"""Cliente HTTP do serviço auxiliar SpotDL (identificação, metadados e download)."""
import os
import re
from urllib.parse import unquote

import httpx

EXT_POR_MIME = {
    "audio/mpeg": "mp3", "audio/mp4": "m4a", "audio/aac": "aac",
    "audio/opus": "opus", "audio/ogg": "ogg", "audio/flac": "flac",
    "audio/wav": "wav", "audio/x-wav": "wav",
}


class SpotDLIndisponivel(RuntimeError):
    pass


class SpotDLBridge:
    def __init__(self, base_url=None, token=None, timeout=70, download_timeout=900):
        self.base_url = (base_url if base_url is not None else os.getenv("SPOTDL_SERVICE_URL", "")).strip().rstrip("/")
        self.token = (token if token is not None else os.getenv("SPOTDL_SERVICE_TOKEN", "")).strip()
        self.timeout = timeout
        self.download_timeout = download_timeout

    @property
    def configurado(self):
        return bool(self.base_url and self.token and re.match(r"^https?://", self.base_url))

    async def identificar(self, spotify_url):
        if not self.configurado:
            raise SpotDLIndisponivel(
                "Serviço auxiliar SpotDL não configurado. A busca e o streaming atuais continuam disponíveis."
            )
        headers = {"Authorization": f"Bearer {self.token}"}
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.post(
                    f"{self.base_url}/v1/metadata",
                    json={"url": str(spotify_url or "")[:500]},
                    headers=headers,
                )
        except httpx.TimeoutException as exc:
            raise SpotDLIndisponivel("O serviço SpotDL demorou demais para responder.") from exc
        except httpx.HTTPError as exc:
            raise SpotDLIndisponivel("Não foi possível conectar ao serviço auxiliar SpotDL.") from exc
        if response.status_code == 401:
            raise SpotDLIndisponivel("A autenticação do serviço auxiliar SpotDL falhou.")
        if response.status_code == 422:
            try:
                detalhe = response.json().get("detail")
            except Exception:
                detalhe = None
            raise ValueError(str(detalhe or "URL Spotify inválida."))
        if response.status_code != 200:
            raise SpotDLIndisponivel(f"Serviço SpotDL indisponível (HTTP {response.status_code}).")
        try:
            data = response.json()
        except ValueError as exc:
            raise SpotDLIndisponivel("O serviço SpotDL retornou uma resposta inválida.") from exc
        songs = data.get("songs") if isinstance(data, dict) else None
        if not isinstance(songs, list):
            raise SpotDLIndisponivel("O serviço SpotDL não retornou uma lista de faixas válida.")
        return songs

    def baixar(self, referencia, destino, progress=None, cancelled=None):
        """Baixa o áudio pelo serviço auxiliar, gravando em `destino` (chamada de thread)."""
        if not self.configurado:
            raise SpotDLIndisponivel("Serviço auxiliar SpotDL não configurado.")
        referencia = str(referencia or "").strip()[:500]
        if not referencia:
            raise ValueError("Informe o link do Spotify ou o nome da música.")
        headers = {"Authorization": f"Bearer {self.token}"}
        baixados = 0
        nome = ""
        mime = ""
        try:
            with httpx.Client(timeout=httpx.Timeout(self.download_timeout, connect=20),
                              follow_redirects=False) as client:
                with client.stream("POST", f"{self.base_url}/v1/download",
                                   json={"url": referencia}, headers=headers) as resposta:
                    if resposta.status_code == 401:
                        raise SpotDLIndisponivel("A autenticação do serviço auxiliar SpotDL falhou.")
                    if resposta.status_code == 422:
                        raise ValueError(_detalhe(resposta) or "Referência inválida para o SpotDL.")
                    if resposta.status_code != 200:
                        raise SpotDLIndisponivel(
                            _detalhe(resposta) or f"Serviço SpotDL indisponível (HTTP {resposta.status_code}).")
                    nome = _nome_resposta(resposta)
                    mime = str(resposta.headers.get("content-type") or "").split(";")[0].strip().lower()
                    tamanho = resposta.headers.get("content-length")
                    esperado = int(tamanho) if tamanho and tamanho.isdigit() else 0
                    with open(destino, "wb") as saida:
                        for bloco in resposta.iter_bytes(64 * 1024):
                            if cancelled and cancelled():
                                raise InterruptedError("Download cancelado.")
                            if not bloco:
                                continue
                            baixados += len(bloco)
                            saida.write(bloco)
                            if progress:
                                progress(baixados, esperado)
        except httpx.TimeoutException as exc:
            raise SpotDLIndisponivel("O serviço SpotDL demorou demais para responder.") from exc
        except httpx.HTTPError as exc:
            raise SpotDLIndisponivel("Não foi possível conectar ao serviço auxiliar SpotDL.") from exc
        if baixados <= 1024:
            raise SpotDLIndisponivel("O serviço SpotDL não entregou um arquivo de áudio válido.")
        extensao = re.sub(r"[^a-z0-9]", "", nome.rsplit(".", 1)[-1].lower()) if "." in nome else ""
        if not extensao:
            extensao = EXT_POR_MIME.get(mime, "mp3")
        return {"provedor": "SpotDL", "extensao": extensao, "mime": mime or "audio/mpeg",
                "bytes": baixados, "titulo_sugerido": nome.rsplit(".", 1)[0][:200]}


def _detalhe(response):
    try:
        dados = response.json()
    except ValueError:
        return ""
    if isinstance(dados, dict):
        return str(dados.get("detail") or dados.get("erro") or "")[:300]
    return ""


def _nome_resposta(response):
    disposicao = str(response.headers.get("content-disposition") or "")
    achado = re.search(r"filename\*=UTF-8''([^;]+)", disposicao, re.I) or \
        re.search(r'filename="?([^";]+)"?', disposicao, re.I)
    if not achado:
        return ""
    return unquote(achado.group(1)).strip()


class SpotDLProvider:
    """Adaptador do serviço SpotDL para a fila do GerenciadorDownloads."""

    nome = "SpotDL"
    # Aceita link de qualquer plataforma ou uma busca em texto: sem validação de origem.
    source_id_pattern = re.compile(r".{1,500}", re.S)

    def __init__(self, bridge):
        self.bridge = bridge

    @property
    def disponivel(self):
        return self.bridge.configurado

    def download(self, referencia, destination, progress=None, cancelled=None):
        item = self.bridge.baixar(referencia, destination, progress=progress, cancelled=cancelled)
        item["licenca_url"] = ""
        item["fonte_url"] = ""
        item["atribuicao"] = ""
        item["licenca_nome"] = ""
        return item, item.get("bytes", 0)

