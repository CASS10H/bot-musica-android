"""Testa o fluxo de download do painel (JS) sem aparelho.

O painel é uma página única: em vez de subir navegador, extraímos as funções de
download do `painel.html` e rodamos no Node com stubs de `api`, `toast` e da ponte
nativa. Foi assim que apareceu o bug do "Baixar playlist" (botão nulo).
"""
from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAINEL_JS = Path(__file__).resolve().parents[2] / "assets" / "bot-musica" / "js" / "painel.js"

HARNESS = r"""
const argumentos = process.argv.slice(1);
const modo = argumentos.includes('cancelar') ? 'cancelar' : 'playlist';
const estado = {dlInfo: {}, savedDownloads: [], toasts: []};
global.window = global;
global.dlInfo = estado.dlInfo;
global.savedDownloads = estado.savedDownloads;
global.toasts = estado.toasts;
global.S = {};
global.spotdlAuto = false;
global.plTracksAtual = [
  {vid: 'aaaaaaaaaa', titulo: 'Primeira', artista: 'A'},
  {vid: 'bbbbbbbbbb', titulo: 'Segunda', artista: 'B'},
];
global.sleep = () => Promise.resolve();
global.toast = (m, tipo) => estado.toasts.push({m, tipo});
global.dlPintar = () => {};
global.loadDownloads = async () => {};
global.TikMusicFiles = {
  salvarDownload: (token, nome, id) => {
    estado.savedDownloads.push({id, nome});
    estado.dlInfo[id] = {fase: 'ok', pct: 100, msg: 'Salvo', token: ''};
  },
};
let proximoToken = 0;
global.api = async (rota, corpo) => {
  if (rota === '/api/download/iniciar') return {ok: true, token: 'tok' + (++proximoToken)};
  if (rota.startsWith('/api/download/status/')) {
    if (modo === 'cancelar') {
      const id = Object.keys(estado.dlInfo)[0];
      if (estado.dlInfo[id]) estado.dlInfo[id].cancelar = true;
      return {ok: false, erro: 'Download não encontrado.'};
    }
    const id = Object.keys(estado.dlInfo).find(k => estado.dlInfo[k].token === rota.split('/').pop());
    return {ok: true, estado: 'pronto', nome_arquivo: 'audio.m4a', nome: id + '.m4a'};
  }
  return {ok: true};
};
"""

DRIVER = r"""
(async () => {
  let excecao = '';
  try {
    if (modo === 'playlist') {
      await baixarPlaylistInteira({innerHTML: 'Baixar', disabled: false});
    } else if (modo === 'cancelar') {
      await baixarManual(null, 'aaaaaaaaaa', {titulo: 'Primeira'});
    }
  } catch (e) { excecao = String(e && e.message || e); }
  console.log(JSON.stringify({
    excecao,
    salvos: estado.savedDownloads.length,
    toasts: estado.toasts.map(t => t.m),
  }));
})();
"""


def _funcao(html: str, nome: str) -> str:
    inicio = html.index(f"async function {nome}(")
    fim = html.index("\nasync function ", inicio + 10)
    return html[inicio:fim]


@unittest.skipUnless(shutil.which("node"), "Node.js não instalado")
class PainelDownloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = PAINEL_JS.read_text(encoding="utf-8")
        cls.codigo = "\n".join([_funcao(cls.js, "baixarManual"),
                                _funcao(cls.js, "baixarPlaylistInteira")])

    def rodar(self, modo: str) -> dict:
        script = f"{HARNESS}\n{self.codigo}\n{DRIVER}"
        saida = subprocess.run(["node", "-e", script, modo],
                               capture_output=True, text=True, timeout=90)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return json.loads(saida.stdout.strip().splitlines()[-1])

    def test_playlist_baixa_todas_as_faixas(self):
        resultado = self.rodar("playlist")
        self.assertEqual(resultado["excecao"], "")
        self.assertEqual(resultado["salvos"], 2)
        self.assertIn("Playlist offline: 2 salvas.", resultado["toasts"])

    def test_cancelar_nao_vira_erro(self):
        resultado = self.rodar("cancelar")
        self.assertEqual(resultado["excecao"], "")
        self.assertIn("Download cancelado.", resultado["toasts"])
        self.assertNotIn("Download não encontrado.", resultado["toasts"])


if __name__ == "__main__":
    unittest.main()
