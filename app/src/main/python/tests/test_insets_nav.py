"""Barra inferior e áreas seguras: o vão acima da navegação nativa não volta.

O MainActivity desenha de borda a borda e reserva as barras do sistema no container
do WebView. Quando o CSS somava `env(safe-area-inset-bottom)` por cima, aparelhos
cujo WebView informa o recorte (típico de navegação por 3 botões) mostravam a barra
inferior flutuando com um vão grande. A regra agora é uma só: `--inset-*` é a única
fonte, vale 0 dentro do APK e só vira `env()` no navegador (injetado pelo painel.js).
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "assets" / "bot-musica"
BASE = (RAIZ / "css" / "design-1-8-4.css").read_text(encoding="utf-8")
ADAPT = (RAIZ / "css" / "vybe-1-8-4-adapt.css").read_text(encoding="utf-8")
HTML = (RAIZ / "painel.html").read_text(encoding="utf-8")
JS = (RAIZ / "js" / "painel.js").read_text(encoding="utf-8")
MAIN_ACTIVITY = (RAIZ.parents[1] / "java" / "br" / "com" /
                 "botmusica" / "app" / "MainActivity.kt").read_text(encoding="utf-8")
CARREGADAS = {"design-1-8-4.css": BASE, "vybe-1-8-4-adapt.css": ADAPT}


def sem_comentarios(css: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def regra(css: str, seletor: str) -> str:
    """Corpo da regra principal (a que começa a linha), sem comentários."""
    limpo = sem_comentarios(css)
    achado = re.search(r"(?m)^" + re.escape(seletor) + r"\s*\{([^}]*)\}", limpo)
    return achado.group(1) if achado else ""


def regra_ou_falha(css: str, seletor: str) -> str:
    corpo = regra(css, seletor)
    assert corpo, f"regra {seletor} não encontrada"
    return corpo


class FonteUnicaTests(unittest.TestCase):
    def test_nenhuma_folha_carregada_usa_env_direto(self):
        for nome, css in CARREGADAS.items():
            with self.subTest(folha=nome):
                self.assertNotIn("env(safe-area-inset", sem_comentarios(css),
                                 f"{nome}: use var(--inset-*) — env() direto duplica o espaço")

    def test_tokens_declarados_em_zero(self):
        for variavel in ("--inset-t", "--inset-b", "--inset-l", "--inset-r"):
            with self.subTest(variavel=variavel):
                self.assertIn(f"{variavel}:0px", ADAPT.replace(" ", ""))

    def test_js_so_usa_env_sem_ponte_nativa(self):
        # env() pode existir, mas só dentro do ramo do navegador.
        self.assertIn("env(safe-area-inset-${lado}", JS)
        self.assertIn("if (ponteNativa()) raiz.removeProperty(variavel)", JS)
        self.assertNotRegex(JS, r"documentElement\.style\.setProperty\('--inset-b'")


class BarraInferiorTests(unittest.TestCase):
    def test_altura_soma_o_inset_uma_vez(self):
        corpo = regra(BASE, ".tabs")
        corpo = regra_ou_falha(BASE, ".tabs")
        self.assertIn("height:calc(var(--nav) + var(--inset-b))", corpo)
        self.assertIn("padding-bottom:var(--inset-b)", corpo)
        # border-box: altura já inclui o padding, então o conteúdo fica com --nav.
        self.assertIn("box-sizing:border-box", BASE)

    def test_conteudo_e_flutuantes_descontam_o_inset(self):
        self.assertIn("var(--mini) + 36px + var(--inset-b)", regra_ou_falha(BASE, "main"))
        self.assertIn("var(--nav) + 8px + var(--inset-b)",
                      regra_ou_falha(BASE, ".vybe-mini-player"))
        self.assertIn("var(--mini) + 22px + var(--inset-b)", regra_ou_falha(BASE, "#toasts"))

    def test_barra_continua_fixa_no_rodape(self):
        corpo = regra_ou_falha(BASE, ".tabs")
        for prop in ("position:fixed", "bottom:0", "left:0", "right:0"):
            self.assertIn(prop, corpo)


class NativoTests(unittest.TestCase):
    """O container é quem conhece os insets de verdade (fabricante, API e modo)."""

    def test_desenha_de_borda_a_borda(self):
        self.assertIn("window.setDecorFitsSystemWindows(false)", MAIN_ACTIVITY)

    def test_considera_barras_recorte_e_teclado(self):
        for tipo in ("WindowInsets.Type.systemBars()", "WindowInsets.Type.displayCutout()",
                     "WindowInsets.Type.tappableElement()", "WindowInsets.Type.ime()"):
            self.assertIn(tipo, MAIN_ACTIVITY)

    def test_padding_aplicado_no_container(self):
        self.assertIn("v.setPadding(barras[0], barras[1], barras[2], barras[3])", MAIN_ACTIVITY)

    def test_caminho_antigo_usa_insets_deprecados(self):
        for campo in ("systemWindowInsetBottom", "systemWindowInsetTop"):
            self.assertIn(campo, MAIN_ACTIVITY)


HARNESS = r"""
const valores = {};
global.window = global;
global.document = {
  documentElement: { style: {
    setProperty: (nome, valor) => { valores[nome] = valor; },
    removeProperty: nome => { delete valores[nome]; },
  } },
  addEventListener: () => {},
};
if (process.env.COM_PONTE === '1') global.TikMusicAuth = { entrar: () => '' };
const fonte = require('fs').readFileSync(process.env.PAINEL, 'utf8');
const bloco = fonte.slice(0, fonte.indexOf('const $ = '));
new Function(bloco)();
console.log(JSON.stringify(valores));
"""


class ComportamentoJsTests(unittest.TestCase):
    """Executa o bloco de áreas seguras do painel.js com um DOM mínimo."""

    def rodar(self, com_ponte: bool) -> dict:
        node = shutil.which("node")
        if not node:
            self.skipTest("node indisponível")
        import os
        env = dict(os.environ, PAINEL=str(RAIZ / "js" / "painel.js"),
                   COM_PONTE="1" if com_ponte else "0")
        saida = subprocess.run([node, "-e", HARNESS], capture_output=True, text=True,
                               env=env, timeout=60, check=True)
        return json.loads(saida.stdout)

    def test_no_aparelho_nada_e_somado(self):
        self.assertEqual(self.rodar(com_ponte=True), {})

    def test_no_navegador_usa_env(self):
        valores = self.rodar(com_ponte=False)
        self.assertEqual(valores.get("--inset-b"), "env(safe-area-inset-bottom, 0px)")
        self.assertEqual(valores.get("--inset-t"), "env(safe-area-inset-top, 0px)")


class CarregamentoTests(unittest.TestCase):
    def test_folhas_carregadas_pelo_html(self):
        for nome in CARREGADAS:
            self.assertIn(f'css/{nome}"', HTML)

    def test_viewport_fit_cover(self):
        self.assertIn("viewport-fit=cover", HTML)


if __name__ == "__main__":
    unittest.main()
