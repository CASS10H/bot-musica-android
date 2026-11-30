"""2.6.4: a pasta de downloads é do aparelho; a lista não some quando a conta muda."""
from __future__ import annotations

import json
import os
import tempfile
import time
import unittest

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-downloads26-"))

import bot  # noqa: E402


def _salvar(vid, titulo, dono="", bytes_=2048):
    """Grava um download como o Android faz: áudio + <id>.json (+ <id>.uid)."""
    bot.APP_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    audio = bot.APP_DOWNLOADS_DIR / f"{vid}-{titulo}.mp3"
    audio.write_bytes(b"\x00" * bytes_)
    (bot.APP_DOWNLOADS_DIR / f"{vid}.json").write_text(json.dumps({
        "id": vid, "titulo": titulo, "artista": "Ana", "arquivo": audio.name,
        "provedor": "wikimedia commons", "licenca_nome": "CC BY 4.0",
        "licenca_url": "https://creativecommons.org/licenses/by/4.0/",
        "fonte_url": "https://commons.wikimedia.org/wiki/File:X.mp3",
    }), encoding="utf-8")
    if dono:
        (bot.APP_DOWNLOADS_DIR / f"{vid}.uid").write_text(dono, encoding="utf-8")
    return audio


class _Base(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient

        bot.APP_DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
        for arquivo in bot.APP_DOWNLOADS_DIR.iterdir():
            if arquivo.is_file():
                arquivo.unlink()
        bot.vids_baixados(recarregar=True)
        cur = bot.db.execute(
            "INSERT INTO usuarios(nome,senha,sal,cfg,overlay,criado) VALUES(?,?,?,?,?,?)",
            (f"d{time.time_ns() % 10**9}", "h", "s", "{}", "{}", time.time()))
        bot.db.commit()
        self.uid = cur.lastrowid
        self.sessao = bot.Sessao(
            bot.db.execute("SELECT * FROM usuarios WHERE id=?", (self.uid,)).fetchone())
        self._orig_auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._orig_auth
        for arquivo in bot.APP_DOWNLOADS_DIR.iterdir():
            if arquivo.is_file():
                arquivo.unlink()


class ListagemTests(_Base):
    def test_lista_download_sem_dono(self):
        _salvar("aaaaaa1111", "Chuva")
        r = self.cliente.get("/api/downloads")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([i["id"] for i in r.json()], ["aaaaaa1111"])

    def test_lista_download_de_conta_anterior(self):
        """O caso do aparelho: arquivos marcados com outra conta ficavam invisíveis."""
        _salvar("bbbbbb2222", "Sol", dono="77")

        inteiros, problemas = bot.varre_downloads()
        self.assertIn("bbbbbb2222", inteiros)
        self.assertEqual(problemas["sem_metadado"], [])

        r = self.cliente.get("/api/downloads")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([i["id"] for i in r.json()], ["bbbbbb2222"],
                         "a lista precisa mostrar o que a verificação conta como íntegro")

    def test_espaco_conta_download_de_conta_anterior(self):
        _salvar("cccccc3333", "Mar", dono="77", bytes_=4096)
        espaco = self.cliente.get("/api/downloads/espaco").json()
        self.assertEqual(espaco["faixas"], 1)
        self.assertEqual(espaco["total_bytes"], 4096)

    def test_offline_status_conta_baixadas(self):
        _salvar("dddddd4444", "Lua", dono="77")
        self.assertEqual(self.cliente.get("/api/offline/status").json()["baixadas"], 1)

    def test_apagar_de_conta_anterior(self):
        _salvar("eeeeee5555", "Vento", dono="77")
        r = self.cliente.delete("/api/downloads/eeeeee5555")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse((bot.APP_DOWNLOADS_DIR / "eeeeee5555.json").exists())
        self.assertEqual(self.cliente.get("/api/downloads").json(), [])


if __name__ == "__main__":
    unittest.main()
