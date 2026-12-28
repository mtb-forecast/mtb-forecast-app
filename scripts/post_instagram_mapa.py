#!/usr/bin/env python3
"""
post_instagram_mapa.py — Story "Mapa das trilhas" de uma região sorteada (26/12/2026).

Roda depois do Story de condição, no workflow instagram-post.yml (após cada rodada do pipeline).
- Regiões em public/geo/regioes-mapa.json (a mesma lista da rota /api/og/instagram/mapa).
- Sorteio só entre as regiões com pelo menos uma trilha monitorada (com favorito): mapa só com
  pontos cinza não diz nada.
- Imagem: /api/og/instagram/mapa?regiao=<chave>. O fundo segue a rotação dos temas.
- Falha de publicação termina com exit 1 (invariante 15: nunca engolir erro de publicação).

Desligar: /admin/funcionalidades (instagram_mapa) ou INSTAGRAM_MAPA_ENABLED=false.
Forçar região: REGIAO=bh. Teste sem postar: DRY_RUN=1 (ou --dry-run).
"""

import json
import os
import random
import sys

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import instagram_comum as ig  # noqa: E402
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades

# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARQ_REGIOES = os.path.join(RAIZ, "public", "geo", "regioes-mapa.json")

OG_API_BASE = os.environ.get("OG_API_BASE", "https://mtbforecaster.com.br").rstrip("/")
SUPABASE_URL = (os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""


def carregar_regioes(caminho: str = ARQ_REGIOES) -> dict:
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)["regioes"]


def dentro(bbox: list[float], lat: float, lon: float) -> bool:
    oeste, sul, leste, norte = bbox
    return oeste <= lon <= leste and sul <= lat <= norte


def regioes_elegiveis(regioes: dict, trilhas: list[dict], monitoradas: set[str]) -> list[str]:
    """Chaves das regiões com pelo menos uma trilha monitorada dentro do quadro, na ordem do arquivo."""
    saida = []
    for chave, r in regioes.items():
        if any(t["id"] in monitoradas and t.get("lat") is not None and t.get("lon") is not None
               and dentro(r["bbox"], t["lat"], t["lon"]) for t in trilhas):
            saida.append(chave)
    return saida


def escolher_regiao(elegiveis: list[str], forcada: str | None = None, rng: random.Random | None = None) -> str | None:
    if forcada:
        return forcada
    if not elegiveis:
        return None
    return (rng or random).choice(elegiveis)


def _get(path: str) -> list[dict]:
    r = requests.get(f"{SUPABASE_URL}/rest/v1/{path}",
                     headers={"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}, timeout=30)
    r.raise_for_status()
    return r.json()


def main(argv: list[str]) -> int:
    if not ff.ligado("instagram_mapa", env="INSTAGRAM_MAPA_ENABLED"):
        print("[Mapa IG] desligado")
        return 0
    dry = "--dry-run" in argv or os.environ.get("DRY_RUN", "").strip() == "1"
    faltam = [n for n, v in (("SUPABASE_URL", SUPABASE_URL), ("SUPABASE_SERVICE_KEY", SUPABASE_KEY)) if not v]
    if not dry:
        faltam += ig.env_ausentes()
    if faltam:
        print(f"✗ Env vars ausentes: {', '.join(faltam)}")
        return 1

    regioes = carregar_regioes()
    forcada = (os.environ.get("REGIAO") or "").strip() or None
    if forcada and forcada not in regioes:
        print(f"✗ Região '{forcada}' não existe. Regiões: {', '.join(regioes)}")
        return 1

    trilhas = _get("trilhas?aprovada=eq.true&lat=not.is.null&select=id,lat,lon")
    monitoradas = {f["trilha_id"] for f in _get("favoritos?select=trilha_id&limit=10000")}
    elegiveis = regioes_elegiveis(regioes, trilhas, monitoradas)
    print(f"[Mapa IG] regiões com trilha monitorada: {', '.join(elegiveis) or 'nenhuma'}")

    chave = escolher_regiao(elegiveis, forcada)
    if not chave:
        print("[Mapa IG] nenhuma região com trilha monitorada — nada a postar")
        return 0
    url = f"{OG_API_BASE}/api/og/instagram/mapa?regiao={chave}"
    print(f"[Mapa IG] região sorteada: {chave} ({regioes[chave]['nome']})")
    print(f"  Story: {url}")
    if dry:
        print("✓ DRY RUN — nada postado.")
        return 0

    if not ig.check_token():
        return 1
    if not ig.warmup(url, timeout=120):
        print("✗ A imagem do mapa não respondeu")
        return 1
    media_id = ig.publicar_imagem(url, stories=True)
    if not media_id:
        print("✗ Falha ao publicar o Story do mapa")
        return 1
    print(f"✅ Story do mapa publicado: {chave} (media_id={media_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
