import asyncio
import json
import tempfile
import unittest
from unittest.mock import patch

import httpx
import spotify_lookup
from spotify_lookup import ErroSpotify, extrair_id, metadados

CLIENTE_HTTPX = httpx.Client
TRACK_ID = "4cOdK2wGLETKBW3PvgPWqT"


def pagina_embed(titulo, artistas, duracao_ms):
    dados = {"props": {"pageProps": {"state": {"data": {"entity": {
        "name": titulo, "artists": [{"name": a} for a in artistas], "duration": duracao_ms,
    }}}}}}
    return f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(dados)}</script></html>'


class Transporte(httpx.BaseTransport):
    def __init__(self, por_url):
        self.por_url = por_url

    def handle_request(self, request):
        for trecho, resposta in self.por_url.items():
            if trecho in str(request.url):
                status, corpo = resposta
                return httpx.Response(status, text=corpo)
        return httpx.Response(404, text="")


def cliente_falso(transporte):
    def cliente(**kwargs):
        kwargs.pop("timeout", None)
        return CLIENTE_HTTPX(transport=transporte, timeout=5)
    return cliente


class ExtrairIdTests(unittest.TestCase):
    def test_aceita_link_uri_e_id(self):
        for valor in (f"https://open.spotify.com/track/{TRACK_ID}",
                      f"https://open.spotify.com/intl-pt/track/{TRACK_ID}?si=abc",
                      f"spotify:track:{TRACK_ID}",
                      TRACK_ID):
            self.assertEqual(extrair_id(valor), TRACK_ID)

    def test_recusa_o_que_nao_e_faixa(self):
        for valor in ("", "   ", "https://open.spotify.com/album/abc", "nao é link",
                      "https://youtube.com/watch?v=x"):
            self.assertEqual(extrair_id(valor), "")


class MetadadosTests(unittest.TestCase):
    def test_le_nome_artistas_e_duracao_da_pagina_de_embed(self):
        transporte = Transporte({"/embed/track/": (
            200, pagina_embed("Never Gonna Give You Up", ["Rick Astley"], 213573))})
        with patch.object(spotify_lookup.httpx, "Client", cliente_falso(transporte)):
            meta = metadados(f"https://open.spotify.com/track/{TRACK_ID}")
        self.assertEqual(meta["titulo"], "Never Gonna Give You Up")
        self.assertEqual(meta["artista"], "Rick Astley")
        self.assertEqual(meta["duracao"], 213)

    def test_usa_oembed_quando_o_embed_nao_traz_dados(self):
        transporte = Transporte({
            "/embed/track/": (200, "<html>vazio</html>"),
            "oembed": (200, json.dumps({"title": "Faixa Teste", "thumbnail_url": "https://img/1"})),
        })
        with patch.object(spotify_lookup.httpx, "Client", cliente_falso(transporte)):
            meta = metadados(f"https://open.spotify.com/track/{TRACK_ID}")
        self.assertEqual(meta["titulo"], "Faixa Teste")
        self.assertEqual(meta["artista"], "")
        self.assertEqual(meta["fonte"], "oembed")

    def test_falha_quando_nada_e_encontrado(self):
        transporte = Transporte({"/embed/track/": (500, ""), "oembed": (404, "")})
        with patch.object(spotify_lookup.httpx, "Client", cliente_falso(transporte)):
            with self.assertRaises(ErroSpotify):
                metadados(f"https://open.spotify.com/track/{TRACK_ID}")

    def test_recusa_link_invalido_sem_rede(self):
        with self.assertRaises(ErroSpotify):
            metadados("https://open.spotify.com/album/xyz")


class EscolhaNoYoutubeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        import os
        os.environ.setdefault("BOT_DATA_DIR", cls._tmp.name)
        import bot
        cls.bot = bot

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @staticmethod
    def _req(dados):
        class Req:
            async def json(self_inner):
                return dados
        return Req()

    def test_prefere_titulo_artista_e_duracao_parecidos(self):
        candidatos = [
            {"id": "aaaaaaaaaaa", "titulo": "Rick Astley - Never Gonna Give You Up (Live 1987)", "artista": "Rick Astley", "duracao": 300},
            {"id": "bbbbbbbbbbb", "titulo": "Never Gonna Give You Up", "artista": "Rick Astley", "duracao": 214},
            {"id": "ccccccccccc", "titulo": "Never Gonna Give You Up (Cover)", "artista": "Outro Cara", "duracao": 205},
        ]
        escolhido = self.bot._escolher_candidato(candidatos, "Never Gonna Give You Up", "Rick Astley", 213)
        self.assertEqual(escolhido["id"], "bbbbbbbbbbb")

    def test_sem_candidatos_devolve_none(self):
        self.assertIsNone(self.bot._escolher_candidato([], "X", "Y", 0))

    def test_resolve_link_do_spotify_no_youtube(self):
        meta = {"titulo": "Never Gonna Give You Up", "artista": "Rick Astley", "duracao": 213}
        candidatos = [{"id": "bbbbbbbbbbb", "titulo": "Never Gonna Give You Up",
                       "artista": "Rick Astley", "duracao": 214}]
        with patch.object(self.bot.spotify_lookup, "metadados", return_value=meta), \
                patch.object(self.bot, "_buscar_sync", return_value=candidatos) as busca:
            escolhido, titulo, artista, duracao = asyncio.run(
                self.bot._resolver_spotify(f"https://open.spotify.com/track/{TRACK_ID}", "", "", 0))
        self.assertEqual(escolhido["id"], "bbbbbbbbbbb")
        self.assertEqual((titulo, artista, duracao), ("Never Gonna Give You Up", "Rick Astley", 213))
        busca.assert_called_once()
        self.assertIn("Rick Astley", busca.call_args[0][0])

    def test_rota_usa_a_faixa_resolvida_e_nao_exige_duracao_no_payload(self):
        # Regressão: a rota consultava a faixa sem a coluna duracao e estourava
        # IndexError quando o painel não enviava "duracao".
        bot = self.bot
        vid_salvo = "dQw4w9WgXcQ"
        bot.db.execute("INSERT OR IGNORE INTO faixas(id,titulo,artista,duracao,arquivo,tamanho,usada)"
                       " VALUES(?,?,?,?,NULL,0,0)", (vid_salvo, "Never Gonna Give You Up", "Rick Astley", 213))
        bot.db.commit()
        enfileirado = {}
        original_auth, original_iniciar = bot.auth, bot.GER_DL.iniciar
        bot.auth = lambda req: type("S", (), {"uid": 5})()
        bot.GER_DL.iniciar = lambda uid, vid, titulo="", artista="", origem="manual", **kw: (
            enfileirado.update(vid=vid, origem=origem) or ("tok", False))
        try:
            resposta = asyncio.run(bot.api_dl_iniciar(self._req({
                "id": vid_salvo, "titulo": "Never Gonna Give You Up",
                "artista": "Rick Astley", "origem": "automatico", "motor": "spotdl"})))
        finally:
            bot.auth, bot.GER_DL.iniciar = original_auth, original_iniciar
        self.assertTrue(resposta["ok"], resposta)
        self.assertEqual(resposta["motor"], "ytdlp")
        self.assertEqual(enfileirado, {"vid": vid_salvo, "origem": "automatico"})

    def test_link_do_spotify_enfileira_o_video_do_youtube(self):
        bot = self.bot
        meta = {"titulo": "Never Gonna Give You Up", "artista": "Rick Astley", "duracao": 213}
        candidatos = [{"id": "bbbbbbbbbbb", "titulo": "Never Gonna Give You Up",
                       "artista": "Rick Astley", "duracao": 214}]
        enfileirado = {}
        original_auth, original_iniciar = bot.auth, bot.GER_DL.iniciar
        bot.auth = lambda req: type("S", (), {"uid": 7})()
        bot.GER_DL.iniciar = lambda uid, vid, titulo="", artista="", origem="manual", **kw: (
            enfileirado.update(vid=vid, titulo=titulo, artista=artista) or ("tok", False))
        try:
            with patch.object(bot.spotify_lookup, "metadados", return_value=meta), \
                    patch.object(bot, "_buscar_sync", return_value=candidatos):
                resposta = asyncio.run(bot.api_dl_iniciar(self._req({
                    "id": "sd_abc123456", "origem": "manual",
                    "spotify_url": f"https://open.spotify.com/track/{TRACK_ID}"})))
        finally:
            bot.auth, bot.GER_DL.iniciar = original_auth, original_iniciar
        self.assertTrue(resposta["ok"], resposta)
        self.assertEqual(resposta["motor"], "interno")
        self.assertEqual(enfileirado["vid"], "bbbbbbbbbbb")
        self.assertEqual(enfileirado["artista"], "Rick Astley")

    def test_erro_claro_quando_a_busca_nao_acha_nada(self):
        meta = {"titulo": "Faixa Inexistente", "artista": "Ninguém", "duracao": 0}
        with patch.object(self.bot.spotify_lookup, "metadados", return_value=meta), \
                patch.object(self.bot, "_buscar_sync", return_value=[]):
            with self.assertRaises(ValueError):
                asyncio.run(self.bot._resolver_spotify(
                    f"https://open.spotify.com/track/{TRACK_ID}", "", "", 0))


if __name__ == "__main__":
    unittest.main()
