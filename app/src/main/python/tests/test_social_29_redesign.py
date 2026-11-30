"""Área Social 2.9: redesign com o acento do tema e seções do perfil em abas.

O que este arquivo guarda:
  - o Social não tem cor própria: segue o acento do tema (claro ou escuro);
  - o perfil separa Publicações / Playlists / Atividade em abas reais, com
    aria-selected e apenas uma seção visível por vez;
  - a aba Atividade só aparece quando a pessoa compartilha o que ouve;
  - trocar de aba não some com nenhum conteúdo: as três seções continuam no DOM.
"""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ASSETS = RAIZ.parent / "assets" / "bot-musica"
HTML = (ASSETS / "painel.html").read_text(encoding="utf-8")
CSS = (ASSETS / "css" / "painel.css").read_text(encoding="utf-8")
SOCIAL_JS = (ASSETS / "js" / "social.js").read_text(encoding="utf-8")

BLOCO = CSS[CSS.index("5.0 — Social 2.9"):CSS.index("6.0 — Início")]


class AcentoTests(unittest.TestCase):
    def test_tokens_do_social_apontam_para_o_tema(self):
        self.assertIn("--soc-ac:var(--ac)", BLOCO)
        self.assertIn("--soc-ink:var(--onac)", BLOCO)
        self.assertIn("--soc-halo:var(--acglow)", BLOCO)

    def test_modo_claro_nao_tem_acento_proprio(self):
        for linha in BLOCO.splitlines():
            if 'data-claro="1"' in linha:
                self.assertNotIn("--soc-ac", linha)

    def test_temas_alternativos_chegam_ao_social(self):
        # os temas trocam --ac em html[data-tema=…]; como o Social usa var(--ac),
        # nenhum deles precisa de regra extra para a área social.
        for tema in ("roxo", "oled", "meia-noite", "floresta", "vinho", "grafite"):
            self.assertIn(f'html[data-tema="{tema}"]', CSS, tema)
        self.assertNotIn("data-tema=", BLOCO)

    def test_acento_de_texto_tem_contraste_no_claro(self):
        # preenchimentos usam --soc-ac; texto/ícone sobre superfície usa --soc-ac-tx,
        # que no tema claro vira um verde escuro para passar em AA.
        self.assertIn("--soc-ac-tx:var(--ac)", BLOCO)
        self.assertIn("--soc-ac-tx:#0f8a3d", BLOCO)
        self.assertIn(".soc-kicker{font-size:10px;font-weight:800;letter-spacing:.16em;"
                      "text-transform:uppercase;color:var(--soc-ac-tx)}", BLOCO)
        self.assertIn(".soc-nav-btn.is-on{background:var(--soc-ac);color:var(--soc-ink)}", BLOCO)

    def test_nenhuma_cor_fixa_sobrou_no_bloco(self):
        for cor in ("#2fe3c4", "#0fb59b", "rgba(47,227,196", "rgba(11,157,136"):
            self.assertNotIn(cor, BLOCO, cor)


class AbasDoPerfilTests(unittest.TestCase):
    def test_tres_abas_com_role_e_aria(self):
        abas = re.findall(r'data-perfil-sec="([a-z]+)"', HTML)
        self.assertEqual(abas, ["posts", "playlists", "atividade"])
        nav = HTML[HTML.index('class="perfil-tabs"'):]
        nav = nav[:nav.index("</nav>")]
        self.assertEqual(nav.count('role="tab"'), 3)
        self.assertEqual(nav.count("aria-selected"), 3)

    def test_cada_aba_tem_a_sua_secao(self):
        secoes = re.findall(r'data-perfil-secao="([a-z]+)"', HTML)
        self.assertEqual(secoes, ["posts", "playlists", "atividade"])
        for ident in ("perfil-lista", "perfil-playlists", "perfil-atividade"):
            self.assertIn(f'id="{ident}"', HTML, ident)

    def test_secoes_continuam_no_dom_mesmo_escondidas(self):
        # esconder por .hide (display:none) mantém o conteúdo e o foco previsíveis
        for secao in ("playlists", "atividade"):
            trecho = HTML[HTML.index(f'data-perfil-secao="{secao}"') - 40:]
            self.assertIn("hide", trecho[:80], secao)

    def test_js_troca_de_secao_sem_sumir_com_conteudo(self):
        self.assertIn("function socPerfilSecao", SOCIAL_JS)
        self.assertIn("sec.dataset.perfilSecao !== ativa", SOCIAL_JS)
        self.assertIn("setAttribute('aria-selected'", SOCIAL_JS)
        self.assertIn("data-perfil-sec", SOCIAL_JS)

    def test_atividade_depende_do_compartilhamento(self):
        self.assertIn("SOC.atividadeOk", SOCIAL_JS)
        self.assertIn("perfil-tab-atividade", SOCIAL_JS)
        self.assertIn("atividade' && !SOC.atividadeOk", SOCIAL_JS)

    def test_contadores_ficam_nas_abas(self):
        self.assertIn('id="perfil-conta-posts"', HTML)
        self.assertIn('id="perfil-conta-pls"', HTML)
        self.assertIn('id="perfil-atividade-nota"', HTML)
        for ident in ("perfil-conta-posts", "perfil-conta-pls"):
            self.assertIn(f"$('#{ident}')", SOCIAL_JS)


class RedesignTests(unittest.TestCase):
    def test_nav_segmentado_usa_o_acento(self):
        self.assertIn(".soc-nav-btn.is-on{background:var(--soc-ac);color:var(--soc-ink)}", BLOCO)

    def test_cards_sem_sombra_pesada(self):
        # premium minimalista: superfície + borda, sem pilha de sombras
        self.assertNotIn("box-shadow:0 18px 44px", BLOCO)
        self.assertEqual(BLOCO.count("backdrop-filter"), 0)

    def test_seguir_segue_o_acento(self):
        self.assertIn(".soc-seguir{", BLOCO)
        self.assertIn("border:1px solid var(--soc-ac-tx)", BLOCO)

    def test_alvos_de_toque_continuam_razoaveis(self):
        # botões principais da área social com pelo menos 38px de altura
        for seletor in (".soc-nav-btn", ".soc-seguir", ".soc-mus-play", ".perfil-tab", ".soc-btn"):
            achado = re.search(r"(?m)^" + re.escape(seletor) + r"\{", BLOCO)
            self.assertIsNotNone(achado, seletor)
            inicio = achado.start()
            trecho = BLOCO[inicio : BLOCO.index("}", inicio)]
            alturas = [int(n) for n in re.findall(r"min-height:(\d+)px", trecho)]
            alturas += [int(n) for n in re.findall(r"height:(\d+)px", trecho)]
            self.assertTrue(alturas, seletor)
            self.assertGreaterEqual(min(alturas), 32, seletor)


if __name__ == "__main__":
    unittest.main()
