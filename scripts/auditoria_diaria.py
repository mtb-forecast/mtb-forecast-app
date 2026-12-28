#!/usr/bin/env python3
"""
auditoria_diaria.py — procura incoerências no que o app está mostrando e manda aos admins um
resumo do que precisa ser feito (27/12/2026).

Só lê: não grava em tabela nenhuma nem mexe no pipeline. Roda uma vez por dia
(`auditoria-diaria.yml`). O e-mail sai pelo `alerta_admin.py` e pode ser lido por um agente de IA
no Gmail (Duet, Muse): o texto tem rótulos fixos ("Status:", "O que fazer:", "Achados:").

Etapas:
1. Checagens determinísticas (sem IA) sobre o banco e o GitHub Actions: cada uma vira um "achado"
   com nível vermelho/amarelo. As regras vêm do CLAUDE.md (invariantes e lições).
2. Claude escreve "o que precisamos fazer" a partir dos achados. Pedido do usuário: Claude, não
   DeepSeek. Se o Claude falhar, sai a lista dos achados montada aqui (`resumo_local`).
3. Grava o JSON para o `alerta_admin.py --de-arquivo` (assunto 🟢/🟡/🔴).

Interruptor: `auditoria_diaria` em /admin/funcionalidades.
Env: SUPABASE_URL, SUPABASE_SERVICE_KEY, ANTHROPIC_API_KEY (opcional), GITHUB_TOKEN e
GITHUB_REPOSITORY (opcionais, para ver workflows que falharam), RELATORIO_ARQUIVO.
Só biblioteca padrão. `--dry-run` imprime o relatório e não chama o Claude.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import funcionalidades as ff  # noqa: E402

# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

BRT = timezone(timedelta(hours=-3))

CLAUDE_MODEL = "claude-opus-5-5"
CLAUDE_URL = "https://api.anthropic.com/v1/messages"

VERMELHO, AMARELO = "vermelho", "amarelo"
_EMOJI = {VERMELHO: "🔴", AMARELO: "🟡"}

# Limiares das checagens (mudou a regra do app, revisar aqui)
HORAS_REPORT_VELHO = 26          # pipeline roda todo dia às 06h; mais que isso = rodada perdida
MIN_TRILHAS_DISTRIBUICAO = 10
PCT_ESPERAR_SUSPEITO = 0.5       # out–dez/2026: 85–99% em MELHOR ESPERAR por bug de chuva
PCT_CHUVA_12H_SUSPEITO = 0.8
FALHA_API_PCT = 0.10
FALHA_API_MIN = 3
DIAS_SEM_NOTICIA = 3
DIAS_PROVA_SEM_COORD = 42        # contagem regressiva começa 6 semanas antes
MAX_EXEMPLOS = 5

_RE_LIBERA = re.compile(r"\b(drop liberado|liberad[ao]|pode ir sem medo|bora pedalar|pode pedalar tranquil)", re.I)
# "umidade" (os mm no solo) não conta, só o solo descrito como úmido
_RE_SOLO_UMIDO = re.compile(r"\b([úu]mid[oa]s?|molhad[oa]s?|encharcad[oa]s?|lamacent[oa]s?|barrent[oa]s?)\b", re.I)


# ── utilitários ──────────────────────────────────────────────────────────────

def achado(nivel: str, area: str, titulo: str, detalhe: str, exemplos: list[str] | None = None) -> dict:
    return {"nivel": nivel, "area": area, "titulo": titulo, "detalhe": detalhe,
            "exemplos": (exemplos or [])[:MAX_EXEMPLOS], "total_exemplos": len(exemplos or [])}


def _dt(txt) -> datetime | None:
    if not txt:
        return None
    try:
        return datetime.fromisoformat(str(txt).replace("Z", "+00:00"))
    except ValueError:
        return None


def _dados_json(v) -> dict:
    """`condicoes.dados_json` é jsonb com uma string JSON dentro (dupla codificação)."""
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return {}
    return v if isinstance(v, dict) else {}


def gravidade(veredicto: str | None) -> int:
    """Mesma ordem de `selecionarVeredicto` (lib/veredicto.ts): ESPERAR/EVITAR > ALERTA > resto."""
    v = (veredicto or "").upper()
    if "ESPERAR" in v or "EVITAR" in v:
        return 2
    if "ALERTA" in v:
        return 1
    return 0


def veredicto_exibido(c: dict) -> str:
    v48, v12 = c.get("veredicto") or "", c.get("veredicto_12h") or ""
    return v12 if gravidade(v12) > gravidade(v48) else v48


def monitorada(c: dict) -> bool:
    s = (c.get("aderencia_status") or "").upper()
    return bool(s) and s != "SEM FAVORITO"


# ── checagens (puras, testadas em tests/test_auditoria_diaria.py) ────────────

def checar_condicoes(rows: list[dict], nomes: dict[str, str], agora: datetime) -> list[dict]:
    out: list[dict] = []
    nome = lambda c: nomes.get(c.get("trilha_id"), str(c.get("trilha_id"))[:8])  # noqa: E731

    sem_fav_12h = [nome(c) for c in rows
                   if (c.get("aderencia_status") or "").upper() == "SEM FAVORITO" and c.get("veredicto_12h")
                   # o pipeline grava "Favorite esta trilha..." de propósito; só veredicto de verdade conta
                   and "FAVORITE" not in c["veredicto_12h"].upper()]
    if sem_fav_12h:
        out.append(achado(VERMELHO, "Hourly", "veredicto_12h gravado em trilha SEM FAVORITO",
                          f"{len(sem_fav_12h)} trilha(s) sem modelo de solo com veredicto de 12h; o card "
                          "mostra 'Melhor esperar'/'Veja os alertas' sem base (regra do Hourly, 23/12/2026).",
                          sem_fav_12h))

    mon = [c for c in rows if monitorada(c)]

    velhas = []
    for c in mon:
        ref = _dt(c.get("historico_atualizado_em")) or _dt(c.get("gerado_em"))
        if ref is None or (agora - ref).total_seconds() / 3600 > HORAS_REPORT_VELHO:
            velhas.append(nome(c))
    if velhas:
        out.append(achado(VERMELHO, "Pipeline", "Report do pipeline desatualizado",
                          f"{len(velhas)} de {len(mon)} trilhas monitoradas sem rodada completa há mais de "
                          f"{HORAS_REPORT_VELHO}h. Conferir se o pipeline das 06h rodou.", velhas))

    libera, umido, sem_texto = [], [], []
    for c in mon:
        texto = c.get("texto_dinamico") or ""
        if not texto.strip():
            sem_texto.append(nome(c))
            continue
        if gravidade(veredicto_exibido(c)) == 2 and _RE_LIBERA.search(texto):
            libera.append(f"{nome(c)} ({veredicto_exibido(c)})")
        ad = (c.get("aderencia_status") or "").upper()
        if (ad == "SECO" or "GRIP PERFEITO" in ad) and _RE_SOLO_UMIDO.search(texto):
            m = _RE_SOLO_UMIDO.search(texto)
            umido.append(f"{nome(c)} ({ad}, texto diz \"{m.group(0)}\")")
    if libera:
        out.append(achado(VERMELHO, "Narrativa", "Texto libera a trilha com veredicto de esperar",
                          "O texto_dinamico diz que dá para pedalar e o card mostra MELHOR ESPERAR. "
                          "Era para o _narrativa_contradiz barrar.", libera))
    if umido:
        out.append(achado(AMARELO, "Narrativa", "Texto chama de úmido um solo seco/grip perfeito",
                          "Aderência SECO ou GRIP PERFEITO e o texto descreve o solo como úmido/molhado "
                          "(regra de 27/12/2026, _PADROES_SOLO_UMIDO).", umido))
    if sem_texto:
        out.append(achado(AMARELO, "Narrativa", "Trilha monitorada sem texto de análise",
                          f"{len(sem_texto)} trilha(s) sem texto_dinamico.", sem_texto))

    lag_suspeito = []
    for c in mon:
        conf = _dados_json(c.get("dados_json")).get("chuva_confirmacao") or {}
        if conf.get("lag") != "aceito":
            continue
        metar = (conf.get("metar") or {}).get("estado")
        om = conf.get("om_ceu_mm")
        if metar != "chuva" and isinstance(om, (int, float)) and om < 0.2:
            lag_suspeito.append(f"{nome(c)} (OWM {conf.get('ow_ceu_mm')} mm, modelo {om} mm, METAR {metar})")
    if lag_suspeito:
        out.append(achado(AMARELO, "Chuva", "Chuva do OWM aceita sem METAR e com o modelo em zero",
                          "Pode ser a regra (4) (sem histórico horário), mas também pode ser o lag falso "
                          "do Mobai voltando (invariante 16). Conferir o motivo em dados_json.chuva_confirmacao.",
                          lag_suspeito))

    if len(mon) >= MIN_TRILHAS_DISTRIBUICAO:
        esperar = sum(1 for c in mon if gravidade(veredicto_exibido(c)) == 2)
        if esperar / len(mon) > PCT_ESPERAR_SUSPEITO:
            out.append(achado(AMARELO, "Modelo", "Muitas trilhas em MELHOR ESPERAR",
                              f"{esperar} de {len(mon)} ({esperar / len(mon):.0%}). Pode ser o tempo, mas foi "
                              "assim que a contaminação de out–dez/2026 apareceu. Conferir com o céu real."))
        chuva12 = sum(1 for c in mon if isinstance(c.get("ultima_chuva_h"), (int, float)) and c["ultima_chuva_h"] < 12)
        if chuva12 / len(mon) > PCT_CHUVA_12H_SUSPEITO:
            out.append(achado(AMARELO, "Chuva", "Quase todas as trilhas com 'choveu nas últimas 12h'",
                              f"{chuva12} de {len(mon)} ({chuva12 / len(mon):.0%}) com última chuva < 12h."))
    return out


def checar_falhas_api(rows: list[dict]) -> list[dict]:
    soma: dict[str, list[int]] = {}
    for r in rows:
        chave = f"{r.get('api_name')}/{r.get('endpoint')}"
        s = soma.setdefault(chave, [0, 0])
        s[0] += int(r.get("chamadas") or 0)
        s[1] += int(r.get("falhas") or 0)
    ruins = [f"{k}: {f} falhas em {c} chamadas ({f / c:.0%})"
             for k, (c, f) in sorted(soma.items()) if c and f >= FALHA_API_MIN and f / c >= FALHA_API_PCT]
    if not ruins:
        return []
    return [achado(AMARELO, "APIs", "APIs com muitas falhas nas últimas 24h",
                   "Pela api_usage_log. Conferir se a reserva entrou (regra do fallback no primeiro erro).", ruins)]


def checar_posts(ultima_dica: str | None, ultima_noticia: str | None, agora: datetime) -> list[dict]:
    out = []
    hoje = agora.astimezone(BRT).date()
    d = _dt(ultima_dica)
    if d is None or d.astimezone(BRT).date() < hoje:
        quando = d.astimezone(BRT).strftime("%d/%m %H:%M") if d else "nunca"
        out.append(achado(AMARELO, "Instagram", "Dica do dia não saiu hoje",
                          f"Última dica postada: {quando}. Ela roda no fim do pipeline das 06h."))
    n = _dt(ultima_noticia)
    if n is None or (agora - n).days >= DIAS_SEM_NOTICIA:
        quando = n.astimezone(BRT).strftime("%d/%m") if n else "nunca"
        out.append(achado(AMARELO, "Instagram", f"Sem notícia externa há {DIAS_SEM_NOTICIA}+ dias",
                          f"Última gravada: {quando}. Dia sem notícia é normal; vários seguidos, não."))
    return out


def checar_provas(rows: list[dict], agora: datetime) -> list[dict]:
    hoje = agora.astimezone(BRT).date()
    limite = hoje + timedelta(days=DIAS_PROVA_SEM_COORD)
    sem = []
    for p in rows:
        try:
            ini = datetime.fromisoformat(str(p.get("data_inicio"))).date()
        except ValueError:
            continue
        if hoje <= ini <= limite and (p.get("lat") is None or p.get("lon") is None):
            sem.append(f"{p.get('nome')} ({ini.strftime('%d/%m')}, {p.get('cidade') or 'local a definir'})")
    if not sem:
        return []
    return [achado(AMARELO, "Provas", "Prova próxima sem coordenada",
                   "Sem lat/lon não sai o Story do tempo. Atualizar cidade/uf/lat/lon da linha em provas.", sem)]


def checar_workflows(runs: list[dict]) -> list[dict]:
    falhas: dict[str, int] = {}
    for r in runs:
        if r.get("conclusion") in ("failure", "timed_out", "startup_failure"):
            falhas[r.get("name") or "?"] = falhas.get(r.get("name") or "?", 0) + 1
    if not falhas:
        return []
    return [achado(VERMELHO, "GitHub Actions", "Workflows que falharam nas últimas 24h",
                   "Ver o log de cada um no GitHub Actions.",
                   [f"{n}: {q}x" for n, q in sorted(falhas.items(), key=lambda x: -x[1])])]


# ── relatório ────────────────────────────────────────────────────────────────

def ordenar(achados: list[dict]) -> list[dict]:
    return sorted(achados, key=lambda a: (a["nivel"] != VERMELHO, a["area"]))


def texto_achados(achados: list[dict]) -> str:
    linhas = []
    for a in ordenar(achados):
        linhas.append(f"{_EMOJI[a['nivel']]} [{a['area']}] {a['titulo']}: {a['detalhe']}")
        for e in a["exemplos"]:
            linhas.append(f"   - {e}")
        resto = a["total_exemplos"] - len(a["exemplos"])
        if resto > 0:
            linhas.append(f"   - e mais {resto}")
    return "\n".join(linhas)


def resumo_local(achados: list[dict]) -> str:
    if not achados:
        return "Nada a fazer: nenhuma incoerência encontrada."
    return "\n".join(f"{i}. {a['titulo']} ({a['area']})" for i, a in enumerate(ordenar(achados), 1))


PROMPT_SISTEMA = (
    "Você revisa a auditoria diária do MTB Forecaster, um app que diz se trilhas de mountain bike "
    "estão boas para pedalar (solo, chuva, vento). Recebe uma lista de incoerências encontradas por "
    "checagens automáticas no banco e no GitHub Actions. Escreva em português, para o dono do app, "
    "uma lista numerada curta do que precisa ser feito hoje, da mais urgente para a menos urgente. "
    "Cada item: uma frase com a ação concreta e, se ajudar, onde olhar (tabela, workflow, script). "
    "Junte achados com a mesma causa provável. Não invente problemas nem números que não estão na "
    "lista. Se um achado pode ser só o tempo real (muita chuva de verdade), diga que é para conferir. "
    "Sem markdown, sem títulos, no máximo 8 itens."
)


def motivo_erro_claude(code: int | None, corpo: bytes | str | None) -> str:
    """Motivo legível da falha, para o e-mail dizer por que o resumo não veio do Claude."""
    txt = corpo.decode("utf-8", "replace") if isinstance(corpo, bytes) else (corpo or "")
    if "credit balance" in txt.lower():
        return "sem crédito na API (Plans & Billing no console.anthropic.com)"
    if code in (401, 403):
        return f"chave da API inválida (HTTP {code})"
    if code == 429:
        return "limite de uso da API (HTTP 429)"
    if code is not None and code >= 500:
        return f"API fora do ar (HTTP {code})"
    return f"HTTP {code}" if code is not None else "sem resposta"


def resumir_com_claude(achados: list[dict], chave: str, timeout: int = 120) -> tuple[str | None, str | None]:
    """Claude escreve o 'o que fazer'. Retorna (texto, motivo da falha); com falha, texto None e
    entra o resumo_local."""
    if not achados:
        return None, None
    if not chave:
        return None, "ANTHROPIC_API_KEY ausente"
    corpo = {
        "model": CLAUDE_MODEL,
        "max_tokens": 4000,
        "output_config": {"effort": "medium"},
        "fallbacks": "default",
        "system": PROMPT_SISTEMA,
        "messages": [{"role": "user", "content": "Achados de hoje:\n\n" + texto_achados(achados)}],
    }
    req = urllib.request.Request(CLAUDE_URL, data=json.dumps(corpo).encode(), method="POST", headers={
        "x-api-key": chave, "anthropic-version": "2023-06-01",
        "anthropic-beta": "server-side-fallback-2026-07-01", "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            resp = json.loads(r.read())
    except urllib.error.HTTPError as e:
        corpo = e.read()[:500]
        print(f"[claude] HTTP {e.code}: {corpo!r}")
        return None, motivo_erro_claude(e.code, corpo)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        print(f"[claude] falhou: {e}")
        return None, "sem resposta"
    texto = extrair_texto_claude(resp)
    if texto:
        return texto, None
    return None, "recusou" if resp.get("stop_reason") == "refusal" else "resposta vazia"


def extrair_texto_claude(resp: dict) -> str | None:
    if resp.get("stop_reason") == "refusal":
        print("[claude] recusou")
        return None
    texto = "\n".join(b.get("text", "") for b in resp.get("content") or [] if b.get("type") == "text").strip()
    return texto or None


def _autor_resumo(resumo: str | None, achados: list[dict], motivo: str | None) -> str:
    if resumo:
        return "Claude"
    if not achados:
        return "lista automática (nada para resumir)"
    return f"lista automática (Claude indisponível: {motivo or 'motivo desconhecido'})"


def montar_relatorio(achados: list[dict], resumo: str | None, agora: datetime, n_monitoradas: int,
                     motivo_sem_claude: str | None = None) -> dict:
    verm = sum(1 for a in achados if a["nivel"] == VERMELHO)
    amar = len(achados) - verm
    if verm:
        icone, status = "🔴", f"{verm} problema(s) e {amar} aviso(s)"
    elif amar:
        icone, status = "🟡", f"{amar} aviso(s)"
    else:
        icone, status = "🟢", "tudo coerente"
    dia = agora.astimezone(BRT).strftime("%d/%m/%Y")
    mensagem = "\n".join([
        f"AUDITORIA DIÁRIA MTB FORECASTER · {dia}",
        f"Status: {icone} {status}",
        f"Trilhas monitoradas conferidas: {n_monitoradas}",
        f"Resumo feito por: {_autor_resumo(resumo, achados, motivo_sem_claude)}",
        "",
        "O que fazer:",
        resumo or resumo_local(achados),
        "",
        "Achados:",
        texto_achados(achados) if achados else "Nenhum.",
    ])
    return {"assunto": f"{icone} Auditoria diária: {status}", "mensagem": mensagem, "icone": icone}


# ── leitura (rede) ───────────────────────────────────────────────────────────

def _get(url: str, headers: dict, timeout: int = 30):
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        return json.loads(r.read())


def _sb(sb_url: str, chave: str, caminho: str):
    return _get(f"{sb_url}/rest/v1/{caminho}", {"apikey": chave, "Authorization": f"Bearer {chave}"})


def coletar(sb_url: str, chave: str, agora: datetime) -> tuple[list[dict], int]:
    """Roda as checagens. Falha de uma leitura vira achado amarelo, não derruba as outras."""
    achados: list[dict] = []
    n_mon = 0
    desde = urllib.parse.quote((agora - timedelta(hours=24)).isoformat())

    def tentar(nome: str, fn):
        try:
            achados.extend(fn())
        except (urllib.error.URLError, ValueError, KeyError, TypeError) as e:
            achados.append(achado(VERMELHO, "Auditoria", f"Checagem '{nome}' não rodou", str(e)[:200]))

    def condicoes():
        nonlocal n_mon
        rows = _sb(sb_url, chave, "condicoes?select=trilha_id,aderencia_status,veredicto,veredicto_12h,"
                                  "texto_dinamico,ultima_chuva_h,historico_atualizado_em,gerado_em,dados_json")
        trilhas = _sb(sb_url, chave, "trilhas?select=id,name")
        n_mon = sum(1 for c in rows if monitorada(c))
        return checar_condicoes(rows, {t["id"]: t["name"] for t in trilhas}, agora)

    def falhas_api():
        return checar_falhas_api(_sb(sb_url, chave, f"api_usage_log?select=api_name,endpoint,chamadas,falhas"
                                                    f"&criado_em=gte.{desde}"))

    def posts():
        dica = _sb(sb_url, chave, "instagram_dicas?select=ultima_postagem&ultima_postagem=not.is.null"
                                  "&order=ultima_postagem.desc&limit=1")
        noticia = _sb(sb_url, chave, "noticias_externas?select=created_at&order=created_at.desc&limit=1")
        return checar_posts(dica[0]["ultima_postagem"] if dica else None,
                            noticia[0]["created_at"] if noticia else None, agora)

    def provas():
        return checar_provas(_sb(sb_url, chave, "provas?select=nome,cidade,data_inicio,lat,lon&ativo=eq.true"
                                                "&data_inicio=not.is.null"), agora)

    tentar("condições", condicoes)
    tentar("falhas de API", falhas_api)
    tentar("posts", posts)
    tentar("provas", provas)

    token, repo = os.getenv("GITHUB_TOKEN", ""), os.getenv("GITHUB_REPOSITORY", "")
    if token and repo:
        def workflows():
            data = (agora - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
            resp = _get(f"https://api.github.com/repos/{repo}/actions/runs?per_page=100&created=%3E%3D{data}",
                        {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
            return checar_workflows(resp.get("workflow_runs") or [])
        tentar("workflows", workflows)
    return achados, n_mon


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="imprime o relatório, sem Claude e sem arquivo")
    args = ap.parse_args(argv)

    if not ff.ligado("auditoria_diaria"):
        return 0
    sb_url = os.getenv("SUPABASE_URL", "").rstrip("/")
    chave = os.getenv("SUPABASE_SERVICE_KEY", "")
    if not (sb_url and chave):
        print("✗ Faltam SUPABASE_URL ou SUPABASE_SERVICE_KEY")
        return 1

    agora = datetime.now(timezone.utc)
    achados, n_mon = coletar(sb_url, chave, agora)
    print(texto_achados(achados) or "Nenhum achado.")

    resumo, motivo = (None, "dry-run") if args.dry_run else \
        resumir_com_claude(achados, os.getenv("ANTHROPIC_API_KEY", ""))
    rel = montar_relatorio(achados, resumo, agora, n_mon, motivo)
    if args.dry_run:
        print("\n" + rel["assunto"] + "\n\n" + rel["mensagem"])
        return 0
    arq = os.getenv("RELATORIO_ARQUIVO", "auditoria.json")
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(rel, f, ensure_ascii=False)
    print(f"✓ Relatório em {arq}: {rel['assunto']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
