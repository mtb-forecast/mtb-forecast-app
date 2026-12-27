#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io as _io
sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = _io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
post_instagram_dica.py — Posta um card de dica no Feed do Instagram (1080x1080).

Seleção round-robin via Supabase: sempre posta a dica com a data de postagem mais
antiga (ou nunca postada), garantindo que todas as dicas sejam exibidas antes de
qualquer repetição.

Uso:
  python scripts/post_instagram_dica.py
  python scripts/post_instagram_dica.py --id 5
  DRY_RUN=1 python scripts/post_instagram_dica.py

Env vars obrigatórias:
  OG_API_BASE                    ex: https://mtbforecaster.com.br
  NEXT_PUBLIC_SUPABASE_URL       ex: https://xxx.supabase.co
  SUPABASE_SERVICE_ROLE_KEY      chave de serviço do Supabase
  INSTAGRAM_ACCESS_TOKEN         token de longa duração (60 dias)
  INSTAGRAM_BUSINESS_ACCOUNT_ID  ex: 17841419948549234

Env vars opcionais:
  DICA_ID   força uma dica específica (sobreposto por --id)
  DRY_RUN=1 mostra o que seria postado sem postar de fato
"""

import argparse
import os
from datetime import datetime, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades
from mtb_api_logger import gravar_uso_api
import instagram_comum as ig

OG_API_BASE    = os.environ.get("OG_API_BASE", "https://mtbforecaster.com.br").rstrip("/")
SUPABASE_URL   = os.environ.get("NEXT_PUBLIC_SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY   = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
IG_TOKEN       = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "")
IG_USER_ID     = os.environ.get("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")
DRY_RUN        = os.environ.get("DRY_RUN", "").strip() == "1"

def _sb_headers() -> dict:
    return {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}


def get_next_dica(force_id: int | None = None) -> dict:
    """
    Retorna a próxima dica a ser postada.
    - Se force_id fornecido: busca essa dica específica.
    - Senão: seleciona a dica ativa com ultima_postagem mais antiga (round-robin).
    """
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise RuntimeError("NEXT_PUBLIC_SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY são obrigatórios")

    if force_id:
        url = f"{SUPABASE_URL}/rest/v1/instagram_dicas?id=eq.{force_id}&ativo=eq.true&select=id,caption"
    else:
        url = (
            f"{SUPABASE_URL}/rest/v1/instagram_dicas"
            f"?ativo=eq.true&select=id,caption&order=ultima_postagem.asc.nullsfirst&limit=1"
        )

    r = requests.get(url, headers=_sb_headers(), timeout=10)
    if not r.ok:
        raise RuntimeError(f"Erro ao buscar dica: {r.status_code} {r.text}")

    rows = r.json()
    if not rows:
        if force_id:
            ativas = requests.get(
                f"{SUPABASE_URL}/rest/v1/instagram_dicas?ativo=eq.true&select=id&order=id",
                headers=_sb_headers(), timeout=10,
            )
            ids = ", ".join(str(d["id"]) for d in ativas.json()) if ativas.ok else "?"
            raise RuntimeError(
                f"Dica id={force_id} não existe ou está desativada. Dicas ativas: {ids}"
            )
        raise RuntimeError("Nenhuma dica ativa na tabela instagram_dicas")

    return rows[0]


def mark_posted(dica_id: int) -> None:
    """Atualiza ultima_postagem da dica para agora."""
    r = requests.patch(
        f"{SUPABASE_URL}/rest/v1/instagram_dicas?id=eq.{dica_id}",
        json={"ultima_postagem": datetime.now(timezone.utc).isoformat()},
        headers={**_sb_headers(), "Content-Type": "application/json", "Prefer": "return=minimal"},
        timeout=10,
    )
    if r.ok:
        print(f"  ✓ ultima_postagem atualizado (dica #{dica_id})")
    else:
        print(f"  ⚠ Falha ao atualizar ultima_postagem: {r.status_code} {r.text}")


def main():
    try:
        _main()
    finally:
        gravar_uso_api()


def _main():
    if not ff.ligado("instagram_dica"):
        return
    parser = argparse.ArgumentParser(description="Posta dica no Instagram Feed (round-robin via Supabase)")
    parser.add_argument("--id", type=int, required=False,
                        help="ID da dica (1–20). Se omitido usa DICA_ID env ou round-robin automático.")
    args = parser.parse_args()

    # Prioridade: --id > env DICA_ID > round-robin
    force_id: int | None = None
    if args.id:
        force_id = args.id
    elif os.environ.get("DICA_ID", "").strip():
        force_id = int(os.environ["DICA_ID"].strip())

    print("=" * 60)
    print(f"MTB Forecaster — Post Dica {'[DRY RUN]' if DRY_RUN else ''}")
    print(f"Horário: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    print("=" * 60)

    # Roda no fim de cada rodada do pipeline (2 por dia de sex a dom) e no schedule de
    # reserva: só a primeira execução automática do dia posta.
    if (not force_id and ig.execucao_automatica()
            and ig.ja_postou_hoje(SUPABASE_URL, _sb_headers(), "instagram_dicas", "ultima_postagem")):
        print("\n— A dica de hoje já foi postada. Nada a fazer.")
        return

    print(f"\n[1/4] Buscando próxima dica{f' (forçado id={force_id})' if force_id else ' (round-robin)'}...")
    dica = get_next_dica(force_id)
    dica_id = dica["id"]
    caption = dica["caption"]
    image_url = f"{OG_API_BASE}/api/og/instagram/dica?id={dica_id}"
    print(f"  ✓ Dica #{dica_id} selecionada")

    if not DRY_RUN:
        required = {
            "INSTAGRAM_ACCESS_TOKEN": IG_TOKEN,
            "INSTAGRAM_BUSINESS_ACCOUNT_ID": IG_USER_ID,
        }
        missing = [k for k, v in required.items() if not v]
        if missing:
            print(f"✗ Env vars ausentes: {', '.join(missing)}")
            raise SystemExit(1)

        print("\n[2/4] Verificando token...")
        if not ig.check_token():
            raise SystemExit(1)
    else:
        print("\n[2/4] DRY RUN — pulando verificação de token")

    print(f"\n[3/4] Aquecendo card (dica #{dica_id})...")
    if DRY_RUN:
        print(f"  DRY RUN — URL: {image_url}")
        print(f"\nCaption:\n{'─'*52}\n{caption}\n{'─'*52}")
        print("\n✓ DRY RUN concluído — nada postado.")
        return

    ig.warmup(image_url)

    print(f"\n[4/4] Postando no Feed...")
    print(f"Caption:\n{'─'*52}\n{caption}\n{'─'*52}")

    media_id = ig.publicar_imagem(image_url, caption=caption)
    if not media_id:
        raise SystemExit(1)

    mark_posted(dica_id)

    print(f"\n✅ Dica #{dica_id} publicada com sucesso!")
    print(f"   URL:      {image_url}")
    print(f"   media_id: {media_id}")


if __name__ == "__main__":
    main()
