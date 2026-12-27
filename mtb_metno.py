"""mtb_metno.py — MET Norway (Locationforecast 2.0 `compact`), última reserva da previsão.

Usado pelo pipeline (`mtb-forecast.py`, `_fetch_metno_forecast`: resumo de 24/48h quando OWM,
Open-Meteo e WeatherAPI falharam) e pelo Hourly (`mtb-forecast-only.py`, `metno_para_dias`: cards
D+1..D+3 que as outras fontes não cobrem). Substituiu o Windy em 27/12/2026: a chave de teste do
Windy devolve dados embaralhados, e não deu para confirmar o plano da nossa.

Serviço meteorológico público da Noruega, base ECMWF, ~9 dias, grátis e sem chave. Os termos de
uso exigem User-Agent com o nome do app e um contato, e coordenadas com no máximo 4 casas.

No Brasil (consulta real de 27/12/2026, SJC) a resposta traz só:
  - chuva: `next_1_hours` até ~+60h, depois `next_6_hours` em passos de 6h;
  - vento médio de 10 min (m/s) e temperatura (°C) nos horários (`instant`).
Não traz rajada nem probabilidade de chuva: a rajada fica ausente (nunca inventada) e a
probabilidade é estimada pelo pico de 3h, com a mesma fórmula que o pipeline usava no Windy.

Só biblioteca padrão (o Hourly não instala dependências).
"""

import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone

URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
USER_AGENT = os.getenv("METNO_USER_AGENT", "MTBForecaster/1.0 https://mtbforecaster.com.br")


def buscar(lat: float, lon: float, timeout: int = 20) -> dict:
    """GET do `compact`. Levanta a exceção da rede/HTTP (quem chama decide a reserva)."""
    url = f"{URL}?lat={round(float(lat), 4)}&lon={round(float(lon), 4)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def utc(iso: str) -> datetime:
    return datetime.strptime(iso[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def serie(data: dict) -> list:
    return ((data or {}).get("properties") or {}).get("timeseries") or []


def chuva_por_hora(ts: list) -> dict:
    """Chuva hora a hora (chave = início da hora, UTC). Passo de 1h usa `next_1_hours`; o bloco de
    6h é dividido igualmente entre as horas que ainda não têm valor (o que sobra depois das horas
    que o passo horário já cobriu)."""
    horas: dict = {}
    for t in ts:
        n1 = ((t.get("data") or {}).get("next_1_hours") or {}).get("details") or {}
        if n1.get("precipitation_amount") is not None:
            horas.setdefault(utc(t["time"]), max(float(n1["precipitation_amount"]), 0.0))
    for t in ts:
        n6 = ((t.get("data") or {}).get("next_6_hours") or {}).get("details") or {}
        if n6.get("precipitation_amount") is None:
            continue
        ini = utc(t["time"])
        janela = [ini + timedelta(hours=k) for k in range(6)]
        livres = [h for h in janela if h not in horas]
        if not livres:
            continue
        resto = max(float(n6["precipitation_amount"]) - sum(horas.get(h, 0.0) for h in janela), 0.0)
        for h in livres:
            horas[h] = resto / len(livres)
    return horas


def instantes(ts: list, ini: datetime, fim: datetime) -> tuple[list, list]:
    """(ventos m/s, temperaturas °C) dos horários em [ini, fim)."""
    ws, tcs = [], []
    for t in ts:
        if not (ini <= utc(t["time"]) < fim):
            continue
        det = ((t.get("data") or {}).get("instant") or {}).get("details") or {}
        if det.get("wind_speed") is not None:
            ws.append(float(det["wind_speed"]))
        if det.get("air_temperature") is not None:
            tcs.append(float(det["air_temperature"]))
    return ws, tcs


def pico_3h(ps: list) -> float:
    """Maior soma de 3 horas seguidas."""
    if len(ps) < 3:
        return sum(ps)
    return max(sum(ps[i:i + 3]) for i in range(len(ps) - 2))


def pop_estimado(pico: float) -> int:
    """Sem probabilidade de chuva na fonte: 0 mm → 0% · < 1 mm → 20% · ~5 mm → 75% · teto 90%."""
    return min(90, max(20, round(pico * 15))) if pico > 0 else 0


def resumo_48h(data: dict, agora: datetime) -> dict | None:
    """Resumo no formato do `_fetch_windy_forecast` antigo, para o pipeline:
    rain = chuva das próximas 24h; pico_3h e wind (m/s) nas próximas 48h; tmax/tmin nas próximas
    24h; pop estimado; rajada_max ausente (None). None se a resposta não cobre as próximas 24h."""
    ts = serie(data)
    chuva = chuva_por_hora(ts)
    hora = agora.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    horas_24 = [hora + timedelta(hours=k) for k in range(24)]
    if any(h not in chuva for h in horas_24):
        return None
    ps_48 = [chuva[h] for h in (hora + timedelta(hours=k) for k in range(48)) if h in chuva]
    ws, _ = instantes(ts, hora, hora + timedelta(hours=48))
    _, tcs = instantes(ts, hora, hora + timedelta(hours=24))
    pico = round(pico_3h(ps_48), 1)
    tmax = round(max(tcs)) if tcs else 25
    return {
        "rain":       round(sum(chuva[h] for h in horas_24), 1),
        "wind":       round(max(ws, default=0.0), 1),
        "pop":        pop_estimado(pico),
        "pico_3h":    pico,
        "rajada_max": None,
        "tmax":       tmax,
        "tmin":       round(min(tcs)) if tcs else tmax,
    }
