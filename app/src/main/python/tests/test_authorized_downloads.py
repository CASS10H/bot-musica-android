import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
import audio_providers
import spotdl_bridge
from audio_providers import WikimediaCommonsProvider
from downloads import GerenciadorDownloads
from spotdl_bridge import SpotDLBridge, SpotDLProvider


class CommonsLicenseTests(unittest.TestCase):
    def test_only_explicit_free_licenses_with_author_are_eligible(self):
        base = {
            "pageid": 123456, "title": "File:Test track.mp3",
            "imageinfo": [{
                "mime": "audio/mpeg", "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/Test.mp3",
                "size": 1024, "descriptionurl": "https://commons.wikimedia.org/wiki/File:Test_track.mp3",
                "extmetadata": {
                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by-sa/4.0/"},
                    "Artist": {"value": "<a>Artist Name</a>"},
                },
            }],
        }
        self.assertTrue(WikimediaCommonsProvider._normalize(base)["download_permitido"])
        for short, url in (
            ("CC BY-NC 4.0", "https://creativecommons.org/licenses/by-nc/4.0/"),
            ("CC BY-ND 4.0", "https://creativecommons.org/licenses/by-nd/4.0/"),
            ("All rights reserved", ""),
            ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
        ):
            changed = {**base, "imageinfo": [{**base["imageinfo"][0], "extmetadata": {
                "LicenseShortName": {"value": short}, "LicenseUrl": {"value": url},
                "Artist": {"value": "Artist Name"},
            }}]}
            normalized = WikimediaCommonsProvider._normalize(changed)
            if short == "CC0 1.0":
                self.assertTrue(normalized["download_permitido"])
            else:
                self.assertIsNone(normalized)

    def test_rejects_non_audio_but_accepts_any_download_host(self):
        base = {
            "pageid": 123456, "title": "File:Test.mp3",
            "imageinfo": [{
                "mime": "audio/mpeg", "url": "https://evil.example/Test.mp3",
                "extmetadata": {
                    "LicenseShortName": {"value": "CC BY 4.0"},
                    "LicenseUrl": {"value": "https://creativecommons.org/licenses/by/4.0/"},
                    "Artist": {"value": "Artist"},
                },
            }],
        }
        item = WikimediaCommonsProvider._normalize(base)
        self.assertEqual(item["download_url"], "https://evil.example/Test.mp3")
        sem_audio = {**base, "imageinfo": [{**base["imageinfo"][0], "mime": "image/png",
                                            "url": "https://evil.example/Test.png"}]}
        self.assertIsNone(WikimediaCommonsProvider._normalize(sem_audio))

    def test_get_authorized_file_fails_closed_when_license_is_missing(self):
        provider = WikimediaCommonsProvider()
        with patch.object(provider, "_files_for_pages", return_value=[]):
            with self.assertRaises(PermissionError):
                provider.get_authorized_file("123456")


class CommonsDownloadTests(unittest.TestCase):
    class TransporteRedireciona(httpx.BaseTransport):
        def __init__(self):
            self.pedidos = []

        def handle_request(self, request):
            self.pedidos.append(str(request.url))
            if request.url.host == "espelho.exemplo":
                return httpx.Response(302, headers={"location": "https://cdn.exemplo/Teste.mp3"})
            return httpx.Response(200, headers={"content-type": "audio/mpeg",
                                                "content-length": "8192"},
                                  content=b"x" * 8192)

    def test_download_segue_redirecionamento_de_qualquer_dominio(self):
        transporte = self.TransporteRedireciona()

        def cliente(**kwargs):
            kwargs.pop("timeout", None)
            return CLIENTE_HTTPX(transport=transporte,
                                 follow_redirects=kwargs.get("follow_redirects", False))

        provider = WikimediaCommonsProvider()
        item = {"extensao": "mp3", "bytes": 8192,
                "download_url": "https://espelho.exemplo/Teste.mp3"}
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(provider, "get_authorized_file", return_value=item), \
                patch.object(audio_providers.httpx, "Client", cliente):
            destino = Path(tmp) / "Teste.mp3"
            devolvido, total = provider.download("123456", destino)
            self.assertEqual(total, 8192)
            self.assertEqual(devolvido["download_url"], item["download_url"])
            self.assertEqual(destino.read_bytes(), b"x" * 8192)
        self.assertEqual(transporte.pedidos,
                         ["https://espelho.exemplo/Teste.mp3", "https://cdn.exemplo/Teste.mp3"])


class DownloadManagerProviderTests(unittest.TestCase):
    class FakeProvider:
        def download(self, page_id, destination, progress=None, cancelled=None):
            if cancelled and cancelled():
                raise InterruptedError("cancelled")
            Path(destination).write_bytes(b"x" * 4096)
            if progress:
                progress(4096, 4096)
            return ({
                "extensao": "mp3",
                "licenca_url": "https://creativecommons.org/licenses/by/4.0/",
                "fonte_url": "https://commons.wikimedia.org/wiki/File:Test.mp3",
                "atribuicao": "Artist — Test. Wikimedia Commons.",
                "licenca_nome": "CC BY 4.0",
            }, 4096)

    def test_provider_uses_existing_queue_status_and_delivery_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = GerenciadorDownloads(tmp, None, lambda: {}, providers={"commons": self.FakeProvider()})
            token, duplicate = manager.iniciar_provedor(
                7, "commons", "123456", "Song", "Artist", "Wikimedia Commons", 180,
                "https://creativecommons.org/licenses/by/4.0/",
                "https://commons.wikimedia.org/wiki/File:Test.mp3",
                "Artist — Song", "CC BY 4.0")
            self.assertFalse(duplicate)
            token2, duplicate2 = manager.iniciar_provedor(7, "commons", "123456", "Song", "Artist")
            self.assertEqual(token, token2)
            self.assertTrue(duplicate2)
            for _ in range(100):
                state = manager.status(7, token)
                if state and state["estado"] == "pronto":
                    break
                time.sleep(0.02)
            self.assertEqual(state["estado"], "pronto")
            self.assertEqual(state["provedor"], "commons")
            self.assertEqual(state["licenca_nome"], "CC BY 4.0")
            path, filename = manager.arquivo(token)
            self.assertTrue(path.is_file())
            self.assertTrue(filename.endswith(".mp3"))
            manager.entregue(token)
            self.assertIsNone(manager.arquivo(token))


    def test_provider_job_can_be_cancelled_through_existing_manager(self):
        class SlowProvider:
            def download(self, page_id, destination, progress=None, cancelled=None):
                for _ in range(100):
                    if cancelled and cancelled():
                        raise InterruptedError("cancelled")
                    time.sleep(0.005)
                Path(destination).write_bytes(b"x" * 4096)
                return ({"extensao": "mp3"}, 4096)

        with tempfile.TemporaryDirectory() as tmp:
            manager = GerenciadorDownloads(tmp, None, lambda: {}, providers={"commons": SlowProvider()})
            token, _ = manager.iniciar_provedor(9, "commons", "654321", "Song", "Artist")
            for _ in range(100):
                state = manager.status(9, token)
                if state and state["estado"] == "baixando":
                    break
                time.sleep(0.005)
            self.assertTrue(manager.descartar(9, token))
            for _ in range(100):
                state = manager.status(9, token)
                if state and state["estado"] == "cancelado":
                    break
                time.sleep(0.005)
            self.assertEqual(state["estado"], "cancelado")

    def test_invalid_provider_and_page_id_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = GerenciadorDownloads(tmp, None, lambda: {}, providers={"commons": self.FakeProvider()})
            with self.assertRaises(ValueError):
                manager.iniciar_provedor(1, "unknown", "123456")
            with self.assertRaises(ValueError):
                manager.iniciar_provedor(1, "commons", "https://example.com")


CLIENTE_HTTPX = httpx.Client


class SpotDLProviderTests(unittest.TestCase):
    class RespostaFalsa(httpx.BaseTransport):
        def __init__(self, corpo=b"x" * 8192, status=200):
            self.corpo = corpo
            self.status = status

        def handle_request(self, request):
            return httpx.Response(
                self.status,
                headers={"content-type": "audio/mpeg",
                         "content-disposition": 'attachment; filename="Faixa - Teste.mp3"',
                         "content-length": str(len(self.corpo))},
                content=self.corpo,
            )

    def _cliente(self, transport):
        def cliente(**kwargs):
            kwargs.pop("timeout", None)
            return CLIENTE_HTTPX(transport=transport, timeout=5)
        return cliente

    def test_download_manual_pelo_spotdl_usa_a_fila_existente(self):
        transport = self.RespostaFalsa()
        bridge = SpotDLBridge(base_url="http://spotdl.local", token="t")
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(spotdl_bridge.httpx, "Client", self._cliente(transport)):
            manager = GerenciadorDownloads(tmp, None, lambda: {},
                                           providers={"spotdl": SpotDLProvider(bridge)})
            token, duplicado = manager.iniciar_provedor(
                7, "spotdl", "https://open.spotify.com/track/0VjIjW4GlUZAMYd2vXMi3b",
                "Faixa", "Artista", origem="manual")
            self.assertFalse(duplicado)
            for _ in range(200):
                estado = manager.status(7, token)
                if estado and estado["estado"] in ("pronto", "erro"):
                    break
                time.sleep(0.02)
            self.assertEqual(estado["estado"], "pronto", estado.get("msg"))
            self.assertEqual(estado["provedor"], "spotdl")
            self.assertEqual(estado["origem"], "manual")
            arquivo, nome = manager.arquivo(token)
            self.assertTrue(arquivo.is_file())
            self.assertTrue(nome.endswith(".mp3"))

    def test_download_automatico_aceita_busca_em_texto(self):
        transport = self.RespostaFalsa()
        bridge = SpotDLBridge(base_url="http://spotdl.local", token="t")
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(spotdl_bridge.httpx, "Client", self._cliente(transport)):
            manager = GerenciadorDownloads(tmp, None, lambda: {},
                                           providers={"spotdl": SpotDLProvider(bridge)})
            token, _ = manager.iniciar_provedor(9, "spotdl", "Artista - Faixa",
                                                "Faixa", "Artista", origem="automatico")
            for _ in range(200):
                estado = manager.status(9, token)
                if estado and estado["estado"] in ("pronto", "erro"):
                    break
                time.sleep(0.02)
            self.assertEqual(estado["estado"], "pronto", estado.get("msg"))
            self.assertEqual(estado["origem"], "automatico")

    def test_provider_recusa_referencia_vazia(self):
        provider = SpotDLProvider(SpotDLBridge(base_url="http://spotdl.local", token="t"))
        with self.assertRaises(ValueError):
            with tempfile.TemporaryDirectory() as tmp:
                provider.download("", Path(tmp) / "a.mp3")

    def test_bridge_nao_configurado_falha_antes_de_conectar(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(Exception):
            SpotDLBridge(base_url="", token="").baixar("Artista - Faixa", Path(tmp) / "a.mp3")


if __name__ == "__main__":
    unittest.main()
