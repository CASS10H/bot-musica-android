"""1.9.2: o que não tocou fica à vista, e a pasta de downloads é conferida.

A varredura roda numa pasta temporária; nada aqui depende de rede nem do Android.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-fila-"))

import bot  # noqa: E402


def _usuario(nome: str) -> int:
    cur = bot.db.execute("INSERT INTO usuarios(nome, senha, sal, cfg, overlay, criado) VALUES(?,?,?,?,?,?)",
                         (nome, "hash", "sal", "{}", "{}", time.time()))
    bot.db.commit()
    return cur.lastrowid


def _item(vid: str, titulo: str) -> dict:
    return {"id": vid, "titulo": titulo, "artista": "Artista", "duracao": 180,
            "por": "painel", "tid": "painel", "avatar": "", "pedido_em": time.time()}


class FalhasDaFilaTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.uid = _usuario(f"f{time.time_ns() % 10**9}")
        self.sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._orig_auth
        bot.db.execute("DELETE FROM estado_player WHERE uid=?", (self.uid,))
        bot.db.commit()

    def test_faixa_que_falhou_nao_desaparece(self):
        self.sessao.registrar_falha(_item("a", "Primeira"), "não foi possível baixar")

        estado = self.cliente.get("/api/estado").json()

        self.assertEqual(estado["nao_tocadas"],
                         [{"id": "a", "titulo": "Primeira", "motivo": "não foi possível baixar"}])

    def test_falha_repetida_nao_duplica(self):
        for _ in range(3):
            self.sessao.registrar_falha(_item("a", "Primeira"), "não foi possível baixar")

        self.assertEqual(len(self.sessao.nao_tocadas), 1)

    def test_lista_de_falhas_nao_cresce_sem_limite(self):
        for i in range(30):
            self.sessao.registrar_falha(_item(f"v{i:02d}", f"Faixa {i}"), "modo offline")

        self.assertEqual(len(self.sessao.nao_tocadas), 20)
        self.assertEqual(self.sessao.nao_tocadas[-1]["item"]["id"], "v29")

    def test_retentar_devolve_ao_topo_da_fila(self):
        self.sessao.fila = [_item("z", "Da fila")]
        self.sessao.registrar_falha(_item("a", "Primeira"), "modo offline")

        r = self.cliente.post("/api/fila/retentar", json={}).json()

        self.assertEqual(r["voltaram"], 1)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["a", "z"])
        self.assertEqual(self.sessao.nao_tocadas, [])

    def test_retentar_uma_so_por_id(self):
        self.sessao.registrar_falha(_item("a", "Primeira"), "modo offline")
        self.sessao.registrar_falha(_item("b", "Segunda"), "modo offline")

        r = self.cliente.post("/api/fila/retentar", json={"id": "b"}).json()

        self.assertEqual(r["voltaram"], 1)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["b"])
        self.assertEqual([x["item"]["id"] for x in self.sessao.nao_tocadas], ["a"])

    def test_retentar_nao_duplica_o_que_ja_esta_na_fila(self):
        self.sessao.fila = [_item("a", "Primeira")]
        self.sessao.registrar_falha(_item("a", "Primeira"), "modo offline")

        r = self.cliente.post("/api/fila/retentar", json={}).json()

        self.assertEqual(r["voltaram"], 0)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["a"])

    def test_descartar_esquece_as_falhas(self):
        self.sessao.registrar_falha(_item("a", "Primeira"), "modo offline")

        r = self.cliente.post("/api/fila/descartar", json={}).json()

        self.assertEqual(r["descartadas"], 1)
        self.assertEqual(self.sessao.nao_tocadas, [])

    def test_disponibilidade_offline_marca_as_baixadas(self):
        pasta = Path(tempfile.mkdtemp(prefix="vybe-disp-"))
        (pasta / "baixada1-faixa.mp3").write_bytes(b"audio" * 100)
        (pasta / "baixada1.json").write_text(
            json.dumps({"id": "baixada1", "arquivo": "baixada1-faixa.mp3"}), encoding="utf-8")
        orig = bot.APP_DOWNLOADS_DIR
        bot.APP_DOWNLOADS_DIR = pasta
        bot.vids_baixados(recarregar=True)
        try:
            self.sessao.fila = [_item("baixada1", "Baixada"), _item("solneta1", "Só na rede")]
            self.sessao.atual = _item("baixada1", "Baixada")

            d = self.sessao.disponibilidade()
        finally:
            bot.APP_DOWNLOADS_DIR = orig
            bot.vids_baixados(recarregar=True)

        self.assertTrue(d["disponivel_offline"])
        self.assertEqual(d["fila_offline"], 1)
        self.assertEqual(d["fila_baixada"], [{"id": "baixada1", "baixada": True},
                                             {"id": "solneta1", "baixada": False}])


class PastaDeDownloadsTests(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp(prefix="vybe-dl-"))
        self._orig = bot.APP_DOWNLOADS_DIR
        bot.APP_DOWNLOADS_DIR = self.pasta
        bot.vids_baixados(recarregar=True)

    def tearDown(self):
        bot.APP_DOWNLOADS_DIR = self._orig
        bot.vids_baixados(recarregar=True)

    def _baixada(self, vid: str, nome: str) -> None:
        (self.pasta / nome).write_bytes(b"audio" * 100)
        (self.pasta / f"{vid}.json").write_text(
            json.dumps({"id": vid, "titulo": vid, "arquivo": nome}), encoding="utf-8")

    def test_pasta_limpa_nao_aponta_problema(self):
        self._baixada("boazinha1", "boazinha1-faixa.mp3")

        integros, problemas = bot.varre_downloads()

        self.assertEqual(integros, ["boazinha1"])
        self.assertEqual(sum(len(v) for v in problemas.values()), 0)

    def test_acha_restos_de_download_interrompido(self):
        self._baixada("boazinha1", "boazinha1-faixa.mp3")
        (self.pasta / "quebrada1-faixa.mp3.part").write_bytes(b"meio")
        (self.pasta / "orfao123-faixa.mp3").write_bytes(b"audio" * 10)
        (self.pasta / "semjson1.uid").write_text("7", encoding="utf-8")
        (self.pasta / "sumiu123.json").write_text(json.dumps({"id": "sumiu123", "arquivo": "nada.mp3"}),
                                                 encoding="utf-8")

        integros, problemas = bot.varre_downloads()

        self.assertEqual(integros, ["boazinha1"])
        self.assertEqual(problemas["parcial"], ["quebrada1-faixa.mp3.part"])
        self.assertEqual(problemas["sem_metadado"], ["orfao123-faixa.mp3"])
        self.assertEqual(problemas["uid_orfao"], ["semjson1"])
        self.assertEqual(problemas["sem_audio"], ["sumiu123"])

    def test_limpar_remove_so_o_lixo(self):
        from fastapi.testclient import TestClient

        self._baixada("boazinha1", "boazinha1-faixa.mp3")
        (self.pasta / "quebrada1-faixa.mp3.part").write_bytes(b"meio")
        (self.pasta / "sumiu123.json").write_text(json.dumps({"id": "sumiu123", "arquivo": "nada.mp3"}),
                                                 encoding="utf-8")
        uid = _usuario(f"d{time.time_ns() % 10**9}")
        sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (uid,)).fetchone())
        orig_auth = bot.auth
        bot.auth = lambda req: sessao
        try:
            r = TestClient(bot.app).post("/api/downloads/limpar", json={}).json()
        finally:
            bot.auth = orig_auth

        self.assertEqual(r["removidos"], 2)
        self.assertEqual(r["integros"], 1)
        self.assertTrue((self.pasta / "boazinha1-faixa.mp3").is_file())
        self.assertTrue((self.pasta / "boazinha1.json").is_file())
        self.assertFalse((self.pasta / "quebrada1-faixa.mp3.part").exists())
        self.assertFalse((self.pasta / "sumiu123.json").exists())

    def test_arquivo_vazio_nao_conta_como_baixado(self):
        (self.pasta / "vazia1234-faixa.mp3").write_bytes(b"")
        (self.pasta / "vazia1234.json").write_text(
            json.dumps({"id": "vazia1234", "arquivo": "vazia1234-faixa.mp3"}), encoding="utf-8")

        integros, problemas = bot.varre_downloads()

        self.assertEqual(integros, [])
        self.assertEqual(problemas["sem_audio"], ["vazia1234"])


if __name__ == "__main__":
    unittest.main()
