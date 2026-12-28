"""
clima_sem_favorito.py — clima (histórico + previsão de 24h) das trilhas SEM favorito (26/12/2026).

Trilha sem favorito não passa pelo modelo de solo (o pipeline grava 'SEM FAVORITO'), mas
mostra o clima: última chuva, chuva de ontem e hoje, temperatura, umidade e nuvens do
histórico, e máxima, mínima, chuva, probabilidade e vento das próximas 24h. A previsão
horária (12h, blocos de 24h, D+1 a D+3) já vem do Hourly (mtb-forecast-only.py) para todas
as trilhas; este script cuida do resto.

Fonte por grupo de clima (local_key, o mesmo agrupamento do pipeline e do Hourly):
  · MESMA REGIÃO: o grupo tem trilha favoritada com report do pipeline de HOJE (BRT).
    Copia da trilha monitorada o histórico (chuva do céu de ontem e hoje, última chuva,
    temperatura, umidade, nuvens) e a previsão de 24h. A chuva que caiu DEPOIS do report
    vem do Open-Meteo e é somada (o report é das 6h; às 16h faltariam 10h de chuva).
    A chuva copiada é a do céu (`dados_json.chuva_ceu_48h`), nunca a que passou pela mata
    (`chuva_solo_48h`): a mata de uma trilha não é a da outra (invariante 2).
  · FORA DA REGIÃO: Open-Meteo em lote (gratuito, 1 consulta), mesma janela do histórico do
    pipeline (anteontem 00h até a hora corrente) + 24h de previsão. No primeiro erro do
    Open-Meteo, WeatherAPI por grupo (history de ontem + forecast de hoje e amanhã).
  · Sem nenhuma fonte: o grupo não é gravado (os valores da rodada anterior ficam) e o script
    termina com exit 1.

Regras:
  · Só grava em linha ainda marcada 'SEM FAVORITO' (filtro no PATCH): nunca sobrescreve uma
    trilha que o pipeline já modelou. Quando alguém favorita, a trilha entra no pipeline na
    rodada seguinte e sai deste script sozinha.
  · Não toca em solo, veredicto, chuva_solo_48h nem acumulo_ef.
  · `gerado_em` = agora: o app soma ao `ultima_chuva_h` as horas desde `gerado_em`.
  · "Última chuva" só a partir de 0.2 mm/h, igual ao pipeline (_CHUVA_MIN_ULTIMA_MM).
  · `precipitation` do OM (rain + showers + snow), nunca só `rain` (invariante 3).
  · Só biblioteca padrão: roda no Hourly, que não instala dependências.

Onde roda: depois do pipeline completo (continue-on-error) e no Hourly (a cada 4h).
Desligar: /admin/funcionalidades (clima_sem_favorito). `--dry-run` calcula sem gravar.
Testes: tests/test_clima_sem_favorito.py.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades
import mtb_grupo_clima as grupo_clima  # noqa: E402 — mesmo agrupamento do pipeline e do Hourly

# Console do Windows (cp1252) não imprime emoji nem "⚠"/"→": o print levantava
# UnicodeEncodeError. Força UTF-8 na saída quando ela permite (no Actions já é).
for _fluxo in (sys.stdout, sys.stderr):
    if hasattr(_fluxo, "reconfigure"):
        try:
            _fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

SUPABASE_URL = (os.getenv("SUPABASE_URL") or "https://eydlkvrjopffyqpdstzh.supabase.co").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY") or ""
WEATHERAPI_KEY = os.getenv("WEATHERAPI_KEY", "")

BRT = timezone(timedelta(hours=-3))

STATUS_SEM_FAVORITO = "SEM FAVORITO"
TEXTO_SEM_FAVORITO = "Favorite esta trilha para gerar as condições"
CHUVA_MIN_ULTIMA_MM = 0.2      # igual a _CHUVA_MIN_ULTIMA_MM do pipeline
OM_LOTE = 100                  # coordenadas por consulta ao Open-Meteo


# ── HTTP / Supabase ──────────────────────────────────────────────────────────
def _sb_headers(extra: dict | None = None) -> dict:
    h = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}",
         "Content-Type": "application/json"}
    if extra:
        h.update(extra)
    return h


def _sb_get(path: str) -> list:
    req = urllib.request.Request(f"{SUPABASE_URL}/rest/v1/{path}", headers=_sb_headers())
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _sb_patch(path: str, payload: dict) -> None:
    req = urllib.request.Request(f"{SUPABASE_URL}/rest/v1/{path}", data=json.dumps(payload).encode(),
                                 headers=_sb_headers({"Prefer": "return=minimal"}), method="PATCH")
    with urllib.request.urlopen(req, timeout=20):
        pass


def _sb_insert_ignorando(tabela: str, rows: list) -> None:
    """INSERT que ignora linha já existente (on_conflict=trilha_id): nunca sobrescreve."""
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/{tabela}?on_conflict=trilha_id", data=json.dumps(rows).encode(),
        headers=_sb_headers({"Prefer": "resolution=ignore-duplicates,return=minimal"}), method="POST")
    with urllib.request.urlopen(req, timeout=20):
        pass


def _get_json(url: str, timeout: int = 60):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())


def _em_lotes(seq: list, n: int):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


# ── Carga ────────────────────────────────────────────────────────────────────
def carregar_trilhas() -> list[dict]:
    rows = _sb_get("trilhas?select=id,name,lat,lon"
                   "&aprovada=eq.true&order=name.asc")
    out = []
    for r in rows:
        if r.get("lat") is None or r.get("lon") is None:
            continue
        out.append({"id": r["id"], "name": r["name"], "lat": float(r["lat"]), "lon": float(r["lon"])})
    # Grupo de clima por distância, com todas as trilhas aprovadas (o mesmo do pipeline)
    grupo_clima.aplicar(out)
    return out


def carregar_favoritos() -> set[str]:
    return {r["trilha_id"] for r in _sb_get("favoritos?select=trilha_id") if r.get("trilha_id")}


_COLS_COND = ("trilha_id,aderencia_status,gerado_em,historico_atualizado_em,ultima_chuva_h,"
              "temp_media_c,humidity_pct,cloud_pct,temp_max,temp_min,rain_mm,pop_24h,wind_ms,"
              "chuva_solo_48h,dados_json")


def carregar_condicoes() -> dict[str, dict]:
    return {r["trilha_id"]: r for r in _sb_get(f"condicoes?select={_COLS_COND}")}


# ── Agrupamento e referência da mesma região ─────────────────────────────────
def _parse_ts(v) -> datetime | None:
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=BRT)


def _dados_json(cond: dict) -> dict:
    d = cond.get("dados_json")
    if isinstance(d, str):
        try:
            d = json.loads(d)
        except ValueError:
            return {}
    return d if isinstance(d, dict) else {}


def montar_grupos(trilhas: list[dict], favoritos: set[str], condicoes: dict[str, dict],
                  agora: datetime) -> dict[str, dict]:
    """local_key → {lat, lon, ids (sem favorito), ref (condição da monitorada ou None)}.
    Só grupos com ao menos uma trilha sem favorito."""
    grupos: dict[str, dict] = {}
    for t in trilhas:
        if t["id"] in favoritos:
            continue
        lat_g, lon_g = grupo_clima.coord_clima(t)
        g = grupos.setdefault(t["local_key"], {"lat": lat_g, "lon": lon_g, "ids": [], "ref": None})
        g["ids"].append(t["id"])
    nomes = {t["id"]: t["name"] for t in trilhas}
    for t in trilhas:
        g = grupos.get(t["local_key"])
        if g is None or t["id"] not in favoritos:
            continue
        cand = referencia_valida(condicoes.get(t["id"]), agora)
        if cand and (g["ref"] is None or cand["_ts"] > g["ref"]["_ts"]):
            g["ref"] = {**cand, "_nome": nomes[t["id"]]}
    return grupos


def referencia_valida(cond: dict | None, agora: datetime) -> dict | None:
    """Condição do pipeline que serve de referência: modelada (não 'SEM FAVORITO'), com
    histórico de HOJE (BRT) e não do futuro. De outro dia não serve: a janela "ontem e hoje"
    do report era outra."""
    if not cond:
        return None
    if (cond.get("aderencia_status") or STATUS_SEM_FAVORITO) == STATUS_SEM_FAVORITO:
        return None
    ts = _parse_ts(cond.get("historico_atualizado_em")) or _parse_ts(cond.get("gerado_em"))
    if ts is None:
        return None
    ts_brt, agora_brt = ts.astimezone(BRT), agora.astimezone(BRT)
    if ts_brt.date() != agora_brt.date() or ts_brt > agora_brt + timedelta(minutes=5):
        return None
    return {**cond, "_ts": ts_brt}


def chuva_ceu_da_referencia(ref: dict) -> float | None:
    """Chuva do céu de ontem e hoje da trilha monitorada. Prefere dados_json.chuva_ceu_48h;
    em report antigo (sem esse campo) desfaz a penetração da mata no chuva_solo_48h."""
    d = _dados_json(ref)
    if d.get("chuva_ceu_48h") is not None:
        return round(float(d["chuva_ceu_48h"]), 1)
    solo = ref.get("chuva_solo_48h")
    if solo is None:
        return None
    pen = d.get("chuva_penetracao")
    try:
        pen = float(pen) if pen is not None else 1.0
    except (TypeError, ValueError):
        pen = 1.0
    return round(float(solo) / pen, 1) if pen > 0 else round(float(solo), 1)


# ── Série horária (formato comum OM / WeatherAPI) ────────────────────────────
# Cada hora: {"dt": datetime BRT, "p": mm, "t": °C, "u": %, "n": %, "v": km/h, "pop": %}.
# "p" no horário T = chuva de T-1 a T (convenção do OM).

def serie_om(item: dict) -> list[dict]:
    h = item.get("hourly") or {}
    times = h.get("time") or []

    def col(nome):
        c = h.get(nome) or []
        return lambda i: c[i] if i < len(c) else None
    p, t, u = col("precipitation"), col("temperature_2m"), col("relative_humidity_2m")
    n, v, pop = col("cloud_cover"), col("wind_speed_10m"), col("precipitation_probability")
    out = []
    for i, ts in enumerate(times):
        try:
            dt = datetime.strptime(ts[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=BRT)
        except (TypeError, ValueError):
            continue
        out.append({"dt": dt, "p": p(i), "t": t(i), "u": u(i), "n": n(i), "v": v(i), "pop": pop(i)})
    return out


def serie_weatherapi(historico: dict | None, previsao: dict | None) -> list[dict]:
    """history.json (ontem) + forecast.json (hoje e amanhã) → série horária. Horário pelo
    `time_epoch` (o `time` é no fuso do local). A WeatherAPI dá a chuva da hora que COMEÇA
    em T; desloca +1h para a convenção do OM (chuva que TERMINA em T)."""
    out, vistos = [], set()
    for corpo in (historico, previsao):
        for dia in ((corpo or {}).get("forecast") or {}).get("forecastday") or []:
            for h in dia.get("hour") or []:
                ep = h.get("time_epoch")
                if ep is None or ep in vistos:
                    continue
                vistos.add(ep)
                out.append({
                    "dt": datetime.fromtimestamp(ep, BRT) + timedelta(hours=1),
                    "p": h.get("precip_mm"), "t": h.get("temp_c"), "u": h.get("humidity"),
                    "n": h.get("cloud"), "v": h.get("wind_kph"), "pop": h.get("chance_of_rain"),
                })
    out.sort(key=lambda x: x["dt"])
    return out


def _media(vals: list) -> float | None:
    vals = [float(x) for x in vals if x is not None]
    return round(sum(vals) / len(vals), 1) if vals else None


def resumir_serie(serie: list[dict], agora: datetime, desde: datetime | None = None) -> dict:
    """Histórico (até agora) e previsão (agora → +24h) a partir da série horária.

    - chuva_ontem_hoje_mm: de ontem 00h até agora (mesma janela do chuva_solo_48h);
    - ultima_chuva_h: hora mais recente com >= 0.2 mm (toda a série passada);
    - temp/umidade/nuvens: média do passado (anteontem 00h → agora, janela do pipeline);
    - previsão: máx/mín, soma da chuva, pop máx, vento máx (km/h → m/s);
    - desde: só a chuva depois desse instante (chuva_pos_mm / ultima_pos_h), para somar ao
      report da trilha monitorada.
    """
    agora = agora.astimezone(BRT)
    ontem_00h = (agora - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    passado = [h for h in serie if h["dt"] <= agora]
    futuro = [h for h in serie if agora < h["dt"] <= agora + timedelta(hours=24)]

    def horas(h):
        return round(max(0.0, (agora - h["dt"]).total_seconds() / 3600), 1)

    chuvosas = [h for h in passado if (h["p"] or 0) >= CHUVA_MIN_ULTIMA_MM]
    r = {
        "tem_passado": bool(passado),
        "tem_futuro": bool(futuro),
        "chuva_ontem_hoje_mm": round(sum(h["p"] or 0 for h in passado if h["dt"] >= ontem_00h), 1),
        "ultima_chuva_h": min((horas(h) for h in chuvosas), default=None),
        "temp_media_c": _media([h["t"] for h in passado]),
        "humidity_pct": _media([h["u"] for h in passado]),
        "cloud_pct": _media([h["n"] for h in passado]),
    }
    temps = [h["t"] for h in futuro if h["t"] is not None]
    r.update({
        "temp_max": round(max(temps)) if temps else None,
        "temp_min": round(min(temps)) if temps else None,
        "rain_mm": round(sum(h["p"] or 0 for h in futuro), 1) if futuro else None,
        "pop_24h": round(max((h["pop"] or 0) for h in futuro)) if futuro else None,
        "wind_ms": round(max((h["v"] or 0) for h in futuro) / 3.6, 1) if futuro else None,
    })
    if desde is not None:
        pos = [h for h in passado if h["dt"] > desde]
        r["chuva_pos_mm"] = round(sum(h["p"] or 0 for h in pos), 1)
        r["ultima_pos_h"] = min((horas(h) for h in pos if (h["p"] or 0) >= CHUVA_MIN_ULTIMA_MM), default=None)
    return r


# ── Fontes ───────────────────────────────────────────────────────────────────
def om_past_hours(agora: datetime) -> int:
    """De anteontem 00h até a hora corrente (igual a _om_past_hours_hist do pipeline)."""
    return 48 + agora.astimezone(BRT).hour


def buscar_om(grupos: dict[str, dict], agora: datetime) -> dict[str, list]:
    """Open-Meteo em lote. Levanta no primeiro erro (a WeatherAPI assume os grupos)."""
    chaves = list(grupos)
    res: dict[str, list] = {}
    for lote in _em_lotes(chaves, OM_LOTE):
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={','.join(str(grupos[k]['lat']) for k in lote)}"
            f"&longitude={','.join(str(grupos[k]['lon']) for k in lote)}"
            "&hourly=precipitation,temperature_2m,relative_humidity_2m,cloud_cover,"
            "wind_speed_10m,precipitation_probability"
            # forecast_hours=25: a entrada da hora corrente (já fechada) + 24h de previsão
            f"&past_hours={om_past_hours(agora)}&forecast_hours=25"
            "&timezone=America%2FSao_Paulo"
        )
        raw = _get_json(url)
        itens = raw if isinstance(raw, list) else [raw]   # 1 coordenada → objeto
        for k, item in zip(lote, itens):
            res[k] = serie_om(item)
    return res


def buscar_weatherapi(grupos: dict[str, dict], chaves: list[str], agora: datetime) -> dict[str, list]:
    """WeatherAPI por grupo, sem nova tentativa (é a última fonte com dado novo)."""
    if not WEATHERAPI_KEY or not chaves:
        if chaves:
            print("  [WeatherAPI] WEATHERAPI_KEY ausente — sem reserva para o Open-Meteo")
        return {}
    ontem = (agora.astimezone(BRT) - timedelta(days=1)).strftime("%Y-%m-%d")
    res, erro = {}, None
    for k in chaves:
        q = f"{grupos[k]['lat']},{grupos[k]['lon']}"
        base = f"key={WEATHERAPI_KEY}&q={urllib.parse.quote(q)}"
        try:
            hist = _get_json(f"https://api.weatherapi.com/v1/history.json?{base}&dt={ontem}", timeout=20)
            prev = _get_json(f"https://api.weatherapi.com/v1/forecast.json?{base}&days=2&aqi=no&alerts=no",
                             timeout=20)
            res[k] = serie_weatherapi(hist, prev)
        except Exception as exc:  # a chave nunca vai para o log (só o tipo/status)
            erro = getattr(exc, "code", None) or type(exc).__name__
    print(f"  [WeatherAPI] reserva do Open-Meteo: {len(res)} de {len(chaves)} grupo(s)"
          + (f" (falha: {erro})" if erro else ""))
    return res


# ── Montagem do que é gravado ────────────────────────────────────────────────
_COPIA_REF = ("temp_media_c", "humidity_pct", "cloud_pct", "temp_max", "temp_min",
              "rain_mm", "pop_24h", "wind_ms")


def clima_do_grupo(g: dict, serie: list[dict] | None, fonte_serie: str | None,
                   agora: datetime) -> dict | None:
    """Campos de condicoes de um grupo, ou None se não há fonte nenhuma."""
    agora = agora.astimezone(BRT)
    ref = g.get("ref")

    if ref:
        # Mesma região: report do pipeline + a chuva que caiu depois dele (série, se houver)
        ts_ref = ref["_ts"]
        drift = max(0.0, (agora - ts_ref).total_seconds() / 3600)
        chuva = chuva_ceu_da_referencia(ref)
        uc = ref.get("ultima_chuva_h")
        uc = round(float(uc) + drift, 1) if uc is not None else None
        fonte = "Pipeline (mesma região)"
        if serie:
            s = resumir_serie(serie, agora, desde=ts_ref)
            if s["tem_passado"]:
                chuva = round((chuva or 0) + s["chuva_pos_mm"], 1)
                if s["ultima_pos_h"] is not None and (uc is None or s["ultima_pos_h"] < uc):
                    uc = s["ultima_pos_h"]
                fonte = f"Pipeline (mesma região) + {fonte_serie}"
        campos = {k: ref.get(k) for k in _COPIA_REF}
        clima = {"origem": "regiao", "fonte": fonte, "chuva_ontem_hoje_mm": chuva,
                 "referencia": {"trilha": ref["_nome"], "report_em": ts_ref.isoformat()}}
    elif serie:
        s = resumir_serie(serie, agora)
        if not s["tem_passado"] and not s["tem_futuro"]:
            return None
        uc = s["ultima_chuva_h"]
        fonte = fonte_serie
        campos = {k: s[k] for k in _COPIA_REF}
        clima = {"origem": "api", "fonte": fonte,
                 "chuva_ontem_hoje_mm": s["chuva_ontem_hoje_mm"] if s["tem_passado"] else None}
    else:
        return None

    return {
        **campos,
        "ultima_chuva_h": uc,
        "gerado_em": agora.isoformat(),
        "historico_atualizado_em": agora.isoformat(),
        "fonte": fonte,
        "dados_json": json.dumps({"clima": clima}, ensure_ascii=False),
    }


def gravar_grupo(ids: list[str], payload: dict) -> None:
    """PATCH só nas linhas ainda 'SEM FAVORITO' (nunca numa trilha que o pipeline modelou)."""
    status = urllib.parse.quote(STATUS_SEM_FAVORITO)
    for lote in _em_lotes(ids, 100):
        _sb_patch(f"condicoes?trilha_id=in.({','.join(lote)})&aderencia_status=eq.{status}", payload)


def garantir_linhas(ids_sem_linha: list[str], agora: datetime) -> None:
    """Trilha aprovada depois da última rodada ainda não tem linha em condicoes."""
    if not ids_sem_linha:
        return
    _sb_insert_ignorando("condicoes", [{
        "trilha_id": tid, "gerado_em": agora.isoformat(), "aderencia_status": STATUS_SEM_FAVORITO,
        "veredicto": TEXTO_SEM_FAVORITO, "veredicto_12h": TEXTO_SEM_FAVORITO,
    } for tid in ids_sem_linha])


# ── Main ─────────────────────────────────────────────────────────────────────
def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    dry = "--dry-run" in argv
    agora = datetime.now(BRT)
    print(f"[Clima sem favorito] {agora:%Y-%m-%d %H:%M} BRT{' (dry-run)' if dry else ''}")

    if not ff.ligado("clima_sem_favorito"):
        return 0
    if not SUPABASE_KEY:
        print("[Clima sem favorito] ERRO: SUPABASE_SERVICE_KEY ausente")
        return 1

    try:
        trilhas = carregar_trilhas()
        favoritos = carregar_favoritos()
        condicoes = carregar_condicoes()
    except Exception as exc:
        # Sem saber quem é favorita, não grava nada (poderia marcar clima numa monitorada)
        print(f"[Clima sem favorito] ERRO na leitura do Supabase: {type(exc).__name__} {exc}")
        return 1

    grupos = montar_grupos(trilhas, favoritos, condicoes, agora)
    n_trilhas = sum(len(g["ids"]) for g in grupos.values())
    n_regiao = sum(1 for g in grupos.values() if g["ref"])
    print(f"[Clima sem favorito] {n_trilhas} trilha(s) sem favorito em {len(grupos)} grupo(s): "
          f"{n_regiao} na região de uma monitorada, {len(grupos) - n_regiao} fora")
    if not grupos:
        return 0

    try:
        from mtb_api_logger import log_api, gravar_uso_api
    except Exception:  # noqa: BLE001 — o log de uso nunca derruba o script
        def log_api(*a, **k): pass
        def gravar_uso_api(): pass

    # Série horária: Open-Meteo para todos os grupos (os da região usam só a chuva depois do
    # report); no primeiro erro, WeatherAPI só para os grupos fora da região (os da região
    # ainda têm o report da monitorada).
    series: dict[str, list] = {}
    fonte_serie: dict[str, str] = {}
    try:
        series = buscar_om(grupos, agora)
        fonte_serie = {k: "Open-Meteo" for k in series}
        log_api("open_meteo", "clima_sem_favorito", chamadas=-(-len(grupos) // OM_LOTE))
        print(f"  [Open-Meteo] OK — {len(series)} grupo(s)")
    except Exception as exc:
        motivo = getattr(exc, "code", None) or type(exc).__name__
        print(f"  [Open-Meteo] falhou ({motivo}) — WeatherAPI para os grupos fora da região")
        log_api("open_meteo", "clima_sem_favorito", sucesso=0, falhas=1)
        fora = [k for k, g in grupos.items() if not g["ref"]]
        series = buscar_weatherapi(grupos, fora, agora)
        fonte_serie = {k: "WeatherAPI" for k in series}
        if fora:
            log_api("weatherapi", "clima_sem_favorito", chamadas=2 * len(fora),
                    sucesso=len(series), falhas=len(fora) - len(series))

    sem_linha = [tid for g in grupos.values() for tid in g["ids"] if tid not in condicoes]
    if sem_linha:
        print(f"  [condicoes] {len(sem_linha)} trilha(s) sem linha — criando 'SEM FAVORITO'")
        if not dry:
            try:
                garantir_linhas(sem_linha, agora)
            except Exception as exc:
                print(f"  [condicoes] ERRO ao criar linhas: {exc}")

    falhas_fonte, falhas_gravacao, gravados = [], 0, 0
    for lk, g in sorted(grupos.items()):
        payload = clima_do_grupo(g, series.get(lk), fonte_serie.get(lk), agora)
        if payload is None:
            falhas_fonte.append(lk)
            print(f"  [sem fonte] {lk}: mantém o valor anterior")
            continue
        clima = json.loads(payload["dados_json"])["clima"]
        ultima = payload.get("ultima_chuva_h")
        ultima_txt = f"{ultima}h" if ultima is not None else "sem chuva na janela"
        maxima = payload.get("temp_max")
        maxima_txt = f"{maxima}°" if maxima is not None else "—"
        print(f"  [{clima['origem']}] {lk}: {len(g['ids'])} trilha(s) · {clima['fonte']} · "
              f"chuva ontem+hoje={clima['chuva_ontem_hoje_mm']}mm · última={ultima_txt} · "
              f"máx={maxima_txt}")
        if dry:
            continue
        try:
            gravar_grupo(g["ids"], payload)
            gravados += len(g["ids"])
        except Exception as exc:
            falhas_gravacao += 1
            print(f"  [ERRO] gravar {lk}: {exc}")

    gravar_uso_api()
    print(f"[Clima sem favorito] Concluído — {gravados} trilha(s) gravada(s), "
          f"{len(falhas_fonte)} grupo(s) sem fonte, {falhas_gravacao} erro(s) de gravação")
    return 1 if (falhas_fonte or falhas_gravacao) else 0


if __name__ == "__main__":
    sys.exit(main())
