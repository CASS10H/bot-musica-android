"""2.0: as telas de espaço, backup e tempo de escuta montam o texto certo.

As funções de render do `painel.js` rodam no Node com um DOM mínimo e uma API
falsa; o clique real continua sendo conferido no aparelho.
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
  if (!nos[sel]) nos[sel] = { innerHTML: '', textContent: '' };
  return nos[sel];
}
global.$ = el;
global.esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
global.fmtBytes = n => {
  const v = Number(n) || 0;
  if (v >= 1048576) return (v / 1048576).toFixed(1).replace('.', ',') + ' MB';
  if (v >= 1024) return Math.round(v / 1024) + ' KB';
  return v + ' B';
};
global.api = async p => RESPOSTAS[p];
const RESPOSTAS = JSON.parse(process.env.RESPOSTAS);

(async () => {
  await loadEspaco();
  await loadBackups();
  await loadEscuta();
  console.log(JSON.stringify({
    espacoTotal: nos['#espaco-total'].textContent,
    espacoBarras: nos['#espaco-barras'].innerHTML,
    espacoArtistas: nos['#espaco-artistas'].textContent,
    espacoMaiores: nos['#espaco-maiores'].innerHTML,
    resumoArmazenamento: nos['#downloads-cache-summary'].textContent,
    backupLista: nos['#backup-lista'].innerHTML,
    escutaTotal: nos['#escuta-total'].textContent,
    escutaBarras: nos['#escuta-barras'].innerHTML,
  }));
})();
"""

ESPACO = {
    "ok": True, "total_bytes": 6000, "faixas": 3,
    "por_provedor": [{"provedor": "wikimedia commons", "rotulo": "Wikimedia Commons",
                      "bytes": 3000, "faixas": 1},
                     {"provedor": "", "rotulo": "Outros", "bytes": 2000, "faixas": 1},
                     {"provedor": "spotdl", "rotulo": "SpotDL", "bytes": 1000, "faixas": 1}],
    "por_artista": [{"artista": "Ana", "bytes": 4000, "faixas": 2},
                    {"artista": "Beto", "bytes": 2000, "faixas": 1}],
    "maiores": [{"id": "bbb222", "titulo": "Grande", "artista": "Ana", "bytes": 3000,
                 "provedor": "Wikimedia Commons"}],
}

BACKUPS = {"ok": True, "itens": [{"nome": "vybe-2026-11-24T03-10-00.json", "bytes": 2048,
                                  "modificado": 1763953800}]}

ESCUTA = {"ok": True,
          "dias": [{"data": "2026-11-22", "rotulo": "22/11", "segundos": 0, "faixas": 0},
                   {"data": "2026-11-23", "rotulo": "23/11", "segundos": 90, "faixas": 1},
                   {"data": "2026-11-24", "rotulo": "hoje", "segundos": 180, "faixas": 2}],
          "total_segundos": 270, "total_faixas": 3, "media_segundos": 38}


def _funcao(js: str, nome: str) -> str:
    inicio = js.index(f"async function {nome}(")
    fim = js.index("\n}", inicio) + 2
    return js[inicio:fim]


@unittest.skipUnless(shutil.which("node"), "Node.js não instalado")
class TelasDaColecaoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = PAINEL_JS.read_text(encoding="utf-8")
        cls.codigo = "\n".join(_funcao(js, nome) for nome in ("loadEspaco", "loadBackups", "loadEscuta"))

    def rodar(self, respostas: dict) -> dict:
        import os

        ambiente = dict(os.environ, RESPOSTAS=json.dumps(respostas))
        saida = subprocess.run(["node", "-e", f"{self.codigo}\n{HARNESS}"],
                               capture_output=True, text=True, timeout=60, env=ambiente)
        self.assertEqual(saida.returncode, 0, saida.stderr)
        return json.loads(saida.stdout.strip().splitlines()[-1])

    def test_espaco_mostra_total_provedores_e_maiores(self):
        tela = self.rodar({"/api/downloads/espaco": ESPACO, "/api/backups": BACKUPS,
                           "/api/stats/semana": ESCUTA})

        self.assertEqual(tela["espacoTotal"], "6 KB em 3 músicas baixadas.")
        self.assertIn("Wikimedia Commons", tela["espacoBarras"])
        self.assertIn("width:100%", tela["espacoBarras"])
        self.assertIn("SpotDL", tela["espacoBarras"])
        self.assertIn("Mais espaço: Ana", tela["espacoArtistas"])
        self.assertIn('data-dldel="bbb222"', tela["espacoMaiores"])
        self.assertEqual(tela["resumoArmazenamento"], "Downloads privados do app: 3 arquivo(s), 6 KB.")

    def test_sem_downloads_o_card_avisa(self):
        vazio = {"ok": True, "total_bytes": 0, "faixas": 0, "por_provedor": [], "por_artista": [],
                 "maiores": []}

        tela = self.rodar({"/api/downloads/espaco": vazio, "/api/backups": BACKUPS,
                           "/api/stats/semana": ESCUTA})

        self.assertEqual(tela["espacoTotal"], "Nenhuma música baixada ainda.")
        self.assertEqual(tela["espacoBarras"], "")
        self.assertEqual(tela["resumoArmazenamento"], "Downloads privados do app: nenhum arquivo guardado.")

    def test_backup_lista_mostra_o_arquivo_e_o_botao(self):
        tela = self.rodar({"/api/downloads/espaco": ESPACO, "/api/backups": BACKUPS,
                           "/api/stats/semana": ESCUTA})

        self.assertIn("vybe-2026-11-24T03-10-00.json", tela["backupLista"])
        self.assertIn("Restaurar", tela["backupLista"])
        self.assertIn("2 KB", tela["backupLista"])

    def test_escuta_resume_os_ultimos_dias(self):
        tela = self.rodar({"/api/downloads/espaco": ESPACO, "/api/backups": BACKUPS,
                           "/api/stats/semana": ESCUTA})

        self.assertEqual(tela["escutaTotal"], "5 min em 3 faixas nos últimos 7 dias.")
        self.assertIn("height:100%", tela["escutaBarras"])
        self.assertIn("hoje", tela["escutaBarras"])

    def test_sem_escuta_o_card_explica_o_que_fazer(self):
        zerado = {"ok": True, "total_segundos": 0, "total_faixas": 0, "media_segundos": 0,
                  "dias": [{"data": "2026-11-24", "rotulo": "hoje", "segundos": 0, "faixas": 0}]}

        tela = self.rodar({"/api/downloads/espaco": ESPACO, "/api/backups": BACKUPS,
                           "/api/stats/semana": zerado})

        self.assertIn("Ouça uma faixa até o fim", tela["escutaTotal"])


if __name__ == "__main__":
    unittest.main()
