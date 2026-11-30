import base64
import json
import os
import tempfile
import unittest
from pathlib import Path

import cofre


class FaixaTests(unittest.TestCase):
    def test_intervalos_validos(self):
        self.assertEqual(cofre.faixa("bytes=0-99", 1000), (0, 99))
        self.assertEqual(cofre.faixa("bytes=500-", 1000), (500, 999))
        self.assertEqual(cofre.faixa("bytes=-100", 1000), (900, 999))
        self.assertEqual(cofre.faixa("bytes=900-5000", 1000), (900, 999))
        self.assertEqual(cofre.faixa("Bytes=0-0", 1000), (0, 0))

    def test_pedidos_recusados(self):
        for valor in ("", None, "itens=0-1", "bytes=", "bytes=abc-def", "bytes=2000-",
                      "bytes=0-10,20-30", "bytes=-", "bytes=-0", "bytes=10-5"):
            self.assertIsNone(cofre.faixa(valor, 1000), valor)
        self.assertIsNone(cofre.faixa("bytes=0-10", 0))


class IvTests(unittest.TestCase):
    def test_contador_soma_sem_mexer_no_nonce(self):
        iv = bytes(range(8)) + bytes(8)
        novo = cofre.iv_deslocado(iv, 0)
        self.assertEqual(novo, iv)
        self.assertEqual(cofre.iv_deslocado(iv, 1)[:8], iv[:8])
        self.assertEqual(int.from_bytes(cofre.iv_deslocado(iv, 1)[8:], "big"), 1)
        self.assertEqual(int.from_bytes(cofre.iv_deslocado(iv, 4096)[8:], "big"), 4096)

    def test_bloco_negativo_e_estouro(self):
        with self.assertRaises(ValueError):
            cofre.iv_deslocado(bytes(16), -1)
        with self.assertRaises(ValueError):
            cofre.iv_deslocado(b"\x00" * 8 + b"\xff" * 8, 1)


class _CifraFalsa:
    """Keystream determinístico (depende só da posição absoluta no arquivo)."""

    def __init__(self, inicio_bloco):
        self.pos = inicio_bloco * 16

    def update(self, dados):
        saida = bytearray(len(dados))
        for i, b in enumerate(dados):
            saida[i] = b ^ ((self.pos + i) // 16 % 251)
        self.pos += len(dados)
        return bytes(saida)


class LeituraTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.arquivo = Path(self.dir.name) / "faixa.mp3.enc"
        self.plano = bytes((i * 37) % 256 for i in range(5000))
        self.arquivo.write_bytes(self.plano)
        self.iv = base64.b64encode(os.urandom(8) + b"\x00" * 8).decode()
        self._orig = cofre._decifrador
        self._disp = cofre._disponivel
        cofre._disponivel = True
        cofre._decifrador = lambda iv, bloco: _CifraFalsa(bloco)

    def tearDown(self):
        cofre._decifrador = self._orig
        cofre._disponivel = self._disp
        self.dir.cleanup()

    @staticmethod
    def _claro(dados, posicao):
        """O que o cofre deve devolver para `dados` que começam em `posicao` no arquivo."""
        return bytes(b ^ ((posicao + i) // 16 % 251) for i, b in enumerate(dados))

    def test_le_arquivo_inteiro(self):
        self.assertEqual(b"".join(cofre.ler(self.arquivo, self.iv)), self._claro(self.plano, 0))

    def test_pedacos_concatenam_igual_ao_arquivo(self):
        for pedaco in (1, 7, 16, 999, 64 * 1024):
            obtido = b"".join(cofre.ler(self.arquivo, self.iv, 0, None, pedaco))
            self.assertEqual(obtido, self._claro(self.plano, 0), pedaco)

    def test_range_comeca_no_meio(self):
        for inicio, quantidade in ((1, 100), (15, 2), (16, 16), (17, 33), (4990, 10), (5000, 10)):
            obtido = b"".join(cofre.ler(self.arquivo, self.iv, inicio, quantidade))
            self.assertEqual(obtido, self._claro(self.plano[inicio:inicio + quantidade], inicio),
                             (inicio, quantidade))

    def test_iv_invalido(self):
        with self.assertRaises(ValueError):
            list(cofre.ler(self.arquivo, base64.b64encode(b"curto").decode()))
        with self.assertRaises(ValueError):
            list(cofre.ler(self.arquivo, "não é base64"))

    def test_sem_cofre_nao_inventa_audio(self):
        cofre._disponivel = False
        with self.assertRaises(cofre.CofreIndisponivel):
            list(cofre.ler(self.arquivo, self.iv))


class MigracaoTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.pasta = Path(self.dir.name)
        self._orig = cofre.cifrar_arquivo
        self._disp = cofre._disponivel

    def tearDown(self):
        cofre.cifrar_arquivo = self._orig
        cofre._disponivel = self._disp
        self.dir.cleanup()

    def _download(self, vid, conteudo=b"audio"):
        (self.pasta / f"{vid}-faixa.mp3").write_bytes(conteudo)
        (self.pasta / f"{vid}.json").write_text(json.dumps({"id": vid, "arquivo": f"{vid}-faixa.mp3"}))

    def test_cifra_downloads_antigos(self):
        self._download("abc123")
        cofre._disponivel = True
        cofre.cifrar_arquivo = lambda origem, destino=None: (
            Path(destino).write_bytes(b"cifrado"), base64.b64encode(bytes(16)).decode())[1]
        self.assertEqual(cofre.migrar(self.pasta), 1)
        dados = json.loads((self.pasta / "abc123.json").read_text())
        self.assertEqual(dados["cifrado"], cofre.MARCA)
        self.assertEqual(dados["arquivo"], "abc123-faixa.mp3.enc")
        self.assertFalse((self.pasta / "abc123-faixa.mp3").exists())

    def test_nao_repete_o_que_ja_esta_protegido(self):
        cofre._disponivel = True
        (self.pasta / "abc123-faixa.mp3.enc").write_bytes(b"cifrado")
        (self.pasta / "abc123.json").write_text(json.dumps(
            {"id": "abc123", "arquivo": "abc123-faixa.mp3.enc", "cifrado": cofre.MARCA, "iv": "AAAA"}))
        cofre.cifrar_arquivo = lambda *a, **k: self.fail("não deveria cifrar de novo")
        self.assertEqual(cofre.migrar(self.pasta), 0)

    def test_sem_cofre_nao_mexe_em_nada(self):
        self._download("abc123")
        cofre._disponivel = False
        cofre.cifrar_arquivo = lambda *a, **k: self.fail("não deveria cifrar")
        self.assertEqual(cofre.migrar(self.pasta), 0)
        self.assertTrue((self.pasta / "abc123-faixa.mp3").exists())


if __name__ == "__main__":
    unittest.main()
