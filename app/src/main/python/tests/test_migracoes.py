"""Migrações do banco: um `dados.db` da 1.8.5 vira o esquema novo sem perder dados."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

import migracoes
import recomendador

# Esquema exatamente como a 1.8.5 deixava o banco: sem user_version e sem as
# colunas que entraram depois (ovcfg/ovmcfg/supabase_uid e as flags de playlist).
ESQUEMA_185 = """
CREATE TABLE usuarios(
  id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT UNIQUE, senha TEXT, sal TEXT,
  tiktok TEXT DEFAULT '', cfg TEXT, overlay TEXT, criado REAL);
CREATE TABLE sessoes(token TEXT PRIMARY KEY, uid INTEGER, criada REAL);
CREATE TABLE faixas(
  id TEXT PRIMARY KEY, titulo TEXT, artista TEXT, duracao INTEGER,
  arquivo TEXT, tamanho INTEGER DEFAULT 0, usada REAL DEFAULT 0);
CREATE TABLE biblioteca(
  uid INTEGER, vid TEXT, tocadas INTEGER DEFAULT 0, ultima REAL DEFAULT 0,
  favorita INTEGER DEFAULT 0, PRIMARY KEY(uid, vid));
CREATE TABLE playlists_local(
  id TEXT PRIMARY KEY, uid INTEGER NOT NULL, nome TEXT NOT NULL, descricao TEXT DEFAULT '',
  cover_url TEXT DEFAULT '', is_public INTEGER DEFAULT 0, updated_at TEXT);
CREATE TABLE playlist_tracks_local(
  id TEXT PRIMARY KEY, playlist_id TEXT NOT NULL, uid INTEGER NOT NULL, vid TEXT NOT NULL,
  titulo TEXT NOT NULL, artista TEXT DEFAULT '', album TEXT DEFAULT '', duracao INTEGER DEFAULT 0,
  artwork_url TEXT DEFAULT '', source_url TEXT DEFAULT '', position INTEGER DEFAULT 0);
CREATE TABLE sync_meta(chave TEXT PRIMARY KEY, valor TEXT);
"""


def _conectar(caminho: Path) -> sqlite3.Connection:
    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row
    return conexao


class MigracaoTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.caminho = Path(self.dir.name) / "dados.db"
        self.banco = _conectar(self.caminho)
        self.banco.executescript(ESQUEMA_185)
        self.banco.execute("INSERT INTO usuarios(nome, senha, sal, criado) VALUES(?,?,?,?)",
                           ("ana", "hash", "sal", 1.0))
        self.banco.execute("INSERT INTO faixas(id, titulo, artista, duracao) VALUES(?,?,?,?)",
                           ("vid1", "Musica", "Artista", 200))
        self.banco.execute("INSERT INTO biblioteca(uid, vid, tocadas, favorita) VALUES(1,?,?,?)",
                           ("vid1", 7, 1))
        self.banco.execute("""INSERT INTO playlists_local(id, uid, nome) VALUES('pl1', 1, 'Favoritas')""")
        self.banco.execute("""INSERT INTO playlist_tracks_local(id, playlist_id, uid, vid, titulo)
                              VALUES('t1', 'pl1', 1, 'vid1', 'Musica')""")
        self.banco.commit()

    def tearDown(self):
        self.banco.close()
        self.dir.cleanup()

    def test_banco_da_185_migra_sem_perder_dados(self):
        self.assertEqual(migracoes.versao(self.banco), 0)

        self.assertEqual(migracoes.aplicar(self.banco, extra=recomendador.garantir_schema),
                         migracoes.VERSAO)

        usuario = self.banco.execute("SELECT nome, ovcfg, ovmcfg, supabase_uid FROM usuarios").fetchone()
        self.assertEqual(usuario["nome"], "ana")
        self.assertIsNone(usuario["ovcfg"])
        self.assertEqual(self.banco.execute("SELECT COUNT(*) FROM faixas").fetchone()[0], 1)
        self.assertEqual(self.banco.execute("SELECT tocadas FROM biblioteca").fetchone()[0], 7)
        playlist = self.banco.execute(
            "SELECT nome, shuffle, repeat_playlist, repeat_track FROM playlists_local").fetchone()
        self.assertEqual(tuple(playlist), ("Favoritas", 0, 0, 0))
        self.assertEqual(self.banco.execute("SELECT COUNT(*) FROM playlist_tracks_local").fetchone()[0], 1)
        self.assertIsNotNone(self.banco.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='pedidos'").fetchone())
        self.assertIsNotNone(self.banco.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='estado_player'").fetchone())

    def test_banco_da_190_ganha_a_fila_persistente_sem_perder_nada(self):
        migracoes.aplicar(self.banco, extra=recomendador.garantir_schema)
        self.banco.execute("PRAGMA user_version = 1")   # como a 1.9.0 deixava o banco
        self.banco.execute("DELETE FROM estado_player")
        self.banco.commit()

        self.assertEqual(migracoes.aplicar(self.banco), migracoes.VERSAO)

        colunas = [r["name"] for r in self.banco.execute("PRAGMA table_info(estado_player)")]
        self.assertEqual(colunas, ["uid", "atual", "fila", "pos", "tocando", "pausado",
                                   "velocidade", "atualizado"])
        self.assertIsNotNone(self.banco.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='escuta'").fetchone())
        self.assertEqual(self.banco.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0], 1)
        self.assertEqual(self.banco.execute("SELECT COUNT(*) FROM biblioteca").fetchone()[0], 1)

    def test_banco_da_20_preserva_a_fila_salva(self):
        migracoes.aplicar(self.banco, extra=recomendador.garantir_schema)
        self.banco.execute("PRAGMA user_version = 2")   # como a 2.0 deixava o banco
        self.banco.execute("DROP TABLE IF EXISTS escuta")
        self.banco.execute("INSERT INTO estado_player(uid, atual, fila, pos, tocando, pausado, "
                           "velocidade, atualizado) VALUES(1,?,?,12.5,1,0,1,?)",
                           ('{"id": "vid1"}', '[{"id": "vid1"}]', 99.0))
        self.banco.commit()

        self.assertEqual(migracoes.aplicar(self.banco), migracoes.VERSAO)

        linha = self.banco.execute("SELECT atual, pos, tocando FROM estado_player WHERE uid=1").fetchone()
        self.assertEqual(tuple(linha), ('{"id": "vid1"}', 12.5, 1))
        self.assertIsNotNone(self.banco.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='escuta'").fetchone())


    def test_banco_de_versao_futura_nao_e_rebaixado(self):
        migracoes.aplicar(self.banco, extra=recomendador.garantir_schema)
        self.banco.execute("PRAGMA user_version = 99")
        self.banco.commit()

        self.assertEqual(migracoes.aplicar(self.banco, extra=recomendador.garantir_schema), 99)
        self.assertEqual(self.banco.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0], 1)

    def test_migrar_de_novo_nao_muda_nada(self):
        migracoes.aplicar(self.banco, extra=recomendador.garantir_schema)
        colunas = [r["name"] for r in self.banco.execute("PRAGMA table_info(usuarios)")]
        migracoes.aplicar(self.banco, extra=recomendador.garantir_schema)
        self.assertEqual(migracoes.versao(self.banco), migracoes.VERSAO)
        self.assertEqual(colunas, [r["name"] for r in self.banco.execute("PRAGMA table_info(usuarios)")])
        self.assertEqual(self.banco.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0], 1)

    def test_banco_novo_termina_com_o_mesmo_esquema(self):
        novo = _conectar(Path(self.dir.name) / "novo.db")
        try:
            novo.executescript(ESQUEMA_185)
            migracoes.aplicar(novo, extra=recomendador.garantir_schema)
            migracoes.aplicar(self.banco, extra=recomendador.garantir_schema)
            tabelas = ("usuarios", "playlists_local", "pedidos")
            for tabela in tabelas:
                colunas_novo = [r["name"] for r in novo.execute(f"PRAGMA table_info({tabela})")]
                colunas_velho = [r["name"] for r in self.banco.execute(f"PRAGMA table_info({tabela})")]
                self.assertEqual(colunas_novo, colunas_velho, tabela)
        finally:
            novo.close()


if __name__ == "__main__":
    unittest.main()
