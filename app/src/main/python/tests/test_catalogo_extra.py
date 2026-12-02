"""Catálogo v2: chart por gênero, álbuns, faixas de álbum, gêneros do artista e cache.

Nada aqui toca a rede: `catalogo._get` é trocado por um dublê que responde por caminho.
O que está sob teste é o mapeamento, a validação de id e o cache em memória.
"""
from __future__ import annotations

import asyncio
import unittest

import catalogo


def rodar(coro):
    return asyncio.run(coro)


class Base(unittest.TestCase):
    def setUp(self):
        catalogo.limpar_cache()
        self.original = catalogo._get
        self.chamadas = []

    def tearDown(self):
        catalogo._get = self.original
        catalogo.limpar_cache()

    def dublar(self, respostas):
        async def falso(caminho, **params):
            self.chamadas.append((caminho, params))
            for prefixo, resposta in respostas.items():
                if caminho.startswith(prefixo):
                    return resposta(caminho, params) if callable(resposta) else resposta
            raise AssertionError(f"caminho inesperado: {caminho}")

        catalogo._get = falso


class TestGenero(Base):
    def test_mapeia_o_chart(self):
        self.dublar({"/chart/132/tracks": {"data": [
            {"title": "Faixa", "duration": 200, "rank": 500000,
             "artist": {"id": 1, "name": "Banda"}, "album": {"cover_medium": "https://x/1.jpg"}},
        ]}})
        faixas = rodar(catalogo.faixas_por_genero("132", 10))
        self.assertEqual(faixas[0]["titulo"], "Faixa")
        self.assertEqual(faixas[0]["artista"], "Banda")
        self.assertEqual(faixas[0]["popularidade"], 500000)

    def test_id_invalido_nao_chama_a_rede(self):
        self.dublar({})
        self.assertEqual(rodar(catalogo.faixas_por_genero("abc", 10)), [])
        self.assertEqual(self.chamadas, [])

    def test_cache_evita_segunda_chamada(self):
        self.dublar({"/chart/132/tracks": {"data": [
            {"title": "Faixa", "duration": 200, "rank": 1,
             "artist": {"id": 1, "name": "Banda"}}]}})
        rodar(catalogo.faixas_por_genero("132", 10))
        rodar(catalogo.faixas_por_genero("132", 10))
        self.assertEqual(len(self.chamadas), 1)


class TestAlbuns(Base):
    def test_lista_albuns_do_artista(self):
        self.dublar({
            "/search/artist": {"data": [{"id": 27, "name": "Daft Punk"}]},
            "/artist/27/albums": {"data": [
                {"id": 100, "title": "Discovery", "release_date": "2001-03-12",
                 "cover_medium": "https://x/a.jpg"},
                {"id": "invalido", "title": "Ruim"},
            ]},
        })
        albuns = rodar(catalogo.albuns_do_artista("Daft Punk", 5))
        self.assertEqual([a["id"] for a in albuns], ["100"])
        self.assertEqual(albuns[0]["ano"], 2001)

    def test_artista_desconhecido_devolve_vazio(self):
        self.dublar({"/search/artist": {"data": []}})
        self.assertEqual(rodar(catalogo.albuns_do_artista("Ninguem", 5)), [])

    def test_faixas_do_album_trazem_o_nome_do_album(self):
        self.dublar({"/album/100/tracks": {"data": [
            {"title": "One More Time", "duration": 320, "rank": 900000,
             "artist": {"id": 27, "name": "Daft Punk"},
             "album": {"title": "Discovery", "cover_medium": "https://x/a.jpg"}},
        ]}})
        faixas = rodar(catalogo.faixas_do_album("100", 10))
        self.assertEqual(faixas[0]["album"], "Discovery")
        self.assertEqual(faixas[0]["duracao"], 320)

    def test_album_invalido_nao_chama_a_rede(self):
        self.dublar({})
        self.assertEqual(rodar(catalogo.faixas_do_album("../etc", 10)), [])
        self.assertEqual(self.chamadas, [])


class TestGenerosDoArtista(Base):
    def test_le_os_generos_do_primeiro_album(self):
        self.dublar({
            "/search/artist": {"data": [{"id": 27, "name": "Daft Punk"}]},
            "/artist/27/albums": {"data": [{"id": 100, "title": "Discovery"}]},
            "/album/100": {"genres": {"data": [{"id": 132, "name": "Electronic"}]}},
        })
        generos = rodar(catalogo.generos_do_artista("Daft Punk"))
        self.assertEqual(generos[0]["nome"], "Electronic")
        self.assertEqual(generos[0]["id"], "132")

    def test_generos_do_album_como_lista(self):
        self.dublar({
            "/search/artist": {"data": [{"id": 27, "name": "Daft Punk"}]},
            "/artist/27/albums": {"data": [{"id": 100, "title": "Discovery"}]},
            "/album/100": {"genres": [{"id": 152, "name": "Rock"}]},
        })
        generos = rodar(catalogo.generos_do_artista("Daft Punk"))
        self.assertEqual(generos[0]["nome"], "Rock")

    def test_sem_genero_devolve_vazio(self):
        self.dublar({
            "/search/artist": {"data": [{"id": 27, "name": "Daft Punk"}]},
            "/artist/27/albums": {"data": [{"id": 100, "title": "Discovery"}]},
            "/album/100": {},
        })
        self.assertEqual(rodar(catalogo.generos_do_artista("Daft Punk")), [])


if __name__ == "__main__":
    unittest.main()
