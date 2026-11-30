"""1.9.1: geometria do arrasto da fila e texto da soneca, sem navegador.

As funções puras do `painel.js` são extraídas e rodadas no Node, como no teste de
download: o resto do arrasto é DOM e `fetch`, o que o aparelho exercita de verdade.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAINEL_JS = Path(__file__).resolve().parents[2] / "assets" / "bot-musica" / "js" / "painel.js"

HARNESS = r"""
global.window = global;
const linhas = [
  {nome: 'a', getBoundingClientRect: () => ({top: 0, bottom: 100})},
  {nome: 'b', getBoundingClientRect: () => ({top: 100, bottom: 200})},
  {nome: 'c', getBoundingClientRect: () => ({top: 200, bottom: 300})},
];
const casos = [10, 55, 99, 150, 199, 250, 299, 320, -5].map(y => {
  const achada = linhaSobPonto(linhas, y);
  return [y, achada ? achada.nome : null];
});
console.log(JSON.stringify({
  casos,
  restante: [0, 59, 60, 61, 3599].map(fmtRestante),
}));
"""


def _funcao(js: str, nome: str) -> str:
    inicio = js.index(f"function {nome}(")
    fim = js.index("\n}", inicio) + 2
    return js[inicio:fim]


@unittest.skipUnless(shutil.which("node"), "Node.js não instalado")
class FilaArrastarTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = PAINEL_JS.read_text(encoding="utf-8")
        cls.codigo = "\n".join([_funcao(js, "linhaSobPonto"), _funcao(js, "fmtRestante")])

    def rodar(self) -> dict:
        saida = subprocess.run(["node", "-e", f"{self.codigo}\n{HARNESS}"],
                               capture_output=True, text=True, timeout=60)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return json.loads(saida.stdout.strip().splitlines()[-1])

    def test_ponto_cai_na_linha_certa(self):
        casos = dict(self.rodar()["casos"])
        self.assertEqual(casos[10], "a")
        self.assertEqual(casos[55], "a")
        self.assertEqual(casos[99], "a")
        self.assertEqual(casos[150], "b")
        self.assertEqual(casos[199], "b")
        self.assertEqual(casos[250], "c")
        self.assertEqual(casos[299], "c")

    def test_fora_da_lista_nao_move(self):
        casos = dict(self.rodar()["casos"])
        self.assertIsNone(casos[320])
        self.assertIsNone(casos[-5])

    def test_contagem_da_soneca(self):
        self.assertEqual(self.rodar()["restante"], ["0:00", "0:59", "1:00", "1:01", "59:59"])


if __name__ == "__main__":
    unittest.main()
