"""Autoplay como rádio: a fila nunca fica vazia e a mistura é automática.

Nada aqui toca a rede: `arquivo_baixado_app` diz que tudo está disponível e as
descobertas são substituídas por um dublê. O que está sob teste é a montagem da
fila (folga, sem repetir, sem banido, com descoberta quando dá).
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import time
import unittest

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-autoplay-"))

import bot  # noqa: E402
import recomendador  # noqa: E402


def rodar(coro):
    return asyncio.run(coro)


def _usuario(nome: str, cfg: str = "{}") -> int:
    cur = bot.db.execute(
        "INSERT INTO usuarios(nome, senha, sal, cfg, overlay, criado) VALUES(?,?,?,?,?,?)",
        (nome, "hash", "sal", cfg, "{}", time.time()))
    bot.db.commit()
    return cur.lastrowid


def _faixa(vid: str, titulo: str, artista: str = "Artista", duracao: int = 180) -> None:
    bot.db.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao,arquivo,tamanho,usada) "
                   "VALUES(?,?,?,?,NULL,0,0)", (vid, titulo, artista, duracao))
    bot.db.commit()


def _biblioteca(uid: int, vid: str, tocadas: int = 1) -> None:
    bot.db.execute("INSERT OR REPLACE INTO biblioteca(uid,vid,tocadas,ultima,favorita) "
                   "VALUES(?,?,?,?,0)", (uid, vid, tocadas, time.time()))
    bot.db.commit()


class Base(unittest.TestCase):
    def setUp(self):
        recomendador.invalida_cache()
        self.uid = _usuario(f"a{time.time_ns() % 10**9}")
        self.sessao = bot.Sessao(bot.db.execute(
            "SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self._orig_disponivel = bot.arquivo_baixado_app
        self._orig_descobertas = bot._montar_descobertas
        self._orig_streaming = bot.STREAMING
        self._orig_so_biblioteca = bot.SO_BIBLIOTECA
        bot.arquivo_baixado_app = lambda vid: True
        bot.STREAMING = True
        bot.SO_BIBLIOTECA = False
        self.chamou_descobertas = 0

    def tearDown(self):
        bot.arquivo_baixado_app = self._orig_disponivel
        bot._montar_descobertas = self._orig_descobertas
        bot.STREAMING = self._orig_streaming
        bot.SO_BIBLIOTECA = self._orig_so_biblioteca
        recomendador.invalida_cache()

    def sem_descobertas(self):
        async def vazio(s, limite, modo=None):
            self.chamou_descobertas += 1
            return []
        bot._montar_descobertas = vazio

    def com_descobertas(self, ids):
        async def falso(s, limite, modo=None):
            self.chamou_descobertas += 1
            return [{"id": vid, "titulo": f"Externa {vid}", "artista": "Fora",
                     "duracao": 200, "motivo": "Mais de X", "score": 1.0} for vid in ids]
        bot._montar_descobertas = falso

    def biblioteca(self, quantidade=10, artista="Artista"):
        for i in range(quantidade):
            vid = f"au{i:04d}"
            _faixa(vid, f"Faixa {i}", f"{artista} {i}")
            _biblioteca(self.uid, vid, tocadas=2)
        return [f"au{i:04d}" for i in range(quantidade)]

    def enfileirar(self):
        return [x["id"] for x in self.sessao.fila]


class TestEnchimento(Base):
    def test_enche_ate_a_folga(self):
        self.biblioteca(10)
        self.sem_descobertas()
        entraram = rodar(self.sessao._encher_autoplay())
        self.assertEqual(entraram, bot.AUTOPLAY_FOLGA)
        self.assertEqual(len(self.sessao.fila), bot.AUTOPLAY_FOLGA)
        self.assertTrue(all(x["por"] == "autoplay" for x in self.sessao.fila))
        self.assertTrue(all(x["tid"] == "autoplay" for x in self.sessao.fila))

    def test_nao_passa_da_folga(self):
        self.biblioteca(10)
        self.sem_descobertas()
        rodar(self.sessao._encher_autoplay())
        self.assertEqual(rodar(self.sessao._encher_autoplay()), 0)
        self.assertEqual(len(self.sessao.fila), bot.AUTOPLAY_FOLGA)

    def test_nao_repete_o_que_ja_esta_na_fila(self):
        self.biblioteca(10)
        self.sem_descobertas()
        rodar(self.sessao._encher_autoplay())
        ids = self.enfileirar()
        self.assertEqual(len(ids), len(set(ids)))

    def test_nao_repete_a_faixa_atual(self):
        ids = self.biblioteca(4)
        self.sessao.atual = {"id": ids[0], "titulo": "Faixa 0", "artista": "Artista 0"}
        self.sem_descobertas()
        rodar(self.sessao._encher_autoplay())
        self.assertNotIn(ids[0], self.enfileirar())

    def test_autoplay_desligado_nao_enche(self):
        self.biblioteca(10)
        self.sessao.autoplay = False
        self.assertEqual(rodar(self.sessao._encher_autoplay()), 0)
        self.assertEqual(self.sessao.fila, [])

    def test_biblioteca_vazia_nao_quebra(self):
        self.sem_descobertas()
        self.assertEqual(rodar(self.sessao._encher_autoplay()), 0)
        self.assertEqual(self.sessao.fila, [])

    def test_biblioteca_menor_que_a_folga_completa_o_que_da(self):
        self.biblioteca(2)
        self.sem_descobertas()
        rodar(self.sessao._encher_autoplay())
        self.assertEqual(len(self.sessao.fila), 2)


class TestBanidos(Base):
    def test_artista_banido_nao_entra(self):
        self.biblioteca(6, artista="Chata")
        recomendador.banir_artista(bot.db, self.uid, "Chata 0")
        recomendador.banir_artista(bot.db, self.uid, "Chata 1")
        recomendador.banir_artista(bot.db, self.uid, "Chata 2")
        recomendador.banir_artista(bot.db, self.uid, "Chata 3")
        recomendador.banir_artista(bot.db, self.uid, "Chata 4")
        recomendador.banir_artista(bot.db, self.uid, "Chata 5")
        self.sem_descobertas()
        rodar(self.sessao._encher_autoplay())
        self.assertEqual(self.sessao.fila, [], "só havia artistas banidos")

    def test_banido_no_meio_da_biblioteca_fica_de_fora(self):
        self.biblioteca(8, artista="Artista")
        for i in (0, 1, 2):
            recomendador.banir_artista(bot.db, self.uid, f"Artista {i}")
        self.sem_descobertas()
        rodar(self.sessao._encher_autoplay())
        artistas = {x["artista"] for x in self.sessao.fila}
        self.assertFalse(artistas & {"Artista 0", "Artista 1", "Artista 2"})


class TestDescobertas(Base):
    def test_offline_nao_busca_descobertas(self):
        self.biblioteca(10)
        self.com_descobertas(["yt0001", "yt0002"])
        self.sessao.offline_mode = True
        rodar(self.sessao._encher_autoplay())
        self.assertEqual(self.chamou_descobertas, 0)
        self.assertEqual(len(self.sessao.fila), bot.AUTOPLAY_FOLGA)

    def test_descobertas_desligadas_nas_preferencias(self):
        self.biblioteca(10)
        self.com_descobertas(["yt0001"])
        recomendador.salvar_preferencias(bot.db, self.uid, {"incluir_descobertas": "0"})
        rodar(self.sessao._encher_autoplay())
        self.assertEqual(self.chamou_descobertas, 0)

    def test_mistura_descoberta_quando_pode_tocar_de_fora(self):
        self.biblioteca(10)
        self.com_descobertas(["yt0001", "yt0002", "yt0003"])
        rodar(self.sessao._encher_autoplay())
        ids = self.enfileirar()
        self.assertIn("yt0001", ids)
        self.assertGreater(self.chamou_descobertas, 0)

    def test_descoberta_nao_duplica_o_que_ja_esta_na_fila(self):
        self.biblioteca(10)
        self.sessao.fila = [{"id": "yt0001", "titulo": "x", "artista": "y", "duracao": 1,
                             "por": "painel", "tid": "", "avatar": "", "pedido_em": 0}]
        self.com_descobertas(["yt0001"])
        rodar(self.sessao._encher_autoplay())
        ids = self.enfileirar()
        self.assertEqual(ids.count("yt0001"), 1)

    def test_falha_do_catalogo_cai_na_biblioteca(self):
        self.biblioteca(10)

        async def explode(s, limite, modo=None):
            raise RuntimeError("sem rede")

        bot._montar_descobertas = explode
        # _descobertas_autoplay engole a exceção; o enchimento segue pela biblioteca
        self.sessao._descobertas_autoplay = lambda quantidade: _vazio()
        rodar(self.sessao._encher_autoplay())
        self.assertEqual(len(self.sessao.fila), bot.AUTOPLAY_FOLGA)


class TestLoop(Base):
    def test_loop_nao_fica_em_silencio(self):
        self.biblioteca(10)
        self.sem_descobertas()
        vistas = []
        original = self.sessao._encher_autoplay

        async def espia(*args, **kw):
            resultado = await original(*args, **kw)
            vistas.append(len(self.sessao.fila))
            return resultado

        self.sessao._encher_autoplay = espia

        async def trava(vid):
            await asyncio.Event().wait()      # segura o player na primeira faixa

        original_arquivo = bot.garantir_arquivo
        bot.garantir_arquivo = trava

        async def cenario():
            tarefa = asyncio.create_task(self.sessao.loop_player())
            for _ in range(50):
                await asyncio.sleep(0.01)
                if vistas:
                    break
            tarefa.cancel()
            try:
                await tarefa
            except asyncio.CancelledError:
                pass

        try:
            rodar(cenario())
        finally:
            bot.garantir_arquivo = original_arquivo
        self.assertTrue(vistas, "o laço precisa encher a fila")
        self.assertGreaterEqual(max(vistas), bot.AUTOPLAY_FOLGA)


class TestApi(Base):
    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient

        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._orig_auth
        super().tearDown()

    def test_liga_e_desliga(self):
        self.assertEqual(self.cliente.post("/api/autoplay", json={"on": False}).status_code, 200)
        self.assertFalse(self.sessao.autoplay)
        self.cliente.post("/api/autoplay", json={"on": True})
        self.assertTrue(self.sessao.autoplay)

    def test_estado_nao_expoe_escolha_de_fonte(self):
        estado = self.sessao.estado()
        self.assertIn("autoplay", estado)
        self.assertNotIn("autoplay_fonte", estado)


async def _vazio():
    return []


if __name__ == "__main__":
    unittest.main()
