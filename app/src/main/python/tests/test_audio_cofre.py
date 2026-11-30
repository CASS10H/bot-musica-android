import base64
import json
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-audio-"))

import cofre  # noqa: E402
import bot  # noqa: E402


class _CifraFalsa:
    """Keystream determinístico por posição absoluta (substitui o Keystore nos testes)."""

    def __init__(self, inicio_bloco):
        self.pos = inicio_bloco * 16

    def update(self, dados):
        saida = bytearray(len(dados))
        for i, b in enumerate(dados):
            saida[i] = b ^ ((self.pos + i) // 16 % 251)
        self.pos += len(dados)
        return bytes(saida)


class AudioProtegidoTests(unittest.TestCase):
    VID = "dQw4w9WgXcQ"

    def setUp(self):
        from fastapi.testclient import TestClient

        self.pasta = tempfile.mkdtemp(prefix="vybe-dl-")
        self.plano = bytes((i * 13) % 256 for i in range(3000))
        nome = f"{self.VID}-faixa.mp3{cofre.EXTENSAO}"
        bot.Path(self.pasta, nome).write_bytes(self.plano)
        bot.Path(self.pasta, f"{self.VID}.json").write_text(json.dumps({
            "id": self.VID, "titulo": "Faixa", "artista": "Artista", "arquivo": nome,
            "cifrado": cofre.MARCA, "iv": base64.b64encode(os.urandom(8) + b"\x00" * 8).decode(),
        }))
        self._orig = (bot.APP_DOWNLOADS_DIR, bot.auth, cofre._decifrador, cofre._disponivel)
        bot.APP_DOWNLOADS_DIR = bot.Path(self.pasta)
        bot.auth = lambda req: SimpleNamespace(uid=1)
        cofre._disponivel = True
        cofre._decifrador = lambda iv, bloco: _CifraFalsa(bloco)
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.APP_DOWNLOADS_DIR, bot.auth, cofre._decifrador, cofre._disponivel = self._orig
        shutil.rmtree(self.pasta, ignore_errors=True)

    @staticmethod
    def claro(dados, posicao):
        return bytes(b ^ ((posicao + i) // 16 % 251) for i, b in enumerate(dados))

    def test_arquivo_inteiro_sem_range(self):
        r = self.cliente.get(f"/audio/{self.VID}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers["content-type"], "audio/mpeg")
        self.assertEqual(r.headers["accept-ranges"], "bytes")
        self.assertEqual(r.content, self.claro(self.plano, 0))

    def test_range_do_inicio(self):
        r = self.cliente.get(f"/audio/{self.VID}", headers={"Range": "bytes=0-99"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r.headers["content-range"], f"bytes 0-99/{len(self.plano)}")
        self.assertEqual(r.content, self.claro(self.plano[:100], 0))

    def test_range_no_meio_para_seek(self):
        for inicio, fim in ((1000, 1099), (15, 15), (2999, 2999), (1500, 2998)):
            r = self.cliente.get(f"/audio/{self.VID}", headers={"Range": f"bytes={inicio}-{fim}"})
            self.assertEqual(r.status_code, 206, (inicio, fim))
            self.assertEqual(r.headers["content-length"], str(fim - inicio + 1))
            self.assertEqual(r.content, self.claro(self.plano[inicio:fim + 1], inicio), (inicio, fim))

    def test_range_aberto_e_sufixo(self):
        r = self.cliente.get(f"/audio/{self.VID}", headers={"Range": "bytes=2000-"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r.content, self.claro(self.plano[2000:], 2000))
        r = self.cliente.get(f"/audio/{self.VID}", headers={"Range": "bytes=-50"})
        self.assertEqual(r.status_code, 206)
        self.assertEqual(r.content, self.claro(self.plano[-50:], len(self.plano) - 50))

    def test_range_impossivel_responde_416(self):
        r = self.cliente.get(f"/audio/{self.VID}", headers={"Range": "bytes=99999-"})
        self.assertEqual(r.status_code, 416)
        self.assertEqual(r.headers["content-range"], f"bytes */{len(self.plano)}")

    def test_head_nao_decifra_corpo(self):
        r = self.cliente.head(f"/audio/{self.VID}")
        self.assertIn(r.status_code, (200, 206))
        self.assertEqual(r.headers["content-length"], str(len(self.plano)))
        self.assertEqual(r.content, b"")

    def test_arquivo_em_claro_continua_tocando(self):
        bot.APP_DOWNLOADS_DIR = bot.Path(tempfile.mkdtemp(prefix="vybe-plano-"))
        nome = "plano-faixa.mp3"
        bot.Path(bot.APP_DOWNLOADS_DIR, nome).write_bytes(b"abc123")
        bot.Path(bot.APP_DOWNLOADS_DIR, "plano1.json").write_text(
            json.dumps({"id": "plano1", "arquivo": nome}))
        r = self.cliente.get("/audio/plano1")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b"abc123")

    def test_sem_cofre_nao_serve_nada(self):
        cofre._disponivel = False
        r = self.cliente.get(f"/audio/{self.VID}")
        self.assertEqual(r.status_code, 409)
        self.assertNotIn(self.plano[:32], r.content)
        self.assertIn(b"protegido", r.content)


if __name__ == "__main__":
    unittest.main()
