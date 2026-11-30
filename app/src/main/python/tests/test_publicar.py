"""Anexos da release: só o que é Android, nunca o exe antigo de PC.

A release 1.8.5 pausou o build de PC; o publicador já anexou um `VYBE.exe` velho
por engano uma vez, então esse recorte fica travado por teste.
"""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[5]
PUBLICADOR = RAIZ / "ferramentas" / "publicar.py"
publicar = None
if PUBLICADOR.exists():
    _spec = importlib.util.spec_from_file_location("publicar", PUBLICADOR)
    publicar = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(publicar)


@unittest.skipIf(publicar is None, "publicar.py não está neste checkout")
class AnexosDaReleaseTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.pasta = Path(self.dir.name)
        for nome in ("VYBE-9.9.9.apk", "VYBE-9.9.9.apk.sha256", "versoes.json",
                     "VYBE-9.9.9-PC.zip", "VYBE-9.9.9-PC-exe.zip", "VYBE.exe",
                     "VYBE-9.9.8.apk", "VYBE-9.9.8-PC.zip"):
            (self.pasta / nome).write_bytes(b"x")
        self.manifesto = self.pasta / "versoes.json"

    def tearDown(self):
        self.dir.cleanup()

    def nomes(self, com_pc: bool) -> set[str]:
        arquivos = publicar.arquivos_da_release(self.pasta, "9.9.9", self.manifesto, com_pc)
        return {arquivo.name for arquivo in arquivos}

    def test_padrao_e_so_android(self):
        self.assertEqual(self.nomes(com_pc=False),
                         {"VYBE-9.9.9.apk", "VYBE-9.9.9.apk.sha256", "versoes.json"})

    def test_pc_so_com_pedido_e_sempre_da_versao_pedida(self):
        self.assertEqual(self.nomes(com_pc=True),
                         {"VYBE-9.9.9.apk", "VYBE-9.9.9.apk.sha256", "versoes.json",
                          "VYBE-9.9.9-PC.zip", "VYBE-9.9.9-PC-exe.zip"})

    def test_exe_solto_nunca_entra(self):
        for com_pc in (False, True):
            self.assertNotIn("VYBE.exe", self.nomes(com_pc))

    def test_pc_de_outra_versao_nunca_entra(self):
        for com_pc in (False, True):
            self.assertNotIn("VYBE-9.9.8-PC.zip", self.nomes(com_pc))


if __name__ == "__main__":
    unittest.main()
