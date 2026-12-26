#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io as _io
sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = _io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
post_instagram.py — Postagem automática diária no Instagram (Stories).

Fluxo:
  1. Busca trilhas com condições reais no Supabase
  2. Seleciona uma trilha aleatória (priorizando veredictos interessantes)
  3. Aquece o endpoint Stories (1080x1920) para garantir que o bucket já tem a imagem
  4. Posta no Instagram como Stories

Env vars obrigatórias:
  OG_API_BASE                  ex: https://mtbforecaster.com.br
  NEXT_PUBLIC_SUPABASE_URL     ex: https://xyz.supabase.co
  SUPABASE_SERVICE_ROLE_KEY    chave de serviço
  INSTAGRAM_ACCESS_TOKEN       token de longa duração (60 dias)
  INSTAGRAM_BUSINESS_ACCOUNT_ID  ex: 17841419948549234

Env vars opcionais:
  DRY_RUN=1     mostra o que seria postado sem postar
  TRAIL_ID=UUID força uma trilha específica

Uso:
  python scripts/post_instagram.py
  DRY_RUN=1 python scripts/post_instagram.py
  TRAIL_ID=abc-123 DRY_RUN=1 python scripts/post_instagram.py
"""

import math
import os
import random
import time
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades
from mtb_api_logger import gravar_uso_api
import instagram_comum as ig

# ─── Config ──────────────────────────────────────────────────────────────────

OG_API_BASE  = os.environ.get("OG_API_BASE", "https://mtbforecaster.com.br").rstrip("/")
SUPABASE_URL = os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
IG_TOKEN     = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "")
IG_USER_ID   = os.environ.get("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")
DRY_RUN      = os.environ.get("DRY_RUN", "").strip() == "1"
FORCE_TRAIL  = os.environ.get("TRAIL_ID", "").strip()

# ─── Supabase helpers ─────────────────────────────────────────────────────────

def sb_headers() -> dict:
    return {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
    }


def fetch_trails_with_conditions(trail_id: str | None) -> list[dict]:
    """Busca trilhas aprovadas com condições reais (sem placeholders)."""
    fields = (
        "id,name,regiao,bioma,exposicao,solo_type,altitude_m,trail_type,"
        "ultimo_ig_post,"
        "localidades(cidade,estado),"
        "condicoes(veredicto,acumulo_ef,meia_vida_h,rain_mm,"
        "wind_ms,temp_max,temp_min,humidity_pct,cloud_pct,gerado_em,"
        "texto_dinamico,horarios_chuva)"
    )
    url = (
        f"{SUPABASE_URL}/rest/v1/trilhas"
        f"?select={fields}&aprovada=eq.true&order=ultimo_ig_post.asc.nullsfirst"
    )
    if trail_id:
        url += f"&id=eq.{trail_id}"

    r = requests.get(url, headers=sb_headers(), timeout=30)
    r.raise_for_status()
    trails = r.json()

    # Achata localidades
    for t in trails:
        loc = t.pop("localidades", None) or {}
        t["cidade"] = loc.get("cidade") or ""
        t["estado"] = loc.get("estado") or ""

    # Filtra só trilhas com condições reais (sem placeholders)
    PLACEHOLDER = "favorite esta trilha"
    result = []
    for t in trails:
        conds = t.get("condicoes") or []
        # Embed trilhas->condicoes(*) virou to-one após UNIQUE(trilha_id) em
        # condicoes (ver commit 3aaefe6) — PostgREST devolve objeto único em
        # vez de array. Normaliza antes de iterar, senão `for c in conds`
        # itera as CHAVES do dict (strings), quebrando c.get(...) abaixo.
        if isinstance(conds, dict):
            conds = [conds]
        real = [
            c for c in conds
            if c.get("veredicto") and PLACEHOLDER not in c["veredicto"].lower()
        ]
        if real:
            t["condicoes"] = real
            result.append(t)
    return result


def latest_condition(trail: dict) -> dict | None:
    conds = trail.get("condicoes") or []
    if not conds:
        return None
    return sorted(conds, key=lambda c: c.get("gerado_em") or "", reverse=True)[0]


# ─── Seleção de trilha ────────────────────────────────────────────────────────

def interest_score(trail: dict) -> float:
    """Pontuação de interesse para variar posts. ALERTA e ESPERAR geram mais engajamento."""
    c = latest_condition(trail)
    if not c:
        return 0.0
    v = (c.get("veredicto") or "").upper()
    score = 1.0
    if "ALERTA" in v:
        score = 1.8
    elif "ESPERAR" in v or "EVITAR" in v:
        score = 1.4
    chuva = c.get("rain_mm") or 0
    if chuva >= 10:
        score += 0.5
    elif chuva >= 3:
        score += 0.2
    return score + random.uniform(0, 0.3)


def pick_trail(trails: list[dict]) -> dict:
    if len(trails) == 1:
        return trails[0]
    # Já vêm ordenadas por ultimo_ig_post ASC NULLS FIRST — pegamos o 1º terço
    # para sortear entre as menos postadas recentemente, evitando repetição.
    pool_size = max(5, len(trails) // 3)
    pool = trails[:pool_size]
    scores = [interest_score(t) for t in pool]
    total = sum(scores)
    return random.choices(pool, weights=[s / total for s in scores], k=1)[0]


def mark_trail_posted(trail_id: str) -> None:
    """Registra o momento do post em trilhas.ultimo_ig_post."""
    url = f"{SUPABASE_URL}/rest/v1/trilhas?id=eq.{trail_id}"
    r = requests.patch(
        url,
        headers={**sb_headers(), "Content-Type": "application/json", "Prefer": "return=minimal"},
        json={"ultimo_ig_post": datetime.now(timezone.utc).isoformat()},
        timeout=15,
    )
    if r.ok:
        print(f"  ✓ ultimo_ig_post atualizado para trilha {trail_id}")
    else:
        print(f"  ⚠ Falha ao atualizar ultimo_ig_post: {r.status_code} {r.text}")


# ─── Drift de acumulo_ef ──────────────────────────────────────────────────────

def acumulo_agora(c: dict) -> float:
    ef = c.get("acumulo_ef") or 0.0
    mh = c.get("meia_vida_h") or 36.0
    gerado_em = c.get("gerado_em")
    if not gerado_em or ef <= 0:
        return ef
    try:
        dt = datetime.fromisoformat(gerado_em.replace("Z", "+00:00"))
        horas = (datetime.now(timezone.utc) - dt).total_seconds() / 3600
        return ef * math.pow(0.5, horas / mh)
    except Exception:
        return ef


# ─── Imagem OG ───────────────────────────────────────────────────────────────

def og_stories_url(trail_id: str) -> str:
    """URL pública do endpoint OG (Stories 1080x1920)."""
    return f"{OG_API_BASE}/api/og/instagram/stories?trilha_id={trail_id}"


# ─── Validação de env ─────────────────────────────────────────────────────────

def validate_env():
    required = {
        "OG_API_BASE":                  OG_API_BASE,
        "NEXT_PUBLIC_SUPABASE_URL":     SUPABASE_URL,
        "SUPABASE_SERVICE_ROLE_KEY":    SUPABASE_KEY,
    }
    if not DRY_RUN:
        required["INSTAGRAM_ACCESS_TOKEN"]       = IG_TOKEN
        required["INSTAGRAM_BUSINESS_ACCOUNT_ID"] = IG_USER_ID
    missing = [k for k, v in required.items() if not v]
    if missing:
        print(f"✗ Env vars ausentes: {', '.join(missing)}")
        raise SystemExit(1)


# ─── Main ─────────────────────────────────────────────────────────────────────

def main():
    try:
        _main()
    finally:
        gravar_uso_api()


def _main():
    if not ff.ligado("instagram_story_condicao"):
        return
    validate_env()

    print("=" * 60)
    print(f"MTB Forecaster — Post Instagram Stories {'[DRY RUN]' if DRY_RUN else ''}")
    print(f"Horário: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)

    # [1] Token
    if not DRY_RUN:
        print("\n[1/4] Verificando token de acesso...")
        if not ig.check_token():
            raise SystemExit(1)
    else:
        print("\n[1/4] DRY RUN — pulando verificação de token")

    # [2] Trilhas
    print(f"\n[2/4] Buscando trilhas {'(ID específico)' if FORCE_TRAIL else '(todas)'}...")
    trails = fetch_trails_with_conditions(FORCE_TRAIL or None)
    print(f"  {len(trails)} trilha(s) com condições reais encontrada(s)")
    if not trails:
        print("✗ Nenhuma trilha disponível.")
        raise SystemExit(1)

    # [3] Seleciona
    trail = pick_trail(trails)
    cond  = latest_condition(trail)
    ef    = acumulo_agora(cond)
    print(f"\n[3/4] Trilha selecionada: {trail.get('name')} — {trail.get('cidade')}/{trail.get('estado')}")
    print(f"  Veredicto: {cond.get('veredicto')}  |  Acúmulo agora: {ef:.1f}mm")

    # [4] Stories
    stories_image_url = og_stories_url(trail["id"])
    print(f"\n[4/4] Aquecendo Stories (1080x1920)...")
    if DRY_RUN:
        print(f"  DRY RUN — URL: {stories_image_url}")
        print("\n✓ DRY RUN concluído — nada postado.")
        return

    if not ig.warmup(stories_image_url, timeout=120):
        print("  ⚠ Warm-up falhou — Instagram tentará buscar diretamente")

    print("  Postando Stories...")
    time.sleep(3)
    stories_id = ig.publicar_imagem(stories_image_url, stories=True)
    if not stories_id:
        raise SystemExit(1)

    print(f"\n✅ Stories publicado com sucesso!")
    print(f"   Trilha:   {trail.get('name')}")
    print(f"   Imagem:   {stories_image_url}")
    print(f"   media_id: {stories_id}")

    mark_trail_posted(trail["id"])


if __name__ == "__main__":
    main()
