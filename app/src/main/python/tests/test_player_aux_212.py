"""Player em tela cheia, telas auxiliares e movimento (blocos 8.0 a 10.0).

O player era o último ponto do app com visual fixo: texto branco e superfícies
roxas em qualquer tema. Aqui ficam garantidos:

  - o player segue o tema (nenhuma cor fixa de texto ou de superfície);
  - a lavagem de cor da capa não deixa emenda e não escurece o tema claro;
  - telas auxiliares (importar, arquivos, overlays) no mesmo cartão do bloco 7.0;
  - movimento, esqueleto e foco declarados uma vez só.
"""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ASSETS = RAIZ.parent / "assets" / "bot-musica"
HTML = (ASSETS / "painel.html").read_text(encoding="utf-8")
CSS = (ASSETS / "css" / "painel.css").read_text(encoding="utf-8")

PLAYER = CSS[CSS.index("8.0 — Player em tela cheia"):CSS.index("9.0 — Importar")]
AUX = CSS[CSS.index("9.0 — Importar"):CSS.index("10.0 — Movimento")]
MOV = CSS[CSS.index("10.0 — Movimento"):]


class TemaDoPlayerTests(unittest.TestCase):
    def test_paleta_roxa_fixa_saiu(self):
        # o tema "roxo" continua existindo como opção; o que saiu foi o
        # visual fixo aplicado ao player, à bandeja e ao catálogo
        self.assertNotIn(".vybe-fullplayer,#ftray .tray-sheet,.cat-sheet{--tx:#fff", CSS)

    def test_player_usa_tokens_do_tema(self):
        self.assertIn(".vybe-fullplayer,#ftray .tray-sheet,.cat-sheet{color:var(--tx)}", PLAYER)
        self.assertIn(".vybe-fullplayer{background:var(--bg)}", PLAYER)

    def test_titulo_e_controles_sem_branco_fixo(self):
        regra = PLAYER[PLAYER.index(".vfp-meta b{"):]
        self.assertIn("color:var(--tx)", regra[:regra.index("}")])
        controles = PLAYER[PLAYER.index(".vfp-controls button{"):]
        self.assertIn("color:var(--tx)", controles[:controles.index("}")])
        self.assertNotIn("color:#fff", PLAYER)

    def test_lavagem_sem_emenda(self):
        regra = PLAYER[PLAYER.index(".vfp-bg{position:fixed"):]
        regra = regra[:regra.index("}")]
        self.assertIn("position:fixed", regra)
        self.assertIn("color-mix", regra)
        self.assertIn("var(--bg) 86%", regra)

    def test_tema_claro_nao_herda_veu_escuro(self):
        self.assertIn('html[data-claro="1"] .vfp-bg:after{background:linear-gradient(180deg,rgba(255,255,255,.45)',
                      PLAYER)

    def test_vinil_tem_aro(self):
        regra = PLAYER[PLAYER.index("#vybe-fullplayer.estilo-vinil .vfp-art{"):]
        self.assertIn("0 0 0 10px #131316", regra[:regra.index("}")])


class TelasAuxiliaresTests(unittest.TestCase):
    def test_linhas_de_status_sem_caixa(self):
        regra = AUX[AUX.index("#tab-arq #cache_info"):]
        regra = regra[:regra.index("}")]
        for prop in ("padding:0", "border:0", "background:none"):
            self.assertIn(prop, regra)

    def test_linha_de_status_vazia_nao_aparece(self):
        self.assertIn("#tab-arq #cofre-status:empty{display:none}", AUX)

    def test_acao_secundaria_e_pilula_de_contorno(self):
        regra = AUX[AUX.index("#tab-cfg .row button:not(.p):not(.danger),"):]
        regra = regra[:regra.index("}")]
        self.assertIn("background:none", regra)
        self.assertIn("border:1px solid var(--ln)", regra)

    def test_area_de_soltar_arquivo_usa_o_tema(self):
        regra = AUX[AUX.index("#tab-imp .dz,"):]
        regra = regra[:regra.index("}")]
        self.assertIn("border:1px dashed var(--ln)", regra)
        self.assertIn("background:var(--s2)", regra)

    def test_titulo_do_overlay_em_caixa_de_frase(self):
        self.assertIn("<h2>Personalizar overlay de músicas</h2>", HTML)
        self.assertNotIn("PERSONALIZAR OVERLAY DE MÚSICAS", HTML)


class MovimentoTests(unittest.TestCase):
    def test_duracoes_declaradas_uma_vez(self):
        self.assertIn("--dur-1:.14s", MOV)
        self.assertIn("--dur-2:.22s", MOV)

    def test_esqueleto_visivel_no_claro(self):
        self.assertIn('html[data-claro="1"] .sk i{background:linear-gradient(90deg,#ececf1', MOV)

    def test_foco_unico(self):
        self.assertIn(":focus-visible{outline:2px solid var(--ac)", MOV)

    def test_respeita_menos_movimento_do_sistema(self):
        self.assertIn("@media(prefers-reduced-motion:reduce)", MOV)


class GanchosTests(unittest.TestCase):
    def test_controles_do_player_intactos(self):
        for ident in ("vfp-close", "vfp-more", "vfp-cover", "vfp-title", "vfp-artist",
                      "vfp-fav", "vfp-seek", "vfp-bar", "vfp-prev", "vfp-play", "vfp-next",
                      "vfp-download", "vfp-queue"):
            self.assertIn(f'id="{ident}"', HTML, ident)

    def test_quatro_estilos_de_player(self):
        js = (ASSETS / "js" / "painel.js").read_text(encoding="utf-8")
        self.assertIn("player: ['capa', 'compacto', 'vinil', 'minimal']", js)
        for estilo in ("estilo-compacto", "estilo-vinil", "estilo-minimal"):
            self.assertIn(estilo, CSS, estilo)

    def test_ids_de_arquivos_e_overlay_intactos(self):
        for ident in ("cache_info", "cofre-status", "backup-criar", "om_res", "om_capa", "ompv"):
            self.assertIn(f'id="{ident}"', HTML, ident)


if __name__ == "__main__":
    unittest.main()
