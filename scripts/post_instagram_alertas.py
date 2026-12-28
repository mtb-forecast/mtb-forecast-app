#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
post_instagram_alertas.py — Stories de alerta de calor e fogo no Instagram (26/12/2026).

Roda no Hourly, logo depois de scripts/alertas_risco.py. O gatilho são os eventos de feed
que aquele script cria (alerta novo ou que piorou: calor extremo, fogo perto, focos na região;
calor forte não gera evento). Cada evento é tratado uma vez só (tabela alertas_instagram).

- Fogo: um Story por trilha (/api/og/instagram/alerta?tipo=fogo), até MAX_FOGO_POR_RODADA.
- Calor: um Story por dia (BRT) com a lista das trilhas em calor extremo agora
  (/api/og/instagram/alerta?tipo=calor). Evento de calor depois do Story do dia não posta de novo.
- Evento cujo alerta já expirou é marcado como pulado, sem post.
- Falha de publicação: o evento não é marcado (tenta de novo na próxima rodada, até 24h) e o
  script termina com exit 1 (invariante 15: nunca engolir erro de publicação).

Desligar: /admin/funcionalidades (alertas_instagram).
Teste sem postar: --dry-run (ou DRY_RUN=1).
"""

import os
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone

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

OG_API_BASE = os.environ.get("OG_API_BASE", "https://mtbforecaster.com.br").rstrip("/")
SUPABASE_URL = (os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""

BRT = timezone(timedelta(hours=-3))
JANELA_H = 24             # eventos mais velhos que isso não são mais postados
MAX_FOGO_POR_RODADA = 5   # o resto fica para a próxima rodada
TIPO_EVENTO = {"alerta_incendio": "incendio", "alerta_calor": "calor"}


# ── Decisão (pura, testada em tests/test_post_instagram_alertas.py) ──────────

def planejar(pendentes: list[dict], ativos: list[dict], calor_postado_hoje: bool) -> dict:
    """pendentes: eventos de feed ainda não tratados (id, trilha_id, tipo).
    ativos: alertas vigentes em alertas_trilha (trilha_id, tipo, nivel).
    Devolve {"fogo": [(trilha_id, [ids])], "calor": (trilha_ids, [ids]) | None,
             "pular": [(id, tipo, trilha_id, motivo)]}."""
    fogo_ativo = {a["trilha_id"] for a in ativos if a["tipo"] == "incendio"}
    calor_extremo = sorted({a["trilha_id"] for a in ativos if a["tipo"] == "calor" and a["nivel"] == "extremo"})
    pular, fogo_por_trilha, calor_ids = [], {}, []

    for e in sorted(pendentes, key=lambda x: x["id"]):
        tipo = TIPO_EVENTO.get(e["tipo"])
        if tipo == "incendio":
            if e["trilha_id"] in fogo_ativo:
                fogo_por_trilha.setdefault(e["trilha_id"], []).append(e["id"])
            else:
                pular.append((e["id"], tipo, e["trilha_id"], "alerta_expirou"))
        elif tipo == "calor":
            calor_ids.append(e)

    fogo = list(fogo_por_trilha.items())[:MAX_FOGO_POR_RODADA]

    calor = None
    if calor_ids:
        if calor_postado_hoje:
            pular += [(e["id"], "calor", e["trilha_id"], "calor_ja_postado_hoje") for e in calor_ids]
        elif not calor_extremo:
            pular += [(e["id"], "calor", e["trilha_id"], "alerta_expirou") for e in calor_ids]
        else:
            calor = (calor_extremo, [e["id"] for e in calor_ids])
    return {"fogo": fogo, "calor": calor, "pular": pular}


def inicio_do_dia_brt(agora: datetime) -> datetime:
    local = agora.astimezone(BRT)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


# ── Supabase ─────────────────────────────────────────────────────────────────

def _h(extra: dict | None = None) -> dict:
    h = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}", "Content-Type": "application/json"}
    return {**h, **(extra or {})}


def _get(path: str) -> list:
    r = requests.get(f"{SUPABASE_URL}/rest/v1/{path}", headers=_h(), timeout=30)
    r.raise_for_status()
    return r.json()


def _registrar(linhas: list[dict]) -> None:
    if not linhas:
        return
    r = requests.post(f"{SUPABASE_URL}/rest/v1/alertas_instagram?on_conflict=feed_evento_id", json=linhas,
                      headers=_h({"Prefer": "resolution=ignore-duplicates,return=minimal"}), timeout=30)
    r.raise_for_status()


def _iso(dt: datetime) -> str:
    return urllib.parse.quote(dt.astimezone(timezone.utc).isoformat())


# ── Publicação ───────────────────────────────────────────────────────────────

def _postar(url: str, dry: bool) -> str | None:
    print(f"  Story: {url}")
    if dry:
        return "dry-run"
    if not ig.warmup(url):
        return None
    return ig.publicar_imagem(url, stories=True)


def main(argv: list[str]) -> int:
    if not (ff.ligado("alertas_risco", env="ALERTAS_RISCO_ENABLED")
            and ff.ligado("alertas_instagram", env="ALERTAS_INSTAGRAM_ENABLED")):
        print("[Alertas IG] desligado")
        return 0
    dry = "--dry-run" in argv or os.environ.get("DRY_RUN", "").strip() == "1"
    faltam = [n for n, v in (("SUPABASE_URL", SUPABASE_URL), ("SUPABASE_SERVICE_KEY", SUPABASE_KEY)) if not v]
    if not dry:
        faltam += ig.env_ausentes()
    if faltam:
        print(f"[Alertas IG] faltam variáveis: {', '.join(faltam)}")
        return 1

    agora = datetime.now(timezone.utc)
    eventos = _get("feed_eventos?tipo=in.(alerta_incendio,alerta_calor)"
                   f"&created_at=gte.{_iso(agora - timedelta(hours=JANELA_H))}&select=id,trilha_id,tipo&order=id")
    if not eventos:
        print("[Alertas IG] nenhum alerta novo nas últimas 24h")
        return 0
    ids = ",".join(str(e["id"]) for e in eventos)
    tratados = {r["feed_evento_id"] for r in _get(f"alertas_instagram?feed_evento_id=in.({ids})&select=feed_evento_id")}
    pendentes = [e for e in eventos if e["id"] not in tratados]
    if not pendentes:
        print(f"[Alertas IG] {len(eventos)} alerta(s) nas últimas 24h, todos já tratados")
        return 0

    ativos = _get(f"alertas_trilha?valido_ate=gt.{_iso(agora)}&select=trilha_id,tipo,nivel")
    calor_hoje = _get("alertas_instagram?tipo=eq.calor&media_id=not.is.null"
                      f"&postado_em=gte.{_iso(inicio_do_dia_brt(agora))}&select=feed_evento_id&limit=1")
    plano = planejar(pendentes, ativos, bool(calor_hoje))
    print(f"[Alertas IG] pendentes={len(pendentes)} fogo={len(plano['fogo'])} "
          f"calor={'sim' if plano['calor'] else 'não'} pular={len(plano['pular'])}{' (dry-run)' if dry else ''}")

    falhas = 0
    registros = []
    for trilha_id, ev_ids in plano["fogo"]:
        media = _postar(f"{OG_API_BASE}/api/og/instagram/alerta?tipo=fogo&trilha_id={trilha_id}", dry)
        if not media:
            falhas += 1
            continue
        registros += [{"feed_evento_id": i, "tipo": "incendio", "trilha_id": trilha_id, "media_id": media} for i in ev_ids]

    if plano["calor"]:
        trilhas, ev_ids = plano["calor"]
        media = _postar(f"{OG_API_BASE}/api/og/instagram/alerta?tipo=calor&ids={','.join(trilhas)}", dry)
        if media:
            registros += [{"feed_evento_id": i, "tipo": "calor", "trilha_id": None, "media_id": media} for i in ev_ids]
        else:
            falhas += 1

    for ev_id, tipo, trilha_id, motivo in plano["pular"]:
        print(f"  pulado: evento {ev_id} ({tipo}) — {motivo}")
        registros.append({"feed_evento_id": ev_id, "tipo": tipo, "trilha_id": trilha_id, "media_id": None, "motivo": motivo})

    if not dry:
        for r in registros:
            r.setdefault("motivo", None)
        _registrar(registros)

    if falhas:
        print(f"[Alertas IG] {falhas} Story(s) não publicado(s); tenta de novo na próxima rodada")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
