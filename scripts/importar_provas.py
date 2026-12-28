#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
importar_provas.py — carrega o calendário de provas de Enduro e Downhill na tabela `provas` (27/12/2026).

Entrada: o CSV do painel de provas do usuário (separador ";", UTF-8), com as colunas
prova;modalidade;data_inicio;data_fim;data_texto;cidade;uf;local;organizador;instagram_organizador;
instagram_url;status;secao;quero_ir;fonte;fonte_url;observacoes

- Reimportar atualiza a mesma linha (chave = nome normalizado). `ativo`, mudado em /admin/provas,
  é preservado. Prova que sumiu do CSV não é apagada: o script só lista.
- Coordenadas: cidade + UF pelo geocoding do Open-Meteo e, no primeiro erro, pela WeatherAPI
  (regra das reservas de API). Linha sem cidade única ("A definir", "SP · MG · RJ") fica sem lat/lon:
  a contagem sai, o Story de clima não. Coordenada já gravada não é consultada de novo.
- Os @ dos organizadores vão para `instagram` (sem @), usados na marcação dos Stories.

Uso: python scripts/importar_provas.py calendario.csv [--dry-run]
Precisa de NEXT_PUBLIC_SUPABASE_URL e SUPABASE_SERVICE_ROLE_KEY (lidos também do .env.local).
"""

import csv
import io
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timezone

# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

MODALIDADES = {
    "downhill": "Downhill", "enduro": "Enduro", "downhill + enduro": "Downhill + Enduro",
    "mountain bike": "Mountain Bike", "mtb": "Mountain Bike", "xcm": "Mountain Bike",
}
UF_NOME = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão", "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará", "PB": "Paraíba", "PR": "Paraná",
    "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro", "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima", "SC": "Santa Catarina",
    "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}
_USERNAME = re.compile(r"^[A-Za-z0-9._]{1,30}$")
_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ── Leitura do CSV (pura, testada em tests/test_provas.py) ───────────────────

def sem_acento(s: str) -> str:
    return unicodedata.normalize("NFD", s or "").encode("ascii", "ignore").decode().lower().strip()


def chave_prova(nome: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", sem_acento(nome)).strip("-")


def usernames(texto: str) -> list[str]:
    """"@a ; @b" → ["a", "b"]. Ignora o que não é um username válido do Instagram."""
    saida = []
    for parte in re.split(r"[;,\s]+", texto or ""):
        u = parte.strip().lstrip("@").rstrip(".")
        if u and _USERNAME.match(u) and u.lower() not in [x.lower() for x in saida]:
            saida.append(u)
    return saida


def cidade_unica(cidade: str, uf: str) -> bool:
    """Só geocodifica cidade de verdade: nada de "A definir", listas ou UF desconhecida."""
    if not cidade or uf not in UF_NOME:
        return False
    return not re.search(r"[·/,;]|\ba definir\b|\(", cidade, re.IGNORECASE)


def _data(v: str) -> str | None:
    v = (v or "").strip()
    return v if _DATA.match(v) else None


def ler_csv(texto: str) -> tuple[list[dict], list[str]]:
    """Devolve (provas, avisos). Linha sem nome ou com modalidade desconhecida vira aviso."""
    provas, avisos = [], []
    leitor = csv.DictReader(io.StringIO(texto.lstrip("﻿")), delimiter=";")
    for n, l in enumerate(leitor, start=2):
        nome = (l.get("prova") or "").strip()
        mod = MODALIDADES.get(sem_acento(l.get("modalidade") or "").replace("  ", " "))
        if not nome:
            avisos.append(f"linha {n}: sem nome")
            continue
        if not mod:
            avisos.append(f"linha {n} ({nome}): modalidade desconhecida '{l.get('modalidade')}'")
            continue
        ini, fim = _data(l.get("data_inicio")), _data(l.get("data_fim"))
        if fim and not ini:
            fim = None
        if ini and not fim:
            fim = ini
        if ini and fim and fim < ini:
            avisos.append(f"linha {n} ({nome}): data_fim antes de data_inicio, usando data_inicio")
            fim = ini
        uf = (l.get("uf") or "").strip().upper()
        org = (l.get("organizador") or "").strip()
        provas.append({
            "chave": chave_prova(nome),
            "nome": nome,
            "modalidade": mod,
            "data_inicio": ini,
            "data_fim": fim,
            "data_texto": (l.get("data_texto") or "").strip() or None,
            "cidade": (l.get("cidade") or "").strip() or None,
            "uf": uf if uf in UF_NOME else None,
            "local": (l.get("local") or "").strip() or None,
            # "@conta" no campo de organizador não é nome: o @ já vai em `instagram`
            "organizador": None if org.startswith("@") else (org or None),
            "instagram": usernames(l.get("instagram_organizador") or ""),
            "status": (l.get("status") or "").strip() or None,
            "fonte": (l.get("fonte") or "").strip() or None,
            "fonte_url": (l.get("fonte_url") or "").strip() or None,
            "observacoes": (l.get("observacoes") or "").strip() or None,
        })
    return provas, avisos


# ── Geocoding ────────────────────────────────────────────────────────────────

def _json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": "mtb-forecaster-provas/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def escolher_resultado_om(resultados: list[dict], cidade: str, uf: str) -> tuple[float, float] | None:
    """Do geocoding do Open-Meteo, o resultado na UF certa (admin1) com o nome igual à cidade."""
    estado = sem_acento(UF_NOME[uf])
    na_uf = [r for r in resultados if sem_acento(r.get("admin1", "")) == estado]
    iguais = [r for r in na_uf if sem_acento(r.get("name", "")) == sem_acento(cidade)]
    r = (iguais or na_uf or [None])[0]
    return (r["latitude"], r["longitude"]) if r else None


_GEO_CACHE: dict[tuple[str, str], tuple] = {}


def geocodificar(cidade: str, uf: str) -> tuple[tuple[float, float] | None, str]:
    """(lat, lon) e a fonte, com cache por cidade/UF na execução."""
    k = (sem_acento(cidade), uf)
    if k not in _GEO_CACHE:
        _GEO_CACHE[k] = _geocodificar(cidade, uf)
    return _GEO_CACHE[k]


def _geocodificar(cidade: str, uf: str) -> tuple[tuple[float, float] | None, str]:
    """Open-Meteo e, no primeiro erro, WeatherAPI. Sem resultado = (None, motivo)."""
    try:
        q = urllib.parse.urlencode({"name": cidade, "count": 20, "language": "pt", "countryCode": "BR"})
        res = _json(f"https://geocoding-api.open-meteo.com/v1/search?{q}").get("results") or []
        achou = escolher_resultado_om(res, cidade, uf)
        return (achou, "open-meteo") if achou else (None, "open-meteo sem resultado")
    except Exception as e:  # noqa: BLE001 — qualquer erro aciona a reserva
        print(f"  ⚠ geocoding Open-Meteo falhou ({e}); tentando WeatherAPI")
    chave = os.environ.get("WEATHERAPI_KEY", "")
    if not chave:
        return None, "Open-Meteo falhou e WEATHERAPI_KEY ausente"
    try:
        q = urllib.parse.urlencode({"key": chave, "q": f"{cidade}, {UF_NOME[uf]}, Brazil"})
        res = _json(f"https://api.weatherapi.com/v1/search.json?{q}")
        estado = sem_acento(UF_NOME[uf])
        for r in res:
            if sem_acento(r.get("region", "")) == estado:
                return (r["lat"], r["lon"]), "weatherapi"
        return None, "weatherapi sem resultado"
    except Exception as e:  # noqa: BLE001
        return None, f"weatherapi falhou ({e})"


# ── Supabase ─────────────────────────────────────────────────────────────────

def _env_local() -> None:
    caminho = os.path.join(RAIZ, ".env.local")
    if not os.path.exists(caminho):
        return
    for linha in open(caminho, encoding="utf-8"):
        if "=" in linha and not linha.lstrip().startswith("#"):
            k, v = linha.rstrip("\n").split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))


def _sb(path: str, metodo: str = "GET", corpo=None, prefer: str | None = None):
    url = (os.environ.get("SUPABASE_URL") or os.environ["NEXT_PUBLIC_SUPABASE_URL"]).rstrip("/")
    chave = os.environ.get("SUPABASE_SERVICE_KEY") or os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    h = {"apikey": chave, "Authorization": f"Bearer {chave}", "Content-Type": "application/json"}
    if prefer:
        h["Prefer"] = prefer
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(f"{url}/rest/v1/{path}", data=dados, headers=h, method=metodo)
    with urllib.request.urlopen(req, timeout=30) as r:
        txt = r.read()
        return json.loads(txt) if txt else None


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    dry = "--dry-run" in argv
    if not args:
        print(__doc__)
        return 1
    _env_local()
    texto = open(args[0], encoding="utf-8").read()
    provas, avisos = ler_csv(texto)
    for a in avisos:
        print(f"  ⚠ {a}")
    print(f"[Provas] {len(provas)} lidas do CSV ({sum(1 for p in provas if p['data_inicio'])} com data)")

    try:
        existentes = {p["chave"]: p for p in _sb("provas?select=chave,cidade,uf,lat,lon")}
    except Exception as e:  # noqa: BLE001
        if not dry:
            print(f"[Provas] não consegui ler a tabela provas: {e}")
            return 1
        existentes = {}

    sem_coord = []
    for p in provas:
        ant = existentes.get(p["chave"])
        if ant and ant.get("lat") is not None and ant.get("cidade") == p["cidade"] and ant.get("uf") == p["uf"]:
            p["lat"], p["lon"] = ant["lat"], ant["lon"]
            continue
        p["lat"] = p["lon"] = None
        if cidade_unica(p["cidade"] or "", p["uf"] or ""):
            coord, fonte = geocodificar(p["cidade"], p["uf"])
            if coord:
                p["lat"], p["lon"] = round(coord[0], 4), round(coord[1], 4)
                print(f"  📍 {p['cidade']}/{p['uf']}: {p['lat']}, {p['lon']} ({fonte})")
            else:
                print(f"  ⚠ {p['cidade']}/{p['uf']}: sem coordenada ({fonte})")
        if p["data_inicio"] and p["lat"] is None:
            sem_coord.append(p["nome"])

    sumiram = sorted(set(existentes) - {p["chave"] for p in provas})
    for c in sumiram:
        print(f"  ℹ no banco e fora do CSV (não apaguei): {c}")
    for n in sem_coord:
        print(f"  ⚠ com data e sem coordenada (o Story de clima não sai): {n}")

    if dry:
        print("[Provas] dry-run: nada gravado")
        print(json.dumps(provas[:3], ensure_ascii=False, indent=1))
        return 0
    agora = datetime.now(timezone.utc).isoformat()
    for p in provas:
        p["atualizado_em"] = agora
    _sb("provas?on_conflict=chave", "POST", provas, prefer="resolution=merge-duplicates,return=minimal")
    print(f"[Provas] {len(provas)} gravadas")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
