"""Metadados de faixa do Spotify sem credenciais, para o download dentro do app.

Lê a página de embed (HTML com __NEXT_DATA__) e, como reserva, o endpoint oEmbed.
Não exige app do Spotify, token ou serviço externo.
"""
from __future__ import annotations

import json
import re
from urllib.parse import urlparse

import httpx


USER_AGENT = "Mozilla/5.0 (Linux; Android 14) VYBE/1.5.4"
EMBED_URL = "https://open.spotify.com/embed/track/{id}"
PLAYLIST_EMBED = "https://open.spotify.com/embed/playlist/{id}"
OEMBED_URL = "https://open.spotify.com/oembed?url=https://open.spotify.com/track/{id}"
TRACK_ID_RE = re.compile(r"[A-Za-z0-9]{22}")
NEXT_DATA_RE = re.compile(
    r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)


class ErroSpotify(RuntimeError):
    pass


def extrair_id(referencia):
    """Aceita link (inclusive /intl-xx/track/...), URI spotify:track:... ou o id puro."""
    valor = str(referencia or "").strip()
    if not valor:
        return ""
    if valor.startswith("spotify:track:"):
        candidato = valor.rsplit(":", 1)[-1]
        return candidato if TRACK_ID_RE.fullmatch(candidato) else ""
    if "://" in valor or valor.startswith("open.spotify.com"):
        url = valor if "://" in valor else f"https://{valor}"
        partes = [p for p in urlparse(url).path.split("/") if p]
        if len(partes) >= 2 and partes[-2] == "track":
            candidato = partes[-1]
            return candidato if TRACK_ID_RE.fullmatch(candidato) else ""
        return ""
    return valor if TRACK_ID_RE.fullmatch(valor) else ""


def _texto(valor):
    return re.sub(r"\s+", " ", str(valor or "")).strip()


def _do_embed(pagina, track_id):
    achado = NEXT_DATA_RE.search(pagina)
    if not achado:
        return None
    try:
        dados = json.loads(achado.group(1))
    except ValueError:
        return None
    try:
        entidade = dados["props"]["pageProps"]["state"]["data"]["entity"]
    except (KeyError, TypeError):
        return None
    if not isinstance(entidade, dict):
        return None
    titulo = _texto(entidade.get("name") or entidade.get("title"))
    artistas = entidade.get("artists")
    nomes = []
    if isinstance(artistas, list):
        for artista in artistas:
            nome = _texto(artista.get("name") if isinstance(artista, dict) else artista)
            if nome:
                nomes.append(nome)
    if not titulo:
        return None
    try:
        duracao = max(0, int(entidade.get("duration") or 0) // 1000)
    except (TypeError, ValueError):
        duracao = 0
    return {"id": track_id, "titulo": titulo[:200], "artista": ", ".join(nomes)[:200],
            "duracao": duracao, "capa": "", "fonte": "embed"}


def _do_oembed(corpo, track_id):
    try:
        dados = json.loads(corpo)
    except ValueError:
        return None
    if not isinstance(dados, dict):
        return None
    titulo = _texto(dados.get("title"))
    if not titulo:
        return None
    return {"id": track_id, "titulo": titulo[:200], "artista": "", "duracao": 0,
            "capa": _texto(dados.get("thumbnail_url"))[:500], "fonte": "oembed"}


def _baixar(url, timeout):
    with httpx.Client(timeout=timeout, follow_redirects=True,
                      headers={"User-Agent": USER_AGENT}) as cliente:
        resposta = cliente.get(url)
        resposta.raise_for_status()
        return resposta.text


def extrair_id_playlist(referencia):
    """Aceita link /playlist/<id>, URI spotify:playlist:<id> ou o id puro."""
    valor = str(referencia or "").strip()
    if not valor:
        return ""
    if valor.startswith("spotify:playlist:"):
        candidato = valor.rsplit(":", 1)[-1]
        return candidato if TRACK_ID_RE.fullmatch(candidato) else ""
    if "://" in valor or valor.startswith("open.spotify.com"):
        url = valor if "://" in valor else f"https://{valor}"
        partes = [p for p in urlparse(url).path.split("/") if p]
        if len(partes) >= 2 and partes[-2] == "playlist":
            candidato = partes[-1].split("?")[0]
            return candidato if TRACK_ID_RE.fullmatch(candidato) else ""
        return ""
    return valor if TRACK_ID_RE.fullmatch(valor) else ""


def _faixas_do_embed(pagina, limite):
    achado = NEXT_DATA_RE.search(pagina)
    if not achado:
        return "", []
    try:
        dados = json.loads(achado.group(1))
        entidade = dados["props"]["pageProps"]["state"]["data"]["entity"]
    except (ValueError, KeyError, TypeError):
        return "", []
    if not isinstance(entidade, dict):
        return "", []
    nome = _texto(entidade.get("name") or entidade.get("title"))[:120]
    lista = entidade.get("trackList")
    if not isinstance(lista, list):
        return nome, []
    faixas = []
    for item in lista[:limite]:
        if not isinstance(item, dict):
            continue
        titulo = _texto(item.get("title"))
        if not titulo:
            continue
        artista = _texto(item.get("subtitle")).split(" · ")[0]
        uri = str(item.get("uri") or "")
        sid = uri.rsplit(":", 1)[-1] if uri.startswith("spotify:track:") else ""
        faixas.append({
            "titulo": titulo[:200],
            "artista": artista[:200],
            "spotify_id": sid if TRACK_ID_RE.fullmatch(sid or "") else "",
            "url": f"https://open.spotify.com/track/{sid}" if sid else "",
        })
    return nome, faixas


def playlist(referencia, limite=60, timeout=15):
    """Lê a lista de faixas de uma playlist pública sem credenciais.

    Devolve {"id", "nome", "total", "faixas": [{titulo, artista, spotify_id, url}]}.
    """
    playlist_id = extrair_id_playlist(referencia)
    if not playlist_id:
        raise ErroSpotify("Link de playlist do Spotify inválido.")
    try:
        corpo = _baixar(PLAYLIST_EMBED.format(id=playlist_id), timeout)
    except httpx.HTTPError as exc:
        raise ErroSpotify("Não foi possível abrir a playlist no Spotify.") from exc
    nome, faixas = _faixas_do_embed(corpo, limite)
    if not faixas:
        raise ErroSpotify("Essa playlist está vazia ou não é pública.")
    return {"id": playlist_id, "nome": nome, "total": len(faixas), "faixas": faixas}


def metadados(referencia, timeout=12):
    """Devolve {id, titulo, artista, duracao, capa, fonte} da faixa do Spotify."""
    track_id = extrair_id(referencia)
    if not track_id:
        raise ErroSpotify("Link do Spotify inválido.")
    for url, parser in ((EMBED_URL, _do_embed), (OEMBED_URL, _do_oembed)):
        try:
            corpo = _baixar(url.format(id=track_id), timeout)
        except httpx.HTTPError:
            continue
        item = parser(corpo, track_id)
        if item:
            return item
    raise ErroSpotify("Não foi possível obter os dados da faixa no Spotify.")
