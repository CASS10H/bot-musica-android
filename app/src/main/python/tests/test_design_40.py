"""VYBE 4.0 — Design System PULSO (camada vybe-4-0.css).

Guarda as decisões da camada nova: tokens, carregamento por último, marca
`data-vybe`, tema-color e ausência do verde antigo do Spotify.
"""
import json
import pathlib
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[2] / "assets" / "bot-musica"
CSS = (RAIZ / "css" / "vybe-4-0.css").read_text(encoding="utf-8")
HTML = (RAIZ / "painel.html").read_text(encoding="utf-8")
VERSAO = json.loads((pathlib.Path(__file__).resolve().parents[5] / "version.json").read_text(encoding="utf-8"))


class TokensPulsoTests(unittest.TestCase):
    def test_jade_vybe(self):
        self.assertIn("--ac:#2BD98A", CSS)
        self.assertIn("--ac2:#17B873", CSS)
        self.assertIn("--onac:#04140D", CSS)

    def test_escala_de_espaco_e_movimento(self):
        for t in ("--sp-1:4px", "--sp-6:24px", "--sp-8:40px", "--dur-1:140ms", "--dur-2:220ms", "--ease:cubic-bezier"):
            self.assertIn(t, CSS)

    def test_sem_verde_spotify(self):
        self.assertNotIn("#1ed760", CSS.lower())
        self.assertNotIn("#1db954", CSS.lower())


class CarregamentoTests(unittest.TestCase):
    def test_camada_carregada_por_ultimo(self):
        self.assertLess(HTML.index("vybe-3-compat.css"), HTML.index("vybe-4-0.css"))

    def test_marca_data_vybe(self):
        self.assertIn('data-vybe="4"', HTML)

    def test_theme_color_pulso(self):
        self.assertIn('name="theme-color" content="#060809"', HTML)

    def test_movimento_reduzido(self):
        self.assertIn("prefers-reduced-motion:reduce", CSS)

    def test_utilitario_pulso(self):
        self.assertIn(".v-pulse", CSS)


class PolimentoTests(unittest.TestCase):
    def test_g_utilitario_restaurado(self):
        # .g é "crescer" no painel; o vybe-3-7.css (chat) pinta .g como "presente".
        self.assertIn(".g{flex:1;min-width:0;background:none;border:0;padding:0}", CSS)

    def test_logo_com_barras_visiveis(self):
        self.assertIn(".mark i{background:var(--onac)", CSS)

    def test_dl_bar_nao_e_progresso(self):
        # .dl-bar é a linha de ações; pintar fundo quebra o cabeçalho de Downloads.
        self.assertNotIn("#tab-downloads .dl-bar{", CSS)

    def test_barras_preenchem_o_i(self):
        self.assertIn("#tab-downloads .espaco-barras i{background:var(--acgrad)}", CSS)
        self.assertIn("#tab-arq .escuta-barras i{background:var(--acgrad)}", CSS)

    def test_auth_card_pulso(self):
        self.assertIn(".auth .card{background:var(--s1)", CSS)


class VersaoTests(unittest.TestCase):
    def test_versao_4_0_0(self):
        self.assertEqual(VERSAO["versao"], "4.0.0")
        self.assertEqual(VERSAO["code"], 78)


if __name__ == "__main__":
    unittest.main()
