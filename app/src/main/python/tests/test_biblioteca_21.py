"""2.1: editar metadados, remover duplicados, exportar M3U e comandos do bot.

Os endpoints rodam com `TestClient` e uma sessão falsa; o M3U é conferido no
Node, porque a montagem do arquivo acontece no painel.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-bib21-"))

import bot  # noqa: E402

PAINEL_JS = Path(__file__).resolve().parents[2] / "assets" / "bot-musica" / "js" / "painel.js"
PAINEL_HTML = Path(__file__).resolve().parents[2] / "assets" / "bot-musica" / "painel.html"


def _usuario(nome: str) -> int:
    cur = bot.db.execute("INSERT INTO usuarios(nome, senha, sal, cfg, overlay, criado) VALUES(?,?,?,?,?,?)",
                         (nome, "hash", "sal", "{}", "{}", time.time()))
    bot.db.commit()
    return cur.lastrowid


def _faixa(vid: str, titulo: str, artista: str = "Artista", duracao: int = 180) -> None:
    bot.db.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao,arquivo,tamanho,usada) "
                   "VALUES(?,?,?,?,NULL,0,0)", (vid, titulo, artista, duracao))


def _playlist(uid: int, playlist_id: str, nome: str = "Minha lista") -> None:
    bot.db.execute("INSERT OR REPLACE INTO playlists_local(id,uid,nome,descricao,cover_url,is_public,"
                   "shuffle,repeat_playlist,repeat_track,updated_at) VALUES(?,?,?,'',NULL,0,0,0,0,'')",
                   (playlist_id, uid, nome))
    bot.db.commit()


def _track(uid: int, playlist_id: str, track_id: str, vid: str, titulo: str,
           artista: str = "Artista", position: int = 0) -> None:
    bot.db.execute("INSERT OR REPLACE INTO playlist_tracks_local"
                   "(id,playlist_id,uid,vid,titulo,artista,album,duracao,artwork_url,source_url,position) "
                   "VALUES(?,?,?,?,?,?,'',180,'','',?)",
                   (track_id, playlist_id, uid, vid, titulo, artista, position))
    bot.db.commit()


class _ComCliente(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.uid = _usuario(f"b{time.time_ns() % 10**9}")
        self.sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._orig_auth


class EditarFaixaTests(_ComCliente):
    def test_atualiza_biblioteca_e_playlists_da_conta(self):
        _faixa("vid0001", "Titulo errado", "Artista")
        _playlist(self.uid, "pl0001")
        _track(self.uid, "pl0001", "t0001", "vid0001", "Titulo errado")

        r = self.cliente.patch("/api/faixas/vid0001", json={"titulo": "Título certo", "artista": "Outro"})

        self.assertEqual(r.status_code, 200)
        faixa = bot.db.execute("SELECT titulo, artista FROM faixas WHERE id='vid0001'").fetchone()
        self.assertEqual((faixa["titulo"], faixa["artista"]), ("Título certo", "Outro"))
        linha = bot.db.execute("SELECT titulo, artista FROM playlist_tracks_local WHERE id='t0001'").fetchone()
        self.assertEqual((linha["titulo"], linha["artista"]), ("Título certo", "Outro"))

    def test_titulo_vazio_e_faixa_inexistente_sao_recusados(self):
        _faixa("vid0002", "Original")

        vazio = self.cliente.patch("/api/faixas/vid0002", json={"titulo": "   ", "artista": "X"})
        inexistente = self.cliente.patch("/api/faixas/naoexiste", json={"titulo": "Nova"})

        self.assertEqual(vazio.status_code, 400)
        self.assertEqual(inexistente.status_code, 404)
        self.assertEqual(bot.db.execute("SELECT titulo FROM faixas WHERE id='vid0002'").fetchone()["titulo"],
                         "Original")

    def test_nao_edita_a_playlist_de_outra_conta(self):
        outro = _usuario(f"o{time.time_ns() % 10**9}")
        _faixa("vid0003", "Antes")
        _playlist(outro, "pl-outra")
        _track(outro, "pl-outra", "t-outra", "vid0003", "Antes")

        r = self.cliente.patch("/api/faixas/vid0003", json={"titulo": "Depois"})

        self.assertEqual(r.status_code, 200)
        alheia = bot.db.execute("SELECT titulo FROM playlist_tracks_local WHERE id='t-outra'").fetchone()
        self.assertEqual(alheia["titulo"], "Antes")


class DuplicadosTests(_ComCliente):
    def test_remove_repeticao_mantendo_a_primeira(self):
        _playlist(self.uid, "pl-dup")
        _track(self.uid, "pl-dup", "d1", "vidA", "Café com Leite", "Ana", 0)
        _track(self.uid, "pl-dup", "d2", "vidB", "cafe com leite", "ana", 1)
        _track(self.uid, "pl-dup", "d3", "vidC", "Outra", "Beto", 2)

        r = self.cliente.post("/api/playlists/pl-dup/duplicados/remover", json={})

        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"ok": True, "removidos": 1, "restantes": 2})
        restantes = [x["id"] for x in bot.db.execute(
            "SELECT id FROM playlist_tracks_local WHERE playlist_id='pl-dup' ORDER BY position").fetchall()]
        self.assertEqual(restantes, ["d1", "d3"])
        marcada = bot.db.execute("SELECT 1 FROM playlist_track_deletions WHERE track_id='d2'").fetchone()
        self.assertIsNotNone(marcada)

    def test_playlist_sem_duplicados_nao_mexe_em_nada(self):
        _playlist(self.uid, "pl-limpa")
        _track(self.uid, "pl-limpa", "l1", "vidX", "Uma")
        _track(self.uid, "pl-limpa", "l2", "vidY", "Outra")

        r = self.cliente.post("/api/playlists/pl-limpa/duplicados/remover", json={})

        self.assertEqual(r.json()["removidos"], 0)
        total = bot.db.execute("SELECT COUNT(*) FROM playlist_tracks_local WHERE playlist_id='pl-limpa'").fetchone()[0]
        self.assertEqual(total, 2)

    def test_playlist_de_outra_conta_responde_404(self):
        outro = _usuario(f"o{time.time_ns() % 10**9}")
        _playlist(outro, "pl-alheia")

        r = self.cliente.post("/api/playlists/pl-alheia/duplicados/remover", json={})

        self.assertEqual(r.status_code, 404)


HARNESS_M3U = r"""
let exportado = null;
global.TikMusicFiles = {exportarTexto: (nome, mime, texto) => { exportado = {nome, mime, texto}; }};
global.window = {TikMusicFiles: global.TikMusicFiles};
global.toast = () => {};
"""


@unittest.skipUnless(shutil.which("node"), "Node.js não instalado")
class M3UTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = PAINEL_JS.read_text(encoding="utf-8")
        inicio = js.index("function exportarM3U(")
        fim = js.index("\n}\n", inicio) + 2
        cls.codigo = js[inicio:fim]

    def _rodar(self, itens):
        script = (f"{HARNESS_M3U}\n{self.codigo}\n"
                  f"exportarM3U('Minha lista', {json.dumps(itens)});\n"
                  "console.log(JSON.stringify(exportado));")
        saida = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return json.loads(saida.stdout.strip().splitlines()[-1])

    def test_gera_extm3u_com_extinf_e_origem(self):
        arquivo = self._rodar([
            {"vid": "abc", "titulo": "Primeira", "artista": "Ana", "duracao": 182,
             "source_url": "https://upload.wikimedia.org/a.mp3"},
            {"vid": "def", "titulo": "Segunda", "artista": "", "duracao": 0, "source_url": ""},
        ])

        self.assertEqual(arquivo["nome"], "Minha lista.m3u8")
        self.assertEqual(arquivo["mime"], "audio/x-mpegurl")
        linhas = arquivo["texto"].strip().splitlines()
        self.assertEqual(linhas[0], "#EXTM3U")
        self.assertEqual(linhas[1], "#EXTINF:182,Ana - Primeira")
        self.assertEqual(linhas[2], "https://upload.wikimedia.org/a.mp3")
        self.assertEqual(linhas[3], "#EXTINF:0,Segunda")
        self.assertEqual(linhas[4], "vybe:def")

    def test_lista_vazia_nao_exporta(self):
        self.assertIsNone(self._rodar([]))

    def test_menu_e_formulario_existem_no_painel(self):
        html = PAINEL_HTML.read_text(encoding="utf-8")
        for marca in ('id="bpl_menu_export_m3u"', 'id="bpl_menu_dup"', 'id="track_edit_form"',
                      'id="track_edit_titulo"', 'id="track_edit_artista"'):
            self.assertIn(marca, html)


class ComandosDoBotTests(unittest.TestCase):
    def setUp(self):
        self.uid = _usuario(f"c{time.time_ns() % 10**9}")
        self.sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self.mensagens = []
        self.sessao.say = self.mensagens.append
        self._orig_buscar = bot.buscar_auto
        self.buscas = []

        async def buscar_falso(q, n=1):
            self.buscas.append(q)
            return []

        bot.buscar_auto = buscar_falso

    def tearDown(self):
        bot.buscar_auto = self._orig_buscar

    def _comando(self, texto, tid="fan", nome="Fã", eh_mod=False):
        asyncio.run(self.sessao.comando(texto, tid, nome, eh_mod))

    def test_help_lista_comandos_e_esconde_os_de_moderador(self):
        self._comando("!help")
        self.assertIn("!song", self.mensagens[-1])
        self.assertNotIn("!banir", self.mensagens[-1])

        self._comando("!ajuda", eh_mod=True)
        self.assertIn("!banir", self.mensagens[-1])

    def test_cooldown_impede_dois_pedidos_seguidos(self):
        self.sessao.cfg["cooldown_pedido"] = 30
        self._comando("!song Primeira")
        self._comando("!song Segunda")

        self.assertEqual(self.buscas, ["Primeira"])
        self.assertIn("espere", self.mensagens[-1])

    def test_moderador_ignora_o_cooldown(self):
        self.sessao.cfg["cooldown_pedido"] = 30
        self._comando("!song Primeira")
        self._comando("!song Segunda", eh_mod=True)

        self.assertEqual(self.buscas, ["Primeira", "Segunda"])

    def test_usuario_banido_nao_pede(self):
        self._comando("!banir @Troll", tid="dono", eh_mod=True)
        self.assertIn("troll", self.sessao.cfg["banidos"])

        self._comando("!song Qualquer", tid="Troll")
        self.assertEqual(self.buscas, [])

        self._comando("!liberar @troll", tid="dono", eh_mod=True)
        self.assertNotIn("troll", self.sessao.cfg["banidos"])

    def test_favorita_marca_a_faixa_atual(self):
        _faixa("atual001", "Tocando agora")
        bot.db.execute("INSERT OR REPLACE INTO biblioteca(uid,vid,tocadas,ultima,favorita) VALUES(?,?,0,0,0)",
                       (self.uid, "atual001"))
        bot.db.commit()
        self.sessao.atual = {"id": "atual001", "titulo": "Tocando agora"}

        self._comando("!favorita")

        favorita = bot.db.execute("SELECT favorita FROM biblioteca WHERE uid=? AND vid='atual001'",
                                  (self.uid,)).fetchone()["favorita"]
        self.assertEqual(favorita, 1)
        self.assertIn("Favoritada", self.mensagens[-1])

    def test_pular_e_alias_de_skip(self):
        chamadas = []

        async def pular_falso():
            chamadas.append(1)

        self.sessao.pular = pular_falso
        self._comando("!pular", eh_mod=True)

        self.assertEqual(chamadas, [1])

    def test_presente_coloca_o_pedido_no_topo(self):
        self.sessao.fila = [{"id": "a", "titulo": "A", "tid": "fan1"},
                            {"id": "b", "titulo": "B", "tid": "fan2"}]

        self.sessao.priorizar_por_presente("Fan2", "Fã 2")

        self.assertEqual([x["id"] for x in self.sessao.fila], ["b", "a"])
        self.assertIn("topo", self.mensagens[-1])

    def test_prioridade_desligada_nao_mexe_na_fila(self):
        self.sessao.cfg["prioridade_presente"] = False
        self.sessao.fila = [{"id": "a", "titulo": "A", "tid": "fan1"},
                            {"id": "b", "titulo": "B", "tid": "fan2"}]

        self.sessao.priorizar_por_presente("fan2", "Fã 2")

        self.assertEqual([x["id"] for x in self.sessao.fila], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
