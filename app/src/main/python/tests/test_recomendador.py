import sqlite3
import unittest

import recomendador as rec

AGORA = 1_800_000_000.0
DIA = 86400.0


def banco():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("""
CREATE TABLE faixas(id TEXT PRIMARY KEY, titulo TEXT, artista TEXT, duracao INTEGER);
CREATE TABLE biblioteca(uid INTEGER, vid TEXT, tocadas INTEGER DEFAULT 0,
                        ultima REAL DEFAULT 0, favorita INTEGER DEFAULT 0,
                        PRIMARY KEY(uid, vid));
CREATE TABLE playlist_tracks_local(id TEXT PRIMARY KEY, playlist_id TEXT, uid INTEGER,
                        vid TEXT, titulo TEXT, artista TEXT);
""")
    rec.garantir_schema(conn)
    return conn


def faixa(conn, vid, titulo, artista, duracao=200):
    conn.execute("INSERT INTO faixas(id,titulo,artista,duracao) VALUES(?,?,?,?)",
                 (vid, titulo, artista, duracao))
    conn.execute("INSERT INTO biblioteca(uid,vid,tocadas,ultima,favorita) VALUES(1,?,0,0,0)",
                 (vid,))


def ouviu(conn, vid, tocadas=1, dias=0.0, favorita=0):
    conn.execute("UPDATE biblioteca SET tocadas=?, ultima=?, favorita=? WHERE uid=1 AND vid=?",
                 (tocadas, AGORA - dias * DIA, favorita, vid))


class Base(unittest.TestCase):
    def setUp(self):
        rec.invalida_cache()
        self.db = banco()

    def tearDown(self):
        self.db.close()

    def recomendar(self, **kw):
        kw.setdefault("agora", AGORA)
        return rec.recomendar(self.db, 1, **kw)


class TestBibliotecaVazia(Base):
    def test_sem_faixas_devolve_lista_vazia(self):
        self.assertEqual(rec.recomendar(self.db, 1, agora=AGORA), [])

    def test_cold_start_usa_popularidade(self):
        for i, (vid, pops) in enumerate([("a", 1), ("b", 9), ("c", 4)]):
            faixa(self.db, vid, f"Musica {i}", "Artista X")
            self.db.execute("UPDATE biblioteca SET tocadas=? WHERE uid=1 AND vid=?", (pops, vid))
        itens = self.recomendar()
        self.assertEqual([i["id"] for i in itens][0], "b")
        self.assertTrue(all(i["motivo"] for i in itens))

    def test_popularidade_de_outros_usuarios_conta(self):
        faixa(self.db, "a", "A", "X")
        faixa(self.db, "b", "B", "Y")
        self.db.execute("INSERT INTO biblioteca(uid,vid,tocadas,ultima) VALUES(2,'b',40,?)",
                        (AGORA,))
        itens = self.recomendar()
        self.assertEqual(itens[0]["id"], "b")
        self.assertEqual(itens[0]["motivo"], "Popular no VYBE")


class TestAfinidade(Base):
    def test_tocada_recentemente_vale_mais_que_antiga(self):
        faixa(self.db, "nova", "Nova", "A1")
        faixa(self.db, "velha", "Velha", "A2")
        ouviu(self.db, "nova", tocadas=4, dias=1)
        ouviu(self.db, "velha", tocadas=4, dias=120)
        itens = {i["id"]: i for i in self.recomendar()}
        self.assertGreater(itens["nova"]["score"], itens["velha"]["score"])

    def test_favorita_sobe(self):
        faixa(self.db, "a", "A", "Artista 1")
        faixa(self.db, "b", "B", "Artista 2")
        ouviu(self.db, "a", tocadas=2, dias=3)
        ouviu(self.db, "b", tocadas=2, dias=3, favorita=1)
        itens = {i["id"]: i for i in self.recomendar()}
        self.assertGreater(itens["b"]["score"], itens["a"]["score"])
        self.assertEqual(itens["b"]["motivo"], "Favorita sua")

    def test_pular_cedo_derruba_a_faixa(self):
        faixa(self.db, "ruim", "Ruim", "Artista 1")
        faixa(self.db, "boa", "Boa", "Artista 2")
        for _ in range(3):
            rec.registrar(self.db, 1, "ruim", "play", 1.0, ts=AGORA - 2 * DIA)
            rec.registrar(self.db, 1, "ruim", "pulou", 0.05, ts=AGORA - 2 * DIA)
            rec.registrar(self.db, 1, "boa", "play", 1.0, ts=AGORA - 2 * DIA)
            rec.registrar(self.db, 1, "boa", "fim", 0.98, ts=AGORA - 2 * DIA)
        itens = {i["id"]: i for i in self.recomendar()}
        self.assertGreater(itens["boa"]["score"], itens["ruim"]["score"])
        self.assertGreater(itens["ruim"]["sinais"]["afinidade"], 0.0,
                           "a afinidade bruta negativa é normalizada para 0..1")

    def test_artista_amado_puxa_faixa_nunca_ouvida(self):
        for i in range(3):
            faixa(self.db, f"dp{i}", f"Daft {i}", "Daft Punk")
            ouviu(self.db, f"dp{i}", tocadas=6, dias=2)
        faixa(self.db, "outro", "Outro", "Outro Artista")
        itens = self.recomendar()
        self.assertIn("dp0", [i["id"] for i in itens])
        self.assertTrue(any("Mais de" in i["motivo"] or "Você" in i["motivo"] for i in itens))


class TestSimilaridade(Base):
    def test_faixa_parecida_com_a_ultima_aparece_com_motivo(self):
        faixa(self.db, "tocada", "One More Time", "Daft Punk")
        faixa(self.db, "irma", "Aerodynamic", "Daft Punk")
        faixa(self.db, "alheia", "Bagunca", "Ze Qualquer")
        ouviu(self.db, "tocada", tocadas=3, dias=0.05)
        ouviu(self.db, "alheia", tocadas=1, dias=30)
        itens = {i["id"]: i for i in self.recomendar()}
        self.assertIn("irma", itens)
        self.assertGreater(itens["irma"]["sinais"]["similaridade"], 0.5)
        self.assertIn("Parecido com", itens["irma"]["motivo"])

    def test_playlist_em_comum_aumenta_similaridade(self):
        faixa(self.db, "a", "Alpha", "Zeta")
        faixa(self.db, "b", "Beta", "Omega")
        self.db.execute("INSERT INTO playlist_tracks_local(id,playlist_id,uid,vid) VALUES('1','p1',1,'a')")
        self.db.execute("INSERT INTO playlist_tracks_local(id,playlist_id,uid,vid) VALUES('2','p1',1,'b')")
        self.assertGreater(rec.similaridade({"titulo": "Alpha", "artista": "Zeta"},
                                           {"titulo": "Beta", "artista": "Omega"},
                                           {"p1"}, {"p1"}, False), 0.4)

    def test_mesma_sessao_aumenta_similaridade(self):
        faixa(self.db, "a", "Alpha", "Zeta")
        rec.registrar(self.db, 1, "a", "play", 1.0, ts=AGORA - 1800)
        rec.registrar(self.db, 1, "b", "play", 1.0, ts=AGORA - 1700)
        sessoes = rec._sessoes(self.db, 1, AGORA)
        self.assertIn("b", sessoes.get("a", set()))


class TestFiltrosEDiversidade(Base):
    def test_exclui_o_que_esta_na_fila_e_o_atual(self):
        for i in range(4):
            faixa(self.db, f"f{i}", f"F{i}", f"A{i}")
        itens = self.recomendar(excluir={"f0", "f1"})
        self.assertNotIn("f0", [i["id"] for i in itens])
        self.assertNotIn("f1", [i["id"] for i in itens])

    def test_nao_repete_o_que_acabou_de_tocar(self):
        for i in range(10):
            faixa(self.db, f"f{i}", f"F{i}", f"Artista {i}")
        ouviu(self.db, "f0", tocadas=5, dias=0.01)  # ~15 minutos atrás
        ids = [i["id"] for i in self.recomendar()]
        self.assertNotIn("f0", ids)

    def test_cota_por_artista(self):
        for i in range(6):
            faixa(self.db, f"x{i}", f"X{i}", "Mesmo Artista")
            ouviu(self.db, f"x{i}", tocadas=5, dias=3)
        for i in range(8):
            faixa(self.db, f"y{i}", f"Y{i}", f"Outro {i}")
        ids = [i["id"] for i in self.recomendar(limite=6)]
        self.assertEqual(len(ids), 6)
        self.assertLessEqual(sum(1 for i in ids if i.startswith("x")), rec.COTA_ARTISTA)

    def test_cota_cede_quando_a_biblioteca_tem_um_artista_so(self):
        for i in range(5):
            faixa(self.db, f"x{i}", f"X{i}", "Mesmo Artista")
        ids = [i["id"] for i in self.recomendar(limite=4)]
        self.assertEqual(len(ids), 4, "sem outras opções a lista precisa ser completada")

    def test_limite_e_respeitado(self):
        for i in range(20):
            faixa(self.db, f"f{i}", f"F{i}", f"A{i}")
        self.assertEqual(len(self.recomendar(limite=5)), 5)

    def test_limite_maior_que_biblioteca_devolve_tudo(self):
        faixa(self.db, "a", "A", "X")
        faixa(self.db, "b", "B", "Y")
        self.assertEqual(len(self.recomendar(limite=16)), 2)


class TestAutoplayECache(Base):
    def test_autoplay_devolve_o_topo(self):
        faixa(self.db, "a", "A", "X")
        faixa(self.db, "b", "B", "Y")
        ouviu(self.db, "b", tocadas=7, dias=1)
        topo = self.recomendar()[0]
        escolha = rec.escolher_autoplay(self.db, 1, excluir=())
        self.assertEqual(escolha["id"], topo["id"])

    def test_cache_expira_quando_entra_sinal_novo(self):
        faixa(self.db, "a", "A", "X")
        faixa(self.db, "b", "B", "Y")
        primeiro = {i["id"]: i["score"] for i in self.recomendar()}
        rec.registrar(self.db, 1, "a", "favor", 1.0, ts=AGORA)
        segundo = {i["id"]: i["score"] for i in self.recomendar()}
        self.assertGreater(segundo["a"], primeiro["a"])

    def test_cache_serve_o_mesmo_pedido(self):
        faixa(self.db, "a", "A", "X")
        um = self.recomendar()
        dois = self.recomendar()
        self.assertIs(um, dois, "sem sinal novo o resultado vem do cache")

    def test_evento_desconhecido_e_ignorado(self):
        faixa(self.db, "a", "A", "X")
        rec.registrar(self.db, 1, "a", "tipoestranho", 5.0, ts=AGORA)
        self.assertEqual(self.db.execute("SELECT COUNT(*) c FROM eventos").fetchone()["c"], 0)


class TestDecaimento(unittest.TestCase):
    def test_meia_vida(self):
        self.assertAlmostEqual(rec._decaimento(AGORA - 21 * DIA, AGORA), 0.5, places=6)
        self.assertAlmostEqual(rec._decaimento(AGORA - 42 * DIA, AGORA), 0.25, places=6)
        self.assertEqual(rec._decaimento(0, AGORA), 0.0)

    def test_normalizacao(self):
        self.assertEqual(rec._normalizar({"a": 10, "b": 5}), {"a": 1.0, "b": 0.5})
        self.assertEqual(rec._normalizar({"a": 0}), {"a": 0.0})


if __name__ == "__main__":
    unittest.main()
