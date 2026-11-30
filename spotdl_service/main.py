"""Serviço auxiliar SpotDL do VYBE: identificação, metadados e download de áudio.

O download é feito pelo próprio SpotDL, que resolve a referência recebida (URL de
faixa do Spotify, de outra plataforma ou uma busca em texto) e obtém o áudio da
fonte que ele utiliza. Não existe validação de origem da referência: o serviço
aceita qualquer URL ou consulta enviada pelo VYBE.
"""
from __future__ import annotations

import hmac
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

APP_TOKEN = os.getenv("SPOTDL_SERVICE_TOKEN", "").strip()
SPOTDL_BIN = os.getenv("SPOTDL_BIN", "spotdl")
SPOTDL_TIMEOUT = int(os.getenv("SPOTDL_TIMEOUT", "60"))
SPOTDL_DOWNLOAD_TIMEOUT = int(os.getenv("SPOTDL_DOWNLOAD_TIMEOUT", "900"))
SPOTDL_FORMAT = (os.getenv("SPOTDL_FORMAT", "mp3").strip().lower() or "mp3")
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "").strip()
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "").strip()

MIMES = {
    "mp3": "audio/mpeg", "m4a": "audio/mp4", "aac": "audio/aac",
    "opus": "audio/opus", "ogg": "audio/ogg", "oga": "audio/ogg",
    "flac": "audio/flac", "wav": "audio/wav",
}

app = FastAPI(title="VYBE SpotDL Service", version="0.2.0")


class MediaRequest(BaseModel):
    url: str = Field(min_length=1, max_length=500)


def referencia_limpa(value: str) -> str:
    """Normaliza a referência recebida.

    Não há restrição de origem: vale URL do Spotify, de outra plataforma ou uma
    busca em texto. A única recusa é uma referência que o SpotDL interpretaria
    como opção de linha de comando (começa com "-").
    """
    value = str(value or "").strip()
    if not value:
        raise ValueError("Informe um link ou o nome da música.")
    if value.startswith("-"):
        raise ValueError("Referência inválida para o SpotDL.")
    return value


def _first(data: dict[str, Any], *keys: str, default=None):
    for key in keys:
        value = data.get(key)
        if value not in (None, "", []):
            return value
    return default


def normalize_song(item: Any) -> dict[str, Any]:
    if not isinstance(item, dict):
        raise ValueError("Formato de metadados SpotDL inválido.")
    artists = _first(item, "artists", "artist", default=[])
    if isinstance(artists, str):
        artists = [artists]
    elif not isinstance(artists, list):
        artists = []
    artists = [str(a.get("name", "") if isinstance(a, dict) else a).strip()
               for a in artists]
    artists = [a for a in artists if a]
    try:
        duration = max(0, int(float(_first(item, "duration", "duration_seconds", default=0))))
    except (TypeError, ValueError):
        duration = 0
    title = str(_first(item, "name", "title", default="")).strip()
    if not title:
        raise ValueError("SpotDL não retornou o título da faixa.")
    return {
        "titulo": title[:200],
        "artista": ", ".join(artists)[:200],
        "album": str(_first(item, "album_name", "album", default=""))[:200],
        "duracao": duration,
        "spotify_url": str(_first(item, "url", "spotify_url", default=""))[:500],
        "spotify_id": str(_first(item, "song_id", "id", default=""))[:64],
        "capa": str(_first(item, "cover_url", "cover", default=""))[:1000],
        "isrc": str(_first(item, "isrc", default=""))[:32],
    }


def _extract_items(payload: Any) -> list[Any]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("songs", "tracks", "items"):
            if isinstance(payload.get(key), list):
                return payload[key]
        # Algumas versões serializam uma única Song diretamente.
        if _first(payload, "name", "title"):
            return [payload]
    raise ValueError("O arquivo de metadados do SpotDL não contém faixas reconhecíveis.")


def _spotdl(*args: str) -> list[str]:
    """Comando do SpotDL; inclui as credenciais Spotify quando configuradas por env.

    Sem credenciais o SpotDL tenta pedi-las no terminal — impossível aqui, porque
    o processo roda com stdin fechado.
    """
    comando = [SPOTDL_BIN]
    if SPOTIFY_CLIENT_ID and SPOTIFY_CLIENT_SECRET:
        comando += ["--client-id", SPOTIFY_CLIENT_ID, "--client-secret", SPOTIFY_CLIENT_SECRET]
    return comando + list(args)


def _run(command: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, timeout=timeout,
            check=False, shell=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("SpotDL não está instalado no serviço auxiliar.") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("O SpotDL demorou demais; tente novamente.") from exc


def identify(url: str) -> list[dict[str, Any]]:
    reference = referencia_limpa(url)
    with tempfile.TemporaryDirectory(prefix="vybe-spotdl-") as tmp:
        output = Path(tmp) / "metadata.spotdl"
        result = _run(_spotdl("save", reference, "--save-file", str(output)), SPOTDL_TIMEOUT)
        if result.returncode != 0:
            detail = (result.stdout or "")[-700:].strip()
            raise RuntimeError("SpotDL não conseguiu identificar a faixa." + (f" {detail}" if detail else ""))
        if not output.is_file() or output.stat().st_size <= 0:
            raise RuntimeError("SpotDL terminou sem gerar os metadados esperados.")
        try:
            payload = json.loads(output.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("O SpotDL gerou metadados em formato inesperado.") from exc
        return [normalize_song(item) for item in _extract_items(payload)]


def baixar(url: str) -> Path:
    """Baixa o áudio pelo SpotDL e devolve o arquivo gerado (em pasta temporária)."""
    reference = referencia_limpa(url)
    workdir = Path(tempfile.mkdtemp(prefix="vybe-spotdl-dl-"))
    template = str(workdir / "{artists} - {title}.{output-ext}")
    result = _run(_spotdl("download", reference, "--output", template,
                          "--format", SPOTDL_FORMAT), SPOTDL_DOWNLOAD_TIMEOUT)
    arquivos = [p for p in workdir.iterdir()
                if p.is_file() and p.suffix.lower().lstrip(".") in MIMES]
    if result.returncode != 0 or not arquivos:
        shutil.rmtree(workdir, True)
        detail = (result.stdout or "")[-700:].strip()
        motivo = ("SpotDL não conseguiu baixar o áudio." if result.returncode != 0
                  else "SpotDL terminou sem gerar um arquivo de áudio.")
        raise RuntimeError(motivo + (f" {detail}" if detail else ""))
    return max(arquivos, key=lambda p: p.stat().st_size)


def authorize(authorization: str | None) -> None:
    if not APP_TOKEN:
        raise HTTPException(status_code=503, detail="Serviço auxiliar sem token configurado.")
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, APP_TOKEN):
        raise HTTPException(status_code=401, detail="Não autorizado.")


@app.get("/health")
def health():
    return {"ok": True, "service": "spotdl", "download_enabled": True,
            "format": SPOTDL_FORMAT}


@app.post("/v1/metadata")
def metadata(body: MediaRequest, authorization: str | None = Header(default=None)):
    authorize(authorization)
    try:
        songs = identify(body.url)
        return {"ok": True, "songs": songs}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@app.post("/v1/download")
def download(body: MediaRequest, authorization: str | None = Header(default=None)):
    authorize(authorization)
    try:
        arquivo = baixar(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    mime = MIMES.get(arquivo.suffix.lower().lstrip("."), "application/octet-stream")
    return FileResponse(
        arquivo, media_type=mime, filename=arquivo.name,
        background=BackgroundTask(shutil.rmtree, str(arquivo.parent), True),
    )
