"""Polimento final (bloco 11.0): resposta ao toque, disco e troca de aba.

Guarda o que foi corrigido depois da 2.12.0:

  - o vinil girava mesmo com a música pausada;
  - a capa, que é metade do botão, não dava retorno nenhum ao toque;
  - a troca de aba entrava com o keyframe antigo, mais longo e mais alto.
"""
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ASSETS = RAIZ.parent / "assets" / "bot-musica"
CSS = (ASSETS / "css" / "painel.css").read_text(encoding="utf-8")
JS = (ASSETS / "js" / "painel.js").read_text(encoding="utf-8")

BLOCO = CSS[CSS.index("11.0 — Polimento final"):]


class DiscoTests(unittest.TestCase):
    def test_vinil_parado_por_padrao(self):
        self.assertIn("#vybe-fullplayer.estilo-vinil .vfp-art{animation-play-state:paused}", BLOCO)

    def test_vinil_gira_so_tocando(self):
        self.assertIn("#vybe-fullplayer.estilo-vinil.tocando .vfp-art{animation-play-state:running}", BLOCO)

    def test_render_player_liga_tocando_no_player(self):
        self.assertIn("$('#vybe-fullplayer')?.classList.toggle('tocando'", JS)
        linha = next(l for l in JS.splitlines() if "'tocando'" in l)
        self.assertIn("s.tocando && !s.pausado", linha)


class ToqueTests(unittest.TestCase):
    def test_capa_transiciona(self):
        self.assertIn(".cv{transition:transform var(--dur-1) var(--ease)}", BLOCO)

    def test_capa_afunda_ao_toque(self):
        self.assertIn(".home-tile:active .cv,.mc:active .cv{transform:scale(.97)}", BLOCO)

    def test_capa_cresce_no_mouse(self):
        regra = BLOCO[BLOCO.index("@media(hover:hover){"):]
        self.assertIn(".rail .mc:hover .cv,.home-tile:hover .cv{transform:scale(1.02)}", regra[:200])

    def test_acao_principal_afunda_menos(self):
        self.assertIn("button.p:active,.vfp-controls .main-play:active,.soc-pub:active{transform:scale(.98)}",
                      BLOCO)


class AbaTests(unittest.TestCase):
    def test_keyframe_da_aba(self):
        self.assertIn("@keyframes entraAba{from{opacity:.5;transform:translateY(4px)}", BLOCO)
        self.assertIn(".panel{animation:entraAba .18s var(--ease) both}", BLOCO)

    def test_selecao_no_acento(self):
        self.assertIn("::selection{background:var(--ac);color:var(--onac)}", BLOCO)


if __name__ == "__main__":
    unittest.main()
