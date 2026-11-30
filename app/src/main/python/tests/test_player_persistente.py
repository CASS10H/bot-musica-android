"""1.9.1: fila e faixa atual sobrevivem a fechar o app, além de velocidade e soneca."""
from __future__ import annotations

import os
import tempfile
import time
import unittest

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-player-"))

import bot  # noqa: E402


def _usuario(nome: str) -> int:
    cur = bot.db.execute("INSERT INTO usuarios(nome, senha, sal, cfg, overlay, criado) VALUES(?,?,?,?,?,?)",
                         (nome, "hash", "sal", "{}", "{}", time.time()))
    bot.db.commit()
    return cur.lastrowid


def _linha(uid: int):
    return bot.db.execute("SELECT * FROM usuarios WHERE id=?", (uid,)).fetchone()


def _item(vid: str, titulo: str) -> dict:
    return {"id": vid, "titulo": titulo, "artista": "Artista", "duracao": 200,
            "por": "painel", "tid": "painel", "avatar": "", "pedido_em": time.time()}


class PlayerPersistenteTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.uid = _usuario(f"p{time.time_ns() % 10**9}")
        self.sessao = bot.Sessao(_linha(self.uid))
        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._orig_auth
        bot.db.execute("DELETE FROM estado_player WHERE uid=?", (self.uid,))
        bot.db.commit()

    def test_fila_e_faixa_voltam_na_proxima_sessao(self):
        self.sessao.fila = [_item("b", "Segunda"), _item("c", "Terceira")]
        self.sessao.atual = _item("a", "Primeira")
        self.sessao.tocando, self.sessao.pausado = True, False
        self.sessao.pos, self.sessao.pos_t, self.sessao.pos_dur = 42.0, time.time(), 200
        self.sessao.salvar_player(forcar=True)

        nova = bot.Sessao(_linha(self.uid))

        self.assertEqual([x["id"] for x in nova.fila], ["a", "b", "c"])
        self.assertEqual(nova._retomar_id, "a")
        self.assertEqual(nova._retomar_pos, 42.0)
        self.assertFalse(nova.pausado)
        self.assertIsNone(nova.atual, "a faixa retomada só toca quando o loop do player rodar")

    def test_faixa_pausada_volta_pausada(self):
        self.sessao.fila = []
        self.sessao.atual = _item("a", "Primeira")
        self.sessao.tocando, self.sessao.pausado = True, True
        self.sessao.salvar_player(forcar=True)

        nova = bot.Sessao(_linha(self.uid))

        self.assertTrue(nova.pausado)

    def test_faixa_que_ja_terminou_nao_volta(self):
        self.sessao.fila = [_item("b", "Segunda")]
        self.sessao.atual = _item("a", "Primeira")
        self.sessao.tocando, self.sessao.pausado = True, False
        self.sessao.pos, self.sessao.pos_t, self.sessao.pos_dur = 200.0, time.time(), 200
        self.sessao.salvar_player(forcar=True)

        nova = bot.Sessao(_linha(self.uid))

        self.assertEqual([x["id"] for x in nova.fila], ["b"])
        self.assertEqual(nova._retomar_id, "")
        self.assertEqual(nova._retomar_pos, 0.0)

    def test_mover_na_fila_reordena_e_persiste(self):
        self.sessao.fila = [_item("a", "A"), _item("b", "B"), _item("c", "C")]

        r = self.cliente.post("/api/fila/mover", json={"de": 2, "para": 0})

        self.assertEqual(r.status_code, 200)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["c", "a", "b"])
        salvo = bot.db.execute("SELECT fila FROM estado_player WHERE uid=?", (self.uid,)).fetchone()
        self.assertIn('"c"', salvo["fila"])
        self.assertLess(salvo["fila"].index('"c"'), salvo["fila"].index('"a"'))

    def test_mover_para_posicao_inexistente_nao_mexe_na_fila(self):
        self.sessao.fila = [_item("a", "A"), _item("b", "B")]

        r = self.cliente.post("/api/fila/mover", json={"de": 0, "para": 9})

        self.assertEqual(r.status_code, 400)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["a", "b"])

    def test_velocidade_fica_entre_meia_e_duas(self):
        self.assertEqual(self.cliente.post("/api/velocidade", json={"v": 1.5}).json()["velocidade"], 1.5)
        self.assertEqual(self.cliente.post("/api/velocidade", json={"v": 9}).json()["velocidade"], 2.0)
        self.assertEqual(self.cliente.post("/api/velocidade", json={"v": 0.1}).json()["velocidade"], 0.5)

        nova = bot.Sessao(_linha(self.uid))
        self.assertEqual(nova.velocidade, 0.5)

    def test_soneca_no_fim_da_faixa(self):
        self.assertEqual(self.cliente.post("/api/soneca", json={"min": -1}).json()["fim"], True)
        self.assertTrue(self.sessao.soneca_fim)
        self.assertEqual(self.sessao.soneca_ate, 0)

    def test_soneca_por_tempo_agenda_e_cancela(self):
        r = self.cliente.post("/api/soneca", json={"min": 15}).json()
        self.assertGreater(r["ate"], time.time() + 14 * 60)
        self.assertFalse(r["fim"])

        r = self.cliente.post("/api/soneca", json={"min": 0}).json()
        self.assertEqual((r["ate"], r["fim"]), (0, False))
        self.assertEqual(self.sessao.soneca_ate, 0)
        self.assertIsNone(self.sessao.t_soneca)

    def test_soneca_recusa_tempo_absurdo(self):
        self.assertEqual(self.cliente.post("/api/soneca", json={"min": 999}).status_code, 400)

    def test_tocar_com_player_parado_volta_a_andar_a_fila(self):
        self.sessao.fila = [_item("a", "A")]
        self.sessao.tocando = False
        self.sessao.acordar.clear()

        self.assertTrue(self.sessao.pausa())
        self.assertTrue(self.sessao.acordar.is_set())

    def test_pausar_com_fila_vazia_nao_finge_que_tocou(self):
        self.sessao.fila = []
        self.sessao.tocando = False

        self.assertFalse(self.sessao.pausa())

    def test_estado_traz_velocidade_posicao_e_soneca(self):
        self.sessao.fila = [_item("a", "A")]
        self.sessao.atual = _item("a", "A")
        self.sessao.tocando, self.sessao.pos_dur = True, 200
        self.sessao.pos, self.sessao.pos_t = 30.0, time.time()

        estado = self.cliente.get("/api/estado").json()

        self.assertEqual(estado["velocidade"], 1.0)
        self.assertGreaterEqual(estado["pos"], 30.0)
        self.assertEqual(estado["soneca"], {"ate": 0, "fim": False})
        self.assertIn("pos_seq", estado)


if __name__ == "__main__":
    unittest.main()
