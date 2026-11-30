import sqlite3
import unittest

import catalogo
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


def faixa(conn, vid, titulo, artista, tocadas=0, dias=2.0, favorita=0):
    conn.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao) VALUES(?,?,?,200)",
                 (vid, titulo, artista))
    conn.execute("INSERT OR REPLACE INTO biblioteca(uid,vid,tocadas,ultima,favorita) VALUES(1,?,?,?,?)",
                 (vid, tocadas, AGORA - dias * DIA, favorita))


def cand(titulo, artista, origem="relacionado", via="Daft Punk", popularidade=500_000):
    return {"titulo": titulo, "artista": artista, "duracao": 200, "capa": "",
            "popularidade": popularidade, "origem": origem, "via": via}


class Base(unittest.TestCase):
    def setUp(self):
        self.db = banco()
        for vid, titulo in (("d1", "One More Time"), ("d2", "Aerodynamic"), ("d3", "Digital Love")):
            faixa(self.db, vid, titulo, "Daft Punk", tocadas=6)

    def tearDown(self):
        self.db.close()

    def ranquear(self, candidatos, **kw):
        kw.setdefault("agora", AGORA)
        return rec.descobertas(self.db, 1, candidatos, **kw)


class TestFiltros(Base):
    def test_descarta_o_que_ja_esta_na_biblioteca(self):
        itens = self.ranquear([cand("One More Time", "Daft Punk", origem="artista", via="Daft Punk"),
                               cand("Nova Faixa", "Daft Punk", origem="artista", via="Daft Punk")])
        self.assertEqual([i["titulo"] for i in itens], ["Nova Faixa"])

    def test_descarta_duplicados(self):
        itens = self.ranquear([cand("Faixa Repetida", "Justice"),
                               cand("faixa repetida", "JUSTICE")])
        self.assertEqual(len(itens), 1)

    def test_descarta_versoes_da_mesma_faixa(self):
        itens = self.ranquear([cand("Get Lucky (feat. Pharrell Williams)", "Daft Punk",
                                    origem="artista", via="Daft Punk"),
                               cand("Get Lucky - Radio Edit", "Daft Punk",
                                    origem="artista", via="Daft Punk")])
        self.assertEqual(len(itens), 1)

    def test_versao_de_faixa_da_biblioteca_tambem_e_descartada(self):
        itens = self.ranquear([cand("One More Time (Remastered 2021)", "Daft Punk"),
                               cand("Outra Qualquer", "Justice")])
        self.assertEqual([i["titulo"] for i in itens], ["Outra Qualquer"])

    def so_metadados(self, vid, titulo, artista):
        """Faixa só no catálogo (nunca esteve na biblioteca) — o alvo das descobertas."""
        self.db.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao) VALUES(?,?,?,200)",
                        (vid, titulo, artista))

    def test_descarta_o_que_foi_pulado_cedo(self):
        self.so_metadados("chata", "Faixa Chata", "Justice")
        rec.registrar(self.db, 1, "chata", "pulou", 0.9, ts=AGORA - 3 * DIA)
        itens = self.ranquear([cand("Faixa Chata", "Justice"), cand("Faixa Boa", "Justice")])
        self.assertEqual([i["titulo"] for i in itens], ["Faixa Boa"])

    def test_pulo_leve_nao_exclui(self):
        self.so_metadados("quase", "Quase Gostei", "Justice")
        rec.registrar(self.db, 1, "quase", "pulou", 0.1, ts=AGORA - 3 * DIA)
        self.assertEqual(len(self.ranquear([cand("Quase Gostei", "Justice")])), 1)

    def test_pulo_antigo_nao_exclui(self):
        self.so_metadados("velha", "Faixa Velha", "Justice")
        rec.registrar(self.db, 1, "velha", "pulou", 0.9, ts=AGORA - 120 * DIA)
        self.assertEqual(len(self.ranquear([cand("Faixa Velha", "Justice")])), 1)

    def test_sem_candidatos_devolve_vazio(self):
        self.assertEqual(self.ranquear([]), [])


class TestNotasEMotivos(Base):
    def test_artista_que_voce_ama_vem_antes(self):
        itens = self.ranquear([
            cand("Desconhecida", "Artista Aleatorio", popularidade=900_000),
            cand("Inedita", "Daft Punk", origem="artista", via="Daft Punk"),
        ])
        self.assertEqual(itens[0]["artista"], "Daft Punk")
        self.assertEqual(itens[0]["motivo"], "Mais de Daft Punk")

    def test_relacionado_explica_o_porque(self):
        itens = self.ranquear([cand("D.A.N.C.E.", "Justice", via="Daft Punk")])
        self.assertEqual(itens[0]["motivo"], "Porque você ouve Daft Punk")

    def test_artista_novo_ganha_rotulo_de_novo(self):
        itens = self.ranquear([cand("Inedita", "Daft Punk", origem="artista", via="Daft Punk"),
                               cand("Primeira", "Kavinsky")])
        motivos = {i["artista"]: i["motivo"] for i in itens}
        self.assertEqual(motivos["Kavinsky"], "Porque você ouve Daft Punk")

    def test_origem_popular_para_biblioteca_sem_historico(self):
        itens = self.ranquear([cand("Hit", "Qualquer Um", origem="popular", via="Qualquer Um")])
        self.assertEqual(itens[0]["motivo"], "Popular no VYBE")

    def test_saturacao_derruba_o_mesmo_artista(self):
        for i in range(5):          # artista já bem presente na biblioteca
            faixa(self.db, f"x{i}", f"Extra {i}", "Muito Ouvido", tocadas=4)
        itens = self.ranquear([
            cand("Mais Uma", "Muito Ouvido", origem="artista", via="Muito Ouvido"),
            cand("Novidade", "Kavinsky"),
        ])
        self.assertEqual(itens[0]["artista"], "Kavinsky")

    def test_popularidade_desempata_quando_o_resto_e_igual(self):
        itens = self.ranquear([cand("Menos Ouvida", "Justice", popularidade=0),
                               cand("Mais Ouvida", "Justice", popularidade=900_000)])
        self.assertEqual(itens[0]["titulo"], "Mais Ouvida")


class TestDiversidade(Base):
    def test_cota_por_artista(self):
        candidatos = [cand(f"Faixa {i}", "Justice") for i in range(6)]
        candidatos += [cand("Outra A", "Kavinsky"), cand("Outra B", "SebastiAn")]
        itens = self.ranquear(candidatos, limite=4)
        self.assertLessEqual(sum(1 for i in itens if i["artista"] == "Justice"), rec.COTA_ARTISTA)
        self.assertEqual(len(itens), 4)


class TestPerfil(unittest.TestCase):
    def setUp(self):
        self.db = banco()

    def tearDown(self):
        self.db.close()

    def test_perfil_ordena_por_afinidade_e_usa_nome_original(self):
        faixa(self.db, "a", "A1", "Daft Punk", tocadas=9)
        faixa(self.db, "b", "B1", "Daft Punk", tocadas=8)
        faixa(self.db, "c", "C1", "The Weeknd", tocadas=1, dias=60)
        perfil = rec.perfil_artistas(self.db, 1, 3, agora=AGORA)
        self.assertEqual(perfil[0][0], "Daft Punk")
        self.assertGreater(perfil[0][1], perfil[-1][1])

    def test_perfil_vazio_sem_biblioteca(self):
        self.assertEqual(rec.perfil_artistas(self.db, 1, 3, agora=AGORA), [])

    def test_contagem_por_artista(self):
        faixa(self.db, "a", "A", "Daft Punk")
        faixa(self.db, "b", "B", "Daft Punk feat. Pharrell")
        self.assertEqual(rec.artistas_da_biblioteca(self.db, 1).get("daft punk"), 2)


class TestCatalogoTrack(unittest.TestCase):
    def test_mapeia_faixa_do_deezer(self):
        item = {"id": 3135556, "title": "One More Time", "duration": 320, "rank": 900000,
                "artist": {"id": 27, "name": "Daft Punk"},
                "album": {"cover_medium": "https://cdn-images.deezer.com/x.jpg"}}
        faixa = catalogo._faixa_track(item)
        self.assertEqual(faixa["titulo"], "One More Time")
        self.assertEqual(faixa["artista"], "Daft Punk")
        self.assertEqual(faixa["duracao"], 320)
        self.assertEqual(faixa["popularidade"], 900000)
        self.assertEqual(faixa["artista_id"], "27")
        self.assertTrue(faixa["capa"].startswith("https://"))

    def test_ignora_item_invalido(self):
        self.assertIsNone(catalogo._faixa_track({"title": "", "artist": {"name": "X"}}))
        self.assertIsNone(catalogo._faixa_track(None))


if __name__ == "__main__":
    unittest.main()
