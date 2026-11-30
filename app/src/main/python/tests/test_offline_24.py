"""2.4: busca que sobrevive sem rede e painel de pendências de sincronização."""
from __future__ import annotations

import os
import tempfile
import time
import unittest

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-offline24-"))

import bot  # noqa: E402


def _faixa(vid, titulo, artista="Ana", duracao=180):
    bot.db.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao,arquivo,tamanho,usada) "
                   "VALUES(?,?,?,?,NULL,0,0)", (vid, titulo, artista, duracao))
    bot.db.commit()


def _na_biblioteca(uid, vid, tocadas=1):
    bot.db.execute("INSERT OR REPLACE INTO biblioteca(uid,vid,tocadas,ultima,favorita) VALUES(?,?,?,?,0)",
                   (uid, vid, tocadas, time.time()))
    bot.db.commit()


class _Base(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        cur = bot.db.execute("INSERT INTO usuarios(nome,senha,sal,cfg,overlay,criado) VALUES(?,?,?,?,?,?)",
                             (f"o{time.time_ns() % 10**9}", "h", "s", "{}", "{}", time.time()))
        bot.db.commit()
        self.uid = cur.lastrowid
        self.sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._orig_auth


class BuscaLocalTests(_Base):
    def test_sem_rede_devolve_a_biblioteca(self):
        _faixa("loc1", "Chuva de Verão", "Bia")
        _faixa("loc2", "Outra Coisa", "Bia")
        _na_biblioteca(self.uid, "loc1")
        self._orig = bot.buscar_auto

        async def sem_rede(*_a, **_k):
            raise RuntimeError("sem rede")

        bot.buscar_auto = sem_rede
        try:
            resposta = self.cliente.post("/api/buscar", json={"q": "chuva"})
        finally:
            bot.buscar_auto = self._orig

        self.assertEqual(resposta.status_code, 200, resposta.text)
        achados = resposta.json()
        self.assertEqual([x["id"] for x in achados], ["loc1"])
        self.assertEqual(achados[0]["origem"], "biblioteca")

    def test_local_nao_chama_a_rede(self):
        _faixa("loc3", "Só Minha", "Caio")
        _na_biblioteca(self.uid, "loc3")
        chamou = []

        async def espiao(*_a, **_k):
            chamou.append(1)
            return []

        self._orig = bot.buscar_auto
        bot.buscar_auto = espiao
        try:
            achados = self.cliente.post("/api/buscar", json={"q": "minha", "local": 1}).json()
        finally:
            bot.buscar_auto = self._orig

        self.assertEqual(chamou, [])
        self.assertEqual([x["id"] for x in achados], ["loc3"])

    def test_busca_local_ignora_faixa_de_outra_pessoa(self):
        outro = bot.db.execute("INSERT INTO usuarios(nome,senha,sal,cfg,overlay,criado) VALUES(?,?,?,?,?,?)",
                              (f"x{time.time_ns() % 10**9}", "h", "s", "{}", "{}", time.time()))
        bot.db.commit()
        _faixa("loc4", "Do Outro", "Duda")
        _na_biblioteca(outro.lastrowid, "loc4")

        achados = self.cliente.post("/api/buscar", json={"q": "outro", "local": 1}).json()

        self.assertEqual(achados, [])

    def test_termo_curto_nao_busca(self):
        self.assertEqual(self.cliente.post("/api/buscar", json={"q": "a", "local": 1}).json(), [])


class StatusOfflineTests(_Base):
    def test_conta_pendentes_e_baixadas(self):
        bot.db.execute("INSERT INTO favorite_changes(uid,vid,is_favorite) VALUES(?,?,1)", (self.uid, "p1"))
        bot.db.execute("INSERT INTO favorite_changes(uid,vid,is_favorite) VALUES(?,?,0)", (self.uid, "p2"))
        bot.db.execute("INSERT INTO playlist_deletions(uid,playlist_id) VALUES(?,?)", (self.uid, "pl-x"))
        bot.db.commit()

        dados = self.cliente.get("/api/offline/status").json()

        self.assertTrue(dados["ok"])
        self.assertEqual(dados["pendentes"], {"favoritos": 2, "playlists": 1, "faixas_playlist": 0})
        self.assertEqual(dados["total_pendente"], 3)
        self.assertFalse(dados["conta"])
        bot.db.execute("DELETE FROM favorite_changes WHERE uid=?", (self.uid,))
        bot.db.execute("DELETE FROM playlist_deletions WHERE uid=?", (self.uid,))
        bot.db.commit()

    def test_sem_pendencias_zera_o_total(self):
        dados = self.cliente.get("/api/offline/status").json()

        self.assertEqual(dados["total_pendente"], 0)
        self.assertIsInstance(dados["baixadas"], int)

    def test_modo_offline_aparece_no_status(self):
        self.sessao.offline_mode = True
        try:
            self.assertTrue(self.cliente.get("/api/offline/status").json()["modo_offline"])
        finally:
            self.sessao.offline_mode = False


if __name__ == "__main__":
    unittest.main()
