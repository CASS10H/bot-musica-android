"""UI do motor de recomendações v2 (1.0.2): cartão de preferências, chips e cold start.

São testes de contrato do painel: ids/classes que o JS procura, endpoints chamados e
o `node --check` do arquivo. Nada depende de rede.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]          # app/src/main
PAINEL = RAIZ / "assets" / "bot-musica" / "painel.html"
JS = RAIZ / "assets" / "bot-musica" / "js" / "painel.js"
CSS = RAIZ / "assets" / "bot-musica" / "css" / "vybe-1-8-4-adapt.css"


class TestMarkup(unittest.TestCase):
    def setUp(self):
        self.html = PAINEL.read_text(encoding="utf-8")

    def test_cartao_de_preferencias_tem_todos_os_campos(self):
        for id_ in ("reco-card", "reco_modo", "reco_diversidade", "reco_descobertas",
                    "reco-banidos", "reco-salvar", "reco-recomecar", "reco_st"):
            self.assertIn(f'id="{id_}"', self.html, f"falta #{id_}")

    def test_modos_e_diversidades_no_select(self):
        for valor in ("familiar", "equilibrado", "explorar"):
            self.assertRegex(self.html, rf'<option value="{valor}"')
        for valor in ("baixa", "media", "alta"):
            self.assertRegex(self.html, rf'<option value="{valor}"')

    def test_cold_start(self):
        for id_ in ("reco-cold", "reco-cold-q", "reco-cold-add", "reco-cold-sug",
                    "reco-cold-chips"):
            self.assertIn(f'id="{id_}"', self.html, f"falta #{id_}")

    def test_radio_e_automatica_sem_botoes(self):
        for marca in ('id="reco-radio-shelf"', 'id="reco-chips"', "Rádio rápida"):
            self.assertNotIn(marca, self.html, f"a rádio manual voltou: {marca}")

    def test_secoes_novas_comecam_escondidas(self):
        self.assertRegex(self.html, r'<section class="shelf hide" id="reco-cold"')

    def test_ids_antigos_continuam(self):
        for id_ in ("recommendations", "descobertas", "rec-refresh", "desc-refresh"):
            self.assertIn(f'id="{id_}"', self.html)


class TestJavascript(unittest.TestCase):
    def setUp(self):
        self.js = JS.read_text(encoding="utf-8")

    def test_chama_os_endpoints_do_motor(self):
        for rota in ("/api/recomendacoes/preferencias", "/api/recomendacoes/feedback",
                     "/api/radio?limite=12&vid=", "/api/catalogo/buscar"):
            self.assertIn(rota, self.js, f"o painel não chama {rota}")

    def test_recomendacoes_pedem_a_superficie(self):
        self.assertIn("/api/recomendacoes?superficie=inicio", self.js)

    def test_botoes_novos_dos_cards(self):
        for marca in ("data-recomais", "data-reconao", "data-desconao",
                      "data-recoban", "data-recocoldadd", "data-recocoldsem"):
            self.assertIn(marca, self.js, f"falta o botão {marca}")

    def test_botoes_antigos_continuam(self):
        for marca in ("data-recadd", "data-descadd"):
            self.assertIn(marca, self.js)

    def test_funcoes_do_motor_existem(self):
        for funcao in ("renderRecommendations", "loadRecoPrefs", "salvarRecoPrefs",
                       "recoFeedback", "buscarSementes", "adicionarSemente",
                       "renderColdStart", "renderBanidos"):
            self.assertRegex(self.js, rf"function {funcao}\s*\(")

    def test_cold_start_so_aparece_sem_recomendacoes(self):
        trecho = self.js[self.js.index("function renderColdStart"):]
        trecho = trecho[:trecho.index("function renderBanidos")]
        self.assertIn("classList.toggle('hide'", trecho)

    def test_sintaxe_do_painel(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node não está instalado")
        r = subprocess.run([node, "--check", str(JS)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class TestCss(unittest.TestCase):
    def test_chips_estilizados(self):
        css = CSS.read_text(encoding="utf-8")
        for classe in (".reco-chips", ".reco-chip", ".reco-cold-row", ".reco-check",
                       ".reco-banidos"):
            self.assertIn(classe, css, f"falta {classe} no CSS")

    def test_alvo_de_toque_minimo(self):
        css = CSS.read_text(encoding="utf-8")
        trecho = css[css.index(".reco-chip{"):]
        trecho = trecho[:trecho.index("}")]
        altura = re.search(r"min-height:(\d+)px", trecho)
        self.assertIsNotNone(altura)
        self.assertGreaterEqual(int(altura.group(1)), 32)

    def test_tema_claro_tem_contraste(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn('html[data-tema="claro"] .reco-chip', css)


if __name__ == "__main__":
    unittest.main()
