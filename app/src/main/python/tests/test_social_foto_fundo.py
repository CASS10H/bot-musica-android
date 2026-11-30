"""Foto de perfil e fundo (2.8.1): validação no servidor e controles na tela.

A foto sobe como data URL reduzida pelo app e mora em `profiles.avatar_url`.
O fundo aceita tema padrão (`tema:aurora`) ou imagem; enquanto a coluna
`profiles.cover` não existir na nuvem, o app guarda o fundo só no aparelho.
"""
import unittest
from pathlib import Path

import social

RAIZ = Path(__file__).resolve().parents[1]
HTML = (RAIZ.parent / "assets" / "bot-musica" / "painel.html").read_text(encoding="utf-8")
CSS = (RAIZ.parent / "assets" / "bot-musica" / "css" / "painel.css").read_text(encoding="utf-8")
SOCIAL_JS = (RAIZ.parent / "assets" / "bot-musica" / "js" / "social.js").read_text(encoding="utf-8")

FOTO = "data:image/jpeg;base64," + "A" * 200
CAPA = "data:image/webp;base64," + "B" * 200


class ImagemTests(unittest.TestCase):
    def test_aceita_png_jpeg_e_webp(self):
        for mime in ("png", "jpeg", "jpg", "webp"):
            self.assertEqual(social._imagem(f"data:image/{mime};base64,AAAA", 1000, "Foto"), 
                             f"data:image/{mime};base64,AAAA")

    def test_vazio_limpa_a_imagem(self):
        self.assertEqual(social._imagem("", 1000, "Foto"), "")
        self.assertEqual(social._imagem(None, 1000, "Foto"), "")

    def test_recusa_endereco_que_nao_e_imagem(self):
        for ruim in ("https://exemplo.com/a.jpg", "javascript:alert(1)",
                     "data:text/html;base64,AAAA", "data:image/svg+xml;base64,AAAA",
                     "data:image/jpeg;base64,AAA A"):
            with self.assertRaises(social.SocialError, msg=ruim) as ctx:
                social._imagem(ruim, 1000, "Foto de perfil")
            self.assertEqual(ctx.exception.status, 400)

    def test_recusa_imagem_acima_do_limite(self):
        grande = "data:image/jpeg;base64," + "A" * (social.AVATAR_MAX + 10)
        with self.assertRaises(social.SocialError) as ctx:
            social._imagem(grande, social.AVATAR_MAX, "Foto de perfil")
        self.assertEqual(ctx.exception.status, 413)

    def test_foto_acima_de_500_caracteres_nao_e_cortada(self):
        # o corte antigo em 500 quebrava a imagem; o limite agora é o do AVATAR_MAX
        self.assertGreater(social.AVATAR_MAX, 500)
        texto = social._imagem(FOTO, social.AVATAR_MAX, "Foto")
        perfil = social._perfil({"id": "1", "handle": "ana", "avatar_url": texto})
        self.assertEqual(perfil["avatar"], texto)


class FundoTests(unittest.TestCase):
    def test_temas_padrao_aceitos(self):
        for tema in social.CAPAS_PADRAO:
            self.assertEqual(social._capa(f"tema:{tema}"), f"tema:{tema}")

    def test_tema_desconhecido_e_recusado(self):
        with self.assertRaises(social.SocialError) as ctx:
            social._capa("tema:arco-iris")
        self.assertEqual(ctx.exception.status, 400)

    def test_fundo_pode_ser_imagem_ou_vazio(self):
        self.assertEqual(social._capa(CAPA), CAPA)
        self.assertEqual(social._capa(""), "")
        with self.assertRaises(social.SocialError):
            social._capa("https://exemplo.com/fundo.jpg")

    def test_perfil_publico_devolve_o_fundo(self):
        perfil = social._perfil({"id": "1", "handle": "ana", "cover": "tema:oceano"})
        self.assertEqual(perfil["capa"], "tema:oceano")


class TelaTests(unittest.TestCase):
    def test_grupo_de_foto_e_fundo_na_edicao(self):
        edicao = HTML[HTML.index('id="tab-perfiledit"'):HTML.index("\n  </div>", HTML.index('id="tab-perfiledit"'))]
        for ident in ('id="social-eu-foto"', 'id="social-eu-capa"',
                      'id="social-eu-foto-preview"', 'id="social-eu-capa-preview"',
                      'id="social-eu-foto-remover"'):
            self.assertIn(ident, edicao)
        self.assertIn("Foto e fundo", edicao)

    def test_arquivos_de_imagem_tem_rotulo(self):
        for ident in ('social-eu-foto', 'social-eu-capa'):
            self.assertIn(f'for="{ident}"', HTML)

    def test_temas_do_seletor_batem_com_o_servidor(self):
        for tema in social.CAPAS_PADRAO:
            self.assertIn(f'data-capa-tema="{tema}"', HTML)
            self.assertIn(f"data-cor=\"{tema}\"", HTML)

    def test_js_recorta_e_reduz_antes_de_enviar(self):
        self.assertIn("function socProcessarImagem", SOCIAL_JS)
        self.assertIn("toDataURL('image/jpeg'", SOCIAL_JS)
        self.assertIn("lado: 192", SOCIAL_JS)
        self.assertIn("proporcao: 16 / 9", SOCIAL_JS)

    def test_fundo_sem_nuvem_fica_no_aparelho(self):
        self.assertIn("socGuardarCapaLocal", SOCIAL_JS)
        self.assertIn("capa_sync", SOCIAL_JS)
        self.assertIn("fica neste aparelho", SOCIAL_JS)

    def test_css_do_seletor_e_das_previas(self):
        for regra in (".pe-foto-preview{", ".pe-capa-preview{", ".pe-tema{", ".pe-arquivo{"):
            self.assertIn(regra, CSS)
        self.assertIn("#tab-perfil .soc-hero.com-capa{", CSS)


if __name__ == "__main__":
    unittest.main()
