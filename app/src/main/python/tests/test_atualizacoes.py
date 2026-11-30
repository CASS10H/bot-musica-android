import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import atualizacoes

SHA = "a" * 64
MANIFESTO = {
    "atual": "9.9.9",
    "versoes": [{
        "versao": "9.9.9", "code": 99, "bytes": 1234, "sha256": SHA,
        "url": ("https://github.com/CASS10H/bot-musica-android"
                "/releases/download/v9.9.9/VYBE-9.9.9.apk"),
        "notas": ["teste"],
    }],
}


class _Manifesto(BaseHTTPRequestHandler):
    pedidos = 0

    def do_GET(self):
        type(self).pedidos += 1
        corpo = json.dumps(MANIFESTO).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):
        pass


class VersaoInstaladaTests(unittest.TestCase):
    def setUp(self):
        self.pasta = TemporaryDirectory()
        self.base = Path(self.pasta.name) / "bot-musica"
        self.base.mkdir()
        self.env = {k: os.environ.pop(k, None) for k in ("VYBE_APP_VERSION", "VYBE_APP_CODE")}

    def tearDown(self):
        for chave, valor in self.env.items():
            if valor is not None:
                os.environ[chave] = valor
        self.pasta.cleanup()

    def gravar(self, caminho, versao, code):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(json.dumps({"versao": versao, "code": code}), encoding="utf-8")

    def test_le_versao_json_no_diretorio_de_dados(self):
        self.gravar(self.base / "versao.json", "1.8.1", 43)
        dados = atualizacoes.versao_instalada(self.base)
        self.assertEqual((dados["versao"], dados["code"]), ("1.8.1", 43))

    def test_le_versao_json_um_nivel_acima(self):
        # Layout do Android antes do ajuste: o Kotlin gravava em filesDir.
        self.gravar(self.base.parent / "versao.json", "1.7.8", 41)
        dados = atualizacoes.versao_instalada(self.base)
        self.assertEqual((dados["versao"], dados["code"]), ("1.7.8", 41))

    def test_le_versao_json_em_subpasta(self):
        self.gravar(self.base / "bot-musica" / "versao.json", "1.7.7", 40)
        dados = atualizacoes.versao_instalada(self.base)
        self.assertEqual((dados["versao"], dados["code"]), ("1.7.7", 40))

    def test_sem_arquivo_fica_desconhecida(self):
        dados = atualizacoes.versao_instalada(self.base)
        self.assertEqual(dados["versao"], "desconhecida")
        self.assertEqual(dados["code"], 0)

    def test_arquivo_invalido_e_ignorado(self):
        (self.base / "versao.json").write_text("nao é json", encoding="utf-8")
        self.assertEqual(atualizacoes.versao_instalada(self.base)["versao"], "desconhecida")


class CacheDoManifestoTests(unittest.TestCase):
    def setUp(self):
        _Manifesto.pedidos = 0
        self.servidor = HTTPServer(("127.0.0.1", 0), _Manifesto)
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.servidor.server_port}/versoes.json"
        self.anteriores = {k: os.environ.get(k) for k in ("VYBE_UPDATE_URL",)}
        os.environ["VYBE_UPDATE_URL"] = self.url
        self.cache = dict(atualizacoes._cache)
        atualizacoes._cache.update({"quando": 0.0, "dados": None})
        self.pasta = TemporaryDirectory()

    def tearDown(self):
        self.servidor.shutdown()
        self.servidor.server_close()
        atualizacoes._cache.update(self.cache)
        for chave, valor in self.anteriores.items():
            if valor is None:
                os.environ.pop(chave, None)
            else:
                os.environ[chave] = valor
        self.pasta.cleanup()

    def test_reaproveita_manifesto_em_cache(self):
        base = Path(self.pasta.name)
        atualizacoes.estado(base)
        atualizacoes.estado(base)
        self.assertEqual(_Manifesto.pedidos, 1)

    def test_forcar_ignora_o_cache(self):
        base = Path(self.pasta.name)
        atualizacoes.estado(base)
        dados = atualizacoes.estado(base, forcar=True)
        self.assertEqual(_Manifesto.pedidos, 2)
        self.assertTrue(dados["ok"])
        self.assertEqual(dados["nova"]["versao"], "9.9.9")


if __name__ == "__main__":
    unittest.main()
