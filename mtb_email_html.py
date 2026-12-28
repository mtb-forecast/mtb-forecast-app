#!/usr/bin/env python3
"""
mtb_email_html.py — Report de trilhas por email.

Lê veredictos já gravados em condicoes + previsao_blocos + favoritos do Supabase,
monta o e-mail (HTML + texto puro) e envia via proxy Vercel (/api/send-email).
Não recalcula o modelo — é um leitor do banco. Só aplica as MESMAS regras de
exibição do app (24/12/2026), pra o e-mail nunca divergir da tela:
  - veredicto: o pior entre 12h e 48h (lib/veredicto.ts selecionarVeredicto) e
    escalado pra "com alerta" quando há alerta visível (veredictoComAlerta);
  - status "fechada" relatado pelos riders nos últimos 7 dias vence o modelo
    (lib/statusTrilha.ts + CardTrilhaAgora.resumirTrilha);
  - solo com drift desde o report (components/condicao/helpers.ts recalcularSolo);
  - vento/rajada em km/h.

Agentes de IA (Claude Duet, Muse, Dots, Gemini Agent) leem este e-mail: a parte em texto puro
tem uma ficha por trilha com rótulos FIXOS ("Status:", "Solo agora:", "Chuva de ontem e hoje:"…).
Não renomear rótulos sem necessidade — prompts de usuários dependem deles. Os prompts estão em
lib/promptsAgentes.ts (página /agentes) e docs/prompt-duet-dashboard.md: mudou aqui, muda lá.

Dica do app (28/12/2026): no fim do e-mail vai a dica do dia (instagram_dicas, a mesma do feed e
do Instagram), num bloco "=== DICA DO APP ===" com "Dica:", "Sobre:", itens "- " e "Nota:", para o
agente de IA ajudar o usuário a usar o app. Interruptor `dica_no_report`; falha = e-mail sem a dica.

Uso:
  python mtb_email_html.py                     # envio normal (respeita dia/horário de cada usuário)
  python mtb_email_html.py --somente a@b.com   # só esse destinatário, ignora preferência de horário
  python mtb_email_html.py --preview pasta/    # não envia: grava .html/.txt de cada usuário na pasta
"""

import argparse
import json
import math
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import sys  # noqa: E402
# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scripts"))
import funcionalidades as ff  # noqa: E402

# ─── Config ───────────────────────────────────────────────────────────────────

SUPABASE_URL = os.getenv("SUPABASE_URL", "https://eydlkvrjopffyqpdstzh.supabase.co")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_SERVICE_KEY")
SEND_SECRET  = os.getenv("SEND_EMAIL_SECRET")
APP_URL      = "https://www.mtbforecaster.com.br"
# Logo em PNG com URL absoluta (cliente de e-mail não mostra SVG). www responde sem redirecionar.
LOGO_PNG     = f"{APP_URL}/brand/horizontal-fundo-escuro-1600.png"
PREFS_URL    = f"{APP_URL}/perfil?aba=report"  # rodapé: desativar o report
BRT          = timezone(timedelta(hours=-3))

# Janelas fixas de envio do pipeline (ver lib/schedule.ts / mtb-forecast-workflow.yml)
_JANELAS = (6, 12)

# Espelha lib/display.ts DISPLAY_THR
_RAJADA_ALERTA = {"aberta": 25, "fechada": 30}
_RAJADA_TEMPESTADE = 40
# Relatos de status expiram em 7 dias (lib/statusTrilha.ts STATUS_TRILHA_JANELA_DIAS)
_STATUS_JANELA_DIAS = 7
_STATUS_LABEL = {
    "fechada": "Fechada",
    "manutencao": "Bem conservada",
    "sem_manutencao": "Sem manutenção",
    "arvore_caida": "Árvore caída",
    "incendio": "Incêndio florestal",
}
# Chuva prevista abaixo disso não vira alerta/chip (ruído de modelo) — igual ao card
_CHUVA_MIN_MM = 1.0


def _janela_atual(agora: datetime) -> str:
    """Janela de envio mais próxima do horário atual (o script roda logo após o disparo)."""
    mais_proxima = min(_JANELAS, key=lambda h: abs(h - agora.hour))
    return f"{mais_proxima:02d}h"

# Desde 24/12/2026 não há mais escolha de dias/janelas: quem tem o report ligado recebe em
# toda rodada do pipeline. notif_dias/notif_horarios ficam no banco, mas não filtram mais.

# ─── Regras de exibição (espelham o app) ──────────────────────────────────────

# lib/veredicto.ts veredictoSeverity / selecionarVeredicto — nunca "prefira o 12h só
# porque existe" (ver CLAUDE.md).
def _veredicto_severity(v: str | None) -> int:
    u = (v or "").upper()
    if not u:
        return -1
    if "ESPERAR" in u or "EVITAR" in u:
        return 2
    if "ALERTA" in u:
        return 1
    return 0


def _selecionar_veredicto(veredicto: str | None, veredicto_12h: str | None) -> str:
    v48 = (veredicto or "").strip()
    v12 = (veredicto_12h or "").strip()
    if not v12:
        return v48
    if not v48:
        return v12
    return v12 if _veredicto_severity(v12) >= _veredicto_severity(v48) else v48


_ADER_SEV = {"SECO": 0, "GRIP PERFEITO": 1, "BOA ADERÊNCIA - ÚMIDO": 2, "BAIXA ADERÊNCIA": 3}

_SOLO_CURTO = {
    "SECO": "Solo seco",
    "GRIP PERFEITO": "Grip perfeito",
    "BOA ADERÊNCIA - ÚMIDO": "Solo úmido",
    "BAIXA ADERÊNCIA": "Escorregadio",
}


def _deve_alertar_rajada(kmh, exposicao) -> bool:
    if kmh is None:
        return False
    limiar = _RAJADA_ALERTA["aberta"] if (exposicao or "").lower() == "aberta" else _RAJADA_ALERTA["fechada"]
    return float(kmh) >= limiar


def _alertas(row: dict, blocos: list, exposicao) -> list[str]:
    """Alertas visíveis no app (lib/veredicto.ts possuiAlertaVisivel + AlertasSection), em texto."""
    out = []
    raj = row.get("rajada_max_kmh")
    if raj is not None and float(raj) >= _RAJADA_TEMPESTADE:
        out.append(f"Tempestade prevista: rajadas de até {round(float(raj))} km/h (risco de queda de árvore)")
    elif _deve_alertar_rajada(raj, exposicao):
        out.append(f"Rajada prevista de até {round(float(raj))} km/h")
    raj_hist = row.get("alerta_rajada_kmh")
    if _deve_alertar_rajada(raj_hist, exposicao):
        out.append(f"Rajadas registradas nas últimas 48h: {round(float(raj_hist))} km/h (atenção a galhos e árvores)")
    nivel = row.get("alerta_vento_nivel") or 0
    if nivel > 0:
        out.append({1: "Vento moderado a forte nas últimas 48h",
                    2: "Ventos fortes nas últimas 48h — pode haver árvore caída",
                    3: "Vento de tempestade nas últimas 48h — risco alto de obstrução"}[min(int(nivel), 3)])
    chuvosos = [b for b in blocos if (b.get("rain_mm") or 0) > _CHUVA_MIN_MM]
    if chuvosos:
        partes = ", ".join(f"{_fmt_mm(b['rain_mm'])} ({_label_bloco(b)})" for b in chuvosos)
        out.append(f"Chuva prevista: {partes}")
    fut, fut_label = row.get("aderencia_futura_status"), row.get("aderencia_futura_label")
    if fut and fut_label and _ADER_SEV.get(fut, 0) > _ADER_SEV.get(row.get("aderencia_status") or "", 0):
        out.append(f"Solo deve piorar: {fut_label}")
    return out


def _possui_alerta_visivel(row: dict, blocos: list, exposicao) -> bool:
    """lib/veredicto.ts possuiAlertaVisivel — só ESTES sinais escalam "DROP LIBERADO" pra
    "com alerta". A rajada já registrada (alerta_rajada_kmh) aparece na lista de alertas
    mas não muda o status, igual ao app."""
    fut, fut_label = row.get("aderencia_futura_status"), row.get("aderencia_futura_label")
    piora = bool(fut and fut_label and _ADER_SEV.get(fut, 0) > _ADER_SEV.get(row.get("aderencia_status") or "", 0))
    return bool(
        (row.get("alerta_vento_nivel") or 0) > 0
        or _deve_alertar_rajada(row.get("rajada_max_kmh"), exposicao)
        or any((b.get("rain_mm") or 0) > _CHUVA_MIN_MM for b in blocos)
        or piora
    )


def _veredicto_exibido(row: dict, blocos: list, exposicao, status: list) -> tuple[str, str]:
    """(tom, rótulo) — mesma regra do card do app (CardTrilhaAgora.resumirTrilha)."""
    if "fechada" in status:
        return "vermelho", "Trilha fechada"
    base = _selecionar_veredicto(row.get("veredicto"), row.get("veredicto_12h"))
    if not base:
        return "cinza", "Sem dados"
    if base.strip() == "DROP LIBERADO" and _possui_alerta_visivel(row, blocos, exposicao):
        base = "DROP LIBERADO - Veja os alertas"
    sev = _veredicto_severity(base)
    if sev == 2:
        return "vermelho", "Melhor esperar"
    if sev == 1:
        return "amarelo", "Com alerta"
    return "verde", "Liberado"


def _solo_agora(row: dict, blocos: list, agora: datetime) -> dict:
    """Port de recalcularSolo (components/condicao/helpers.ts): drift do acúmulo desde o
    report + horas até o grip, considerando a chuva prevista nos blocos de 6h."""
    try:
        gerado = datetime.fromisoformat(str(row.get("gerado_em")).replace("Z", "+00:00"))
    except Exception:
        return {"ultima_chuva_h": row.get("ultima_chuva_h"), "horas_para_grip": 0.0}
    drift = max(0.0, (agora - gerado).total_seconds() / 3600)
    meia_vida = float(row.get("meia_vida_h") or 24)
    limiar = float(row.get("grip_threshold_ef") or 3.0)
    acc = float(row.get("acumulo_ef") or 0) * math.pow(0.5, drift / meia_vida)
    seca_em = meia_vida * math.log2(acc / limiar) if acc > limiar else 0.0

    gerado_brt = gerado.astimezone(BRT)
    prev_h, prev_acc = 0.0, acc
    fim_chuva, pico = None, 0.0
    for b in blocos:
        try:
            hora_ini = int(str(b.get("label") or "").split("h")[0])
        except ValueError:
            continue
        inicio = gerado_brt.replace(hour=hora_ini, minute=0, second=0, microsecond=0)
        if inicio <= agora:
            continue
        h = (inicio - agora).total_seconds() / 3600
        acc_ini = prev_acc * math.pow(0.5, (h - prev_h) / meia_vida)
        acc_dep = acc_ini + float(b.get("rain_mm") or 0)
        if (b.get("rain_mm") or 0) > 0.5:
            fim_chuva = h + 6
            pico = acc_dep * math.pow(0.5, 6 / meia_vida)
        prev_h, prev_acc = h, acc_dep
    chuva_futura = fim_chuva is not None and pico > limiar
    horas = meia_vida * math.log2(pico / limiar) if chuva_futura else seca_em

    ult = row.get("ultima_chuva_h")
    return {
        "ultima_chuva_h": (float(ult) + drift) if ult is not None else None,
        "horas_para_grip": round(horas, 1),
        "apos_chuva": chuva_futura,
    }

# ─── Formatação ───────────────────────────────────────────────────────────────

def _fmt_mm(v) -> str:
    v = float(v or 0)
    return f"{v:.1f} mm" if v < 10 else f"{round(v)} mm"


def _fmt_horas(h) -> str:
    if h is None:
        return "sem registro"
    h = float(h)
    if h < 1:
        return "há menos de 1h"
    if h < 48:
        return f"há {round(h)}h"
    return f"há {int(h // 24)} dias"


def _fmt_prazo(h: float, apos_chuva: bool) -> str:
    if h <= 0:
        return "já está bom"
    if h < 24:
        txt = f"~{round(h)}h"
    else:
        d, r = int(h // 24), round(h % 24)
        txt = f"~{d}d {r}h" if r else f"~{d}d"
    return f"{txt} depois da chuva prevista" if apos_chuva else f"em {txt}"


def _label_bloco(b: dict) -> str:
    return str(b.get("label") or "").replace("→", "–")


_DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def _proximos_dias(row: dict, agora: datetime) -> list[dict]:
    dias = []
    for n in (1, 2, 3):
        v = row.get(f"fds_d{n}_veredicto")
        if not v:
            continue
        d = (agora + timedelta(days=n)).date()
        tom = "vermelho" if _veredicto_severity(v) == 2 else "amarelo" if _veredicto_severity(v) == 1 else "verde"
        dias.append({
            "data": f"{d.day:02d}/{d.month:02d} {_DIAS_SEMANA[d.weekday()]}",
            "tom": tom,
            "rotulo": {"verde": "Liberado", "amarelo": "Com alerta", "vermelho": "Melhor esperar"}[tom],
            "chuva": row.get(f"fds_d{n}_rain"),
            "pop": row.get(f"fds_d{n}_pop"),
            "tmax": row.get(f"fds_d{n}_temp"),
            "tmin": row.get(f"fds_d{n}_temp_min"),
        })
    return dias

# ─── Supabase ─────────────────────────────────────────────────────────────────

def _get(path: str) -> list:
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{path}",
        headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"},
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read())


def _buscar_usuarios() -> list:
    return _get(
        "profiles"
        "?select=id,email,apelido,nome,regiao"
        "&email=not.is.null&receber_email=eq.true"
    )  # ligado por padrão (default true); o usuário pode desligar no /perfil


def _buscar_favoritos(user_id: str) -> list:
    rows = _get(f"favoritos?select=trilha_id&user_id=eq.{user_id}")
    return [r["trilha_id"] for r in rows if r.get("trilha_id")]


_CAMPOS_COND = ",".join([
    "trilha_id", "gerado_em", "veredicto", "veredicto_12h",
    "aderencia_status", "aderencia_futura_status", "aderencia_futura_label",
    "chuva_solo_48h", "ultima_chuva_h", "acumulo_ef", "meia_vida_h", "grip_threshold_ef",
    "rajada_max_kmh", "alerta_rajada_kmh", "alerta_vento_nivel",
    "texto_dinamico", "frase_secagem", "horarios_chuva",
    *[f"fds_d{n}_{c}" for n in (1, 2, 3) for c in ("veredicto", "rain", "pop", "temp", "temp_min")],
    "trilhas(name,regiao,trail_type,desnivel_m,extensao_km,exposicao,localidades(cidade,estado))",
])


def _buscar_condicoes(trilha_ids: list) -> list:
    """Condições de hoje para os trilha_ids (a mais recente de cada trilha)."""
    hoje = datetime.now(BRT).strftime("%Y-%m-%d")
    rows = _get(
        f"condicoes?select={_CAMPOS_COND}"
        f"&trilha_id=in.({','.join(trilha_ids)})"
        f"&gerado_em=gte.{hoje}T00:00:00"
        f"&order=gerado_em.desc"
    )
    vistos: set = set()
    resultado = []
    for row in rows:
        tid = row.get("trilha_id")
        if tid and tid not in vistos:
            vistos.add(tid)
            resultado.append(row)
    return resultado


def _buscar_blocos(trilha_ids: list) -> dict:
    rows = _get(
        "previsao_blocos?select=trilha_id,bloco,label,rain_mm,pop_max,wind_max,rajada_max"
        f"&trilha_id=in.({','.join(trilha_ids)})&order=bloco"
    )
    out: dict = {}
    for r in rows:
        out.setdefault(r["trilha_id"], []).append(r)
    return out


def _buscar_status(trilha_ids: list) -> dict:
    """Status relatado mais recente (não expirado) por trilha — lib/statusTrilha.ts."""
    desde = (datetime.now(timezone.utc) - timedelta(days=_STATUS_JANELA_DIAS)).isoformat()
    rows = _get(
        "observacoes_trilha?select=trilha_id,status_trilha,created_at"
        f"&trilha_id=in.({','.join(trilha_ids)})&status_trilha=not.is.null"
        f"&created_at=gte.{urllib.parse.quote(desde)}&order=created_at.desc"
    )
    out: dict = {}
    for r in rows:
        tid, st = r.get("trilha_id"), r.get("status_trilha") or []
        if tid and tid not in out and st:
            out[tid] = st
    return out

# Calor e fogo (alertas_trilha, scripts/alertas_risco.py): o mesmo texto do chip do card do app.
# Fogo perto primeiro, depois calor extremo, focos na região e calor forte (lib/alertasRisco.ts).
_ORDEM_RISCO = {"perto": 0, "extremo": 1, "regiao": 2, "forte": 3}
_COR_RISCO = {
    "perto":   ("#FEF2F2", "#FECACA", "#991B1B"),
    "extremo": ("#FFF7ED", "#FED7AA", "#9A3412"),
    "regiao":  ("#FAFAF9", "#E7E5E4", "#44403C"),
    "forte":   ("#FFFBEB", "#FDE68A", "#92400E"),
}


# Dica do app: a postada hoje no Instagram e no feed (ultima_postagem desde 00h BRT) ou, se o e-mail
# sair antes do post (os dois rodam em paralelo depois do pipeline), a próxima do rodízio, a mesma
# que scripts/post_instagram_dica.py vai postar. Assim o e-mail, o feed e o Instagram mostram a mesma.
_CAMPOS_DICA = "id,titulo,subtitulo,itens,rodape,ultima_postagem"


def _buscar_dica_do_dia(agora: datetime) -> dict | None:
    inicio_dia = agora.astimezone(BRT).replace(hour=0, minute=0, second=0, microsecond=0)
    desde = urllib.parse.quote(inicio_dia.astimezone(timezone.utc).isoformat())
    hoje = _get(f"instagram_dicas?select={_CAMPOS_DICA}&ativo=eq.true&ultima_postagem=gte.{desde}"
                "&order=ultima_postagem.desc&limit=1")
    if hoje:
        return hoje[0]
    proxima = _get(f"instagram_dicas?select={_CAMPOS_DICA}&ativo=eq.true"
                   "&order=ultima_postagem.asc.nullsfirst&limit=1")
    return proxima[0] if proxima else None


def _itens_dica(dica: dict) -> list[str]:
    itens = dica.get("itens") or []
    if isinstance(itens, str):  # jsonb pode vir serializado
        try:
            itens = json.loads(itens)
        except ValueError:
            itens = []
    out = []
    for it in itens:
        texto = (it.get("texto") if isinstance(it, dict) else str(it) if it else "") or ""
        if texto.strip():
            out.append(texto.strip())
    return out


def _dica_texto(dica: dict | None) -> list[str]:
    """Bloco fixo para agentes de IA: '=== DICA DO APP ===', 'Dica:', 'Sobre:', itens '- ', 'Nota:'."""
    if not dica or not (dica.get("titulo") or "").strip():
        return []
    linhas = ["=== DICA DO APP ===", f"Dica: {dica['titulo'].strip()}"]
    if (dica.get("subtitulo") or "").strip():
        linhas.append(f"Sobre: {dica['subtitulo'].strip()}")
    linhas += [f"- {t}" for t in _itens_dica(dica)]
    if (dica.get("rodape") or "").strip():
        linhas.append(f"Nota: {dica['rodape'].strip()}")
    return linhas + [""]


def _dica_html(dica: dict | None) -> str:
    if not dica or not (dica.get("titulo") or "").strip():
        return ""
    sub = (f'<div style="font-size:13px;color:#4A5042;margin-top:4px;line-height:1.5">{_esc(dica["subtitulo"])}</div>'
           if (dica.get("subtitulo") or "").strip() else "")
    itens = "".join(f'<div style="font-size:13px;color:#2A2E25;line-height:1.5;margin-top:6px">• {_esc(t)}</div>'
                    for t in _itens_dica(dica))
    nota = (f'<div class="ts" style="margin-top:10px">{_esc(dica["rodape"])}</div>'
            if (dica.get("rodape") or "").strip() else "")
    return (f'<table class="card" width="100%" cellpadding="0" cellspacing="0"><tr><td style="padding:14px">'
            f'<div class="k" style="color:#6D28D9">💡 Dica do app</div>'
            f'<div class="c" style="font-size:20px;margin-top:4px;line-height:1.1">{_esc(dica["titulo"])}</div>'
            f'{sub}{itens}{nota}</td></tr></table>\n')


def _buscar_alertas_risco(trilha_ids: list) -> dict:
    agora = urllib.parse.quote(datetime.now(timezone.utc).isoformat())
    rows = _get(
        "alertas_trilha?select=trilha_id,tipo,nivel,titulo,chip,texto"
        f"&trilha_id=in.({','.join(trilha_ids)})&valido_ate=gt.{agora}"
    )
    out: dict = {}
    for r in sorted(rows, key=lambda x: _ORDEM_RISCO.get(x.get("nivel"), 9)):
        out.setdefault(r["trilha_id"], []).append(r)
    return out

# ─── Montagem da ficha (fonte única pro HTML e pro texto) ─────────────────────

def _prazo_solo(aderencia: str, solo: dict) -> str:
    if not aderencia:
        return "sem dados"
    if solo.get("apos_chuva") or aderencia in ("BOA ADERÊNCIA - ÚMIDO", "BAIXA ADERÊNCIA"):
        return _fmt_prazo(solo["horas_para_grip"], solo.get("apos_chuva", False))
    return "já está bom"


_ORDEM_TOM = {"verde": 0, "amarelo": 1, "vermelho": 2, "cinza": 3}


def _ficha(row: dict, blocos: list, status: list, agora: datetime, riscos: list | None = None) -> dict:
    t = row.get("trilhas") or {}
    exposicao = t.get("exposicao")
    tom, rotulo = _veredicto_exibido(row, blocos, exposicao, status)
    solo = _solo_agora(row, blocos, agora)
    aderencia = (row.get("aderencia_status") or "").strip()
    loc = t.get("localidades") or {}
    local = ", ".join(x for x in (loc.get("cidade"), loc.get("estado") or t.get("regiao")) if x) or (t.get("regiao") or "")
    tipo = "Bike Park" if t.get("trail_type") == "bikepark" else "Trilha natural"
    fisico = []
    if t.get("desnivel_m"):
        fisico.append(f"{t['desnivel_m']}m desnível")
    if t.get("extensao_km"):
        fisico.append(f"{t['extensao_km']}km")
    chuva24 = sum(float(b.get("rain_mm") or 0) for b in blocos)
    raj24 = max([float(b.get("rajada_max") or 0) for b in blocos] or [0]) or row.get("rajada_max_kmh")
    return {
        "id": row.get("trilha_id"),
        "nome": t.get("name") or "Trilha",
        "local": local,
        "meta": " · ".join([tipo, *fisico]),
        "tom": tom,
        "rotulo": rotulo,
        "solo": _SOLO_CURTO.get(aderencia, "Sem dados"),
        "prazo": _prazo_solo(aderencia, solo),
        "chuva48": row.get("chuva_solo_48h"),
        "ultima": _fmt_horas(solo["ultima_chuva_h"]),
        "chuva24": chuva24,
        "blocos": blocos,
        "rajada24": round(float(raj24)) if raj24 else None,
        "alertas": _alertas(row, blocos, exposicao),
        "riscos": riscos or [],
        "status": [_STATUS_LABEL.get(s, s) for s in status],
        "dias": _proximos_dias(row, agora),
        "analise": (row.get("texto_dinamico") or row.get("frase_secagem") or "").strip(),
        "link": f"{APP_URL}/trilhas/{row.get('trilha_id')}" if row.get("trilha_id") else APP_URL,
    }


def _resumo(fichas: list) -> dict:
    c = {"verde": 0, "amarelo": 0, "vermelho": 0, "cinza": 0}
    for f in fichas:
        c[f["tom"]] += 1
    return c


def _resumo_texto(c: dict) -> str:
    partes = [f"{c['verde']} liberada{'s' if c['verde'] != 1 else ''}",
              f"{c['amarelo']} com alerta",
              f"{c['vermelho']} melhor esperar"]
    if c["cinza"]:
        partes.append(f"{c['cinza']} sem dados")
    return " · ".join(partes)

# ─── Texto puro (lido por agentes de IA) ──────────────────────────────────────

def _dia_texto(d: dict) -> str:
    txt = f"{d['data']}: {d['rotulo']}, chuva {_fmt_mm(d['chuva'])}"
    if d.get("pop") is not None:
        txt += f" ({d['pop']}% de chance)"
    if d.get("tmax") is not None and d.get("tmin") is not None:
        txt += f", {d['tmax']}°/{d['tmin']}°"
    return txt


def _alertas_texto(f: dict) -> list:
    # Calor e fogo primeiro, com o mesmo título e texto do app
    return [f"{r.get('titulo')}: {r.get('texto')}" for r in f["riscos"]] + list(f["alertas"])


def _gerar_texto(apelido: str, fichas: list, data_hora: str, dica: dict | None = None) -> str:
    c = _resumo(fichas)
    linhas = [
        "MTB FORECASTER — REPORT DAS SUAS TRILHAS",
        f"Para: {apelido}",
        f"Gerado em: {data_hora} (horário de Brasília)",
        f"Resumo: {_resumo_texto(c)}",
        f"Total de trilhas: {len(fichas)}",
        "",
        "Legenda — Status: Liberado (pode ir), Com alerta (pode ir, veja os alertas), "
        "Melhor esperar (não recomendado agora), Trilha fechada (relato de rider), Sem dados.",
        "",
    ]
    for i, f in enumerate(fichas, 1):
        dias = " | ".join(_dia_texto(d) for d in f["dias"]) or "sem previsão"
        blocos = " | ".join(f"{_label_bloco(b)}: {_fmt_mm(b.get('rain_mm'))}" for b in f["blocos"]) or "sem previsão"
        linhas += [
            f"=== TRILHA {i}/{len(fichas)}: {f['nome']} ===",
            f"Local: {f['local']} · {f['meta']}",
            f"Status: {f['rotulo'].upper()}",
            f"Solo agora: {f['solo']}",
            f"Solo bom: {f['prazo']}",
            f"Chuva de ontem e hoje: {_fmt_mm(f['chuva48']) if f['chuva48'] is not None else 'sem dado'}",
            f"Última chuva: {f['ultima']}",
            f"Chuva prevista 24h: {_fmt_mm(f['chuva24'])} ({blocos})",
            f"Rajada máxima prevista 24h: {str(f['rajada24']) + ' km/h' if f['rajada24'] else 'sem dado'}",
            f"Alertas: {'; '.join(_alertas_texto(f)) if _alertas_texto(f) else 'nenhum'}",
            f"Status dos riders (7 dias): {', '.join(f['status']) if f['status'] else 'nenhum relato'}",
            f"Próximos dias: {dias}",
            f"Análise: {f['analise'] or 'sem análise'}",
            f"Detalhes: {f['link']}",
            "",
        ]
    linhas += _dica_texto(dica)
    linhas += [
        f"App: {APP_URL}",
        f"Para desativar o report: {PREFS_URL}",
    ]
    return "\n".join(linhas)

# ─── HTML ─────────────────────────────────────────────────────────────────────

_COR = {
    "verde":    {"ponto": "#22C55E", "texto": "#15803D", "fundo": "#ECFDF3"},
    "amarelo":  {"ponto": "#F59E0B", "texto": "#B45309", "fundo": "#FFFBEB"},
    "vermelho": {"ponto": "#EF4444", "texto": "#B91C1C", "fundo": "#FEF2F2"},
    "cinza":    {"ponto": "#C4C8BE", "texto": "#6B7066", "fundo": "#F4F5F0"},
}
_MONO = "'DM Mono',SFMono-Regular,Menlo,Consolas,monospace"
_SANS = "'Helvetica Neue',Helvetica,Arial,sans-serif"
_COND = "'Barlow Condensed','Arial Narrow',Helvetica,Arial,sans-serif"


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;"))


# Estilos em classes (Gmail aceita <style> no <head>): com estilo inline repetido em
# cada célula, 25 trilhas passavam de 180 KB e o Gmail corta a mensagem em ~102 KB —
# o agente de IA que lê o e-mail veria só metade. Manter o HTML enxuto.
_CSS = (
    f"body{{margin:0;padding:0;background:#F5F6F2;font-family:{_SANS}}}"
    f".m{{font-family:{_MONO}}}"
    f".k{{font-family:{_MONO};font-size:9px;letter-spacing:1px;text-transform:uppercase;color:#9AA093}}"
    f".c{{font-family:{_COND};font-weight:700;color:#161914}}"
    ".t{background:#F8F9F5;border:1px solid #ECEEE8;border-radius:10px;padding:9px 10px}"
    ".tv{font-size:17px;margin-top:3px;line-height:1.1}"
    f".ts{{font-family:{_MONO};font-size:10px;color:#9AA093;margin-top:3px}}"
    ".d{border:1px solid #ECEEE8;border-radius:10px;padding:8px;text-align:center}"
    f".dl{{font-family:{_MONO};font-size:10px;color:#6B7066}}"
    f".ds{{font-family:{_MONO};font-size:9.5px;font-weight:600;text-transform:uppercase;margin-top:4px}}"
    f".dv{{font-family:{_MONO};font-size:10.5px;color:#4A5042;margin-top:4px}}"
    ".card{margin-bottom:12px;border-radius:16px;border:1px solid #E3E6DD;background:#FFFFFF}"
    ".al{background:#FFFBEB;border:1px solid #FDE68A;border-radius:10px;padding:8px 12px;margin-top:10px}"
    ".ai{font-size:12px;color:#92400E;line-height:1.45;margin-top:4px}"
    ".an{background:#F8F9F5;border-radius:8px;padding:10px 12px;margin-top:12px;font-size:13px;line-height:1.55;color:#2A2E25}"
    f".lk{{font-family:{_MONO};font-size:11.5px;color:#4A5042;font-weight:600;text-decoration:none}}"
    ".r{border-collapse:separate;width:100%}"
)


def _tile(rotulo: str, valor: str, sub: str = "", cor_valor: str = "") -> str:
    cor = f' style="color:{cor_valor}"' if cor_valor else ""
    sub_html = f'<div class="ts">{_esc(sub)}</div>' if sub else ""
    return (f'<td width="25%" valign="top" style="padding:3px"><div class="t"><div class="k">{_esc(rotulo)}</div>'
            f'<div class="c tv"{cor}>{_esc(valor)}</div>{sub_html}</div></td>')


def _dia_celula(d: dict, largura: int) -> str:
    chuva = _esc(_fmt_mm(d["chuva"])) + (f" · {d['pop']}%" if d.get("pop") is not None else "")
    temp = (f'<div class="ts" style="margin-top:2px">{d["tmax"]}° / {d["tmin"]}°</div>'
            if d.get("tmax") is not None and d.get("tmin") is not None else "")
    return (f'<td width="{largura}%" valign="top" style="padding:3px"><div class="d"><div class="dl">{_esc(d["data"])}</div>'
            f'<div class="ds" style="color:{_COR[d["tom"]]["texto"]}">● {_esc(d["rotulo"])}</div>'
            f'<div class="dv">{chuva}</div>{temp}</div></td>')


def _card(f: dict) -> str:
    cor = _COR[f["tom"]]
    chuva48 = _fmt_mm(f["chuva48"]) if f["chuva48"] is not None else "—"
    sub_solo = f"bom {f['prazo']}" if f["prazo"].startswith("em ") else (f["prazo"] if f["prazo"] not in ("já está bom", "sem dados") else "")
    tiles = "".join([
        _tile("Solo", f["solo"], sub_solo),
        _tile("Última chuva", f["ultima"].replace("há ", "")),
        _tile("Chuva ontem e hoje", chuva48),
        _tile("Prevista 24h", _fmt_mm(f["chuva24"]), f"rajada {f['rajada24']} km/h" if f["rajada24"] else "",
              "#2563EB" if f["chuva24"] >= _CHUVA_MIN_MM else ""),
    ])
    riscos_html = ""
    for r in f["riscos"]:
        fundo, borda, cor_txt = _COR_RISCO.get(r.get("nivel"), _COR_RISCO["forte"])
        riscos_html += (f'<div style="background:{fundo};border:1px solid {borda};border-radius:10px;padding:8px 12px;margin-top:10px">'
                        f'<div style="font-size:12px;font-weight:700;color:{cor_txt}">{"🔥" if r.get("tipo") == "incendio" else "🌡"} {_esc(r.get("titulo"))}</div>'
                        f'<div style="font-size:12px;color:{cor_txt};line-height:1.45;margin-top:3px">{_esc(r.get("texto"))}</div></div>')
    alertas_html = riscos_html
    if f["alertas"]:
        itens = "".join(f'<div class="ai">⚠ {_esc(a)}</div>' for a in f["alertas"])
        alertas_html += f'<div class="al"><div class="k" style="color:#B45309">Alertas</div>{itens}</div>'
    status_html = (f'<div style="font-size:12px;color:#3730A3;margin-top:10px">👥 Riders relataram: <b>{_esc(", ".join(f["status"]))}</b></div>'
                   if f["status"] else "")
    dias_html = ""
    if f["dias"]:
        cels = "".join(_dia_celula(d, 100 // len(f["dias"])) for d in f["dias"])
        dias_html = (f'<div class="k" style="margin:12px 0 2px">Próximos dias</div>'
                     f'<table class="r" cellpadding="0" cellspacing="0" style="margin:0 -3px"><tr>{cels}</tr></table>')
    analise_html = (f'<div class="an" style="border-left:3px solid {cor["ponto"]}">{_esc(f["analise"])}</div>'
                    if f["analise"] else "")
    return (
        f'<table class="card" width="100%" cellpadding="0" cellspacing="0"><tr><td style="padding:14px 14px 4px">'
        f'<div class="m" style="font-size:11px;font-weight:600;letter-spacing:1px;text-transform:uppercase;color:{cor["texto"]}">'
        f'<span style="color:{cor["ponto"]}">●</span> {_esc(f["rotulo"])}</div>'
        f'<div class="c" style="font-size:22px;margin-top:4px;line-height:1.1">{_esc(f["nome"])}</div>'
        f'<div class="m" style="font-size:10.5px;color:#9AA093;margin-top:3px">{_esc(f["local"])} · {_esc(f["meta"])}</div>'
        f'<table class="r" cellpadding="0" cellspacing="0" style="margin:10px -3px 0"><tr>{tiles}</tr></table>'
        f'{alertas_html}{status_html}{dias_html}{analise_html}</td></tr>'
        f'<tr><td style="padding:10px 14px 12px"><a class="lk" href="{f["link"]}">Ver detalhes no app →</a></td></tr></table>\n'
    )


def _gerar_html(apelido: str, fichas: list, data_hora: str, dica: dict | None = None) -> str:
    c = _resumo(fichas)
    blocos_resumo = "".join(
        f'<td width="33%" style="padding:3px"><div style="background:#1E211B;border:1px solid #2E3229;border-radius:12px;padding:9px 11px">'
        f'<div class="k"><span style="color:{cor}">●</span> {rot}</div>'
        f'<div class="c" style="font-size:26px;color:{cor};line-height:1.1;margin-top:3px">{n}</div></div></td>'
        for rot, cor, n in (("Liberadas", "#4ADE80", c["verde"]), ("Com alerta", "#FBBF24", c["amarelo"]),
                            ("Esperar", "#F87171", c["vermelho"]))
    )
    cards_html = "".join(_card(f) for f in fichas) + _dica_html(dica)
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Report das suas trilhas — {_esc(data_hora)}</title><style>{_CSS}</style></head>
<body style="margin:0;padding:0;background:#F5F6F2;font-family:{_SANS}">
<div style="display:none;max-height:0;overflow:hidden">{_esc(_resumo_texto(c))}</div>
<table width="100%" cellpadding="0" cellspacing="0" style="background:#F5F6F2;padding:24px 12px"><tr><td align="center">
<table width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%">
<tr><td style="background:#141612;border-radius:18px 18px 0 0;padding:24px 20px 18px">
<img src="{LOGO_PNG}" width="156" height="45" alt="MTB Forecaster" style="display:block;border:0;outline:none;text-decoration:none;width:156px;height:45px">
<div class="m" style="font-size:10.5px;letter-spacing:1.5px;text-transform:uppercase;color:#9AA093;margin-top:16px">{_esc(data_hora)}</div>
<div class="c" style="font-size:30px;font-weight:800;text-transform:uppercase;color:#F4F3EF;line-height:1;margin-top:8px">Suas trilhas agora</div>
<div style="font-size:13px;color:#C9CDC4;margin-top:6px">Olá, {_esc(apelido)}! Este é o report das suas {len(fichas)} trilhas monitoradas.</div>
<table class="r" cellpadding="0" cellspacing="0" style="margin:14px -3px 0"><tr>{blocos_resumo}</tr></table>
</td></tr>
<tr><td style="background:#ECEEE8;padding:14px 12px 4px">
{cards_html}</td></tr>
<tr><td style="background:#ECEEE8;padding:4px 12px 20px;text-align:center">
<a href="{APP_URL}" style="display:inline-block;padding:12px 28px;background:#141612;color:#F4F3EF;font-size:14px;font-weight:700;border-radius:12px;text-decoration:none">Abrir MTB Forecaster →</a>
</td></tr>
<tr><td style="background:#141612;border-radius:0 0 18px 18px;padding:14px 20px;text-align:center">
<div class="m" style="font-size:11px;color:#9AA093">mtbforecaster.com.br</div>
<div style="font-size:11px;margin-top:6px"><a href="{PREFS_URL}" style="color:#C9CDC4;text-decoration:underline">Desativar o report por e-mail</a></div>
</td></tr>
</table></td></tr></table>
</body></html>"""

# ─── Envio ────────────────────────────────────────────────────────────────────

def _enviar(destinatario: str, assunto: str, html: str, texto: str) -> bool:
    if not SEND_SECRET:
        print("  [Email] SEND_EMAIL_SECRET ausente — email não enviado")
        return False

    payload = json.dumps({
        "to":      destinatario,
        "subject": assunto,
        "html":    html,
        "text":    texto,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{APP_URL}/api/send-email",
        data=payload,
        method="POST",
        headers={"Authorization": f"Bearer {SEND_SECRET}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            r.read()
        return True
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"  [Email] HTTP {exc.code}: {body}")
        return False
    except Exception as exc:
        print(f"  [Email] Erro: {exc}")
        return False

# ─── Main ─────────────────────────────────────────────────────────────────────

def montar_email(apelido: str, rows: list, blocos: dict, status: dict, agora: datetime,
                 riscos: dict | None = None, dica: dict | None = None) -> tuple[str, str, str] | None:
    riscos = riscos or {}
    fichas = [_ficha(r, blocos.get(r.get("trilha_id"), []), status.get(r.get("trilha_id"), []), agora,
                     riscos.get(r.get("trilha_id"))) for r in rows]
    if not fichas:
        return None
    fichas.sort(key=lambda f: (_ORDEM_TOM[f["tom"]], f["nome"].lower()))
    data_hora = agora.strftime("%d/%m/%Y %H:%M")
    c = _resumo(fichas)
    assunto = f"Suas trilhas {agora.strftime('%d/%m %Hh')}: {_resumo_texto(c)}"
    return assunto, _gerar_html(apelido, fichas, data_hora, dica), _gerar_texto(apelido, fichas, data_hora, dica)


def main() -> None:
    ap = argparse.ArgumentParser(description="Report de trilhas por e-mail")
    ap.add_argument("--somente", help="envia só para este e-mail, ignorando preferência de dia/horário")
    ap.add_argument("--preview", help="não envia: grava os e-mails (.html/.txt) nesta pasta")
    args = ap.parse_args()

    if not SUPABASE_KEY:
        print("[Email] SUPABASE_SERVICE_ROLE_KEY ausente — abortando")
        return

    agora         = datetime.now(BRT)
    janela_atual  = _janela_atual(agora)
    print(f"\n[MTB Email] {agora:%d-%m-%Y %H:%M} — janela {janela_atual} — iniciando...")

    try:
        usuarios = _buscar_usuarios()
    except Exception as exc:
        print(f"[Email] Erro ao buscar usuários: {exc}")
        return

    if args.somente:
        usuarios = [u for u in usuarios if (u.get("email") or "").lower() == args.somente.lower()]
        print(f"  --somente: {len(usuarios)} usuário(s) com esse e-mail")

    if not usuarios:
        print("  Nenhum usuário com report ativado")
        return

    print(f"  {len(usuarios)} usuário(s) com report ativado")

    # Dica do app: uma consulta por rodada, igual para todos. Falha ou interruptor desligado =
    # e-mail sem a dica (nunca segura o report).
    dica = None
    if ff.ligado("dica_no_report"):
        try:
            dica = _buscar_dica_do_dia(agora)
            print(f"  Dica do app: #{dica['id']} {dica.get('titulo')}" if dica else "  Dica do app: nenhuma ativa")
        except Exception as exc:
            print(f"  [Email] Dica do app indisponível: {exc}")
    else:
        print("  Dica do app: desligada em /admin/funcionalidades")

    for u in usuarios:
        uid   = u.get("id")
        email = u.get("email")
        if not uid or not email:
            continue

        apelido = u.get("apelido") or u.get("nome") or email.split("@")[0]
        try:
            fav_ids = _buscar_favoritos(uid)
            rows = _buscar_condicoes(fav_ids) if fav_ids else []
            ids = [r["trilha_id"] for r in rows]
            blocos = _buscar_blocos(ids) if ids else {}
            status = _buscar_status(ids) if ids else {}
        except Exception as exc:
            print(f"  [Email] Erro ao buscar dados de {email}: {exc}")
            continue

        # Calor e fogo: falha aqui não segura o e-mail (sai sem esses alertas)
        try:
            riscos = _buscar_alertas_risco(ids) if ids else {}
        except Exception as exc:
            print(f"  [Email] Alertas de calor/fogo indisponíveis: {exc}")
            riscos = {}

        email_pronto = montar_email(apelido, rows, blocos, status, agora, riscos, dica)
        if not email_pronto:
            print(f"  {email}: sem trilhas com dados hoje — pulando")
            continue
        assunto, html, texto = email_pronto

        if args.preview:
            os.makedirs(args.preview, exist_ok=True)
            base = os.path.join(args.preview, uid)
            with open(base + ".html", "w", encoding="utf-8") as fh:
                fh.write(html)
            with open(base + ".txt", "w", encoding="utf-8") as fh:
                fh.write(f"Assunto: {assunto}\n\n{texto}")
            print(f"  {email}: preview gravado em {base}.html/.txt")
            continue

        print(f"  Enviando para {email} ({len(rows)} trilha(s))...")
        ok = _enviar(email, assunto, html, texto)
        print(f"  {'✉️  Enviado' if ok else '❌  Falhou'}")


if __name__ == "__main__":
    main()
