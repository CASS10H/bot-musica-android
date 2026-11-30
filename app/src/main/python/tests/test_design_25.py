"""2.5: redesign do painel — tokens, estados vazios, dica de busca e player.

São checagens de aparência com efeito funcional: o espaço do rodapé muda quando
existe mini player, a dica da busca é escondida depois do primeiro resultado e a
aba ativa é anunciada por `aria-current`.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

PASTA = Path(__file__).resolve().parents[2] / "assets" / "bot-musica"
HTML = (PASTA / "painel.html").read_text(encoding="utf-8")
CSS = (PASTA / "css" / "painel.css").read_text(encoding="utf-8")
JS = (PASTA / "js" / "painel.js").read_text(encoding="utf-8")


class Redesign25Tests(unittest.TestCase):
    def test_tokens_do_redesign(self):
        for token in ("--edge:", "--acgrad:", "--sh1:", "--kick:", "--r-lg:"):
            self.assertIn(token, CSS)

    def test_estado_vazio_compacto_em_prateleira(self):
        self.assertIn(".rail .empty,.grid .empty{display:grid", CSS)

    def test_dica_da_busca_existe_e_e_escondida(self):
        self.assertIn('id="search-hint"', HTML)
        self.assertIn("$('#search-hint')?.classList.add('hide');", JS)

    def test_toda_referencia_de_id_existe_no_html(self):
        ids = set(re.findall(r'id="([^"]+)"', HTML))
        refs = set(re.findall(r"\$\('#([A-Za-z0-9_-]+)'\)", JS))
        refs |= set(re.findall(r"getElementById\('([A-Za-z0-9_-]+)'\)", JS))
        self.assertEqual(sorted(refs - ids), [])

    def test_rodape_acompanha_o_mini_player(self):
        self.assertIn("document.body.classList.toggle('tem-player', !!a);", JS)
        self.assertIn("body:not(.tem-player) main{", CSS)
        self.assertIn("body:not(.tem-player) #toasts{", CSS)

    def test_aba_ativa_anunciada(self):
        self.assertIn("x.setAttribute('aria-current', 'page')", JS)

    def test_tema_claro_declara_color_scheme(self):
        self.assertRegex(CSS, r'html\[data-claro="1"\]\{[^}]*color-scheme:light')

    def test_foco_visivel_e_menos_animacao(self):
        self.assertIn(":focus-visible{outline:2px solid var(--ac)", CSS)
        self.assertIn("prefers-reduced-motion:reduce", CSS)


if __name__ == "__main__":
    unittest.main()
