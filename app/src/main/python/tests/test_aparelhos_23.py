"""2.3: fila entre aparelhos, controle remoto e lista de contas do admin.

A fila e os comandos viajam no JSON de `user_settings`, então os testes trocam o
`sb_request` por um dublê que guarda o "banco" da conta em memória.
"""
from __future__ import annotations

import os
import tempfile
import time
import unittest

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-aparelhos23-"))

import bot  # noqa: E402
import social  # noqa: E402


class _Nuvem:
    """user_settings + profiles em memória, com o mesmo contrato do sb_request."""

    def __init__(self):
        self.settings = {}
        self.updated = {}
        self.profiles = []
        self.playlists = []
        self.historico = []
        self.devices = []
        self.chamadas = []

    async def __call__(self, token, method, tabela, params=None, payload=None, prefer=None):
        self.chamadas.append((method, tabela, params, payload))
        uid = ""
        if params and isinstance(params.get("user_id"), str):
            uid = params["user_id"].removeprefix("eq.")
        if not uid and isinstance(payload, dict):
            uid = str(payload.get("user_id") or "")
        if tabela.startswith("user_settings"):
            if method == "GET":
                if uid not in self.settings:
                    return []
                return [{"settings": self.settings[uid], "updated_at": self.updated.get(uid, "")}]
            if method in ("POST", "PATCH"):
                self.settings[uid] = payload["settings"]
                self.updated[uid] = payload.get("updated_at", self.updated.get(uid, ""))
                return None
        if tabela.startswith("profiles"):
            return self.profiles if method == "GET" else None
        if tabela.startswith("playlists"):
            return self.playlists if method == "GET" else None
        if tabela.startswith("play_history"):
            return self.historico if method == "GET" else None
        if tabela.startswith("devices"):
            return self.devices if method == "GET" else None
        return [] if method == "GET" else None


class _Base(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        self.nuvem = _Nuvem()
        self._orig_sb = bot.sb_request
        bot.sb_request = self.nuvem
        cur = bot.db.execute("INSERT INTO usuarios(nome,senha,sal,cfg,overlay,criado) VALUES(?,?,?,?,?,?)",
                             (f"a{time.time_ns() % 10**9}", "h", "s", "{}", "{}", time.time()))
        bot.db.commit()
        self.uid = cur.lastrowid
        self.sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self.sessao.supabase_uid = f"uid-{self.uid}"
        self.sessao.supabase_token = "token"
        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        # O perfil agora é criado por `social`, que fala HTTP direto: o mesmo dublê
        # atende os dois caminhos para o teste não tocar na nuvem.
        self._orig_lista, self._orig_pedido = social._lista, social._pedido
        social._lista = self._social_lista
        social._pedido = self._social_pedido
        self.cliente = TestClient(bot.app)

    async def _social_lista(self, token, tabela, **params):
        return await self.nuvem(token, "GET", tabela, params=params) or []

    async def _social_pedido(self, token, metodo, caminho, params=None, corpo=None, prefer=None):
        return await self.nuvem(token, metodo, caminho, params=params, payload=corpo, prefer=prefer)

    def tearDown(self):
        bot.auth = self._orig_auth
        bot.sb_request = self._orig_sb
        social._lista, social._pedido = self._orig_lista, self._orig_pedido


def _faixa(vid, titulo="Musica", artista="Ana"):
    bot.db.execute("INSERT OR REPLACE INTO faixas(id,titulo,artista,duracao,arquivo,tamanho,usada) "
                   "VALUES(?,?,?,180,NULL,0,0)", (vid, titulo, artista))
    bot.db.commit()


class FilaTests(_Base):
    def test_snapshot_enxuga_e_limita(self):
        for i in range(3):
            _faixa(f"snap{i}")
            self.sessao.fila.append({"id": f"snap{i}", "titulo": f"T{i}", "artista": "Ana",
                                     "duracao": 100, "por": "chat", "tid": "u1",
                                     "avatar": "x", "pedido_em": 1.0})
        self.sessao.fila.append({"titulo": "sem id"})

        fila = self.sessao.fila_para_sync()

        self.assertEqual([x["id"] for x in fila["itens"]], ["snap0", "snap1", "snap2"])
        self.assertNotIn("avatar", fila["itens"][0])
        self.assertNotIn("pedido_em", fila["itens"][0])
        self.assertTrue(fila["atualizado"])

    def test_snapshot_respeita_o_limite(self):
        for i in range(bot.FILA_SYNC_MAX + 5):
            self.sessao.fila.append({"id": f"m{i}", "titulo": "x"})

        self.assertEqual(len(self.sessao.fila_para_sync()["itens"]), bot.FILA_SYNC_MAX)

    def test_aplicar_ignora_faixa_fora_da_biblioteca(self):
        _faixa("dentro")

        aplicados = self.sessao.aplicar_fila_sync([
            {"id": "dentro", "titulo": "Dentro", "artista": "Ana", "duracao": 90},
            {"id": "fora", "titulo": "Fora"},
            {"titulo": "sem id"},
            "lixo",
        ])

        self.assertEqual(aplicados, 1)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["dentro"])
        self.assertEqual(self.sessao.fila[0]["por"], "sincronizada")

    def test_sync_envia_a_fila_quando_nao_ha_nada_mais_novo(self):
        _faixa("env1")
        self.sessao.fila.append({"id": "env1", "titulo": "Enviada", "artista": "Ana", "duracao": 100})

        resposta = self.cliente.post("/api/supabase/sync")

        self.assertEqual(resposta.status_code, 200, resposta.text)
        enviada = self.nuvem.settings[self.sessao.supabase_uid][bot.FILA_CHAVE]
        self.assertEqual([x["id"] for x in enviada["itens"]], ["env1"])

    def test_sync_adota_a_fila_do_outro_aparelho(self):
        _faixa("rem1")
        _faixa("rem2")
        self.nuvem.settings[self.sessao.supabase_uid] = {
            bot.FILA_CHAVE: {"atualizado": "2999-01-01T00:00:00+00:00",
                             "itens": [{"id": "rem1", "titulo": "Remota", "artista": "Bia"},
                                       {"id": "rem2", "titulo": "Outra", "artista": "Bia"}]},
        }

        resposta = self.cliente.post("/api/supabase/sync")

        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["rem1", "rem2"])

    def test_sync_nao_sobrescreve_fila_mais_nova_com_antiga(self):
        _faixa("novo")
        self.nuvem.settings[self.sessao.supabase_uid] = {
            bot.FILA_CHAVE: {"atualizado": "2000-01-01T00:00:00+00:00",
                             "itens": [{"id": "velho", "titulo": "Velha"}]},
        }
        self.sessao.cfg[bot.FILA_CHAVE] = {"atualizado": "2025-01-01T00:00:00+00:00",
                                           "itens": [{"id": "novo"}]}
        self.sessao.fila.append({"id": "novo", "titulo": "Nova", "artista": "Ana", "duracao": 60})

        resposta = self.cliente.post("/api/supabase/sync")

        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertEqual([x["id"] for x in self.sessao.fila], ["novo"])


class RemotoTests(_Base):
    def test_comando_invalido_e_recusado(self):
        self.assertEqual(self.cliente.post("/api/remoto", json={"comando": "explodir"}).status_code, 400)

    def test_sem_conta_nao_envia(self):
        self.sessao.supabase_token = ""

        resposta = self.cliente.post("/api/remoto", json={"comando": "pause"})

        self.assertEqual(resposta.status_code, 401)

    def test_envia_comando_para_o_outro_aparelho(self):
        resposta = self.cliente.post("/api/remoto", json={"comando": "pause"})

        self.assertEqual(resposta.status_code, 200, resposta.text)
        gravado = self.nuvem.settings[self.sessao.supabase_uid][bot.REMOTO_CHAVE]
        self.assertEqual(gravado["comando"], "pause")
        self.assertFalse(gravado["executado"])
        self.assertEqual(gravado["de"], bot._device_id(self.sessao.supabase_uid))

    def test_primeira_vez_cria_a_linha_de_ajustes(self):
        resposta = self.cliente.post("/api/remoto", json={"comando": "play"})

        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIn(bot.REMOTO_CHAVE, self.nuvem.settings[self.sessao.supabase_uid])
        metodos = [(m, t) for m, t, _, _ in self.nuvem.chamadas if t.startswith("user_settings")]
        self.assertEqual(metodos[-1][0], "POST")

    def test_envio_preserva_os_outros_ajustes(self):
        self.nuvem.settings[self.sessao.supabase_uid] = {"volume": 42, "autoplay": False}

        self.cliente.post("/api/remoto", json={"comando": "play"})

        gravado = self.nuvem.settings[self.sessao.supabase_uid]
        self.assertEqual(gravado["volume"], 42)
        self.assertIn(bot.REMOTO_CHAVE, gravado)

    def test_recebe_e_executa_uma_vez(self):
        self.nuvem.settings[self.sessao.supabase_uid] = {
            bot.REMOTO_CHAVE: {"comando": "volume", "de": "outro-aparelho",
                               "volume": 35, "executado": False},
        }

        primeira = self.cliente.get("/api/remoto")
        segunda = self.cliente.get("/api/remoto")

        self.assertEqual(primeira.json()["comando"], "volume")
        self.assertEqual(self.sessao.volume, 35)
        self.assertEqual(segunda.json()["comando"], "")
        self.assertTrue(self.nuvem.settings[self.sessao.supabase_uid][bot.REMOTO_CHAVE]["executado"])

    def test_ignora_o_proprio_comando(self):
        self.nuvem.settings[self.sessao.supabase_uid] = {
            bot.REMOTO_CHAVE: {"comando": "pular", "de": bot._device_id(self.sessao.supabase_uid),
                               "executado": False},
        }

        self.assertEqual(self.cliente.get("/api/remoto").json()["comando"], "")

    def test_pause_desliga_o_player(self):
        self.sessao.tocando = True
        self.sessao.pausado = False
        self.nuvem.settings[self.sessao.supabase_uid] = {
            bot.REMOTO_CHAVE: {"comando": "pause", "de": "outro", "executado": False},
        }

        self.cliente.get("/api/remoto")

        self.assertTrue(self.sessao.pausado)

    def test_anterior_volta_do_historico(self):
        _faixa("ant1")
        self.sessao.historico.appendleft({"id": "ant1", "titulo": "Anterior", "artista": "Ana",
                                          "duracao": 100, "quando": time.time()})
        self.nuvem.settings[self.sessao.supabase_uid] = {
            bot.REMOTO_CHAVE: {"comando": "anterior", "de": "outro", "executado": False},
        }

        resposta = self.cliente.get("/api/remoto")

        self.assertTrue(resposta.json()["aplicado"])
        self.assertEqual(self.sessao.fila[0]["id"], "ant1")


class AdminTests(_Base):
    def test_sem_papel_admin_e_403(self):
        self.assertEqual(self.cliente.get("/api/admin/usuarios").status_code, 403)

    def test_admin_ve_contagem_de_uso(self):
        eu = self.sessao.supabase_uid
        self.nuvem.profiles = [{"id": eu, "display_name": "Eu"},
                               {"id": "outra", "display_name": "Outra pessoa"}]
        self.nuvem.playlists = [{"user_id": eu}, {"user_id": "outra"}, {"user_id": "outra"}]
        self.nuvem.historico = [{"user_id": "outra"}] * 5
        self.nuvem.devices = [{"user_id": eu}, {"user_id": "outra"}]
        self._orig_admin = bot.eh_admin
        bot.eh_admin = lambda token: True
        try:
            resposta = self.cliente.get("/api/admin/usuarios")
        finally:
            bot.eh_admin = self._orig_admin

        self.assertEqual(resposta.status_code, 200, resposta.text)
        dados = resposta.json()
        por_nome = {u["nome"]: u for u in dados["usuarios"]}
        self.assertEqual(por_nome["Eu"]["playlists"], 1)
        self.assertEqual(por_nome["Outra pessoa"]["playlists"], 2)
        self.assertEqual(por_nome["Outra pessoa"]["escutas"], 5)
        self.assertTrue(por_nome["Eu"]["sou_eu"])
        self.assertFalse(por_nome["Outra pessoa"]["sou_eu"])
        self.assertEqual(dados["aviso"], "")

    def test_lista_curta_avisa_sobre_politica(self):
        self.nuvem.profiles = [{"id": self.sessao.supabase_uid, "display_name": "Eu"}]
        self._orig_admin = bot.eh_admin
        bot.eh_admin = lambda token: True
        try:
            dados = self.cliente.get("/api/admin/usuarios").json()
        finally:
            bot.eh_admin = self._orig_admin

        self.assertEqual(dados["total"], 1)
        self.assertIn("política", dados["aviso"])


if __name__ == "__main__":
    unittest.main()
