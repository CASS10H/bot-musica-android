"""2.2: exportar/excluir conta (LGPD), gostei/não gostei, rádio e estatísticas.

Nada aqui toca a rede: a exclusão remota fica em "não vinculada" quando a sessão
não tem token do Supabase.
"""
from __future__ import annotations

import os
import tempfile
import time
import unittest

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-conta22-"))

import bot  # noqa: E402
import recomendador  # noqa: E402


def _usuario(nome: str, cfg: str = "{}") -> int:
    cur = bot.db.execute("INSERT INTO usuarios(nome, senha, sal, cfg, overlay, criado) VALUES(?,?,?,?,?,?)",
                         (nome, "hash", "sal", cfg, "{}", time.time()))
    bot.db.commit()
    return cur.lastrowid


def _faixa(vid: str, titulo: str, artista: str = "Artista", duracao: int = 180) -> None:
    bot.db.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao,arquivo,tamanho,usada) "
                   "VALUES(?,?,?,?,NULL,0,0)", (vid, titulo, artista, duracao))
    bot.db.commit()


def _biblioteca(uid: int, vid: str, tocadas: int = 1) -> None:
    bot.db.execute("INSERT OR REPLACE INTO biblioteca(uid,vid,tocadas,ultima,favorita) VALUES(?,?,?,?,0)",
                   (uid, vid, tocadas, time.time()))
    bot.db.commit()


class _ComCliente(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.uid = _usuario(f"l{time.time_ns() % 10**9}")
        self.sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._orig_auth


class ExportarDadosTests(_ComCliente):
    def test_exporta_colecao_ajustes_e_escuta(self):
        _faixa("exp001", "Minha faixa", "Ana")
        _biblioteca(self.uid, "exp001")
        bot.db.execute("UPDATE biblioteca SET favorita=1 WHERE uid=? AND vid='exp001'", (self.uid,))
        bot.db.commit()
        bot.db.execute("INSERT INTO playlists_local(id,uid,nome,descricao,cover_url,is_public,shuffle,"
                       "repeat_playlist,repeat_track,updated_at) VALUES('pl-exp',?,'Lista','',NULL,0,0,0,0,'')",
                       (self.uid,))
        bot.registrar_escuta(self.uid, "exp001", 90)
        self.sessao.cfg["volume"] = 55

        r = self.cliente.get("/api/conta/dados")

        self.assertEqual(r.status_code, 200)
        dados = r.json()
        self.assertEqual(dados["aplicativo"], "VYBE")
        self.assertEqual(dados["configuracoes"]["volume"], 55)
        self.assertEqual([p["nome"] for p in dados["colecao"]["playlists"]], ["Lista"])
        self.assertEqual(dados["colecao"]["favoritas"][0]["vid"], "exp001")
        self.assertEqual(dados["tempo_de_escuta"]["total_segundos"], 90)
        self.assertIn("vybe-meus-dados.json", r.headers["content-disposition"])


class ExcluirContaTests(_ComCliente):
    def test_dois_toques_apagam_os_dados(self):
        _faixa("del001", "Some comigo", "Ana")
        _biblioteca(self.uid, "del001")
        bot.registrar_escuta(self.uid, "del001", 60)
        recomendador.registrar(bot.db, self.uid, "del001", "favor")

        pedido = self.cliente.post("/api/conta/exclusao/pedir", json={})
        codigo = pedido.json()["codigo"]
        self.assertEqual(len(codigo), 6)

        confirmado = self.cliente.request("DELETE", "/api/conta/exclusao", json={"codigo": codigo})

        self.assertEqual(confirmado.status_code, 200)
        self.assertEqual(confirmado.json()["remoto"], "não vinculada")
        self.assertIsNone(bot.db.execute("SELECT 1 FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self.assertIsNone(bot.db.execute("SELECT 1 FROM biblioteca WHERE uid=?", (self.uid,)).fetchone())
        self.assertIsNone(bot.db.execute("SELECT 1 FROM escuta WHERE uid=?", (self.uid,)).fetchone())
        self.assertIsNone(bot.db.execute("SELECT 1 FROM eventos WHERE uid=?", (self.uid,)).fetchone())

    def test_codigo_errado_nao_apaga_nada(self):
        pedido = self.cliente.post("/api/conta/exclusao/pedir", json={})
        codigo = pedido.json()["codigo"]
        errado = "000000" if codigo != "000000" else "111111"

        r = self.cliente.request("DELETE", "/api/conta/exclusao", json={"codigo": errado})

        self.assertEqual(r.status_code, 400)
        self.assertIsNotNone(bot.db.execute("SELECT 1 FROM usuarios WHERE id=?", (self.uid,)).fetchone())

    def test_sem_pedido_nao_exclui(self):
        r = self.cliente.request("DELETE", "/api/conta/exclusao", json={"codigo": "123456"})

        self.assertEqual(r.status_code, 409)
        self.assertIsNotNone(bot.db.execute("SELECT 1 FROM usuarios WHERE id=?", (self.uid,)).fetchone())

    def test_pedido_expirado_e_recusado(self):
        pedido = self.cliente.post("/api/conta/exclusao/pedir", json={})
        codigo = pedido.json()["codigo"]
        bot.EXCLUSOES[self.uid] = (codigo, time.time() - 1)

        r = self.cliente.request("DELETE", "/api/conta/exclusao", json={"codigo": codigo})

        self.assertEqual(r.status_code, 409)
        self.assertIsNotNone(bot.db.execute("SELECT 1 FROM usuarios WHERE id=?", (self.uid,)).fetchone())

    def test_nao_apaga_a_conta_da_outra_pessoa(self):
        outro = _usuario(f"x{time.time_ns() % 10**9}")
        _faixa("del002", "Fica")
        _biblioteca(outro, "del002")

        codigo = self.cliente.post("/api/conta/exclusao/pedir", json={}).json()["codigo"]
        self.cliente.request("DELETE", "/api/conta/exclusao", json={"codigo": codigo})

        self.assertIsNotNone(bot.db.execute("SELECT 1 FROM biblioteca WHERE uid=?", (outro,)).fetchone())


class FeedbackTests(_ComCliente):
    def test_gostei_e_nao_gostei_viram_sinais_do_recomendador(self):
        _faixa("fb0001", "Gostosa", "Ana")

        gostei = self.cliente.post("/api/faixas/fb0001/feedback", json={"gostei": True})
        nao = self.cliente.post("/api/faixas/fb0001/feedback", json={"gostei": False})

        self.assertEqual(gostei.json(), {"ok": True, "id": "fb0001", "gostei": True})
        self.assertFalse(nao.json()["gostei"])
        tipos = [r["tipo"] for r in bot.db.execute(
            "SELECT tipo FROM eventos WHERE uid=? AND vid='fb0001' ORDER BY id", (self.uid,)).fetchall()]
        self.assertEqual(tipos, ["favor", "desfavor"])

    def test_pedido_invalido_e_faixa_desconhecida(self):
        _faixa("fb0002", "Existe", "Ana")

        sem_valor = self.cliente.post("/api/faixas/fb0002/feedback", json={})
        desconhecida = self.cliente.post("/api/faixas/naoexiste/feedback", json={"gostei": True})

        self.assertEqual(sem_valor.status_code, 400)
        self.assertEqual(desconhecida.status_code, 404)


class RadioTests(_ComCliente):
    def test_radio_traz_o_artista_e_evita_o_que_esta_tocando(self):
        _faixa("rd0001", "Um", "Ana")
        _faixa("rd0002", "Dois", "Ana")
        _faixa("rd0003", "Três", "Ana")
        for vid in ("rd0001", "rd0002", "rd0003"):
            _biblioteca(self.uid, vid)
        self.sessao.atual = {"id": "rd0001", "titulo": "Um", "artista": "Ana"}

        r = self.cliente.get("/api/radio", params={"artista": "ana", "limite": 5})

        self.assertEqual(r.status_code, 200)
        corpo = r.json()
        self.assertEqual(corpo["artista"], "ana")
        ids = [x["id"] for x in corpo["faixas"]]
        self.assertNotIn("rd0001", ids)
        self.assertTrue({"rd0002", "rd0003"} <= set(ids))

    def test_radio_aceita_o_id_da_faixa(self):
        _faixa("rd0010", "Base", "Beto")
        _biblioteca(self.uid, "rd0010")

        corpo = self.cliente.get("/api/radio", params={"vid": "rd0010"}).json()

        self.assertEqual(corpo["artista"], "Beto")
        self.assertIn("rd0010", [x["id"] for x in corpo["faixas"]])

    def test_sem_artista_responde_400(self):
        r = self.cliente.get("/api/radio")

        self.assertEqual(r.status_code, 400)


class StatsResumoTests(_ComCliente):
    def test_tops_e_total_da_janela(self):
        _faixa("st0001", "Hit", "Ana")
        _faixa("st0002", "Lado B", "Beto")
        for _ in range(3):
            bot.registrar_escuta(self.uid, "st0001", 60)
        bot.registrar_escuta(self.uid, "st0002", 30)

        r = self.cliente.get("/api/stats/resumo", params={"dias": 30})

        corpo = r.json()
        self.assertEqual(corpo["total_segundos"], 210)
        self.assertEqual(corpo["total_faixas"], 4)
        self.assertEqual(corpo["artistas"][0]["artista"], "Ana")
        self.assertEqual(corpo["faixas"][0]["id"], "st0001")
        self.assertEqual(corpo["faixas"][0]["vezes"], 3)

    def test_sem_escuta_devolve_listas_vazias(self):
        corpo = self.cliente.get("/api/stats/resumo").json()

        self.assertEqual((corpo["total_segundos"], corpo["artistas"], corpo["faixas"]), (0, [], []))


if __name__ == "__main__":
    unittest.main()
