"""Provedor de áudio licenciado via Wikimedia Commons.

Apenas arquivos com metadados de licença inequívocos CC0, CC BY ou CC BY-SA,
autor/atribuição presentes e MIME de áudio são elegíveis. A licença é consultada
novamente imediatamente antes de cada transferência. A origem do arquivo não é
validada: qualquer URL devolvida pelo catálogo é aceita.
"""
from __future__ import annotations

import html
import re
from pathlib import PurePosixPath
from urllib.parse import urlparse, unquote, quote

import httpx


API_URL = "https://commons.wikimedia.org/w/api.php"
USER_AGENT = "VYBE/1.5.4 (Android audio catalog)"
MAX_BYTES = 200 * 1024 * 1024
TRACK_ID_RE = re.compile(r"^[0-9]{1,20}$")
LICENSE_PATTERNS = (
    re.compile(r"^https?://creativecommons\.org/licenses/by/[0-9.]+/?$", re.I),
    re.compile(r"^https?://creativecommons\.org/licenses/by-sa/[0-9.]+/?$", re.I),
    re.compile(r"^https?://creativecommons\.org/publicdomain/zero/1\.0/?$", re.I),
)
ALLOWED_EXTENSIONS = {"mp3", "ogg", "oga", "opus", "flac", "wav", "m4a", "aac"}
ALLOWED_MIMES = {
    "audio/mpeg", "audio/ogg", "audio/opus", "audio/flac",
    "audio/wav", "audio/x-wav", "audio/mp4", "audio/aac",
}


class ProviderError(RuntimeError):
    pass


def _plain(value):
    if isinstance(value, dict):
        value = value.get("value", "")
    value = html.unescape(re.sub(r"<[^>]*>", " ", str(value or "")))
    return re.sub(r"\s+", " ", value).strip()


def _valid_license(url, short_name):
    url = str(url or "").strip()
    if not any(pattern.fullmatch(url) for pattern in LICENSE_PATTERNS):
        return False
    name = str(short_name or "").strip().upper()
    return (name.startswith("CC BY ") or name.startswith("CC BY-SA ")
            or name.startswith("CC0 "))


class WikimediaCommonsProvider:
    def __init__(self, timeout=30, max_bytes=MAX_BYTES):
        self.timeout = timeout
        self.max_bytes = max_bytes

    def _get(self, params):
        query = {"format": "json", "maxlag": 5, **params}
        try:
            with httpx.Client(timeout=self.timeout, headers={"User-Agent": USER_AGENT},
                              follow_redirects=False) as client:
                response = client.get(API_URL, params=query)
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise ProviderError("Não foi possível consultar o catálogo Wikimedia Commons.") from exc
        if not isinstance(payload, dict) or "error" in payload:
            raise ProviderError("A API Wikimedia Commons retornou uma resposta inválida.")
        return payload

    @staticmethod
    def _normalize(page):
        infos = page.get("imageinfo") or []
        if not infos or not isinstance(infos[0], dict):
            return None
        info = infos[0]
        mime = str(info.get("mime") or "").lower()
        url = str(info.get("url") or "")
        parsed = urlparse(url)
        ext = PurePosixPath(unquote(parsed.path)).suffix.lower().lstrip(".")
        if (not mime.startswith("audio/") or mime not in ALLOWED_MIMES
                or ext not in ALLOWED_EXTENSIONS):
            return None
        try:
            size = int(info.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        if size > MAX_BYTES:
            return None
        meta = info.get("extmetadata") or {}
        license_url = _plain(meta.get("LicenseUrl"))
        license_name = _plain(meta.get("LicenseShortName"))
        attribution = (_plain(meta.get("Attribution")) or _plain(meta.get("Artist"))
                       or _plain(meta.get("Credit")))
        if not _valid_license(license_url, license_name) or not attribution:
            return None
        title = str(page.get("title") or "")
        pageid = str(page.get("pageid") or "")
        if not TRACK_ID_RE.fullmatch(pageid):
            return None
        duration = 0
        for item in info.get("commonmetadata") or []:
            if isinstance(item, dict) and str(item.get("name", "")).lower() == "duration":
                try:
                    duration = max(0, int(float(item.get("value") or 0)))
                except (TypeError, ValueError):
                    pass
        description_url = str(info.get("descriptionurl") or "")
        if not description_url:
            filename = title.removeprefix("File:")
            description_url = "https://commons.wikimedia.org/wiki/File:" + quote(filename.replace(" ", "_"), safe="()_,-.")

        return {
            "id": pageid, "titulo": title.removeprefix("File:")[:200],
            "artista": attribution[:300], "album": "Wikimedia Commons",
            "duracao": duration, "licenca_url": license_url[:500],
            "licenca_nome": license_name[:100], "atribuicao": attribution[:500],
            "fonte_url": description_url[:1000], "download_url": url,
            "extensao": ext, "mime": mime, "bytes": size,
            "download_permitido": True,
        }

    def _files_for_pages(self, pages):
        pageids = [str(p.get("pageid")) for p in pages if p.get("pageid") is not None]
        if not pageids:
            return []
        payload = self._get({
            "action": "query", "pageids": "|".join(pageids),
            "prop": "imageinfo",
            "iiprop": "url|mime|size|extmetadata|commonmetadata",
            "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|Attribution|Credit|AttributionRequired|Copyrighted",
        })
        result_pages = (payload.get("query") or {}).get("pages") or {}
        normalized = []
        for page in result_pages.values():
            item = self._normalize(page)
            if item:
                normalized.append(item)
        return normalized

    def search(self, titulo, artista="", limit=12):
        titulo = str(titulo or "").strip()[:140]
        artista = str(artista or "").strip()[:140]
        if len(titulo) < 2:
            raise ValueError("Informe um título com pelo menos 2 caracteres.")
        query = f'filetype:audio "{titulo}"'
        if artista:
            query += f' "{artista}"'
        payload = self._get({
            "action": "query", "list": "search", "srnamespace": 6,
            "srsearch": query, "srlimit": max(1, min(int(limit), 20)),
        })
        pages = (payload.get("query") or {}).get("search") or []
        return self._files_for_pages(pages)

    def get_authorized_file(self, page_id):
        page_id = str(page_id or "")
        if not TRACK_ID_RE.fullmatch(page_id):
            raise ValueError("ID de arquivo Wikimedia inválido.")
        items = self._files_for_pages([{"pageid": page_id}])
        if not items:
            raise PermissionError(
                "Este arquivo não possui metadados suficientes ou licença CC0/CC BY/CC BY-SA compatível."
            )
        return items[0]

    def download(self, page_id, destination, progress=None, cancelled=None):
        item = self.get_authorized_file(page_id)
        url = item["download_url"]
        total = 0
        try:
            with httpx.Client(timeout=httpx.Timeout(60, connect=20),
                              headers={"User-Agent": USER_AGENT},
                              follow_redirects=True) as client:
                with client.stream("GET", url) as response:
                    response.raise_for_status()
                    length = response.headers.get("content-length")
                    expected = int(length) if length and length.isdigit() else item.get("bytes", 0)
                    if expected > self.max_bytes:
                        raise ProviderError("Arquivo excede o limite de tamanho permitido.")
                    with open(destination, "wb") as output:
                        for chunk in response.iter_bytes(64 * 1024):
                            if cancelled and cancelled():
                                raise InterruptedError("Download cancelado.")
                            if not chunk:
                                continue
                            total += len(chunk)
                            if total > self.max_bytes:
                                raise ProviderError("Arquivo excedeu o limite de tamanho permitido.")
                            output.write(chunk)
                            if progress:
                                progress(total, expected)
            if total <= 1024:
                raise ProviderError("O Commons não entregou um arquivo de áudio válido.")
        except Exception:
            try:
                import os
                os.unlink(destination)
            except OSError:
                pass
            raise
        return item, total
