"""2.0: espaço usado, filtros inteligentes, backup da coleção e tempo de escuta.

Tudo roda em pastas temporárias; nada aqui depende de rede nem do Android.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-colecao-"))

import bot  # noqa: E402


def _usuario(nome: str) -> int:
    cur = bot.db.execute("INSERT INTO usuarios(nome, senha, sal, cfg, overlay, criado) VALUES(?,?,?,?,?,?)",
                         (nome, "hash", "sal", "{}", "{}", time.time()))
    bot.db.commit()
    return cur.lastrowid


def _faixa(vid: str, titulo: str, artista: str = "Artista", duracao: int = 180) -> None:
    bot.db.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao,arquivo,tamanho,usada) "
                   "VALUES(?,?,?,?,NULL,0,0)", (vid, titulo, artista, duracao))


def _biblioteca(uid: int, vid: str, tocadas: int = 0, favorita: int = 0, ultima: float = 0) -> None:
    bot.db.execute("INSERT OR REPLACE INTO biblioteca(uid,vid,tocadas,ultima,favorita) VALUES(?,?,?,?,?)",
                   (uid, vid, tocadas, ultima, favorita))


class EspacoUsadoTests(unittest.TestCase):
    def setUp(self):
        self.uid = _usuario(f"e{time.time_ns() % 10**9}")
        self.pasta = Path(tempfile.mkdtemp(prefix="vybe-espaco-"))
        self._orig = bot.APP_DOWNLOADS_DIR
        bot.APP_DOWNLOADS_DIR = self.pasta

    def tearDown(self):
        bot.APP_DOWNLOADS_DIR = self._orig

    def _baixada(self, vid, bytes_, provedor="", artista="Artista", titulo=None):
        nome = f"{vid}-faixa.mp3"
        (self.pasta / nome).write_bytes(b"a" * bytes_)
        (self.pasta / f"{vid}.json").write_text(json.dumps(
            {"id": vid, "titulo": titulo or vid, "artista": artista, "arquivo": nome,
             "provedor": provedor}), encoding="utf-8")

    def test_soma_por_provedor_e_por_artista(self):
        self._baixada("aaa111", 1000, "spotdl", "Ana")
        self._baixada("bbb222", 3000, "Wikimedia Commons", "Ana")
        self._baixada("ccc333", 2000, "", "Beto")

        r = bot.resumo_espaco()

        self.assertEqual(r["total_bytes"], 6000)
        self.assertEqual(r["faixas"], 3)
        self.assertEqual([(x["rotulo"], x["bytes"]) for x in r["por_provedor"]],
                         [("Wikimedia Commons", 3000), ("Outros", 2000), ("SpotDL", 1000)])
        self.assertEqual([(x["artista"], x["bytes"]) for x in r["por_artista"]],
                         [("Ana", 4000), ("Beto", 2000)])
        self.assertEqual(r["maiores"][0]["id"], "bbb222")

    def test_download_marcado_por_outra_conta_conta_no_espaco(self):
        """A pasta é do aparelho: o que toca offline também aparece na lista e no espaço."""
        self._baixada("meu111", 500, "spotdl", "Ana")
        self._baixada("antiga1", 900, "spotdl", "Beto")
        (self.pasta / "antiga1.uid").write_text("999", encoding="utf-8")

        r = bot.resumo_espaco()

        self.assertEqual(r["total_bytes"], 1400)
        self.assertEqual(sorted(m["id"] for m in r["maiores"]), ["antiga1", "meu111"])

    def test_pasta_vazia_nao_quebra(self):
        r = bot.resumo_espaco()

        self.assertEqual((r["total_bytes"], r["faixas"], r["por_provedor"]), (0, 0, []))


class FiltrosInteligentesTests(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.uid = _usuario(f"f{time.time_ns() % 10**9}")
        sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self._orig_auth = bot.auth
        bot.auth = lambda req: sessao
        self.cliente = TestClient(bot.app)
        agora = time.time()
        _faixa("muitas1", "Muitas vezes", "Ana")
        _faixa("poucas1", "Poucas vezes", "Ana")
        _faixa("nunca01", "Nunca tocada", "Beto")
        _biblioteca(self.uid, "muitas1", tocadas=9, ultima=agora - 60)
        _biblioteca(self.uid, "poucas1", tocadas=1, ultima=agora - 86400 * 30)
        _biblioteca(self.uid, "nunca01", tocadas=0)

    def tearDown(self):
        bot.auth = self._orig_auth

    def _ids(self, filtro):
        r = self.cliente.get(f"/api/biblioteca?filtro={filtro}")
        self.assertEqual(r.status_code, 200)
        return [x["id"] for x in r.json()]

    def test_mais_tocadas_vem_primeiro(self):
        self.assertEqual(self._ids("mais_tocadas"), ["muitas1", "poucas1"])

    def test_esquecidas_traz_o_que_ficou_parado(self):
        self.assertEqual(self._ids("esquecidas")[0], "poucas1")

    def test_nunca_tocadas_ignora_o_resto(self):
        self.assertEqual(self._ids("nunca_tocadas"), ["nunca01"])

    def test_baixadas_usa_a_pasta_do_aparelho(self):
        pasta = Path(tempfile.mkdtemp(prefix="vybe-filtro-"))
        (pasta / "muitas1-faixa.mp3").write_bytes(b"a" * 200)
        (pasta / "muitas1.json").write_text(json.dumps({"id": "muitas1", "arquivo": "muitas1-faixa.mp3"}),
                                            encoding="utf-8")
        orig = bot.APP_DOWNLOADS_DIR
        bot.APP_DOWNLOADS_DIR = pasta
        bot.vids_baixados(recarregar=True)
        try:
            self.assertEqual(self._ids("baixadas"), ["muitas1"])
        finally:
            bot.APP_DOWNLOADS_DIR = orig
            bot.vids_baixados(recarregar=True)

    def test_todas_as_linhas_dizem_se_esta_baixada(self):
        r = self.cliente.get("/api/biblioteca?filtro=mais_tocadas").json()

        self.assertTrue(all("baixada" in linha for linha in r))


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.uid = _usuario(f"b{time.time_ns() % 10**9}")
        self.pasta = Path(tempfile.mkdtemp(prefix="vybe-backup-"))
        self._orig = bot.BACKUPS_DIR
        bot.BACKUPS_DIR = self.pasta
        _faixa("aaa111", "Alpha", "Ana")
        _faixa("bbb222", "Beta", "Beto")
        _biblioteca(self.uid, "aaa111", tocadas=4, ultima=1000.0)
        _biblioteca(self.uid, "bbb222", favorita=1)
        self.playlist_id = f"pl-{time.time_ns()}"
        bot.db.execute("INSERT INTO playlists_local(id,uid,nome,descricao,cover_url,is_public,updated_at) "
                       "VALUES(?,?,'Minha lista','','',0,'')", (self.playlist_id, self.uid))
        bot.db.execute("INSERT INTO playlist_tracks_local(id,playlist_id,uid,vid,titulo,artista,position) "
                       "VALUES(?,?,?,?,'Alpha','Ana',0)", (f"t-{self.playlist_id}", self.playlist_id,
                                                          self.uid, "aaa111"))
        bot.db.commit()

    def tearDown(self):
        bot.BACKUPS_DIR = self._orig
        for uid in (self.uid,):
            bot.db.execute("DELETE FROM playlist_tracks_local WHERE uid=?", (uid,))
            bot.db.execute("DELETE FROM playlists_local WHERE uid=?", (uid,))
        bot.db.commit()

    def test_backup_leva_playlists_favoritas_e_historico(self):
        dados = bot.montar_backup(self.uid)

        self.assertEqual(dados["app"], "VYBE")
        self.assertEqual([p["nome"] for p in dados["playlists"]], ["Minha lista"])
        self.assertEqual([f["vid"] for f in dados["playlists"][0]["faixas"]], ["aaa111"])
        self.assertEqual([f["vid"] for f in dados["favoritas"]], ["bbb222"])
        self.assertEqual([(f["vid"], f["tocadas"]) for f in dados["historico"]], [("aaa111", 4)])

    def test_snapshot_fica_na_pasta_da_conta(self):
        criado = bot.gravar_backup(self.uid)

        self.assertTrue((bot.pasta_backups(self.uid) / criado["nome"]).is_file())
        self.assertEqual([b["nome"] for b in bot.listar_backups(self.uid)], [criado["nome"]])
        self.assertEqual(bot.listar_backups(self.uid + 1), [])

    def test_restaurar_em_outra_conta_cria_a_colecao(self):
        outra = _usuario(f"b2{time.time_ns() % 10**9}")
        dados = bot.montar_backup(self.uid)

        r = bot.restaurar_backup(outra, dados)

        self.assertEqual((r["playlists"], r["faixas"], r["favoritas"], r["historico"]), (1, 1, 1, 1))
        linhas = {x["vid"]: dict(x) for x in bot.db.execute(
            "SELECT vid,tocadas,favorita FROM biblioteca WHERE uid=?", (outra,))}
        self.assertEqual(linhas["aaa111"]["tocadas"], 4)
        self.assertEqual(linhas["bbb222"]["favorita"], 1)
        self.assertEqual(bot.db.execute("SELECT COUNT(*) FROM playlist_tracks_local WHERE uid=?",
                                        (outra,)).fetchone()[0], 1)

    def test_restaurar_duas_vezes_nao_duplica(self):
        outra = _usuario(f"b3{time.time_ns() % 10**9}")
        dados = bot.montar_backup(self.uid)

        bot.restaurar_backup(outra, dados)
        r = bot.restaurar_backup(outra, dados)

        self.assertEqual((r["playlists"], r["faixas"]), (0, 0))
        self.assertEqual(bot.db.execute("SELECT COUNT(*) FROM playlists_local WHERE uid=?",
                                        (outra,)).fetchone()[0], 1)
        self.assertEqual(bot.db.execute("SELECT COUNT(*) FROM playlist_tracks_local WHERE uid=?",
                                        (outra,)).fetchone()[0], 1)

    def test_restaurar_nao_apaga_nem_diminui_o_que_ja_existia(self):
        dados = bot.montar_backup(self.uid)
        bot.db.execute("UPDATE biblioteca SET tocadas=10 WHERE uid=? AND vid='aaa111'", (self.uid,))
        bot.db.commit()

        r = bot.restaurar_backup(self.uid, dados)

        self.assertEqual(r["playlists"], 0)
        self.assertEqual(bot.db.execute("SELECT tocadas FROM biblioteca WHERE uid=? AND vid='aaa111'",
                                        (self.uid,)).fetchone()[0], 10)

    def test_arquivo_que_nao_e_do_vybe_e_recusado(self):
        with self.assertRaises(ValueError):
            bot.restaurar_backup(self.uid, {"app": "Outro", "playlists": []})


class EscutaTests(unittest.TestCase):
    def setUp(self):
        self.uid = _usuario(f"s{time.time_ns() % 10**9}")

    def test_migracao_criou_a_tabela(self):
        colunas = {linha[1] for linha in bot.db.execute("PRAGMA table_info(escuta)")}

        self.assertTrue({"uid", "vid", "quando", "segundos"} <= colunas)
        self.assertGreaterEqual(bot.migracoes.versao(bot.db), 3)

    def test_soma_do_dia_aparece_no_ultimo_balde(self):
        bot.registrar_escuta(self.uid, "aaa111", 120)
        bot.registrar_escuta(self.uid, "bbb222", 60)

        r = bot.escuta_por_dia(self.uid)

        self.assertEqual(len(r["dias"]), 7)
        self.assertEqual(r["dias"][-1]["rotulo"], "hoje")
        self.assertEqual(r["dias"][-1]["segundos"], 180)
        self.assertEqual(r["dias"][-1]["faixas"], 2)
        self.assertEqual(r["total_segundos"], 180)
        self.assertEqual(r["dias"][0]["segundos"], 0)

    def test_sem_escuta_os_dias_ficam_zerados(self):
        r = bot.escuta_por_dia(self.uid)

        self.assertEqual(r["total_segundos"], 0)
        self.assertEqual([d["segundos"] for d in r["dias"]], [0] * 7)

    def test_escuta_de_outra_conta_nao_entra(self):
        outra = _usuario(f"s2{time.time_ns() % 10**9}")
        bot.registrar_escuta(outra, "aaa111", 300)

        self.assertEqual(bot.escuta_por_dia(self.uid)["total_segundos"], 0)


if __name__ == "__main__":
    unittest.main()
