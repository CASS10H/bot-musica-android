"""Área Social 2.8.0: estrutura de navegação, perfil próprio e edição separada.

Guarda o que não pode voltar a acontecer depois da reformulação:
  - o Social navega entre quatro destinos e cada um tem uma seção real;
  - bio/@/privacidade saíram de Configurações e vivem na tela de edição;
  - a edição explica as duas opções de privacidade e as duas de compartilhamento;
  - todo botão da barra inferior aponta para um painel que existe.
"""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ.parent / "assets" / "bot-musica" / "painel.html").read_text(encoding="utf-8")
CSS = (RAIZ.parent / "assets" / "bot-musica" / "css" / "painel.css").read_text(encoding="utf-8")
SOCIAL_JS = (RAIZ.parent / "assets" / "bot-musica" / "js" / "social.js").read_text(encoding="utf-8")


def _painel(ident):
    """Trecho do HTML do painel pedido (do id até o fechamento da div do painel)."""
    inicio = HTML.index(f'id="{ident}"')
    fim = HTML.index("\n  </div>", inicio)
    return HTML[inicio:fim]


class EstruturaTests(unittest.TestCase):
    def test_quatro_destinos_sociais_com_secao_correspondente(self):
        destinos = re.findall(r'data-social="([a-z]+)"', HTML)
        self.assertEqual(sorted(set(destinos)), ["alta", "feed", "minhas", "pessoas"])
        for destino in set(destinos):
            self.assertIn(f'id="social-{destino}"', HTML, destino)

    def test_barra_inferior_aponta_para_paineis_existentes(self):
        abas = re.findall(r'data-tab="([a-z]+)"[^>]*><svg', HTML)
        self.assertIn("social", abas)
        for aba in abas:
            self.assertIn(f'id="tab-{aba}"', HTML, aba)

    def test_tela_de_edicao_tem_os_tres_grupos(self):
        edicao = _painel("tab-perfiledit")
        for titulo in ("Informações pessoais", "Privacidade", "Compartilhamento musical"):
            self.assertIn(titulo, edicao)
        for campo in ('id="pe_nome"', 'id="social-eu-handle-input"', 'id="social-eu-bio"', 'id="social-eu-salvar"'):
            self.assertIn(campo, edicao)

    def test_configuracoes_nao_edita_mais_o_perfil_social(self):
        cfg = _painel("tab-cfg")
        for campo in ('id="social-eu-bio"', 'id="social-eu-handle-input"', 'id="social-eu-salvar"'):
            self.assertNotIn(campo, cfg)
        self.assertIn('id="cfg-abrir-perfil"', cfg)

    def test_privacidade_e_compartilhamento_explicados(self):
        edicao = _painel("tab-perfiledit")
        self.assertIn('data-grupo="publico"', edicao)
        self.assertIn('data-grupo="compartilha"', edicao)
        for texto in ("Público", "Privado", "Ligado", "Desligado"):
            self.assertIn(texto, edicao)
        self.assertEqual(edicao.count('role="radio"'), 4)

    def test_perfil_mostra_atividade_apenas_quando_compartilhada(self):
        self.assertIn('id="perfil-sec-atividade"', HTML)
        self.assertIn("p.compartilha", SOCIAL_JS)
        self.assertIn("atividade privada", SOCIAL_JS)

    def test_social_js_exporta_as_entradas_usadas_pelo_painel(self):
        for funcao in ("socAbrirSocial", "socComposePintar", "socIrParaEdicao",
                       "socSeguindoLista", "socAbrirPerfil", "socCarregarFeed"):
            self.assertIn(f"function {funcao}", SOCIAL_JS, funcao)


class EstiloTests(unittest.TestCase):
    def test_social_usa_o_acento_do_tema(self):
        # Nada de cor própria: os tokens --soc-* apontam para os do tema, então
        # trocar de tema (ou ligar o claro) muda o Social junto com o resto.
        bloco = CSS[CSS.index("5.0 — Social 2.9"):]
        self.assertIn("--soc-ac:var(--ac)", bloco)
        self.assertIn("--soc-ac-2:var(--ac2)", bloco)
        self.assertIn("--soc-ink:var(--onac)", bloco)
        self.assertIn("--soc-ln:var(--edge)", bloco)
        self.assertIn("--soc-sup:var(--s2)", bloco)

    def test_social_nao_tem_cor_fixa(self):
        bloco = CSS[CSS.index("5.0 — Social 2.9"):]
        for cor in ("2fe3c4", "0fb59b", "47,227,196", "11,157,136", "#0b9d88"):
            self.assertNotIn(cor, bloco, cor)

    def test_modo_claro_nao_troca_o_acento_do_social(self):
        bloco = CSS[CSS.index("5.0 — Social 2.9"):]
        claro = [l for l in bloco.splitlines() if 'data-claro="1"' in l and "--soc-ac" in l]
        self.assertEqual(claro, [], claro)

    def test_nav_do_social_nao_corta_rotulo(self):
        # até 430px os ícones saem de cena para os quatro rótulos caberem inteiros
        self.assertIn("@media(max-width:430px)", CSS)
        self.assertIn(".soc-nav-btn .ic{display:none}", CSS)

    def test_nao_sobrou_o_css_antigo_do_social(self):
        for morto in (".soc-seg{", ".soc-seg-btn", ".soc-alta-linha", ".soc-cartao"):
            self.assertNotIn(morto, CSS)


if __name__ == "__main__":
    unittest.main()
