"""
check_apis.py — verificação das APIs externas do MTB Forecaster (workflow check-apis.yml).

Gera um painel em Markdown (GITHUB_STEP_SUMMARY + stdout) e termina com exit 1 se alguma
verificação ficar 🔴. Regras (24/12/2026):
  · até 3 tentativas com espera para timeout/erro de rede e HTTP 5xx; 401, 403, 429 e demais
    4xx não são repetidos (repetir 429 gasta cota);
  · 429 do OpenWeather (One Call e Day Summary) = "cota esgotada" → 🔴, falha o job;
  · modelos de LLM: os nomes vêm do próprio código (scan_modelos_em_uso) e são conferidos na
    lista do provedor (paginada). Fora da lista → 1 chamada mínima (1 token) para saber se
    ainda responde: respondeu = 🟡 nome legado/alias, não respondeu = 🔴;
  · consumo diário do OWM (api_usage_log, dia UTC) contra api_limits: 🟡 a partir de 80%,
    🔴 a partir de 100%.
Segredos nunca aparecem no painel: toda mensagem passa por _mascarar().

Rodar local (sem chaves, só mostra ⚠️):  python scripts/check_apis.py
Testes:                                   python -m unittest discover -s tests -v
"""

import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

BRT = timezone(timedelta(hours=-3))
RAIZ = Path(__file__).resolve().parent.parent

# Coordenadas de teste: São Paulo capital
LAT, LON = -23.5505, -46.6333

ALERTA_COTA_PCT = 80
# Resend: em 25/12/2026 o envio parou com HTTP 429 "daily_quota_exceeded" depois de 200 e-mails
# no dia (5 rodadas do report com ~39 cada); 34 usuários ficaram sem o report e o e-mail de
# status foi descartado. O limite observado foi 200. Não se sabe se o dia zera às 00h UTC ou se
# é janela móvel: contamos as últimas 24h e cada destinatário (to + cc + bcc) como um envio.
RESEND_LIMITE_DIA = int(os.getenv("RESEND_LIMITE_DIA") or 200)
RESEND_MAX_PAGINAS = 10

_SEGREDOS = (
    "OPENWEATHER_API_KEY", "ANTHROPIC_API_KEY", "DEEPSEEK_API_KEY", "GEMINI_API_KEY",
    "GROQ_API_KEY", "SUPABASE_SERVICE_KEY", "WEATHERAPI_KEY", "WINDY_API_KEY",
    "RESEND_API_KEY", "GH_DISPATCH_TOKEN", "INSTAGRAM_ACCESS_TOKEN", "META_APP_SECRET",
    "BREVO_API_KEY", "FIRMS_MAP_KEY",
)

# Token do Instagram: 🟡 abaixo de 21 dias para expirar, 🔴 abaixo de 7 (ou já inválido).
TOKEN_IG_AVISO_DIAS = 21
TOKEN_IG_FALHA_DIAS = 7

_ssl_ctx = ssl.create_default_context()
results: list[dict] = []
avisos: list[str] = []


# ── Utilidades ───────────────────────────────────────────────────────────────
def _mascarar(texto) -> str:
    s = str(texto)
    for nome in _SEGREDOS:
        v = os.getenv(nome, "")
        if len(v) >= 6:
            s = s.replace(v, "***")
    return s


def _req_uma(url, headers=None, method="GET", data=None, timeout=15):
    """Uma requisição. Retorna (status ou None, body json ou None, ms, erro ou None)."""
    h = {"User-Agent": "MTBForecaster/check-apis"}
    if headers:
        h.update(headers)
    r = urllib.request.Request(url, headers=h, method=method, data=data)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(r, timeout=timeout, context=_ssl_ctx) as resp:
            ms = round((time.monotonic() - t0) * 1000)
            raw = resp.read()
            try:
                body = json.loads(raw)
            except Exception:
                body = raw.decode("utf-8", "replace") if raw else None
            return resp.status, body, ms, None
    except urllib.error.HTTPError as e:
        ms = round((time.monotonic() - t0) * 1000)
        try:
            body = json.loads(e.read())
        except Exception:
            body = None
        finally:
            e.close()
        return e.code, body, ms, None
    except Exception as e:
        ms = round((time.monotonic() - t0) * 1000)
        return None, None, ms, f"{type(e).__name__}: {e}"


def _repetivel(sc) -> bool:
    return sc is None or sc >= 500


def req(url, headers=None, method="GET", data=None, timeout=15, tentativas=3):
    """Até `tentativas` para timeout/rede e 5xx (espera 3s, 6s). 4xx nunca é repetido.
    Retorna (status, body, ms, erro, nº de tentativas)."""
    for i in range(tentativas):
        sc, body, ms, err = _req_uma(url, headers, method, data, timeout)
        if not _repetivel(sc) or i == tentativas - 1:
            return sc, body, ms, err, i + 1
        time.sleep(3 * (i + 1))
    return sc, body, ms, err, tentativas  # pragma: no cover


def add(name, emoji, status, ms, detail, ok, tentativas=1):
    detail = _mascarar(detail)
    if tentativas > 1:
        detail = f"{detail} · {tentativas} tentativas"
    results.append({"name": name, "emoji": emoji, "status": status,
                    "ms": ms, "detail": detail, "ok": ok})


def _falha_generica(sc, err) -> str:
    if err:
        return err
    if sc is not None and sc >= 500:
        return f"HTTP {sc} — provedor fora do ar"
    return f"HTTP {sc} inesperado" if sc else "sem resposta"


# ── Modelos de LLM usados no código ──────────────────────────────────────────
_RE_MODEL_JSON = re.compile(r'"model"\s*:\s*"([^"]+)"')
_RE_MODEL_GEMINI = re.compile(r'(gemini-[A-Za-z0-9.\-]+):generateContent')
# Constantes de modelo, ex.: _GEMINI_MODEL = "gemini-3.6-flash" (mtb-forecast.py)
_RE_MODEL_CONST = re.compile(r'^\s*_?[A-Z0-9_]*MODEL[A-Z0-9_]*\s*=\s*["\']([^"\']+)["\']', re.M)
_DIRS_IGNORADOS = {"node_modules", ".venv", ".next", ".claude", ".git", "tests", "__pycache__"}


def provedor_do_modelo(modelo: str) -> str | None:
    """Prefixo → provedor. Provedor novo no código = acrescentar o prefixo aqui."""
    if modelo.startswith("claude-"):
        return "anthropic"
    if modelo.startswith("deepseek-"):
        return "deepseek"
    if modelo.startswith("gemini-"):
        return "gemini"
    if modelo.startswith(("llama-", "openai/", "qwen/", "meta-llama/", "moonshotai/", "groq/")):
        return "groq"
    return None


def scan_modelos_em_uso(raiz: Path = RAIZ) -> dict[str, dict[str, list[str]]]:
    """provedor → modelo → arquivos onde aparece. Lê *.py/*.ts/*.tsx do repositório."""
    achados: dict[str, dict[str, list[str]]] = {}
    for arq in raiz.rglob("*"):
        if arq.suffix not in (".py", ".ts", ".tsx") or not arq.is_file():
            continue
        rel = arq.relative_to(raiz)
        if any(p in _DIRS_IGNORADOS for p in rel.parts) or arq.name == "check_apis.py":
            continue
        try:
            texto = arq.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        achados_arq = (set(_RE_MODEL_JSON.findall(texto)) | set(_RE_MODEL_GEMINI.findall(texto))
                       | set(_RE_MODEL_CONST.findall(texto)))
        for m in achados_arq:
            prov = provedor_do_modelo(m)
            if prov:
                achados.setdefault(prov, {}).setdefault(m, []).append(rel.as_posix())
    return achados


def verificar_modelos(nome, em_uso: dict[str, list[str]], listados: set[str], sondar, n_lista: int,
                      ms: int):
    """Uma linha do painel por provedor.

    sondar(modelo) → (respondeu: bool, info: str) — chamada mínima de 1 token, só para
    modelos fora da lista."""
    if not em_uso:
        add(nome, "🟢", 200, ms, f"{n_lista} modelos na lista · nenhum em uso no código", True)
        return
    partes, pior = [], 0   # 0 🟢, 1 🟡, 2 🔴
    for modelo in sorted(em_uso):
        if modelo in listados:
            partes.append(f"`{modelo}` ✓")
            continue
        respondeu, info = sondar(modelo)
        if respondeu:
            pior = max(pior, 1)
            partes.append(f"`{modelo}` fora da lista, mas responde ({info}) — nome legado, migrar")
        else:
            pior = 2
            arquivos = ", ".join(sorted(set(em_uso[modelo]))[:3])
            partes.append(f"`{modelo}` **não existe** ({info}) — usado em {arquivos}")
    emoji = ["🟢", "🟡", "🔴"][pior]
    add(nome, emoji, 200, ms, f"{n_lista} modelos na lista · " + " · ".join(partes), pior < 2)
    if pior == 1:
        avisos.append(f"{nome}: modelo fora da lista oficial ainda respondendo")


def _sonda_chat_openai(url, chave):
    """Sonda OpenAI-compatível (DeepSeek, Groq): 1 token."""
    def sondar(modelo):
        payload = json.dumps({"model": modelo, "max_tokens": 1,
                              "messages": [{"role": "user", "content": "ok"}]}).encode()
        sc, body, _, err, _ = req(url, method="POST", data=payload, timeout=30, headers={
            "Content-Type": "application/json", "Authorization": f"Bearer {chave}"})
        if sc == 200 and isinstance(body, dict):
            return True, f"servido por `{body.get('model', '?')}`"
        return False, f"HTTP {sc}" if sc else (err or "sem resposta")
    return sondar


# ── Verificações ─────────────────────────────────────────────────────────────
def check_open_meteo():
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
           "&hourly=precipitation,windspeed_10m,temperature_2m"
           "&forecast_days=2&timezone=America%2FSao_Paulo")
    sc, body, ms, err, n = req(url)
    if sc == 200 and isinstance(body, dict):
        precip = body.get("hourly", {}).get("precipitation", [])
        total = round(sum(p for p in precip if p is not None), 1)
        add("Open-Meteo Forecast", "🟢", sc, ms,
            f"{len(precip)} horas · acúmulo 48h = **{total} mm**", True, n)
    else:
        add("Open-Meteo Forecast", "🔴", sc, ms, _falha_generica(sc, err), False, n)

    url = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
           "&past_hours=48&forecast_hours=1&hourly=precipitation,windspeed_10m,windgusts_10m"  # janela móvel de 48h (o pipeline usa 48+hora)
           "&timezone=America%2FSao_Paulo")
    sc, body, ms, err, n = req(url)
    if sc == 200 and isinstance(body, dict):
        precip = body.get("hourly", {}).get("precipitation", [])
        winds = body.get("hourly", {}).get("windgusts_10m", [])
        total = round(sum(p for p in precip if p is not None), 1)
        gust = round(max((w for w in winds if w is not None), default=0))
        add("Open-Meteo Histórico ERA5", "🟢", sc, ms,
            f"{len(precip)} horas · chuva 48h = **{total} mm** · rajada máx = **{gust} km/h**", True, n)
    else:
        add("Open-Meteo Histórico ERA5", "🔴", sc, ms, _falha_generica(sc, err), False, n)

    # Mesma consulta do nowcast bridge do pipeline (mtb-forecast.py, _OM_JANELA_HIST):
    # 6 horas passadas + a hora corrente = 7 entradas. A precipitação de cada entrada é a soma
    # da hora anterior, então as 6 últimas cobrem as últimas 6h fechadas. Mais de 7 entradas =
    # a API voltou a ignorar forecast_hours (como fazia com forecast_days=0 em 24/12/2026).
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
           "&past_hours=6&forecast_hours=1&hourly=precipitation&models=icon_seamless"
           "&timezone=America%2FSao_Paulo")
    sc, body, ms, err, n = req(url)
    if sc == 200 and isinstance(body, dict):
        precip = body.get("hourly", {}).get("precipitation", [])
        total = round(sum(p for p in precip[:7][-6:] if p is not None), 1)
        detalhe = f"chuva últimas 6h = **{total} mm**"
        if len(precip) > 7:
            add("Open-Meteo ICON Seamless Nowcast", "🟡", sc, ms,
                f"{detalhe} · API devolveu {len(precip)} horas (esperado 7: "
                "forecast_hours=1 ignorado)", True, n)
            avisos.append("Nowcast ICON: forecast_hours=1 ignorado pela API (ver nowcast bridge)")
        else:
            add("Open-Meteo ICON Seamless Nowcast", "🟢", sc, ms, f"{len(precip)} horas · {detalhe}", True, n)
    else:
        add("Open-Meteo ICON Seamless Nowcast", "🔴", sc, ms, _falha_generica(sc, err), False, n)


def _resultado_owm(nome, sc, body, ms, err, n, detalhe_ok, aceita_400=False):
    if sc == 200 and isinstance(body, dict):
        add(nome, "🟢", sc, ms, detalhe_ok(body), True, n)
    elif sc == 429:
        add(nome, "🔴", sc, ms,
            "**cota esgotada** (HTTP 429) — limite diário do One Call 3.0 atingido; "
            "ver consumo abaixo", False, n)
    elif sc == 401:
        add(nome, "🔴", sc, ms, "Chave inválida ou sem acesso ao plano One Call 3.0", False, n)
    elif sc == 403:
        add(nome, "🔴", sc, ms, "Acesso negado (plano/assinatura do One Call 3.0)", False, n)
    elif sc == 400 and aceita_400:
        add(nome, "🟡", sc, ms, "Data inválida ou ainda sem dados para hoje", True, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_openweather():
    ow_key = os.getenv("OPENWEATHER_API_KEY", "")
    if not ow_key:
        for nome in ("OpenWeather One Call 3.0", "OpenWeather Day Summary"):
            add(nome, "⚠️", "—", 0, "OPENWEATHER_API_KEY ausente nos secrets", False)
        return

    url = (f"https://api.openweathermap.org/data/3.0/onecall?lat={LAT}&lon={LON}"
           f"&appid={ow_key}&units=metric&lang=pt_br&exclude=current,minutely,daily,alerts")
    sc, body, ms, err, n = req(url)

    def det_onecall(b):
        hourly = b.get("hourly", [])[:48]
        rain = round(sum((h.get("rain") or {}).get("1h", 0) or 0 for h in hourly), 1)
        wind = round(max((h.get("wind_speed", 0) or 0 for h in hourly), default=0) * 3.6)
        return f"{len(hourly)} horas · rain 48h = **{rain} mm** · vento máx = **{wind} km/h**"
    _resultado_owm("OpenWeather One Call 3.0", sc, body, ms, err, n, det_onecall)

    hoje = datetime.now(BRT).strftime("%Y-%m-%d")
    url = (f"https://api.openweathermap.org/data/3.0/onecall/day_summary?lat={LAT}&lon={LON}"
           f"&date={hoje}&appid={ow_key}&units=metric")
    sc, body, ms, err, n = req(url)

    def det_day(b):
        total = round((b.get("precipitation") or {}).get("total", 0) or 0, 1)
        return f"Hoje ({hoje}) · precipitação = **{total} mm**"
    _resultado_owm("OpenWeather Day Summary", sc, body, ms, err, n, det_day, aceita_400=True)


def check_consumo_owm():
    """Consumo do dia UTC no api_usage_log contra o limite diário em api_limits."""
    nome = "Consumo OpenWeather (dia UTC)"
    sb_url = os.getenv("SUPABASE_URL", "")
    sb_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    if not sb_url or not sb_key:
        add(nome, "⚠️", "—", 0, "SUPABASE_URL ou SUPABASE_SERVICE_KEY ausente", False)
        return
    h = {"apikey": sb_key, "Authorization": f"Bearer {sb_key}"}

    sc, lim, ms, err, n = req(
        f"{sb_url}/rest/v1/api_limits?select=limite_chamadas"
        "&api_name=eq.openweathermap&tipo=eq.diario&ativo=eq.true", headers=h)
    if sc != 200 or not isinstance(lim, list):
        add(nome, "🔴", sc, ms, f"falha ao ler api_limits: {_falha_generica(sc, err)}", False, n)
        return
    limite = next((r.get("limite_chamadas") for r in lim if r.get("limite_chamadas")), None)

    inicio = datetime.now(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    sc, rows, ms, err, n = req(
        f"{sb_url}/rest/v1/api_usage_log?select=endpoint,chamadas"
        f"&api_name=eq.openweathermap&criado_em=gte.{inicio}", headers=h)
    if sc != 200 or not isinstance(rows, list):
        add(nome, "🔴", sc, ms, f"falha ao ler api_usage_log: {_falha_generica(sc, err)}", False, n)
        return
    resultado_consumo(nome, rows, limite, ms)


def resultado_consumo(nome, rows, limite, ms=0):
    por_endpoint: dict[str, int] = {}
    for r in rows:
        ep = r.get("endpoint") or "?"
        por_endpoint[ep] = por_endpoint.get(ep, 0) + int(r.get("chamadas") or 0)
    total = sum(por_endpoint.values())
    abertura = " · ".join(f"{ep} {c}" for ep, c in sorted(por_endpoint.items(), key=lambda x: -x[1]))
    if not limite:
        add(nome, "🟡", 200, ms, f"**{total}** chamadas · sem limite diário ativo em api_limits"
            + (f" · {abertura}" if abertura else ""), True)
        return
    pct = round(100 * total / limite)
    detalhe = f"**{total}/{limite}** ({pct}%)" + (f" · {abertura}" if abertura else "")
    if pct >= 100:
        add(nome, "🔴", 200, ms, f"{detalhe} — limite diário atingido", False)
    elif pct >= ALERTA_COTA_PCT:
        add(nome, "🟡", 200, ms, f"{detalhe} — acima de {ALERTA_COTA_PCT}% do limite", True)
        avisos.append(f"Consumo OpenWeather em {pct}% do limite diário ({total}/{limite})")
    else:
        add(nome, "🟢", 200, ms, detalhe, True)


def check_noaa():
    sc, body, ms, err, n = req("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt")
    if sc == 200 and isinstance(body, str) and body.strip():
        last = body.strip().splitlines()[-1].split()
        add("NOAA ONI (ENSO)", "🟢", sc, ms,
            f"Último dado: **{last[0]} {last[1]}** · ONI = **{last[-1]}**", True, n)
    else:
        add("NOAA ONI (ENSO)", "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_anthropic(em_uso):
    nome = "Anthropic API (Claude)"
    chave = os.getenv("ANTHROPIC_API_KEY", "")
    if not chave:
        add(nome, "⚠️", "—", 0, "ANTHROPIC_API_KEY ausente nos secrets", False)
        return
    h = {"x-api-key": chave, "anthropic-version": "2023-06-01"}
    sc, body, ms, err, n = req("https://api.anthropic.com/v1/models?limit=1000", headers=h)
    if sc == 200 and isinstance(body, dict):
        ids = {m.get("id", "") for m in body.get("data", [])}

        def sondar(modelo):
            payload = json.dumps({"model": modelo, "max_tokens": 1,
                                  "messages": [{"role": "user", "content": "ok"}]}).encode()
            s, b, _, e, _ = req("https://api.anthropic.com/v1/messages", method="POST",
                                data=payload, timeout=30,
                                headers={**h, "Content-Type": "application/json"})
            if s == 200 and isinstance(b, dict):
                return True, f"servido por `{b.get('model', '?')}`"
            return False, f"HTTP {s}" if s else (e or "sem resposta")
        verificar_modelos(nome, em_uso, ids, sondar, len(ids), ms)
        check_credito_anthropic(h, em_uso)
    elif sc == 401:
        add(nome, "🔴", sc, ms, "Chave inválida", False, n)
    elif sc == 400:
        add(nome, "🔴", sc, ms, "Créditos esgotados ou request inválido", False, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def modelo_sonda_credito(em_uso) -> str:
    """Modelo da chamada de 1 token: o Haiku em uso no código (o mais barato), senão o primeiro em uso."""
    modelos = sorted(em_uso or {})
    return next((m for m in modelos if "haiku" in m), modelos[0] if modelos else "claude-haiku-5-5")


def resultado_credito_anthropic(nome, sc, body, ms, err, n=1, modelo="?"):
    """Listar modelos funciona sem crédito: só uma chamada de verdade mostra se a conta tem saldo
    (27/12/2026: a auditoria caiu com 'credit balance is too low' e o check estava 🟢)."""
    msg = ""
    if isinstance(body, dict):
        msg = str((body.get("error") or {}).get("message") or "")
    if sc == 200:
        add(nome, "🟢", sc, ms, f"chamada de 1 token ok (`{modelo}`)", True, n)
    elif "credit balance" in msg.lower():
        add(nome, "🔴", sc, ms, "Sem crédito na API: Claude fora da narrativa, notícias e auditoria. "
            "Comprar em console.anthropic.com → Plans & Billing", False, n)
    elif sc in (401, 403):
        add(nome, "🔴", sc, ms, "Chave sem permissão para chamar o modelo", False, n)
    elif sc == 429:
        add(nome, "🟡", sc, ms, "Limite de uso (429) na chamada de teste", True, n)
    else:
        add(nome, "🔴", sc, ms, f"{_falha_generica(sc, err)}{': ' + msg[:120] if msg else ''}", False, n)


def check_credito_anthropic(h, em_uso):
    modelo = modelo_sonda_credito(em_uso)
    payload = json.dumps({"model": modelo, "max_tokens": 1,
                          "messages": [{"role": "user", "content": "ok"}]}).encode()
    sc, body, ms, err, n = req("https://api.anthropic.com/v1/messages", method="POST", data=payload,
                               timeout=30, headers={**h, "Content-Type": "application/json"})
    resultado_credito_anthropic("Anthropic (crédito)", sc, body, ms, err, n, modelo)


def check_deepseek(em_uso):
    nome = "DeepSeek API (narrativa primária)"
    chave = os.getenv("DEEPSEEK_API_KEY", "")
    if not chave:
        add(nome, "⚠️", "—", 0, "DEEPSEEK_API_KEY ausente nos secrets", False)
        return
    sc, body, ms, err, n = req("https://api.deepseek.com/models",
                               headers={"Authorization": f"Bearer {chave}"})
    if sc == 200 and isinstance(body, dict):
        ids = {m.get("id", "") for m in body.get("data", [])}
        verificar_modelos(nome, em_uso, ids,
                          _sonda_chat_openai("https://api.deepseek.com/chat/completions", chave),
                          len(ids), ms)
    elif sc == 402:
        add(nome, "🔴", sc, ms, "Saldo insuficiente — recarregar créditos", False, n)
    elif sc == 401:
        add(nome, "🔴", sc, ms, "Chave inválida", False, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def listar_modelos_gemini(chave) -> tuple[int | None, set[str], int, str | None, int]:
    """models.list paginado (padrão 50 por página; pede 1000 e segue nextPageToken)."""
    nomes: set[str] = set()
    token, ms_total, n_total = None, 0, 0
    for _ in range(10):
        qs = {"key": chave, "pageSize": "1000"}
        if token:
            qs["pageToken"] = token
        sc, body, ms, err, n = req(
            "https://generativelanguage.googleapis.com/v1beta/models?" + urllib.parse.urlencode(qs))
        ms_total += ms
        n_total = max(n_total, n)
        if sc != 200 or not isinstance(body, dict):
            return sc, nomes, ms_total, err, n_total
        for m in body.get("models", []):
            nomes.add((m.get("name") or "").removeprefix("models/"))
        token = body.get("nextPageToken")
        if not token:
            break
    return 200, nomes, ms_total, None, n_total


def check_gemini(em_uso):
    nome = "Gemini (narrativa fallback 2)"
    chave = os.getenv("GEMINI_API_KEY", "")
    if not chave:
        add(nome, "⚠️", "—", 0, "GEMINI_API_KEY ausente nos secrets", False)
        return
    sc, nomes, ms, err, n = listar_modelos_gemini(chave)
    if sc == 200:
        def sondar(modelo):
            payload = json.dumps({"contents": [{"parts": [{"text": "ok"}]}],
                                  "generationConfig": {"maxOutputTokens": 1}}).encode()
            s, b, _, e, _ = req(
                f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"
                f"?key={chave}", method="POST", data=payload, timeout=30,
                headers={"Content-Type": "application/json"})
            if s == 200 and isinstance(b, dict):
                return True, f"servido por `{b.get('modelVersion', '?')}`"
            return False, f"HTTP {s}" if s else (e or "sem resposta")
        verificar_modelos(nome, em_uso, nomes, sondar, len(nomes), ms)
    elif sc in (400, 403):
        add(nome, "🔴", sc, ms, "Chave inválida ou API não habilitada", False, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_groq(em_uso):
    nome = "Groq (narrativa fallback 3)"
    chave = os.getenv("GROQ_API_KEY", "")
    if not chave:
        add(nome, "⚠️", "—", 0, "GROQ_API_KEY ausente nos secrets", False)
        return
    sc, body, ms, err, n = req("https://api.groq.com/openai/v1/models",
                               headers={"Authorization": f"Bearer {chave}"})
    if sc == 200 and isinstance(body, dict):
        ids = {m.get("id", "") for m in body.get("data", [])}
        verificar_modelos(nome, em_uso, ids,
                          _sonda_chat_openai("https://api.groq.com/openai/v1/chat/completions", chave),
                          len(ids), ms)
    elif sc == 401:
        add(nome, "🔴", sc, ms, "Chave inválida", False, n)
    elif sc == 429:
        add(nome, "🔴", sc, ms, "Cota/rate limit esgotado (HTTP 429)", False, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_resend():
    chave = os.getenv("RESEND_API_KEY", "")
    if not chave:
        add("Resend (email)", "⚠️", "—", 0, "RESEND_API_KEY ausente nos secrets", False)
        return
    sc, body, ms, err, n = req("https://api.resend.com/domains",
                               headers={"Authorization": f"Bearer {chave}"})
    if sc == 200 and isinstance(body, dict):
        domains = body.get("data", [])
        names = ", ".join(d.get("name", "?") for d in domains[:3])
        add("Resend (email)", "🟢", sc, ms, f"{len(domains)} domínio(s): *{names or 'nenhum'}*", True, n)
    elif sc == 401:
        add("Resend (email)", "🔴", sc, ms, "Chave inválida", False, n)
    else:
        add("Resend (email)", "🔴", sc, ms, _falha_generica(sc, err), False, n)


def resultado_brevo(sc, body, ms, err, n=1):
    nome = "Brevo (fallback de e-mail)"
    if sc == 200 and isinstance(body, dict):
        planos = body.get("plan") or []
        creditos = " · ".join(
            f"{p.get('type', '?')}: {p.get('credits')} {p.get('creditsType', '')}".strip()
            for p in planos if p.get("credits") is not None) or "sem dados de plano"
        add(nome, "🟢", sc, ms, creditos, True, n)
    elif sc == 401:
        add(nome, "🔴", sc, ms, "Chave inválida — o fallback não funciona", False, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_brevo():
    chave = os.getenv("BREVO_API_KEY", "")
    if not chave:
        add("Brevo (fallback de e-mail)", "🟡", "—", 0,
            "BREVO_API_KEY não configurada — se o Resend esgotar a cota, os e-mails se perdem", True)
        return
    sc, body, ms, err, n = req("https://api.brevo.com/v3/account",
                               headers={"api-key": chave, "accept": "application/json"})
    resultado_brevo(sc, body, ms, err, n)


def _resend_data(e) -> datetime | None:
    try:
        return datetime.fromisoformat(str(e.get("created_at", "")).replace(" ", "T"))
    except ValueError:
        return None


def resultado_consumo_resend(emails, agora, limite, ms=0, completo=True):
    """emails: itens da lista do Resend (mais novo primeiro). Conta as últimas 24h."""
    nome = "Consumo Resend (últimas 24h)"
    corte = agora - timedelta(hours=24)
    janela = [e for e in emails if (d := _resend_data(e)) and d >= corte]
    envios = sum(max(1, len(e.get("to") or []) + len(e.get("cc") or []) + len(e.get("bcc") or []))
                 for e in janela)
    falhas = sum(1 for e in janela if e.get("last_event") in ("failed", "bounced"))
    pct = round(100 * envios / limite) if limite else 0
    detalhe = f"**{envios}{'' if completo else '+'}/{limite}** ({pct}%)"
    if falhas:
        detalhe += f" · {falhas} com falha"
    if pct >= 100:
        add(nome, "🔴", 200, ms, f"{detalhe} — limite diário atingido, e-mails estão sendo descartados", False)
    elif pct >= ALERTA_COTA_PCT:
        add(nome, "🟡", 200, ms, f"{detalhe} — acima de {ALERTA_COTA_PCT}% do limite", True)
        avisos.append(f"Resend em {pct}% do limite diário ({envios}/{limite})")
    else:
        add(nome, "🟢", 200, ms, detalhe, True)


def check_consumo_resend():
    nome = "Consumo Resend (últimas 24h)"
    chave = os.getenv("RESEND_API_KEY", "")
    if not chave:
        add(nome, "⚠️", "—", 0, "RESEND_API_KEY ausente nos secrets", False)
        return
    agora = datetime.now(timezone.utc)
    corte = agora - timedelta(hours=24)
    emails, cursor, ms_total, completo = [], None, 0, False
    for _ in range(RESEND_MAX_PAGINAS):
        url = "https://api.resend.com/emails?limit=100" + (f"&after={cursor}" if cursor else "")
        sc, body, ms, err, n = req(url, headers={"Authorization": f"Bearer {chave}"})
        ms_total += ms
        if sc != 200 or not isinstance(body, dict):
            add(nome, "🔴", sc, ms_total, f"falha ao listar e-mails: {_falha_generica(sc, err)}", False, n)
            return
        pagina = body.get("data") or []
        emails.extend(pagina)
        mais_velho = _resend_data(pagina[-1]) if pagina else None
        if not pagina or not body.get("has_more") or (mais_velho and mais_velho < corte):
            completo = True
            break
        cursor = pagina[-1].get("id")
    resultado_consumo_resend(emails, agora, RESEND_LIMITE_DIA, ms_total, completo)


def check_windy():
    chave = os.getenv("WINDY_API_KEY", "")
    if not chave:
        add("Windy Point Forecast", "⚠️", "—", 0, "WINDY_API_KEY ausente nos secrets", False)
        return
    payload = json.dumps({"lat": LAT, "lon": LON, "model": "gfs", "parameters": ["temp"],
                          "levels": ["surface"], "key": chave}).encode("utf-8")
    sc, body, ms, err, n = req("https://api.windy.com/api/point-forecast/v2", method="POST",
                               data=payload, headers={"Content-Type": "application/json"})
    if sc == 200 and isinstance(body, dict):
        add("Windy Point Forecast", "🟢", sc, ms, f"GFS · {len(body.get('ts', []))} timestamps retornados", True, n)
    elif sc == 401:
        add("Windy Point Forecast", "🔴", sc, ms, "Chave inválida", False, n)
    elif sc == 400:
        msg = body.get("message", "parâmetros inválidos") if isinstance(body, dict) else "parâmetros inválidos"
        add("Windy Point Forecast", "🔴", sc, ms, msg, False, n)
    else:
        add("Windy Point Forecast", "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_metar():
    """METAR da NOAA (mtb_chuva_metar.py): confirma a chuva que só o OWM viu antes de ela entrar
    no solo. Fora do ar = 🟡: o pipeline segue conferindo o OWM só pelo Open-Meteo."""
    nome = "METAR aviationweather.gov (confirmação de chuva)"
    sc, body, ms, err, n = req("https://aviationweather.gov/api/data/metar?ids=SBSP,SBGR&hours=3&format=json",
                               headers={"User-Agent": "mtb-forecaster/1.0"}, timeout=30)
    if sc == 200 and isinstance(body, list) and body:
        add(nome, "🟢", sc, ms, f"{len(body)} boletim(ns) de SBSP/SBGR nas últimas 3h", True, n)
    elif sc == 200:
        add(nome, "🟡", sc, ms, "Respondeu sem boletins de SBSP/SBGR: confirmação só pelos modelos", True, n)
    else:
        add(nome, "🟡", sc, ms, f"{_falha_generica(sc, err)} · confirmação só pelos modelos", True, n)


def check_metno():
    """MET Norway (mtb-forecast-only.py, fetch_metno_dias): reserva dos cards D+1 a D+3 quando o
    Open-Meteo falha. Fora do ar = 🟡: com o Open-Meteo no ar ele nem é consultado."""
    nome = "MET Norway (reserva dos cards D+1..D+3)"
    sc, body, ms, err, n = req(f"https://api.met.no/weatherapi/locationforecast/2.0/compact?lat={LAT}&lon={LON}",
                               headers={"User-Agent": "MTBForecaster/1.0 https://mtbforecaster.com.br"},
                               timeout=30)
    ts = ((body or {}).get("properties") or {}).get("timeseries") if isinstance(body, dict) else None
    if sc == 200 and ts:
        add(nome, "🟢", sc, ms, f"{len(ts)} horários de previsão", True, n)
    else:
        add(nome, "🟡", sc, ms, f"{_falha_generica(sc, err)} · sem reserva para o D+3 se o Open-Meteo cair", True, n)


def check_inpe_queimadas():
    """Focos de fogo do INPE (scripts/alertas_risco.py): o CSV diário de hoje (UTC) ou, logo
    depois da meia-noite UTC, o de ontem precisa estar na listagem."""
    nome = "INPE Queimadas (alertas de fogo)"
    sc, body, ms, err, n = req("https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/", timeout=30)
    agora = datetime.now(timezone.utc)
    hoje, ontem = (f"focos_diario_br_{(agora - timedelta(days=d)):%Y%m%d}.csv" for d in (0, 1))
    if sc == 200 and isinstance(body, str):
        if hoje in body:
            add(nome, "🟢", sc, ms, f"Arquivo de hoje publicado (`{hoje}`)", True, n)
        elif ontem in body:
            add(nome, "🟡", sc, ms, f"Só o arquivo de ontem (`{ontem}`): o de hoje ainda não saiu", True, n)
        else:
            add(nome, "🔴", sc, ms, "Nenhum arquivo de hoje nem de ontem: alertas de fogo parados", False, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_firms():
    """Reserva do INPE nos alertas de fogo (NASA FIRMS): a chave responde e tem folga no limite
    de transações (5.000 a cada 10 min). Sem chave = 🟡: o fogo fica só com o INPE."""
    nome = "NASA FIRMS (reserva do fogo)"
    chave = os.getenv("FIRMS_MAP_KEY", "")
    if not chave:
        add(nome, "🟡", "—", 0, "FIRMS_MAP_KEY ausente: alertas de fogo sem reserva do INPE", True)
        return
    sc, body, ms, err, n = req(
        f"https://firms.modaps.eosdis.nasa.gov/mapserver/mapkey_status/?MAP_KEY={chave}", timeout=30)
    if sc == 200 and isinstance(body, dict) and "transaction_limit" in body:
        usado, limite = body.get("current_transactions") or 0, body.get("transaction_limit") or 0
        if limite and usado >= limite:
            add(nome, "🔴", sc, ms, f"Limite de transações atingido ({usado}/{limite})", False, n)
        else:
            add(nome, "🟢", sc, ms, f"Chave válida, {usado}/{limite} transações na janela", True, n)
    elif sc == 200:
        add(nome, "🔴", sc, ms, f"Chave recusada: {str(body)[:120]}", False, n)
    else:
        add(nome, "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_vercel():
    sc, _, ms, err, n = req("https://www.mtbforecaster.com.br", timeout=20)
    if sc == 200:
        add("Vercel (produção)", "🟢", sc, ms, "App respondendo em mtbforecaster.com.br", True, n)
    elif sc in (301, 302, 307, 308):
        add("Vercel (produção)", "🟢", sc, ms, f"Redirect {sc} — app online", True, n)
    elif sc is not None:
        add("Vercel (produção)", "🔴", sc, ms, f"HTTP {sc} inesperado", False, n)
    else:
        add("Vercel (produção)", "🔴", None, ms, err or "timeout ou DNS failure", False, n)


def check_weatherapi():
    chave = os.getenv("WEATHERAPI_KEY", "")
    if not chave:
        add("WeatherAPI (fallback vento)", "⚠️", "—", 0, "WEATHERAPI_KEY ausente nos secrets", False)
        return
    ontem = (datetime.now(BRT) - timedelta(days=1)).strftime("%Y-%m-%d")
    sc, body, ms, err, n = req(
        f"https://api.weatherapi.com/v1/history.json?key={chave}&q={LAT},{LON}&dt={ontem}")
    if sc == 200 and isinstance(body, dict):
        horas = (body.get("forecast", {}).get("forecastday") or [{}])[0].get("hour", [])
        gusts = [h.get("gust_kph", 0) for h in horas if h.get("gust_kph") is not None]
        precip = round(sum(h.get("precip_mm", 0) or 0 for h in horas), 1)
        add("WeatherAPI (fallback vento)", "🟢", sc, ms,
            f"Ontem ({ontem}) · chuva = **{precip} mm** · rajada máx = **{round(max(gusts, default=0))} km/h**",
            True, n)
    elif sc == 403:
        add("WeatherAPI (fallback vento)", "🔴", sc, ms, "Chave inválida ou plano sem histórico", False, n)
    else:
        add("WeatherAPI (fallback vento)", "🔴", sc, ms, _falha_generica(sc, err), False, n)


def check_supabase():
    sb_url = os.getenv("SUPABASE_URL", "")
    sb_key = os.getenv("SUPABASE_SERVICE_KEY", "")
    if not sb_url or not sb_key:
        add("Supabase REST", "⚠️", "—", 0, "SUPABASE_URL ou SUPABASE_SERVICE_KEY ausente", False)
        return
    sc, body, ms, err, n = req(
        f"{sb_url}/rest/v1/trilhas?select=id,name&aprovada=eq.true&limit=3&order=name",
        headers={"apikey": sb_key, "Authorization": f"Bearer {sb_key}"})
    if sc == 200 and isinstance(body, list):
        nomes = ", ".join(t.get("name", "?") for t in body[:3])
        add("Supabase REST", "🟢", sc, ms, f"{len(body)} trilhas amostra: *{nomes}*", True, n)
    elif sc == 401:
        add("Supabase REST", "🔴", sc, ms, "Chave de serviço inválida", False, n)
    else:
        add("Supabase REST", "🔴", sc, ms, _falha_generica(sc, err), False, n)


def resultado_token_instagram(nome, data: dict, agora: datetime, ms=0, n=1):
    """Status do token a partir do `data` do debug_token da Meta.

    expires_at = 0 → token que não expira (token de Página). data_access_expires_at é o
    prazo de acesso a dados (90 dias, renovado quando o token é usado); só gera aviso.
    Em 26/10/2026 o token expirou sem ninguém ver: a renovação mensal não estendia o
    prazo e o alerta ia para o Telegram, que já tinha sido removido."""
    if not data.get("is_valid"):
        msg = (data.get("error") or {}).get("message") or "token inválido"
        add(nome, "🔴", 200, ms, f"Token **inválido**: {msg} — gerar de novo no Graph API Explorer", False, n)
        return

    def dias_ate(ts):
        return (datetime.fromtimestamp(ts, tz=timezone.utc) - agora).total_seconds() / 86400

    exp = int(data.get("expires_at") or 0)
    acesso = int(data.get("data_access_expires_at") or 0)
    extra = ""
    if acesso:
        d_acesso = dias_ate(acesso)
        extra = f" · acesso a dados até {datetime.fromtimestamp(acesso, tz=timezone.utc):%d/%m/%Y}"
        if d_acesso < TOKEN_IG_FALHA_DIAS:
            avisos.append(f"Acesso a dados do token do Instagram vence em {d_acesso:.0f} dia(s)")

    if exp == 0:
        add(nome, "🟢", 200, ms, f"Token válido · **não expira**{extra}", True, n)
        return

    dias = dias_ate(exp)
    quando = f"{datetime.fromtimestamp(exp, tz=timezone.utc):%d/%m/%Y}"
    detalhe = f"Expira em **{dias:.0f} dia(s)** ({quando}){extra}"
    if dias < TOKEN_IG_FALHA_DIAS:
        add(nome, "🔴", 200, ms, f"{detalhe} — trocar por token de Página (não expira)", False, n)
    elif dias < TOKEN_IG_AVISO_DIAS:
        add(nome, "🟡", 200, ms, f"{detalhe} — trocar por token de Página (não expira)", True, n)
        avisos.append(f"Token do Instagram expira em {dias:.0f} dia(s) ({quando})")
    else:
        add(nome, "🟢", 200, ms, detalhe, True, n)


def check_instagram_token():
    nome = "Instagram (token)"
    tok = os.getenv("INSTAGRAM_ACCESS_TOKEN", "")
    app_id = os.getenv("META_APP_ID", "")
    app_secret = os.getenv("META_APP_SECRET", "")
    if not (tok and app_id and app_secret):
        add(nome, "⚠️", "—", 0, "INSTAGRAM_ACCESS_TOKEN, META_APP_ID ou META_APP_SECRET ausente nos secrets", False)
        return
    q = urllib.parse.urlencode({"input_token": tok, "access_token": f"{app_id}|{app_secret}"})
    sc, body, ms, err, n = req(f"https://graph.facebook.com/debug_token?{q}")
    if sc == 200 and isinstance(body, dict) and isinstance(body.get("data"), dict):
        resultado_token_instagram(nome, body["data"], datetime.now(timezone.utc), ms, n)
    else:
        add(nome, "🔴", sc, ms, f"debug_token falhou: {_falha_generica(sc, err)}", False, n)


def check_github():
    tok = os.getenv("GH_DISPATCH_TOKEN", "")
    if not tok:
        add("GitHub API (dispatch)", "⚠️", "—", 0, "GH_DISPATCH_TOKEN ausente nos secrets", False)
        return
    sc, body, ms, err, n = req("https://api.github.com/user", headers={
        "Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"})
    if sc == 200 and isinstance(body, dict):
        add("GitHub API (dispatch)", "🟢", sc, ms, f"Token válido · usuário = **{body.get('login', '?')}**", True, n)
    elif sc == 401:
        add("GitHub API (dispatch)", "🔴", sc, ms, "Token inválido ou expirado", False, n)
    else:
        add("GitHub API (dispatch)", "🔴", sc, ms, _falha_generica(sc, err), False, n)


# ── Painel ───────────────────────────────────────────────────────────────────
def montar_painel(agora_txt: str) -> tuple[str, int]:
    ok_count = sum(1 for r in results if r["ok"])
    total = len(results)
    warn = sum(1 for r in results if r["emoji"] == "⚠️")
    amarelo = sum(1 for r in results if r["emoji"] == "🟡")
    fail = sum(1 for r in results if r["emoji"] == "🔴")

    if fail:
        cab = f"🚨 {fail} API(s) com falha"
    elif warn:
        cab = f"⚠️ {warn} API(s) com secret ausente"
    elif amarelo:
        cab = f"🟡 {amarelo} aviso(s)"
    else:
        cab = "✅ Todas as APIs operacionais"

    lines = [
        f"# {cab.split(' ', 1)[0]} Verificação de APIs — MTB Forecaster",
        f"> Executado em {agora_txt} · **{ok_count}/{total}** operacionais · {cab.split(' ', 1)[1]}",
        "",
        "| # | API | Status | HTTP | Latência | Detalhes |",
        "|---|-----|:------:|:----:|:--------:|----------|",
    ]
    for i, r in enumerate(results, 1):
        http = str(r["status"]) if r["status"] else "—"
        lat = f"{r['ms']} ms" if r["ms"] else "—"
        lines.append(f"| {i} | **{r['name']}** | {r['emoji']} | `{http}` | {lat} | {r['detail']} |")
    lines += [
        "", "---", "", "### Legenda",
        "| Emoji | Significado |", "|:-----:|-------------|",
        "| 🟢 | Operacional e retornando dados |",
        "| 🟡 | Operacional com aviso (consumo ≥ 80%, modelo legado ainda respondendo…) |",
        "| ⚠️ | Secret ausente no repositório |",
        "| 🔴 | Falha — chave, cota, modelo inexistente ou provedor fora do ar (falha o job) |",
        "",
        f"*Coordenadas de teste: São Paulo ({LAT}, {LON}) · timeout/5xx com até 3 tentativas; "
        "401/403/429 sem nova tentativa*",
    ]
    return "\n".join(lines), fail


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def resumo_status(agora_txt: str) -> dict:
    """Relatório de toda rodada para o e-mail dos admins (texto puro, segredos mascarados).

    Assunto com o pior estado; corpo com falhas e avisos detalhados e os 🟢 só pelo nome."""
    def limpo(t):
        return _mascarar(t).replace("**", "").replace("`", "")

    verm = [r for r in results if r["emoji"] == "🔴"]
    amar = [r for r in results if r["emoji"] == "🟡"]
    verd = [r for r in results if r["emoji"] == "🟢"]
    extras = [limpo(a) for a in avisos]

    if verm:
        icone, assunto = "🔴", f"Verificar APIs: {_plural(len(verm), 'falha', 'falhas')}"
    elif amar or extras:
        icone, assunto = "🟡", f"Verificar APIs: {_plural(len(amar) + len(extras), 'aviso', 'avisos')}"
    else:
        icone, assunto = "🟢", "Verificar APIs: tudo ok"

    blocos = [f"Rodada de {agora_txt}."]
    if verm:
        blocos.append("🔴 Falhas:\n" + "\n".join(f"- {r['name']}: {limpo(r['detail'])}" for r in verm))
    if amar or extras:
        linhas = [f"- {r['name']}: {limpo(r['detail'])}" for r in amar] + [f"- {a}" for a in extras]
        blocos.append("🟡 Avisos:\n" + "\n".join(linhas))
    if verd:
        blocos.append(f"🟢 Funcionando ({len(verd)}): " + ", ".join(r["name"] for r in verd))
    return {"icone": icone, "assunto": f"{icone} {assunto}", "mensagem": "\n\n".join(blocos)}


def main() -> int:
    results.clear()
    avisos.clear()
    agora_txt = datetime.now(BRT).strftime("%d/%m/%Y %H:%M BRT")
    em_uso = scan_modelos_em_uso()

    check_open_meteo()
    check_openweather()
    check_consumo_owm()
    check_noaa()
    check_metar()
    check_anthropic(em_uso.get("anthropic", {}))
    check_deepseek(em_uso.get("deepseek", {}))
    check_gemini(em_uso.get("gemini", {}))
    check_groq(em_uso.get("groq", {}))
    check_resend()
    check_consumo_resend()
    check_brevo()
    check_windy()
    check_metno()
    check_inpe_queimadas()
    check_firms()
    check_vercel()
    check_weatherapi()
    check_supabase()
    check_github()
    check_instagram_token()

    painel, fail = montar_painel(agora_txt)
    caminho = os.getenv("GITHUB_STEP_SUMMARY")
    if caminho:
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(painel)
    print(painel)
    # Anotações visíveis na página do run (sem falhar o job)
    for a in avisos:
        print(f"::warning title=Verificar APIs::{_mascarar(a)}")
    for r in results:
        if r["emoji"] == "🔴":
            print(f"::error title={r['name']}::{_mascarar(r['detail'])}")
    # Relatório para o e-mail dos admins, enviado pelo workflow em toda rodada
    arq_relatorio = os.getenv("RELATORIO_ARQUIVO")
    if arq_relatorio:
        with open(arq_relatorio, "w", encoding="utf-8") as f:
            json.dump(resumo_status(agora_txt), f, ensure_ascii=False)
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
