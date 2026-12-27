#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io as _io
sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = _io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
post_noticia_externa.py — Pesquisa notícias reais de clima extremo no Brasil
(via Tavily Search API) e publica um resumo com as fontes de verdade
retornadas pela busca, no feed do app e no Stories do Instagram.

Peça INDEPENDENTE de noticias_clima (que resume só dados das nossas trilhas).
Aqui o conteúdo vem de uma busca real na web — as fontes exibidas ("fontes")
são exatamente os resultados que a Tavily retornou, nunca inventadas.
NUNCA adicionar selo de fonte que não veio de um resultado real da busca.

Arquitetura (ago/2026): busca (Tavily) e resumo (LLM) são etapas separadas —
diferente do desenho anterior, que usava a tool web_search do Claude para
fazer as duas coisas numa chamada só. Resumo tenta DeepSeek primeiro (mais
barato), com Claude como fallback só de texto (sem tool de busca, já que as
fontes vêm prontas da Tavily) — mesmo padrão de post_noticia_clima.py.

Como desligar no futuro (qualquer uma destas opções basta):
  - Desativar o workflow noticia-externa.yml na aba Actions do GitHub.
  - NOTICIA_EXTERNA_ENABLED=0            desliga a geração inteira.
  - NOTICIA_EXTERNA_INSTAGRAM=0          gera e grava no feed do app, mas não
                                          posta no Instagram.
  - NOTICIA_EXTERNA_ATIVO em lib/feed.ts  some do feed do app, sem tocar aqui.

Uso:
  python scripts/post_noticia_externa.py
  DRY_RUN=1 python scripts/post_noticia_externa.py

Env vars obrigatórias:
  SUPABASE_URL, SUPABASE_SERVICE_KEY, TAVILY_API_KEY

Busca: Tavily e, no primeiro erro dela, a tool web_search do Claude (ANTHROPIC_API_KEY),
com as fontes tiradas dos resultados reais da busca (fontes_da_resposta_busca).

Env vars opcionais:
  DEEPSEEK_API_KEY   provider primário do resumo (recomendado)
  ANTHROPIC_API_KEY  fallback do resumo se DeepSeek falhar/não configurada
  OG_API_BASE, INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_BUSINESS_ACCOUNT_ID
"""

import json
import os
import re
import sys
import time
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades
from mtb_api_logger import log_api, gravar_uso_api
import instagram_comum as ig

SUPABASE_URL   = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY   = os.environ.get("SUPABASE_SERVICE_KEY", "")
TAVILY_KEY     = os.environ.get("TAVILY_API_KEY", "")
DEEPSEEK_KEY   = os.environ.get("DEEPSEEK_API_KEY", "")
ANTHROPIC_KEY  = os.environ.get("ANTHROPIC_API_KEY", "")
OG_API_BASE    = os.environ.get("OG_API_BASE", "https://mtbforecaster.com.br").rstrip("/")

ENABLED        = os.environ.get("NOTICIA_EXTERNA_ENABLED", "1").strip() != "0"
POST_INSTAGRAM = os.environ.get("NOTICIA_EXTERNA_INSTAGRAM", "1").strip() != "0"
DRY_RUN        = os.environ.get("DRY_RUN", "").strip() == "1"

_TAVILY_QUERY = (
    "clima extremo Brasil hoje: seca, temporal, chuva forte, onda de calor, "
    "alerta meteorológico regional"
)

# topic="news" NÃO suporta o parâmetro "country" da Tavily (documentado como
# "Available only if topic is general") — com topic=news ele é silenciosamente
# ignorado e a busca volta a ser global, trazendo notícias de qualquer país
# que bata com termos genéricos como "alerta meteorológico regional" (ex.:
# EUA). Fix: restringir via include_domains a fontes brasileiras em vez de
# depender do country param.
_TAVILY_DOMINIOS_BR = [
    "g1.globo.com",
    "climatempo.com.br",
    "gov.br",
    "inmet.gov.br",
    "cnnbrasil.com.br",
    "uol.com.br",
    "metsul.com",
    "folha.uol.com.br",
    "r7.com",
    "terra.com.br",
]


def _sb_headers() -> dict:
    return {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}


def _parse_json_final(texto: str) -> dict:
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.strip("`").split("\n", 1)[-1]
        if texto.rstrip().endswith("```"):
            texto = texto.rstrip()[:-3]
        texto = texto.strip()
    # O modelo às vezes emenda uma frase antes/depois do JSON mesmo com o
    # prompt pedindo "APENAS JSON" — extrai do primeiro '{' ao último '}'
    # em vez de assumir que a string inteira é o objeto.
    inicio, fim = texto.find("{"), texto.rfind("}")
    if inicio == -1 or fim == -1 or fim < inicio:
        raise RuntimeError(f"Nenhum objeto JSON encontrado no texto final: {texto[:300]!r}")
    return json.loads(texto[inicio:fim + 1])


def _tavily_search(include_domains: list[str] | None) -> list[dict]:
    payload = {
        "api_key": TAVILY_KEY,
        "query": _TAVILY_QUERY,
        "topic": "news",
        "search_depth": "basic",  # 1 crédito/busca — suficiente pra manchete, mais barato que "advanced"
        "days": 1,
        "max_results": 8,
        "include_answer": False,
    }
    if include_domains:
        payload["include_domains"] = include_domains

    r = requests.post("https://api.tavily.com/search", json=payload, timeout=30)
    if not r.ok:
        log_api("tavily", "search", sucesso=0, falhas=1)
        raise RuntimeError(f"Erro na API Tavily: {r.status_code} {r.text}")
    log_api("tavily", "search", sucesso=1)
    return r.json().get("results", [])


def _fontes_tavily() -> list[dict]:
    """Busca real na web via Tavily (topic=news, últimas 24h).

    Tenta primeiro restrito a domínios brasileiros (_TAVILY_DOMINIOS_BR); o
    índice de notícias da Tavily nem sempre tem artigo recente casando com a
    query nesses domínios específicos, e um include_domains vazio de match
    retorna results=[] mesmo quando a Tavily teria achado algo em domínios
    fora da lista. Isso gerou falso negativo ("sem alerta no Brasil hoje")
    num dia com alertas reais confirmados (SP, RJ Serrana, RS em 09/09/2026)
    — se a busca restrita vier vazia, tenta de novo sem a restrição de
    domínio, confiando no filtro de país que já existe no prompt do resumo
    (_build_prompt_resumo) pra descartar trechos não-brasileiros."""
    if not TAVILY_KEY:
        raise RuntimeError("TAVILY_API_KEY não configurada")

    results = _tavily_search(_TAVILY_DOMINIOS_BR)
    if not results:
        print("[Notícia Externa] Busca restrita a domínios BR veio vazia — tentando sem restrição de domínio")
        results = _tavily_search(None)

    fontes = []
    for item in results:
        url = item.get("url")
        if not url:
            continue
        fontes.append({
            "titulo": item.get("title") or url,
            "url": url,
            "resumo": (item.get("content") or "")[:600],
        })
    return fontes


_CLAUDE_BUSCA_MODEL = "claude-haiku-4-5-20251001"

_PROMPT_BUSCA = (
    "Pesquise na web notícias das últimas 24 horas sobre clima extremo no BRASIL: seca, "
    "temporal, chuva forte, onda de calor, alertas meteorológicos regionais (Inmet, Defesa "
    "Civil). Prefira veículos brasileiros (g1, Climatempo, MetSul, CNN Brasil, UOL, gov.br). "
    "Depois, liste em poucas frases o que encontrou, citando as fontes."
)


def fontes_da_resposta_busca(body: dict) -> list[dict]:
    """Extrai as fontes de uma resposta do Claude com a tool web_search.

    Só entram URLs que vieram de um bloco web_search_tool_result (resultado real
    da busca), nunca links escritos pelo modelo no texto. O trecho de cada fonte
    vem das citações (cited_text) que apontam para aquela URL."""
    fontes: dict[str, dict] = {}
    for bloco in body.get("content") or []:
        if bloco.get("type") != "web_search_tool_result":
            continue
        conteudo = bloco.get("content")
        if not isinstance(conteudo, list):  # erro da busca vem como objeto
            continue
        for r in conteudo:
            url = r.get("url")
            if r.get("type") == "web_search_result" and url and url not in fontes:
                fontes[url] = {"titulo": r.get("title") or url, "url": url, "resumo": ""}
    for bloco in body.get("content") or []:
        if bloco.get("type") != "text":
            continue
        for c in bloco.get("citations") or []:
            f = fontes.get(c.get("url") or "")
            trecho = (c.get("cited_text") or "").strip()
            if f is not None and trecho and len(f["resumo"]) < 600:
                f["resumo"] = (f["resumo"] + " " + trecho).strip()[:600]
    return list(fontes.values())[:8]


def _fontes_claude_web_search() -> list[dict]:
    """Reserva da Tavily: busca com a tool web_search do Claude. Última fonte da
    cadeia, então vale uma nova tentativa em erro de rede/5xx/429."""
    if not ANTHROPIC_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY não configurada (reserva da busca)")
    payload = {
        "model": _CLAUDE_BUSCA_MODEL,
        "max_tokens": 2048,  # mínimo com web_search (ver CLAUDE.md)
        "tools": [{
            "type": "web_search_20250305", "name": "web_search", "max_uses": 3,
            "user_location": {"type": "approximate", "country": "BR", "timezone": "America/Sao_Paulo"},
        }],
        "messages": [{"role": "user", "content": _PROMPT_BUSCA}],
    }
    headers = {
        "Content-Type": "application/json",
        "x-api-key": ANTHROPIC_KEY,
        "anthropic-version": "2023-06-01",
    }
    last_err = None
    for attempt in range(2):
        try:
            r = requests.post("https://api.anthropic.com/v1/messages", json=payload, headers=headers, timeout=90)
            if not r.ok:
                last_err = f"HTTP {r.status_code}: {r.text[:300]}"
                if r.status_code < 500 and r.status_code != 429:
                    break
                time.sleep(3)
                continue
            body = r.json()
            usage = body.get("usage", {})
            log_api("anthropic", "web_search",
                    tokens_in=usage.get("input_tokens", 0),
                    tokens_out=usage.get("output_tokens", 0), sucesso=1)
            return fontes_da_resposta_busca(body)
        except requests.RequestException as exc:
            last_err = str(exc)
            time.sleep(3)
    log_api("anthropic", "web_search", sucesso=0, falhas=1)
    raise RuntimeError(f"Falha na busca via Claude web_search: {last_err}")


def buscar_fontes() -> list[dict]:
    """Fontes reais de notícia: Tavily e, no primeiro erro dela, a tool
    web_search do Claude (regra do app: toda API tem reserva). Retorna lista de
    {"titulo", "url", "resumo"} — nunca inventado, sempre resultado bruto da
    busca. Tavily sem resultado não é erro: é dia sem notícia."""
    try:
        return _fontes_tavily()
    except Exception as exc:  # noqa: BLE001 — qualquer falha da Tavily aciona a reserva
        print(f"[Notícia Externa] Tavily falhou ({exc}) — buscando via Claude web_search")
        return _fontes_claude_web_search()


def _build_prompt_resumo(fontes: list[dict]) -> str:
    trechos = "\n\n".join(
        f"[{i+1}] {f['titulo']}\nURL: {f['url']}\nTrecho: {f['resumo']}"
        for i, f in enumerate(fontes)
    )
    return f"""Você é editor de notícias climáticas do app MTB Forecaster. Abaixo estão
trechos reais de uma busca na web sobre clima extremo no Brasil hoje:

{trechos or '(nenhum resultado retornado pela busca)'}

IMPORTANTE — filtro de país: alguns trechos podem ser sobre clima em OUTROS
países (ex.: EUA, Europa) mesmo a busca sendo direcionada ao Brasil. IGNORE
COMPLETAMENTE qualquer trecho cujo local (cidade/estado/região) não seja
claramente brasileiro — nunca use eventos, cidades ou alertas de outros
países nos bullets, mesmo que o trecho fale de "risco regional" ou termos
genéricos. Se, depois de descartar os trechos não-brasileiros, sobrar pouco
ou nada de relevante, responda com frase_destaque dizendo que não há alerta
de clima extremo relevante no Brasil hoje e bullets vazio.

Com base SOMENTE nos trechos brasileiros — NUNCA invente números, locais ou
eventos que não estejam neles —, escreva um resumo estilo manchete de clima
extremo no país. Responda APENAS com um JSON válido (sem markdown, sem
cercas ```, sem texto fora do JSON) no formato exato:
{{
  "frase_destaque": "1 frase curta de manchete (até 130 caracteres) resumindo o contraste climático mais notável no país hoje, tom direto de manchete",
  "bullets": [
    {{"regiao": "NOME DA REGIÃO OU TEMA", "texto": "1 frase curta (até 140 caracteres) baseada só nos trechos acima", "fontes_indices": [1]}}
  ]
}}

fontes_indices = lista dos números entre colchetes ([n]) dos trechos acima que
embasam aquele bullet. Inclua no máximo 4 bullets. Se nenhum trecho tiver
conteúdo relevante sobre clima extremo, responda com frase_destaque explicando
isso e bullets vazio — nunca invente pra preencher. Nunca use negrito,
asteriscos, cabeçalhos markdown (#, ##) ou bullets com • dentro dos valores do
JSON — texto corrido simples."""


def _montar_fontes_citadas(noticia: dict, fontes: list[dict]) -> list[dict]:
    usados: set[int] = set()
    for b in noticia.get("bullets", []):
        for idx in (b.pop("fontes_indices", None) or []):
            if isinstance(idx, int) and 1 <= idx <= len(fontes):
                usados.add(idx)
    return [{"titulo": fontes[i - 1]["titulo"], "url": fontes[i - 1]["url"]} for i in sorted(usados)]


def _resumo_via_deepseek(fontes: list[dict]) -> dict | None:
    """DeepSeek Flash — provider primário do resumo. Retorna None se falhar,
    acionando o fallback para Claude."""
    if not DEEPSEEK_KEY:
        return None

    payload = {
        # deepseek-flash raciocina por padrão; disabled = modo do antigo deepseek-chat
        "model": "deepseek-flash",
        "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": _build_prompt_resumo(fontes)}],
        "max_tokens": 700,
        "temperature": 0.5,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {DEEPSEEK_KEY}",
    }

    for attempt in range(1):  # 1 tentativa (26/12/2026): no primeiro erro entra o Claude
        try:
            r = requests.post("https://api.deepseek.com/chat/completions", json=payload, headers=headers, timeout=45)
            if not r.ok:
                print(f"[DeepSeek Notícia Externa] HTTP {r.status_code} (tentativa {attempt+1}): {r.text}")
                if r.status_code in (400, 402):
                    log_api("deepseek", "chat_completions", sucesso=0, falhas=1)
                    return None
                continue
            body = r.json()
            texto = body["choices"][0]["message"]["content"]
            noticia = _parse_json_final(texto)
            if "frase_destaque" not in noticia:
                print(f"[DeepSeek Notícia Externa] JSON sem frase_destaque: {texto[:300]}")
                log_api("deepseek", "chat_completions", sucesso=0, falhas=1)
                return None
            noticia.setdefault("bullets", [])
            usage = body.get("usage", {})
            log_api("deepseek", "chat_completions",
                    tokens_in=usage.get("prompt_tokens", 0),
                    tokens_out=usage.get("completion_tokens", 0), sucesso=1)
            print("[DeepSeek Notícia Externa] OK")
            return noticia
        except Exception as exc:
            print(f"[DeepSeek Notícia Externa] Erro (tentativa {attempt+1}): {exc}")
    log_api("deepseek", "chat_completions", sucesso=0, falhas=1)
    return None


def _resumo_via_claude(fontes: list[dict]) -> dict:
    """Fallback: só gera texto a partir das fontes já buscadas — sem tool de
    busca, que é o item mais caro do fluxo antigo."""
    if not ANTHROPIC_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY não configurada")

    payload = {
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 700,
        "messages": [{"role": "user", "content": _build_prompt_resumo(fontes)}],
    }
    headers = {
        "Content-Type": "application/json",
        "x-api-key": ANTHROPIC_KEY,
        "anthropic-version": "2023-06-01",
    }

    last_err = None
    for attempt in range(3):
        try:
            r = requests.post("https://api.anthropic.com/v1/messages", json=payload, headers=headers, timeout=45)
            if not r.ok:
                last_err = f"HTTP {r.status_code}: {r.text}"
                if r.status_code == 400:
                    break
                time.sleep(2 ** attempt)
                continue
            body = r.json()
            texto = body["content"][0]["text"]
            noticia = _parse_json_final(texto)
            if "frase_destaque" not in noticia:
                raise RuntimeError(f"JSON sem frase_destaque: {texto[:300]}")
            noticia.setdefault("bullets", [])
            usage = body.get("usage", {})
            log_api("anthropic", "messages",
                    tokens_in=usage.get("input_tokens", 0),
                    tokens_out=usage.get("output_tokens", 0), sucesso=1)
            return noticia
        except Exception as exc:
            last_err = str(exc)
            time.sleep(2 ** attempt)

    log_api("anthropic", "messages", sucesso=0, falhas=1)
    raise RuntimeError(f"Falha ao gerar resumo via Claude: {last_err}")


def buscar_e_resumir() -> tuple[dict, list[dict]]:
    """Busca fontes reais (Tavily) e resume (DeepSeek, fallback Claude).

    Retorna (noticia_json, fontes_citadas). noticia_json =
    {"frase_destaque": str, "bullets": [{"regiao","texto"}]}
    """
    fontes = buscar_fontes()

    noticia = _resumo_via_deepseek(fontes)
    if noticia is None:
        print("[Notícia Externa] DeepSeek indisponível — usando Claude como fallback")
        noticia = _resumo_via_claude(fontes)

    fontes_citadas = _montar_fontes_citadas(noticia, fontes)
    return noticia, fontes_citadas


# Manchete que diz que não há nada ("Sem alerta de clima extremo relevante no Brasil hoje; ...").
# Em 26/12/2026 o resumo devolveu essa manchete com 1 bullet de previsão do tempo comum
# (Restinga Seca, RS) e 1 fonte, e o Story saiu como "notícia de que não há notícia".
_MANCHETE_SEM_ALERTA = re.compile(
    r"\b(sem|nenhum|nenhuma|n[ãa]o\s+h[áa]|aus[êe]ncia\s+de)\s+(\w+\s+){0,2}"
    r"(alertas?|eventos?|registros?|ocorr[êe]ncias?|not[íi]cias?|avisos?)\b",
    re.IGNORECASE,
)


def manchete_diz_sem_alerta(frase: str) -> bool:
    return bool(_MANCHETE_SEM_ALERTA.search(frase or ""))


def noticia_tem_conteudo(noticia: dict, fontes: list[dict]) -> bool:
    """Só vale publicar com pelo menos 1 bullet de texto, 1 fonte citada e manchete que não
    diga que não há alerta."""
    bullets = [b for b in (noticia.get("bullets") or []) if (b.get("texto") or "").strip()]
    if manchete_diz_sem_alerta(noticia.get("frase_destaque") or ""):
        return False
    return bool(bullets) and bool(fontes)


def gravar_noticia(noticia: dict, fontes: list[dict]) -> int:
    r = requests.post(
        f"{SUPABASE_URL}/rest/v1/noticias_externas",
        json={"frase_destaque": noticia["frase_destaque"], "bullets": noticia["bullets"], "fontes": fontes},
        headers={**_sb_headers(), "Content-Type": "application/json", "Prefer": "return=representation"},
        timeout=10,
    )
    if not r.ok:
        raise RuntimeError(f"Erro ao gravar noticia_externa: {r.status_code} {r.text}")
    return r.json()[0]["id"]


def postar_instagram(noticia_id: int) -> bool:
    missing = ig.env_ausentes()
    if missing:
        print(f"  ⚠ Env vars ausentes p/ Instagram: {', '.join(missing)} — pulando post")
        return False

    if not ig.check_token():
        return False

    image_url = f"{OG_API_BASE}/api/og/instagram/noticia-externa?id={noticia_id}"
    if not ig.warmup(image_url):
        return False

    # Stories não aceita caption na Graph API — o texto já vai dentro da imagem OG.
    return ig.publicar_imagem(image_url, stories=True) is not None


def main():
    try:
        _main()
    finally:
        gravar_uso_api()


def _main():
    print("=" * 60)
    print(f"MTB Forecaster — Notícia Externa (busca real) {'[DRY RUN]' if DRY_RUN else ''}")
    print(f"Horário: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)

    global POST_INSTAGRAM
    if not (ENABLED and ff.ligado("noticia_externa")):
        print("Notícia externa desligada — encerrando sem fazer nada.")
        return
    POST_INSTAGRAM = POST_INSTAGRAM and ff.ligado("noticia_externa_instagram")

    if not SUPABASE_URL or not SUPABASE_KEY:
        raise SystemExit("SUPABASE_URL e SUPABASE_SERVICE_KEY são obrigatórios")

    # Roda no fim de cada rodada do pipeline e no schedule de reserva: uma notícia por
    # dia. Dia sem notícia gravada (busca vazia ou barrada) tenta de novo na próxima.
    if ig.execucao_automatica() and ig.ja_postou_hoje(
            SUPABASE_URL, _sb_headers(), "noticias_externas", "created_at"):
        print("\n— A notícia externa de hoje já foi gravada. Nada a fazer.")
        return

    print("\n[1/3] Pesquisando na web e gerando resumo...")
    noticia, fontes = buscar_e_resumir()
    print(f"  ✓ {noticia['frase_destaque']}")
    for b in noticia["bullets"]:
        print(f"    • {b['regiao']}: {b['texto']}")
    print(f"  ✓ {len(fontes)} fonte(s) citada(s):")
    for f in fontes:
        print(f"    • {f['titulo']} — {f['url']}")

    # Dia sem notícia relevante: o resumo volta com bullets vazio ("não há alerta de
    # clima extremo hoje"). Isso não é falha. Antes, o script gravava e postava
    # mesmo assim: Story só com essa frase e "FONTES" vazio (25/12/2026). Agora
    # termina sem gravar nem postar (exit 0), e o Reels do dia também não sai.
    if not noticia_tem_conteudo(noticia, fontes):
        print("\n— Sem notícia de clima extremo com fonte hoje. Nada gravado, nada postado.")
        return

    if DRY_RUN:
        print("\nDRY RUN — nada foi gravado nem postado.")
        return

    print("\n[2/3] Gravando em noticias_externas...")
    noticia_id = gravar_noticia(noticia, fontes)
    print(f"  ✓ Gravado (id={noticia_id})")

    if POST_INSTAGRAM:
        print("\n[3/3] Postando no Instagram...")
        ok = postar_instagram(noticia_id)
        if not ok:
            # Notícia já está gravada e visível no feed do app — só o post no
            # Instagram falhou. Falha o workflow (em vez de sair 0 em silêncio)
            # para ficar visível na aba Actions do GitHub.
            raise SystemExit(
                f"✗ Notícia externa gravada (id={noticia_id}), mas o post no "
                "Instagram falhou — ver mensagens acima para a causa."
            )
    else:
        print("\nNOTICIA_EXTERNA_INSTAGRAM=0 — pulando post no Instagram.")

    print("\n✅ Concluído.")


if __name__ == "__main__":
    main()
