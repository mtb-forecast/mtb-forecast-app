"""
instagram_comum.py — chamadas à Graph API do Instagram compartilhadas pelos scripts de post.

Antes, cada script (post_instagram, post_instagram_dica, post_noticia_clima,
post_noticia_externa, post_reels_clima_extremo) tinha sua própria cópia de
check_token / warmup / criar container / publicar. Agora todos usam este módulo.

Contrato (invariante 15 do CLAUDE.md): as funções aqui NUNCA levantam nem engolem
falha em silêncio — retornam None/False e imprimem o motivo. Quem chama decide
propagar com `raise SystemExit` (o que todo script de post deve fazer).

Token e conta são lidos do ambiente a cada chamada (INSTAGRAM_ACCESS_TOKEN,
INSTAGRAM_BUSINESS_ACCOUNT_ID).
"""

import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mtb_api_logger import log_api

GRAPH_API = "https://graph.facebook.com/v21.0"


def _token() -> str:
    return os.environ.get("INSTAGRAM_ACCESS_TOKEN", "")


def _user_id() -> str:
    return os.environ.get("INSTAGRAM_BUSINESS_ACCOUNT_ID", "")


_BRT = timezone(timedelta(hours=-3))


def inicio_do_dia_brt(agora: datetime | None = None) -> str:
    """00h de hoje em BRT, em ISO UTC (ex: 2026-12-27T03:00:00Z), para filtro do PostgREST."""
    agora = agora or datetime.now(timezone.utc)
    inicio = agora.astimezone(_BRT).replace(hour=0, minute=0, second=0, microsecond=0)
    return inicio.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def execucao_automatica() -> bool:
    """True quando o GitHub disparou sozinho (fim do pipeline ou schedule de reserva).

    Disparo manual (workflow_dispatch) ou execução local não passam pela conferência
    de "já postou hoje": quem dispara à mão quer o post (teste, reposição)."""
    return os.environ.get("GITHUB_EVENT_NAME", "") in ("schedule", "workflow_run")


def ja_postou_hoje(supabase_url: str, headers: dict, tabela: str, coluna: str,
                   agora: datetime | None = None) -> bool:
    """Há linha em `tabela` com `coluna` >= 00h de hoje (BRT)?

    Dica, notícia externa e Reels rodam no fim de cada rodada do pipeline (até 2 por dia)
    e de novo no schedule de reserva: só o primeiro do dia posta. Falha na consulta =
    False (posta): perder o post do dia é pior que um post repetido raro."""
    url = (f"{supabase_url}/rest/v1/{tabela}?select=id"
           f"&{coluna}=gte.{inicio_do_dia_brt(agora)}&limit=1")
    try:
        r = requests.get(url, headers=headers, timeout=10)
        if not r.ok:
            print(f"  ⚠ Conferência de 'já postou hoje' falhou ({r.status_code}) — seguindo")
            return False
        return bool(r.json())
    except requests.RequestException as e:
        print(f"  ⚠ Conferência de 'já postou hoje' falhou ({e}) — seguindo")
        return False


def env_ausentes() -> list[str]:
    """Nomes das env vars do Instagram que estão faltando (lista vazia = ok)."""
    req = {"INSTAGRAM_ACCESS_TOKEN": _token(), "INSTAGRAM_BUSINESS_ACCOUNT_ID": _user_id()}
    return [k for k, v in req.items() if not v]


def check_token() -> bool:
    r = requests.get(
        f"{GRAPH_API}/me",
        params={"access_token": _token(), "fields": "id,name"},
        timeout=10,
    )
    if not r.ok:
        print(f"  ⚠ Token inválido ou expirado: {r.text}")
        log_api("instagram", "me", sucesso=0, falhas=1)
        return False
    data = r.json()
    print(f"  ✓ Token OK — conta: {data.get('name')} ({data.get('id')})")
    log_api("instagram", "me", sucesso=1)
    return True


def warmup(url: str, timeout: int = 60) -> bool:
    """Chama a rota OG antes do Instagram, pra imagem já estar gerada/cacheada."""
    print(f"  Warm-up: {url}")
    try:
        r = requests.get(url, timeout=timeout)
        if not r.ok:
            print(f"  ✗ HTTP {r.status_code}")
            return False
        ct = r.headers.get("content-type", "")
        if "image" not in ct:
            print(f"  ✗ Content-type inesperado: {ct}")
            return False
        print(f"  ✓ Imagem OK ({len(r.content) // 1024}KB)")
        return True
    except Exception as e:
        print(f"  ✗ Erro no warm-up: {e}")
        return False


def criar_container(**campos) -> str | None:
    """POST /{ig_user}/media com os campos dados (image_url, video_url, media_type, caption...)."""
    r = requests.post(
        f"{GRAPH_API}/{_user_id()}/media",
        data={**campos, "access_token": _token()},
        timeout=30,
    )
    if not r.ok:
        print(f"  ✗ Erro ao criar container: {r.status_code} {r.text}")
        log_api("instagram", "media", sucesso=0, falhas=1)
        return None
    cid = r.json().get("id")
    print(f"  ✓ Container criado: {cid}")
    log_api("instagram", "media", sucesso=1)
    return cid


def aguardar_processamento(cid: str, tentativas: int = 20, intervalo_s: int = 6) -> bool:
    """Vídeo (Reels) é processado de forma assíncrona: espera status_code=FINISHED."""
    for tentativa in range(tentativas):
        time.sleep(intervalo_s)
        r = requests.get(
            f"{GRAPH_API}/{cid}",
            params={"fields": "status_code,status", "access_token": _token()},
            timeout=15,
        )
        if not r.ok:
            print(f"  ⚠ Erro ao checar status (tentativa {tentativa+1}): {r.text}")
            continue
        status = r.json().get("status_code")
        print(f"  … status: {status} (tentativa {tentativa+1})")
        if status == "FINISHED":
            return True
        if status == "ERROR":
            print(f"  ✗ Processamento falhou: {r.json()}")
            return False
    print("  ✗ Timeout aguardando processamento do vídeo")
    return False


def publicar_container(cid: str) -> str | None:
    r = requests.post(
        f"{GRAPH_API}/{_user_id()}/media_publish",
        data={"creation_id": cid, "access_token": _token()},
        timeout=30,
    )
    if not r.ok:
        print(f"  ✗ Erro ao publicar: {r.status_code} {r.text}")
        log_api("instagram", "media_publish", sucesso=0, falhas=1)
        return None
    media_id = r.json().get("id")
    print(f"  ✓ Publicado! media_id={media_id}")
    log_api("instagram", "media_publish", sucesso=1)
    return media_id


def publicar_imagem(image_url: str, caption: str | None = None, stories: bool = False,
                    user_tags: list[str] | None = None) -> str | None:
    """
    Cria o container de imagem e publica. Retorna media_id ou None.
    Stories não aceita caption na Graph API — todo texto vai dentro da imagem.
    user_tags: usernames (sem @) para marcar. Em Stories, a Graph API aceita desde 07/2025 e não
    pede posição (x/y). Conta inexistente ou privada pode recusar o container: quem chama decide
    se tenta de novo sem marcação.
    """
    campos: dict = {"image_url": image_url}
    if stories:
        campos["media_type"] = "STORIES"
    elif caption:
        campos["caption"] = caption
    if user_tags:
        campos["user_tags"] = json.dumps([{"username": u} for u in user_tags])
    cid = criar_container(**campos)
    if not cid:
        return None
    time.sleep(5)
    return publicar_container(cid)


def publicar_reels(video_url: str, caption: str) -> str | None:
    """Cria container de Reels, espera o processamento e publica. Retorna media_id ou None."""
    cid = criar_container(video_url=video_url, media_type="REELS", caption=caption)
    if not cid or not aguardar_processamento(cid):
        return None
    return publicar_container(cid)
