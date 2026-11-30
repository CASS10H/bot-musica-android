"""Catálogo de álbuns, playlists, artistas e gêneros (API pública do Deezer).

Só metadados: a reprodução continua vindo do resolvedor do YouTube, então não há
credencial, chave ou serviço pago envolvido.
"""
from __future__ import annotations

import re
import unicodedata

import httpx

API = "https://api.deezer.com"
USER_AGENT = "VYBE/1.6.3 (Android catalog)"
LIMITE_MAX = 50
BUSCAS = {"album": "/search/album", "playlist": "/search/playlist", "artist": "/search/artist"}
TIPOS = ("album", "playlist", "artist", "genre")
ID_RE = re.compile(r"[0-9]{1,20}")


class ErroCatalogo(RuntimeError):
    pass


def _texto(valor, limite=200):
    return re.sub(r"\s+", " ", str(valor or "")).strip()[:limite]


def _sem_acento(texto):
    decomposto = unicodedata.normalize("NFD", texto)
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn").lower()


def _inteiro(valor):
    try:
        return max(0, int(valor))
    except (TypeError, ValueError):
        return 0


def _capa(item):
    for chave in ("cover_xl", "cover_big", "picture_xl", "picture_big", "cover_medium", "picture_medium"):
        url = str(item.get(chave) or "")
        if url.startswith("https://"):
            return url
    return ""


async def _get(caminho, **params):
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(12.0, connect=6.0),
                                     headers={"User-Agent": USER_AGENT}) as cliente:
            resposta = await cliente.get(API + caminho, params=params or None)
            resposta.raise_for_status()
            dados = resposta.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ErroCatalogo("O catálogo de álbuns e playlists não respondeu agora.") from exc
    if isinstance(dados, dict) and dados.get("error"):
        raise ErroCatalogo("O catálogo recusou a consulta.")
    return dados


def _grupo(tipo, item):
    if tipo == "album":
        return {"tipo": "album", "id": str(item.get("id") or ""), "titulo": _texto(item.get("title")),
                "sub": _texto((item.get("artist") or {}).get("name")), "capa": _capa(item),
                "faixas": _inteiro(item.get("nb_tracks")), "info": str(item.get("release_date") or "")[:4]}
    if tipo == "playlist":
        dono = _texto((item.get("user") or {}).get("name"))
        if dono.lower() in ("", "anonymous"):
            dono = "Deezer"
        return {"tipo": "playlist", "id": str(item.get("id") or ""), "titulo": _texto(item.get("title")),
                "sub": dono, "capa": _capa(item), "faixas": _inteiro(item.get("nb_tracks")), "info": ""}
    if tipo == "artist":
        return {"tipo": "artist", "id": str(item.get("id") or ""), "titulo": _texto(item.get("name")),
                "sub": f"{_inteiro(item.get('nb_album'))} álbum(ns)" if item.get("nb_album") else "Artista",
                "capa": _capa(item), "faixas": 0, "info": ""}
    return {"tipo": "genre", "id": str(item.get("id") or ""), "titulo": _texto(item.get("name")),
            "sub": "Gênero", "capa": _capa(item), "faixas": 0, "info": ""}


def _faixa(item):
    return {"titulo": _texto(item.get("title") or item.get("title_short")),
            "artista": _texto((item.get("artist") or {}).get("name"), 120),
            "duracao": _inteiro(item.get("duration")),
            "capa": _capa(item)}


async def generos():
    dados = await _get("/genre")
    itens = [g for g in (dados.get("data") or []) if isinstance(g, dict) and _inteiro(g.get("id"))]
    return [_grupo("genre", g) for g in itens]


async def buscar(tipo, termo, limite=24):
    tipo = str(tipo or "").strip().lower()
    termo = _texto(termo, 120)
    limite = min(LIMITE_MAX, max(1, _inteiro(limite) or 24))
    if tipo == "genre":
        filtro = _sem_acento(termo)
        return [g for g in await generos() if not filtro or filtro in _sem_acento(g["titulo"])]
    if tipo not in BUSCAS:
        raise ValueError("Tipo de busca inválido.")
    if len(termo) < 2:
        raise ValueError("Digite pelo menos 2 caracteres.")
    dados = await _get(BUSCAS[tipo], q=termo, limit=limite)
    return [_grupo(tipo, item) for item in (dados.get("data") or []) if isinstance(item, dict)]


def _faixa_track(item):
    """Faixa do Deezer: mesma forma do _faixa + popularidade e id do artista."""
    if not isinstance(item, dict):
        return None
    artista = item.get("artist") or {}
    titulo = _texto(item.get("title") or item.get("title_short"))
    nome = _texto(artista.get("name"), 120)
    if not titulo or not nome:
        return None
    return {"titulo": titulo, "artista": nome, "duracao": _inteiro(item.get("duration")),
            "capa": _capa(item) or _capa(item.get("album") or {}),
            "popularidade": _inteiro(item.get("rank")),
            "artista_id": str(artista.get("id") or "")}


_ARTISTAS: dict[str, str] = {}   # nome normalizado -> id no Deezer (evita busca repetida)


async def _artista_id(nome):
    """Id do artista no Deezer. Casa pelo nome exato e, na falta, pelo primeiro resultado."""
    nome = _texto(nome, 120)
    if len(nome) < 2:
        return ""
    chave = _sem_acento(nome)
    if chave in _ARTISTAS:
        return _ARTISTAS[chave]
    achados = (await _get("/search/artist", q=nome, limit=5)).get("data") or []
    escolhido = ""
    for item in achados:
        if not isinstance(item, dict):
            continue
        if _sem_acento(_texto(item.get("name"), 120)) == chave:
            escolhido = str(item.get("id") or "")
            break
    if not escolhido and achados and isinstance(achados[0], dict):
        escolhido = str(achados[0].get("id") or "")
    if not ID_RE.fullmatch(escolhido):
        return ""
    _ARTISTAS[chave] = escolhido
    return escolhido


async def faixas_do_artista(nome, limite=15):
    """Faixas mais conhecidas de um artista (metadados do Deezer, ainda não tocáveis:
    o bot resolve para o YouTube com `_resolver_descobertas`)."""
    ident = await _artista_id(nome)
    if not ident:
        return []
    dados = await _get(f"/artist/{ident}/top", limit=min(LIMITE_MAX, max(1, _inteiro(limite) or 15)))
    faixas = []
    for item in dados.get("data") or []:
        faixa = _faixa_track(item)
        if faixa:
            faixa["artista"] = faixa["artista"] or _texto(nome, 120)
            faixas.append(faixa)
    return faixas


async def artistas_relacionados(nome, limite=8):
    """Nomes de artistas parecidos, segundo o Deezer (para descobrir fora da biblioteca)."""
    ident = await _artista_id(nome)
    if not ident:
        return []
    dados = await _get(f"/artist/{ident}/related", limit=min(LIMITE_MAX, max(1, _inteiro(limite) or 8)))
    alvo = _sem_acento(_texto(nome, 120))
    nomes = []
    for item in dados.get("data") or []:
        if not isinstance(item, dict):
            continue
        outro = _texto(item.get("name"), 120)
        if outro and _sem_acento(outro) != alvo and outro not in nomes:
            nomes.append(outro)
    return nomes


async def detalhe(tipo, ident, limite=40):
    tipo = str(tipo or "").strip().lower()
    ident = str(ident or "").strip()
    if tipo not in TIPOS:
        raise ValueError("Tipo de catálogo inválido.")
    if not ID_RE.fullmatch(ident):
        raise ValueError("Item do catálogo inválido.")
    limite = min(LIMITE_MAX, max(1, _inteiro(limite) or 40))

    dados = await _get(f"/{tipo}/{ident}")
    if tipo == "genre":
        faixas = (await _get(f"/chart/{ident}/tracks", limit=limite)).get("data") or []
    elif tipo == "artist":
        faixas = (await _get(f"/artist/{ident}/top", limit=limite)).get("data") or []
    else:
        faixas = (await _get(f"/{tipo}/{ident}/tracks", limit=limite)).get("data") or []
    grupo = _grupo(tipo, dados)
    faixas = [_faixa(f) for f in faixas if isinstance(f, dict)]
    for faixa in faixas:                      # capa da faixa herda a do álbum/playlist
        faixa["capa"] = faixa["capa"] or grupo["capa"]
    return {"grupo": grupo, "faixas": faixas}
