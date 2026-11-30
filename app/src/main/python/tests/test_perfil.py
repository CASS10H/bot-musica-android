import sqlite3
import unittest

import perfil


def banco(*nomes):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("CREATE TABLE usuarios(id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT UNIQUE);")
    for nome in nomes:
        conn.execute("INSERT INTO usuarios(nome) VALUES(?)", (nome,))
    conn.commit()
    return conn


class NormalizarTests(unittest.TestCase):
    def test_tira_acento_espaco_e_maiuscula(self):
        self.assertEqual(perfil.normalizar("João Silva"), "joaosilva")
        self.assertEqual(perfil.normalizar("  CASSIO.TX  "), "cassio.tx")
        self.assertEqual(perfil.normalizar("dj_henri-01"), "dj_henri-01")

    def test_corta_em_20(self):
        self.assertEqual(perfil.normalizar("a" * 40), "a" * 20)

    def test_vazio(self):
        for valor in (None, "", "   ", "###", "!!!"):
            self.assertEqual(perfil.normalizar(valor), "", repr(valor))

    def test_numeros_e_simbolos(self):
        self.assertEqual(perfil.normalizar("Cássio 2.0!"), "cassio2.0")
        self.assertEqual(perfil.normalizar("áéí"), "aei")


class RenomearTests(unittest.TestCase):
    def test_grava_nome_normalizado(self):
        conn = banco("antigo")
        self.assertEqual(perfil.renomear(conn, 1, "Cassiotxhtx"), "cassiotxhtx")
        linha = conn.execute("SELECT nome FROM usuarios WHERE id=1").fetchone()
        self.assertEqual(linha["nome"], "cassiotxhtx")

    def test_recusa_nome_de_outro(self):
        conn = banco("eu", "outro")
        with self.assertRaises(perfil.NomeEmUso):
            perfil.renomear(conn, 1, "outro")
        self.assertEqual(conn.execute("SELECT nome FROM usuarios WHERE id=1").fetchone()["nome"], "eu")

    def test_aceita_o_proprio_nome(self):
        conn = banco("eu")
        self.assertEqual(perfil.renomear(conn, 1, "EU"), "eu")

    def test_recusa_nome_curto(self):
        conn = banco("eu")
        for valor in ("", " ", "a", "!", None):
            with self.assertRaises(perfil.NomeInvalido, msg=repr(valor)):
                perfil.renomear(conn, 1, valor)

    def test_nao_mexe_em_outros_perfis(self):
        conn = banco("eu", "outro")
        perfil.renomear(conn, 1, "novo")
        nomes = [r["nome"] for r in conn.execute("SELECT nome FROM usuarios ORDER BY id")]
        self.assertEqual(nomes, ["novo", "outro"])


if __name__ == "__main__":
    unittest.main()
