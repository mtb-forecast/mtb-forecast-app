#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
post_instagram_provas.py — Stories das provas de Enduro e Downhill no Instagram (27/12/2026).

Roda uma vez por dia, às 08h BRT (provas-instagram.yml, via cron-job.org). Decisões do usuário:
- Contagem regressiva: toda SEGUNDA, para cada prova que começa daqui a 4 a 42 dias
  (6 semanas antes até a semana da prova). Na semana da prova, quem fala é o Story de clima.
- Tempo no local: UM STORY POR DIA, de 3 dias antes até o último dia da prova (prova de 2 dias =
  5 Stories). Prova sem coordenada não tem Story de clima.
- Só Stories. Cada Story marca o Instagram dos organizadores (`user_tags`). Se o Instagram recusar
  o container com a marcação, publica sem ela (o post vale mais que a marcação) e avisa no log.

Imagem: /api/og/instagram/prova?id=<uuid>&tipo=semana|clima (a previsão é buscada pela rota).
Controle: tabela provas_instagram (prova, tipo, dia de referência). Post que falha não é gravado
e o script termina com exit 1 (invariante 15). Rodar de novo no mesmo dia não repete o que saiu.

Desligar: /admin/funcionalidades (instagram_provas). Prova a prova: /admin/provas (ativo).
Teste sem postar: --dry-run (ou DRY_RUN=1). Forçar a data: HOJE=2027-03-04.
"""

import os
import sys
import urllib.parse
from datetime import date, datetime, timedelta, timezone

import requests

# Console do Windows em cp1252 não imprime "⚠" e o print levantava UnicodeEncodeError
# no meio do post. Força UTF-8 (com troca do que não couber) quando a saída permite.
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import instagram_comum as ig  # noqa: E402
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades

OG_API_BASE = os.environ.get("OG_API_BASE", "https://mtbforecaster.com.br").rstrip("/")
SUPABASE_URL = (os.environ.get("SUPABASE_URL") or os.environ.get("NEXT_PUBLIC_SUPABASE_URL") or "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or ""

BRT = timezone(timedelta(hours=-3))
SEMANAS_ANTES = 6
DIAS_CLIMA_ANTES = 3
MAX_POR_RODADA = 12   # teto de segurança; o resto sai na próxima execução


# ── Decisão (pura, testada em tests/test_provas.py) ──────────────────────────

def _d(v) -> date | None:
    if not v:
        return None
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def segunda_da_semana(d: date) -> date:
    return d - timedelta(days=d.weekday())


def planejar(provas: list[dict], hoje: date, postados: set[tuple[str, str, str]]) -> list[dict]:
    """provas: linhas de `provas` (id, nome, data_inicio, data_fim, lat, instagram, ativo).
    postados: {(prova_id, tipo, data_ref ISO)} já publicados.
    Devolve a lista de Stories a postar: {prova, tipo, data_ref}. Clima antes da contagem,
    e cada grupo pela data da prova."""
    clima, semana = [], []
    for p in provas:
        ini, fim = _d(p.get("data_inicio")), _d(p.get("data_fim")) or _d(p.get("data_inicio"))
        if not ini or not p.get("ativo", True):
            continue
        faltam = (ini - hoje).days
        if ini - timedelta(days=DIAS_CLIMA_ANTES) <= hoje <= fim:
            if p.get("lat") is not None and p.get("lon") is not None:
                ref = hoje.isoformat()
                if (p["id"], "clima", ref) not in postados:
                    clima.append({"prova": p, "tipo": "clima", "data_ref": ref})
        elif hoje.weekday() == 0 and DIAS_CLIMA_ANTES < faltam <= SEMANAS_ANTES * 7:
            ref = segunda_da_semana(hoje).isoformat()
            if (p["id"], "semana", ref) not in postados:
                semana.append({"prova": p, "tipo": "semana", "data_ref": ref})
    ordem = lambda s: (str(s["prova"]["data_inicio"]), s["prova"].get("nome", ""))  # noqa: E731
    return (sorted(clima, key=ordem) + sorted(semana, key=ordem))[:MAX_POR_RODADA]


def url_story(prova_id: str, tipo: str, hoje: date) -> str:
    q = urllib.parse.urlencode({"id": prova_id, "tipo": tipo, "hoje": hoje.isoformat()})
    return f"{OG_API_BASE}/api/og/instagram/prova?{q}"


# ── Supabase ─────────────────────────────────────────────────────────────────

def _h(extra: dict | None = None) -> dict:
    h = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}", "Content-Type": "application/json"}
    return {**h, **(extra or {})}


def _get(path: str) -> list:
    r = requests.get(f"{SUPABASE_URL}/rest/v1/{path}", headers=_h(), timeout=30)
    r.raise_for_status()
    return r.json()


def _registrar(linha: dict) -> None:
    r = requests.post(f"{SUPABASE_URL}/rest/v1/provas_instagram?on_conflict=prova_id,tipo,data_ref", json=[linha],
                      headers=_h({"Prefer": "resolution=ignore-duplicates,return=minimal"}), timeout=30)
    r.raise_for_status()


# ── Publicação ───────────────────────────────────────────────────────────────

def _postar(url: str, marcar: list[str]) -> tuple[str | None, list[str]]:
    """(media_id, marcados). Tenta com a marcação e, se o Instagram recusar, sem ela."""
    if not ig.warmup(url):
        return None, []
    if marcar:
        media = ig.publicar_imagem(url, stories=True, user_tags=marcar)
        if media:
            return media, marcar
        print(f"  ⚠ não publicou marcando {', '.join('@' + u for u in marcar)}; tentando sem marcação")
    return ig.publicar_imagem(url, stories=True), []


def main(argv: list[str]) -> int:
    if not ff.ligado("instagram_provas", env="INSTAGRAM_PROVAS_ENABLED"):
        print("[Provas IG] desligado")
        return 0
    dry = "--dry-run" in argv or os.environ.get("DRY_RUN", "").strip() == "1"
    faltam = [n for n, v in (("SUPABASE_URL", SUPABASE_URL), ("SUPABASE_SERVICE_KEY", SUPABASE_KEY)) if not v]
    if not dry:
        faltam += ig.env_ausentes()
    if faltam:
        print(f"[Provas IG] faltam variáveis: {', '.join(faltam)}")
        return 1

    hoje = _d(os.environ.get("HOJE")) or datetime.now(BRT).date()
    ate = hoje + timedelta(days=SEMANAS_ANTES * 7)
    desde = hoje - timedelta(days=10)
    provas = _get("provas?ativo=eq.true&data_inicio=not.is.null"
                  f"&data_inicio=lte.{ate.isoformat()}&data_fim=gte.{hoje.isoformat()}"
                  "&select=id,nome,data_inicio,data_fim,lat,lon,instagram,ativo&order=data_inicio")
    postados = {(r["prova_id"], r["tipo"], r["data_ref"]) for r in
                _get(f"provas_instagram?data_ref=gte.{desde.isoformat()}&select=prova_id,tipo,data_ref")}
    plano = planejar(provas, hoje, postados)
    print(f"[Provas IG] {hoje.isoformat()} ({['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom'][hoje.weekday()]}): "
          f"{len(provas)} prova(s) na janela, {len(plano)} Story(s) a postar{' (dry-run)' if dry else ''}")

    falhas = 0
    for s in plano:
        p = s["prova"]
        url = url_story(p["id"], s["tipo"], hoje)
        marcar = list(p.get("instagram") or [])
        print(f"  {s['tipo']:6} {p['data_inicio']} {p['nome']}  marcar={marcar}")
        print(f"         {url}")
        if dry:
            continue
        media, marcados = _postar(url, marcar)
        if not media:
            falhas += 1
            continue
        _registrar({"prova_id": p["id"], "tipo": s["tipo"], "data_ref": s["data_ref"],
                    "media_id": media, "marcados": marcados})

    if falhas:
        print(f"[Provas IG] {falhas} Story(s) não publicado(s); rodar de novo publica só os que faltaram")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
