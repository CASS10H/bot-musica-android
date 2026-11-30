import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import downloads
from downloads import GerenciadorDownloads

VID = "dQw4w9WgXcQ"
CONSULTA = "Rick Astley Never Gonna Give You Up"


class YdlFalhaNoVideo:
    """Falha no vídeo original e grava um arquivo quando a URL é de busca."""

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def extract_info(self, url, download=True):
        if url.startswith("ytsearch1:"):
            Path(self.opts["outtmpl"].replace("%(ext)s", "m4a")).write_bytes(b"a" * 4096)
            return {}
        raise RuntimeError("Video unavailable")


class YdlSempreFalha(YdlFalhaNoVideo):
    def extract_info(self, url, download=True):
        raise RuntimeError("Sign in to confirm you're not a bot")


class ProvedorFalso:
    baixados = []

    def download(self, source_id, destino, progress=None, cancelled=None):
        ProvedorFalso.baixados.append(source_id)
        Path(destino).write_bytes(b"b" * 4096)
        return {"extensao": "mp3", "licenca_url": "", "fonte_url": "",
                "atribuicao": "", "licenca_nome": ""}, 4096


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _esperar(self, gerente, token, limite=15):
        fim = time.time() + limite
        while time.time() < fim:
            estado = gerente.status(1, token)
            if estado and estado["estado"] in ("pronto", "erro"):
                return estado
            time.sleep(0.05)
        self.fail("download não terminou")

    def _gerente(self, classe_ydl, provedores=None):
        return GerenciadorDownloads(self.pasta, classe_ydl, lambda: {},
                                    providers=provedores or {})

    def test_video_indisponivel_cai_na_busca_por_nome(self):
        gerente = self._gerente(YdlFalhaNoVideo)
        with patch.object(downloads.time, "sleep", lambda *_: None):
            token, duplicado = gerente.iniciar(1, VID, "Never Gonna Give You Up",
                                               "Rick Astley", "automatico", consulta=CONSULTA)
            estado = self._esperar(gerente, token)
        self.assertFalse(duplicado)
        self.assertEqual(estado["estado"], "pronto", estado)
        job = gerente.jobs[token]
        self.assertTrue(job.get("via_busca"))
        self.assertTrue(Path(job["arquivo"]).is_file())
        self.assertTrue(estado["nome_arquivo"].endswith(".m4a"))

    def test_busca_sem_resultado_usa_o_provedor_de_reserva(self):
        ProvedorFalso.baixados.clear()
        gerente = self._gerente(YdlSempreFalha, {"spotdl": ProvedorFalso()})
        with patch.object(downloads.time, "sleep", lambda *_: None):
            token, _ = gerente.iniciar(1, VID, "Never Gonna Give You Up", "Rick Astley",
                                       "automatico", consulta=CONSULTA,
                                       provedor_reserva="spotdl")
            estado = self._esperar(gerente, token)
        self.assertEqual(estado["estado"], "pronto", estado)
        self.assertEqual(ProvedorFalso.baixados, [CONSULTA])
        self.assertTrue(Path(gerente.jobs[token]["arquivo"]).is_file())
        self.assertTrue(estado["nome_arquivo"].endswith(".mp3"))

    def test_sem_alternativas_continua_dando_erro(self):
        gerente = self._gerente(YdlSempreFalha)
        with patch.object(downloads.time, "sleep", lambda *_: None):
            token, _ = gerente.iniciar(1, VID, "Never Gonna Give You Up", "Rick Astley")
            estado = self._esperar(gerente, token)
        self.assertEqual(estado["estado"], "erro")
        self.assertIn("estratégias", estado["msg"])

    def test_consulta_e_reserva_ficam_no_job(self):
        gerente = self._gerente(YdlFalhaNoVideo, {"spotdl": ProvedorFalso()})
        with patch.object(downloads.time, "sleep", lambda *_: None), \
                patch.object(gerente, "_rodar", lambda token: None):
            token, _ = gerente.iniciar(1, VID, "Never Gonna Give You Up", "Rick Astley",
                                       consulta=CONSULTA, provedor_reserva="spotdl")
        job = gerente.jobs[token]
        self.assertEqual(job["consulta"], CONSULTA)
        self.assertEqual(job["provedor_reserva"], "spotdl")


if __name__ == "__main__":
    unittest.main()
