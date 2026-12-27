#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys, io as _io
sys.stdout = _io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = _io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
"""
post_reels_clima_extremo.py — Transforma a notícia externa mais recente
([[noticias_externas]], gerada por scripts/post_noticia_externa.py) num Reels
em formato slideshow (~15-18s) e publica no Instagram.

Por quê Reels e não Stories: Stories só alcançam quem já segue a conta.
Reels é o único formato que o Instagram empurra pra fora da base de
seguidores (Explore/descoberta) — é a alavanca de crescimento que faltava.

Peça INDEPENDENTE de post_noticia_externa.py: lê a última linha já gravada
por ele (não busca nem resume de novo — zero custo extra de Tavily/LLM) e só
cuida da parte de vídeo + publicação como Reels. Nunca reprocessa uma notícia
que já tenha reels_postado_em preenchido.

Vídeo — slideshow com várias imagens (pedido do usuário pra ficar mais
"vivo" que uma imagem estática só):
  1. Cena de título: reaproveita a mesma rota OG vertical (1080x1920) já
     usada pro Stories (/api/og/instagram/noticia-externa), passando um
     parâmetro extra `bg` com uma imagem gerada por IA relacionada ao
     conteúdo geral da notícia. A rota OG nunca usa `bg` no Stories — visual
     antigo dele fica 100% inalterado.
  2. Cenas extras (até N_CENAS_EXTRA): uma foto pura de IA por bullet/região
     da notícia (sem texto embutido); se tiver menos bullets que o número de
     cenas, completa com variações de enquadramento da frase de destaque.
Todas as imagens de IA vêm do Pollinations.ai (gratuito, sem chave/cadastro).
O prompt em inglês de cada cena é gerado via DeepSeek a partir do texto
daquela cena (fallback: heurística por palavra-chave se a chave não estiver
configurada ou a chamada falhar). Cena extra que falhar no Pollinations é só
pulada — nunca derruba o pipeline por causa de imagem; se todas falharem,
sobra só a cena de título e o vídeo cai pro modo de imagem única (sem
crossfade).

As cenas são encadeadas com crossfade (ffmpeg xfade) e cada uma tem seu
próprio zoom lento (efeito Ken Burns, via zoompan), sobre uma trilha
ambiente 100% sintetizada (ondas senoidais geradas pelo próprio ffmpeg —
nunca uma faixa de música real, pra não ter risco nenhum de direito
autoral). ffmpeg é instalado via apt-get no início do workflow (não vem mais
pré-instalado no runner ubuntu-latest do GitHub Actions).

Diferente do Stories, Reels aceita caption de verdade — o texto completo
(frase de destaque + bullets + fontes) vai na legenda, não só embutido na
imagem.

Como desligar no futuro (qualquer uma destas opções basta):
  - Desativar o workflow reels-clima-extremo.yml na aba Actions do GitHub.
  - REELS_CLIMA_EXTREMO_ENABLED=0     desliga a geração inteira.
  - REELS_CLIMA_EXTREMO_INSTAGRAM=0   gera o vídeo mas não publica no Instagram.

Uso:
  python scripts/post_reels_clima_extremo.py
  DRY_RUN=1 python scripts/post_reels_clima_extremo.py

Env vars obrigatórias:
  SUPABASE_URL, SUPABASE_SERVICE_KEY

Env vars opcionais:
  OG_API_BASE, INSTAGRAM_ACCESS_TOKEN, INSTAGRAM_BUSINESS_ACCOUNT_ID,
  DEEPSEEK_API_KEY (melhora o prompt da imagem de fundo; sem ela usa heurística)
"""

import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import funcionalidades as ff  # noqa: E402 — interruptores em /admin/funcionalidades
from mtb_api_logger import log_api, gravar_uso_api
import instagram_comum as ig

SUPABASE_URL   = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY   = os.environ.get("SUPABASE_SERVICE_KEY", "")
OG_API_BASE    = os.environ.get("OG_API_BASE", "https://mtbforecaster.com.br").rstrip("/")
DEEPSEEK_KEY   = os.environ.get("DEEPSEEK_API_KEY", "")
POLLINATIONS_API = "https://image.pollinations.ai/prompt/"          # gratuito, sem chave
POLLINATIONS_GEN_API = "https://gen.pollinations.ai/image/"         # com chave (sk_...), cobra por imagem
POLLINATIONS_MODELO = "tongyi-mai/z-image-turbo"                    # US$ 0,004 por imagem no catálogo (26/12/2026)
POLLINATIONS_API_KEY = os.environ.get("POLLINATIONS_API_KEY", "").strip()

ENABLED        = os.environ.get("REELS_CLIMA_EXTREMO_ENABLED", "1").strip() != "0"
POST_INSTAGRAM = os.environ.get("REELS_CLIMA_EXTREMO_INSTAGRAM", "1").strip() != "0"
DRY_RUN        = os.environ.get("DRY_RUN", "").strip() == "1"

VIDEO_DURACAO_S = 15
VIDEO_W, VIDEO_H = 1080, 1920
VIDEO_FPS = 30

# Slideshow: 1 cena de título (texto + imagem, via rota OG) + N cenas extras
# (fotos puras geradas por IA, uma por bullet/região da notícia, sem texto),
# com crossfade entre todas — pedido do usuário pra ficar "mais vivo" que uma
# imagem estática só.
N_CENAS_EXTRA = 3
DURACAO_TITULO_S = 6
DURACAO_CENA_S = 4
CROSSFADE_S = 0.8
VARIACOES_ENQUADRAMENTO = ["wide establishing shot", "aerial drone view", "close-up detail shot"]

HASHTAGS = "#mtb #mountainbike #trilha #mtbbrasil #trailconditions #climaextremo #clima"


def _sb_headers() -> dict:
    return {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}"}


# Só notícia recente vira Reels. Sem isso, num dia em que a notícia é barrada (sem conteúdo ou
# "sem alerta", nada gravado), o Reels pegava a do dia anterior que ainda não tinha virado Reels.
JANELA_NOTICIA_H = 24


def buscar_noticia_pendente(agora: datetime | None = None) -> dict | None:
    agora = agora or datetime.now(timezone.utc)
    desde = (agora - timedelta(hours=JANELA_NOTICIA_H)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = requests.get(
        f"{SUPABASE_URL}/rest/v1/noticias_externas"
        "?select=id,frase_destaque,bullets,fontes,reels_postado_em"
        f"&created_at=gte.{desde}"
        "&order=id.desc&limit=1",
        headers=_sb_headers(),
        timeout=10,
    )
    if not r.ok:
        raise RuntimeError(f"Erro ao buscar noticia_externa: {r.status_code} {r.text}")
    rows = r.json()
    if not rows:
        print(f"[Reels Clima Extremo] Nenhuma notícia nas últimas {JANELA_NOTICIA_H}h — nada a postar")
        return None
    noticia = rows[0]
    if noticia.get("reels_postado_em"):
        print(f"[Reels Clima Extremo] Notícia #{noticia['id']} já virou Reels — nada a fazer")
        return None
    # Notícia sem conteúdo ("não há alerta hoje", sem bullets/fontes) não vira Reels.
    # post_noticia_externa.py já deixa de gravar esse caso; isto cobre as linhas antigas.
    if not noticia.get("bullets") or not noticia.get("fontes"):
        print(f"[Reels Clima Extremo] Notícia #{noticia['id']} sem conteúdo (sem bullets/fontes) — nada a postar")
        return None
    # Manchete "Sem alerta de clima extremo ... hoje": mesma regra de post_noticia_externa.py.
    if _MANCHETE_SEM_ALERTA.search(noticia.get("frase_destaque") or ""):
        print(f"[Reels Clima Extremo] Notícia #{noticia['id']} diz que não há alerta — nada a postar")
        return None
    return noticia


# Mantida igual à de post_noticia_externa.py (os dois scripts não se importam).
_MANCHETE_SEM_ALERTA = re.compile(
    r"\b(sem|nenhum|nenhuma|n[ãa]o\s+h[áa]|aus[êe]ncia\s+de)\s+(\w+\s+){0,2}"
    r"(alertas?|eventos?|registros?|ocorr[êe]ncias?|not[íi]cias?|avisos?)\b",
    re.IGNORECASE,
)


_PALAVRAS_CHAVE_IMAGEM = [
    (("seca", "estiagem", "sem chuva"), "severe drought, cracked dry earth, wilted vegetation, "
        "harsh sunlight, brazilian countryside, dramatic cinematic photo"),
    (("calor", "onda de calor", "temperatura recorde"), "brutal heatwave, shimmering heat haze over "
        "a brazilian city skyline, intense sun, dramatic cinematic photo"),
    (("frio", "geada", "baixas temperaturas"), "cold front, frost covered fields, grey misty morning "
        "in southern brazil, dramatic cinematic photo"),
    (("temporal", "chuva forte", "enchente", "alagamento", "tempestade"), "intense tropical storm, "
        "heavy rain and lightning over a brazilian city, flooded street, dramatic cinematic photo"),
    (("vento", "rajada", "vendaval"), "powerful windstorm bending trees, storm clouds over brazil, "
        "dramatic cinematic photo"),
]
_PROMPT_FALLBACK = "dramatic extreme weather over Brazil, storm clouds, cinematic photo, moody lighting"


def _prompt_heuristico(texto: str) -> str:
    texto_lower = texto.lower()
    for palavras, prompt in _PALAVRAS_CHAVE_IMAGEM:
        if any(p in texto_lower for p in palavras):
            return prompt
    return _PROMPT_FALLBACK


def _prompt_via_deepseek(texto: str) -> str | None:
    if not DEEPSEEK_KEY:
        return None
    payload = {
        # deepseek-flash raciocina por padrão; disabled = modo do antigo deepseek-chat
        "model": "deepseek-flash",
        "thinking": {"type": "disabled"},
        "messages": [{
            "role": "user",
            "content": (
                "Baseado neste resumo de clima extremo no Brasil, escreva UM prompt em "
                "inglês (máx. 30 palavras) pra um gerador de imagens, descrevendo uma cena "
                "fotorrealista e cinematográfica do fenômeno climático descrito (chuva, seca, "
                "calor, frio, vento etc.), sempre ambientada no Brasil. NUNCA inclua texto, "
                "letras, palavras ou pessoas em close no prompt. Responda APENAS com o prompt, "
                f"sem aspas, sem explicação.\n\nResumo: {texto}"
            ),
        }],
        "max_tokens": 120,
        "temperature": 0.7,
    }
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {DEEPSEEK_KEY}"}
    try:
        r = requests.post("https://api.deepseek.com/chat/completions", json=payload, headers=headers, timeout=20)
        if not r.ok:
            print(f"[Reels Clima Extremo] DeepSeek prompt HTTP {r.status_code} — usando heurística")
            log_api("deepseek", "chat_completions", sucesso=0, falhas=1)
            return None
        body = r.json()
        prompt = body["choices"][0]["message"]["content"].strip().strip('"')
        usage = body.get("usage", {})
        log_api("deepseek", "chat_completions",
                tokens_in=usage.get("prompt_tokens", 0),
                tokens_out=usage.get("completion_tokens", 0), sucesso=1)
        return prompt or None
    except Exception as exc:
        print(f"[Reels Clima Extremo] Erro ao gerar prompt via DeepSeek: {exc} — usando heurística")
        log_api("deepseek", "chat_completions", sucesso=0, falhas=1)
        return None


def montar_prompt_titulo(noticia: dict) -> str:
    texto = noticia["frase_destaque"] + " " + " ".join(
        b.get("texto", "") for b in noticia.get("bullets", [])
    )
    prompt = _prompt_via_deepseek(texto) or _prompt_heuristico(texto)
    print(f"  ✓ Prompt da cena de título: {prompt}")
    return prompt


def baixar_imagem_fundo(noticia_id: int, destino: str, bg_prompt: str | None) -> None:
    # A rota OG nunca recebe uma URL pronta (CodeQL SSRF) — só o texto do
    # prompt e a seed; ela mesma monta o endereço do Pollinations a partir de
    # uma base fixa (ver app/api/og/instagram/noticia-externa/route.tsx).
    url = f"{OG_API_BASE}/api/og/instagram/noticia-externa?id={noticia_id}"
    if bg_prompt:
        url += f"&bgPrompt={urllib.parse.quote(bg_prompt)}&bgSeed={noticia_id}"
    r = requests.get(url, timeout=60)
    if not r.ok or "image" not in r.headers.get("content-type", ""):
        raise RuntimeError(f"Falha ao baixar imagem de fundo: HTTP {r.status_code}")
    with open(destino, "wb") as f:
        f.write(r.content)
    print(f"  ✓ Cena de título OK ({len(r.content) // 1024}KB)")


def montar_textos_cenas_extra(noticia: dict, n: int) -> list[str]:
    """Um texto por bullet/região da notícia (até n); se tiver menos bullets
    que n, completa com variações de enquadramento da frase de destaque pra
    sempre ter n fotos diferentes, mesmo em notícia com pouco conteúdo."""
    textos = [b["texto"] for b in noticia.get("bullets", []) if b.get("texto")][:n]
    i = 0
    while len(textos) < n:
        variacao = VARIACOES_ENQUADRAMENTO[i % len(VARIACOES_ENQUADRAMENTO)]
        textos.append(f"{noticia['frase_destaque']} ({variacao})")
        i += 1
    return textos


# Plano gratuito do Pollinations: 1 imagem a cada 45 s por rede (IP). Acima disso responde
# HTTP 402 {"error": {"code": "FREE_LIMIT", "message": "... Retry after 41s ..."}}. Em 26/12/2026
# as cenas extras, pedidas em sequência, perdiam 2 de 3 para esse limite.
POLLINATIONS_INTERVALO_S = 46
POLLINATIONS_ESPERA_MAX_S = 60
_ultimo_pedido_pollinations: float | None = None


def _espera_free_limit(r) -> float | None:
    """Segundos a esperar se a resposta for o 402 FREE_LIMIT; None se for outro erro."""
    if r.status_code != 402:
        return None
    try:
        erro = (r.json() or {}).get("error") or {}
    except ValueError:
        return None
    if erro.get("code") != "FREE_LIMIT":
        return None
    m = re.search(r"Retry after (\d+)\s*s", erro.get("message") or "")
    espera = int(m.group(1)) + 2 if m else POLLINATIONS_INTERVALO_S
    return float(min(espera, POLLINATIONS_ESPERA_MAX_S))


def _pedir_pollinations(url: str, relogio=time.monotonic, dormir=time.sleep):
    """GET respeitando o intervalo do plano gratuito; no 402 FREE_LIMIT espera e tenta 1 vez mais."""
    global _ultimo_pedido_pollinations
    if _ultimo_pedido_pollinations is not None:
        falta = POLLINATIONS_INTERVALO_S - (relogio() - _ultimo_pedido_pollinations)
        if falta > 0:
            print(f"  … aguardando {falta:.0f}s (limite gratuito do Pollinations)")
            dormir(falta)
    _ultimo_pedido_pollinations = relogio()
    r = requests.get(url, timeout=30)
    espera = _espera_free_limit(r)
    if espera is not None:
        print(f"  … Pollinations no limite gratuito, nova tentativa em {espera:.0f}s")
        dormir(espera)
        _ultimo_pedido_pollinations = relogio()
        r = requests.get(url, timeout=30)
    return r


def _pedir_pollinations_chave(prompt: str, seed: int):
    """Endpoint pago (gen.pollinations.ai) com a chave no cabeçalho, nunca na URL. None sem chave."""
    if not POLLINATIONS_API_KEY:
        return None
    params = urllib.parse.urlencode({"model": POLLINATIONS_MODELO, "width": 1080, "height": 1920,
                                     "seed": seed, "nologo": "true"})
    url = f"{POLLINATIONS_GEN_API}{urllib.parse.quote(prompt)}?{params}"
    return requests.get(url, headers={"Authorization": f"Bearer {POLLINATIONS_API_KEY}"}, timeout=60)


def _e_imagem(r) -> bool:
    return r is not None and r.ok and "image" in r.headers.get("content-type", "")


def baixar_imagem_pollinations(prompt: str, seed: int, destino: str) -> bool:
    """Com POLLINATIONS_API_KEY: endpoint pago; no primeiro erro cai para o gratuito (1 a cada 45 s)."""
    try:
        r = None
        if POLLINATIONS_API_KEY:
            try:
                r = _pedir_pollinations_chave(prompt, seed)
            except Exception as exc:
                print(f"  ⚠ Pollinations com chave falhou ({exc}) — usando o gratuito")
            if r is not None and not _e_imagem(r):
                print(f"  ⚠ Pollinations com chave: HTTP {r.status_code} {r.text[:200]!r} — usando o gratuito")
            fonte = "com chave"
        if not _e_imagem(r):
            url = f"{POLLINATIONS_API}{urllib.parse.quote(prompt)}?width=1080&height=1920&nologo=true&seed={seed}"
            r = _pedir_pollinations(url)
            fonte = "gratuito"
        if not _e_imagem(r):
            print(f"  ⚠ Pollinations falhou pra {prompt!r}: HTTP {r.status_code}")
            return False
        with open(destino, "wb") as f:
            f.write(r.content)
        print(f"  ✓ Cena extra OK ({len(r.content) // 1024}KB, {fonte}): {prompt}")
        return True
    except Exception as exc:
        print(f"  ⚠ Erro ao baixar cena extra do Pollinations: {exc}")
        return False


def montar_cenas(noticia: dict, tmp: str) -> list[tuple[str, float]]:
    """Baixa a cena de título (texto + IA, via rota OG) e N cenas extras
    (fotos puras de IA, uma por bullet). Cenas que falharem no Pollinations
    são simplesmente puladas — o vídeo sai com menos cenas, nunca quebra."""
    cenas: list[tuple[str, float]] = []

    caminho_titulo = os.path.join(tmp, "cena_0.png")
    baixar_imagem_fundo(noticia["id"], caminho_titulo, montar_prompt_titulo(noticia))
    cenas.append((caminho_titulo, DURACAO_TITULO_S))

    for i, texto in enumerate(montar_textos_cenas_extra(noticia, N_CENAS_EXTRA), start=1):
        prompt = _prompt_via_deepseek(texto) or _prompt_heuristico(texto)
        caminho = os.path.join(tmp, f"cena_{i}.jpg")
        if baixar_imagem_pollinations(prompt, noticia["id"] * 10 + i, caminho):
            cenas.append((caminho, DURACAO_CENA_S))

    return cenas


def gerar_video(imagem_path: str, video_path: str) -> None:
    """Fallback pra quando só a cena de título ficou disponível (todas as
    cenas extras falharam no Pollinations): 1 imagem só, com zoom, sem
    crossfade — mesmo comportamento da primeira versão do Reels."""
    total_frames = VIDEO_DURACAO_S * VIDEO_FPS
    zoompan = (
        f"scale=8000:-1,zoompan=z='min(zoom+0.0008,1.15)':d={total_frames}:"
        f"s={VIDEO_W}x{VIDEO_H}:fps={VIDEO_FPS}"
    )
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", imagem_path,
        "-f", "lavfi", "-i", f"sine=frequency=110:duration={VIDEO_DURACAO_S}",
        "-f", "lavfi", "-i", f"sine=frequency=146.83:duration={VIDEO_DURACAO_S}",
        "-filter_complex",
        f"[0:v]{zoompan}[v];"
        f"[1:a]volume=0.10,afade=t=in:st=0:d=2,afade=t=out:st={VIDEO_DURACAO_S-2}:d=2[a1];"
        f"[2:a]volume=0.07,afade=t=in:st=0:d=2,afade=t=out:st={VIDEO_DURACAO_S-2}:d=2[a2];"
        f"[a1][a2]amix=inputs=2:duration=first[a]",
        "-map", "[v]", "-map", "[a]",
        "-t", str(VIDEO_DURACAO_S),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(VIDEO_FPS),
        "-c:a", "aac", "-b:a", "96k",
        "-movflags", "+faststart",
        video_path,
    ]
    resultado = subprocess.run(cmd, capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou: {resultado.stderr[-2000:]}")
    print(f"  ✓ Vídeo gerado ({os.path.getsize(video_path) // 1024}KB)")


def gerar_video_slideshow(cenas: list[tuple[str, float]], video_path: str) -> None:
    """Anima cada cena com zoom lento (Ken Burns) e encadeia todas com
    crossfade (ffmpeg xfade), sobre uma trilha ambiente 100% sintetizada
    (senoides geradas pelo próprio ffmpeg — nunca uma gravação de música
    real, zero risco de direito autoral)."""
    if len(cenas) == 1:
        gerar_video(cenas[0][0], video_path)
        return

    cf = CROSSFADE_S
    inputs_args: list[str] = []
    zoompan_parts: list[str] = []
    for i, (caminho, duracao) in enumerate(cenas):
        clip_dur = duracao + cf  # margem extra pro xfade ter frames sobrando
        inputs_args += ["-loop", "1", "-t", str(clip_dur), "-i", caminho]
        frames = int(round(clip_dur * VIDEO_FPS))
        zoompan_parts.append(
            f"[{i}:v]scale=8000:-1,zoompan=z='min(zoom+0.0006,1.12)':d={frames}:"
            f"s={VIDEO_W}x{VIDEO_H}:fps={VIDEO_FPS},setsar=1[v{i}]"
        )

    xfade_parts: list[str] = []
    running_label = "v0"
    running_length = cenas[0][1]
    for i in range(1, len(cenas)):
        offset = running_length - cf
        out_label = f"vx{i}"
        xfade_parts.append(
            f"[{running_label}][v{i}]xfade=transition=fade:duration={cf}:offset={offset:.3f}[{out_label}]"
        )
        running_label = out_label
        running_length = running_length + cenas[i][1] - cf

    total_duracao = running_length
    n = len(cenas)
    filter_complex = ";".join(zoompan_parts + xfade_parts) + (
        f";[{n}:a]volume=0.10,afade=t=in:st=0:d=2,afade=t=out:st={total_duracao-2:.3f}:d=2[a1];"
        f"[{n+1}:a]volume=0.07,afade=t=in:st=0:d=2,afade=t=out:st={total_duracao-2:.3f}:d=2[a2];"
        f"[a1][a2]amix=inputs=2:duration=first[a]"
    )

    cmd = [
        "ffmpeg", "-y",
        *inputs_args,
        "-f", "lavfi", "-i", f"sine=frequency=110:duration={total_duracao:.3f}",
        "-f", "lavfi", "-i", f"sine=frequency=146.83:duration={total_duracao:.3f}",
        "-filter_complex", filter_complex,
        "-map", f"[{running_label}]", "-map", "[a]",
        "-t", f"{total_duracao:.3f}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", str(VIDEO_FPS),
        "-c:a", "aac", "-b:a", "96k",
        "-movflags", "+faststart",
        video_path,
    ]
    resultado = subprocess.run(cmd, capture_output=True, text=True)
    if resultado.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou: {resultado.stderr[-2000:]}")
    print(f"  ✓ Vídeo gerado ({os.path.getsize(video_path) // 1024}KB, {total_duracao:.1f}s, {n} cenas)")


def upload_video(video_path: str, noticia_id: int) -> str:
    path = f"clima-extremo-{noticia_id}-{int(time.time())}.mp4"
    with open(video_path, "rb") as f:
        r = requests.post(
            f"{SUPABASE_URL}/storage/v1/object/reels/{path}",
            data=f.read(),
            headers={**_sb_headers(), "Content-Type": "video/mp4"},
            timeout=60,
        )
    if not r.ok:
        raise RuntimeError(f"Erro ao subir vídeo pro Storage: {r.status_code} {r.text}")
    url = f"{SUPABASE_URL}/storage/v1/object/public/reels/{path}"
    print(f"  ✓ Vídeo publicado no Storage: {url}")
    return url


def montar_caption(noticia: dict) -> str:
    linhas = [noticia["frase_destaque"], ""]
    for b in noticia.get("bullets", []):
        linhas.append(f"📍 {b.get('regiao', '')}: {b.get('texto', '')}")
    fontes = noticia.get("fontes") or []
    if fontes:
        linhas.append("")
        linhas.append("Fontes: " + ", ".join(f["titulo"] for f in fontes[:3]))
    linhas.append("")
    linhas.append("🔗 mtbforecaster.com.br")
    linhas.append(HASHTAGS)
    return "\n".join(linhas)


def marcar_postado(noticia_id: int) -> None:
    r = requests.patch(
        f"{SUPABASE_URL}/rest/v1/noticias_externas?id=eq.{noticia_id}",
        json={"reels_postado_em": datetime.now(timezone.utc).isoformat()},
        headers={**_sb_headers(), "Content-Type": "application/json", "Prefer": "return=minimal"},
        timeout=10,
    )
    if not r.ok:
        raise RuntimeError(f"Erro ao marcar reels_postado_em: {r.status_code} {r.text}")


def main() -> None:
    # Grava o uso de API acumulado (DeepSeek, Instagram) mesmo se der erro —
    # antes este script nunca chamava gravar_uso_api() e o uso se perdia.
    try:
        _main()
    finally:
        gravar_uso_api()


def _main() -> None:
    global POST_INSTAGRAM
    if not (ENABLED and ff.ligado("reels_clima_extremo")):
        print("[Reels Clima Extremo] desligado")
        return
    POST_INSTAGRAM = POST_INSTAGRAM and ff.ligado("reels_instagram")
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise RuntimeError("SUPABASE_URL / SUPABASE_SERVICE_KEY não configuradas")

    # Roda depois de cada notícia externa (encadeada no fim do pipeline) e no schedule
    # de reserva: no máximo um Reels por dia.
    if ig.execucao_automatica() and ig.ja_postou_hoje(
            SUPABASE_URL, _sb_headers(), "noticias_externas", "reels_postado_em"):
        print("[Reels Clima Extremo] O Reels de hoje já foi postado — nada a fazer")
        return

    noticia = buscar_noticia_pendente()
    if noticia is None:
        return

    noticia_id = noticia["id"]
    print(f"[Reels Clima Extremo] Gerando Reels a partir da notícia #{noticia_id}")

    with tempfile.TemporaryDirectory() as tmp:
        video_path = os.path.join(tmp, "reels.mp4")

        cenas = montar_cenas(noticia, tmp)
        gerar_video_slideshow(cenas, video_path)

        if DRY_RUN:
            print(f"[DRY RUN] Vídeo gerado em {video_path} — não vai subir nem postar")
            return

        video_url = upload_video(video_path, noticia_id)

    if not POST_INSTAGRAM:
        print("[Reels Clima Extremo] publicação no Instagram desligada — vídeo gerado mas não publicado")
        return

    missing = ig.env_ausentes()
    if missing:
        raise SystemExit(f"Env vars ausentes p/ Instagram: {', '.join(missing)}")

    if not ig.check_token():
        raise SystemExit("Token do Instagram inválido ou expirado")

    caption = montar_caption(noticia)
    if not ig.publicar_reels(video_url, caption):
        log_api("instagram", "reels_clima_extremo", sucesso=0, falhas=1)
        raise SystemExit("Falha ao publicar Reels no Instagram")

    log_api("instagram", "reels_clima_extremo", sucesso=1)
    marcar_postado(noticia_id)


if __name__ == "__main__":
    main()
