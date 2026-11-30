"""2.3: cartões "Outro aparelho" e "Contas e uso" no painel.

Confere que todo botão novo tem listener e roda o envio de comando no Node, que é
onde o corpo do POST e a mensagem de erro de fato aparecem.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

PASTA = Path(__file__).resolve().parents[2] / "assets" / "bot-musica"
PAINEL_JS = PASTA / "js" / "painel.js"
PAINEL_HTML = PASTA / "painel.html"


def _js() -> str:
    return PAINEL_JS.read_text(encoding="utf-8")


def _corpo(nome: str) -> str:
    js = _js()
    for marca in (f"function {nome}(", f"const {nome} = "):
        if marca in js:
            inicio = js.index(marca)
            if js[:inicio].rstrip().endswith("async"):
                inicio = js.rindex("async", 0, inicio)
            return js[inicio:js.index("\n}\n", inicio) + 3]
    raise AssertionError(f"{nome} não existe no painel.js")


class EstruturaTests(unittest.TestCase):
    def test_ids_existem_no_html(self):
        html = PAINEL_HTML.read_text(encoding="utf-8")
        for ident in ("remoto-card", "remoto-play", "remoto-pause", "remoto-anterior",
                      "remoto-pular", "remoto-receber", "remoto-status",
                      "sis-admin", "convites-card"):
            self.assertIn(f'id="{ident}"', html)

    def test_botoes_do_remoto_tem_listener(self):
        js = _js()
        for ident in ("remoto-play", "remoto-pause", "remoto-anterior", "remoto-pular"):
            self.assertIn(f"$('#{ident}').addEventListener", js)
        self.assertIn("$('#remoto-receber').addEventListener", js)

    def test_convites_so_aparecem_para_admin(self):
        corpo = _corpo("carregarConvites")

        self.assertIn("TikMusicAuth.souAdmin", corpo)
        self.assertIn("display = 'none'", corpo)

    def test_recebimento_e_persistido(self):
        corpo = _corpo("ligarRecebimentoRemoto")

        self.assertIn("localStorage.setItem(REMOTO_RECEBER", corpo)
        self.assertIn("setInterval(consultarRemoto, 5000)", corpo)
        self.assertIn("clearInterval(remotoTimer)", corpo)

    def test_aba_sistema_carrega_convites_e_atualizacoes(self):
        self.assertIn("if (tab === 'sis') { carregarConvites(); carregarAtualizacoes(false);", _js())
        self.assertNotIn("carregarAdminUsuarios", _js())


@unittest.skipUnless(shutil.which("node"), "Node.js não instalado")
class EnvioNoNodeTests(unittest.TestCase):
    def _rodar(self, resposta_api):
        corpo = _corpo("enviarRemoto")
        script = f"""
let pedido = null;
const mensagens = [];
global.document = {{}};
global.$ = () => null;
global.toast = (texto, tipo) => mensagens.push([texto, tipo || '']);
global.api = async (caminho, b, metodo) => {{
  pedido = {{caminho, b, metodo}};
  if ({json.dumps(resposta_api)} === 'falha') throw new Error('Sem rede.');
  return {{ok: true}};
}};
{corpo}
enviarRemoto('pause').then(() => console.log(JSON.stringify({{pedido, mensagens}})));
"""
        saida = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return json.loads(saida.stdout.strip().splitlines()[-1])

    def test_manda_o_comando_para_o_backend(self):
        resultado = self._rodar("ok")

        self.assertEqual(resultado["pedido"]["caminho"], "/api/remoto")
        self.assertEqual(resultado["pedido"]["b"], {"comando": "pause"})
        self.assertEqual(resultado["mensagens"][0][0], "Pausar enviado para o outro aparelho")

    def test_falha_vira_toast_de_erro(self):
        resultado = self._rodar("falha")

        self.assertEqual(resultado["mensagens"][0], ["Sem rede.", "err"])


if __name__ == "__main__":
    unittest.main()
