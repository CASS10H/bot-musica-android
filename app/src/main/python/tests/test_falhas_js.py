"""1.9.2: aviso de falhas na bandeja e selo "offline" da fila, sem navegador.

Como no teste do arrasto, as funções puras do `painel.js` rodam no Node com um
DOM mínimo; o clique em si fica para o aparelho.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAINEL_JS = Path(__file__).resolve().parents[2] / "assets" / "bot-musica" / "js" / "painel.js"

HARNESS = r"""
const nos = {};
function el(sel) {
  if (!nos[sel]) {
    nos[sel] = {
      innerHTML: '', _oculto: null,
      classList: {
        toggle(classe, ligado) { nos[sel]._oculto = ligado; },
        contains() { return !!nos[sel]._oculto; },
      },
    };
  }
  return nos[sel];
}
global.$ = el;
global.esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
global.cover = id => `<capa:${id}>`;
global.ic = nome => `<i:${nome}>`;
global.fmt = s => `0:${String(s).padStart(2, '0')}`;

const saida = {};

pintarFalhas([]);
saida.vazio = { oculto: el('#ftray-falhas').classList.contains(), txt: el('#ftray-falhas-txt').innerHTML };

pintarFalhas([{ id: 'a', titulo: 'Primeira', motivo: 'modo offline' }]);
saida.uma = { oculto: el('#ftray-falhas').classList.contains(), txt: el('#ftray-falhas-txt').innerHTML };

pintarFalhas([{ id: 'a', titulo: 'A', motivo: 'modo offline' },
              { id: 'b', titulo: 'B', motivo: 'modo offline' }]);
saida.varias = { oculto: el('#ftray-falhas').classList.contains(), txt: el('#ftray-falhas-txt').innerHTML };

pintarFalhas([{ id: 'a', titulo: 'A', motivo: 'modo offline' },
              { id: 'b', titulo: 'B', motivo: 'não foi possível baixar' }]);
saida.motivos = el('#ftray-falhas-txt').innerHTML;

filaOffline = new Set(['baixada']);
saida.linhaBaixada = ftrayLinha({ id: 'baixada', titulo: 'Baixada', artista: 'X', duracao: 30 }, 0);
saida.linhaRede = ftrayLinha({ id: 'solneta', titulo: 'Só rede', artista: 'X', duracao: 30 }, 1);

console.log(JSON.stringify(saida));
"""


def _funcao(js: str, nome: str) -> str:
    inicio = js.index(f"function {nome}(")
    fim = js.index("\n}", inicio) + 2
    return js[inicio:fim]


def _const_ate(js: str, inicio_marca: str, fim_marca: str) -> str:
    inicio = js.index(inicio_marca)
    fim = js.index(fim_marca, inicio)
    return js[inicio:fim].rstrip().rstrip(";")


@unittest.skipUnless(shutil.which("node"), "Node.js não instalado")
class AvisoDeFalhasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = PAINEL_JS.read_text(encoding="utf-8")
        cls.codigo = "\n".join([
            _const_ate(js, "let filaOffline", "const ftrayLinha"),
            _const_ate(js, "const ftrayLinha", "let ftraySig"),
            _funcao(js, "pintarFalhas"),
        ])

    def rodar(self) -> dict:
        saida = subprocess.run(["node", "-e", f"{self.codigo}\n{HARNESS}"],
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return json.loads(saida.stdout.strip().splitlines()[-1])

    def test_sem_falhas_o_aviso_fica_escondido(self):
        self.assertEqual(self.rodar()["vazio"], {"oculto": True, "txt": ""})

    def test_uma_falha_mostra_o_titulo_e_o_motivo(self):
        uma = self.rodar()["uma"]
        self.assertFalse(uma["oculto"])
        self.assertIn("Primeira", uma["txt"])
        self.assertIn("modo offline", uma["txt"])

    def test_varias_falhas_mostram_a_contagem(self):
        varias = self.rodar()["varias"]
        self.assertFalse(varias["oculto"])
        self.assertIn("2 músicas", varias["txt"])

    def test_motivos_diferentes_nao_mentem_sobre_a_causa(self):
        self.assertIn("erro", self.rodar()["motivos"])

    def test_selo_offline_so_na_faixa_baixada(self):
        saida = self.rodar()
        self.assertIn("tray-off", saida["linhaBaixada"])
        self.assertNotIn("tray-off", saida["linhaRede"])


if __name__ == "__main__":
    unittest.main()
