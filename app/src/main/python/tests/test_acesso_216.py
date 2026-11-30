"""Tela de acesso 2.16: entrar e criar conta são formulários separados.

O cartão de login tinha os dois formulários empilhados (e-mail e confirmação
apareciam no modo Entrar, "Entrar" e "Criar conta" apareciam juntos). Aqui
travamos o contrato: cada modo mostra só os seus campos e o login aceita
nome de usuário **ou** e-mail.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[5]
ASSETS = RAIZ / "app" / "src" / "main" / "assets" / "bot-musica"
HTML = (ASSETS / "painel.html").read_text(encoding="utf-8")
JS = (ASSETS / "js" / "painel.js").read_text(encoding="utf-8")
CSS = (ASSETS / "css" / "vybe-1-8-4-adapt.css").read_text(encoding="utf-8")
KOTLIN = (RAIZ / "app" / "src" / "main" / "java" / "br" / "com" / "botmusica" / "app" / "TikMusicAuth.kt").read_text(encoding="utf-8")
FUNCAO = (RAIZ / "supabase" / "functions" / "login-with-handle" / "index.ts").read_text(encoding="utf-8")


class TelaDeAcesso(unittest.TestCase):
    def test_cartao_comeca_no_modo_entrar(self):
        self.assertIn('class="card" data-authmode="entrar"', HTML)

    def test_cada_modo_tem_seus_campos(self):
        # E-mail, confirmação e convite são exclusivos do cadastro.
        for campo in ('id="l_email"', 'id="l_senha2"', 'id="l_conv"'):
            inicio = HTML.index(campo)
            bloco = HTML[max(0, inicio - 400):inicio]
            self.assertIn("only-criar", bloco, f"{campo} deveria estar no modo criar")
        # O rótulo do identificador muda com o modo.
        self.assertIn('<span class="only-entrar">Nome de usuário ou e-mail</span>', HTML)
        self.assertIn('<span class="only-criar">Nome de usuário</span>', HTML)

    def test_botoes_seguem_o_modo(self):
        self.assertRegex(HTML, r'class="p g only-entrar" id="bentrar"')
        self.assertRegex(HTML, r'class="p g only-criar" id="bcriar"')
        self.assertRegex(HTML, r'class="link-btn only-entrar" id="rec_abrir"')

    def test_css_esconde_o_outro_modo(self):
        self.assertIn('.auth .card[data-authmode="entrar"] .only-criar{display:none}', CSS)
        self.assertIn('.auth .card[data-authmode="criar"] .only-entrar{display:none}', CSS)

    def test_senha_tem_olho(self):
        self.assertEqual(HTML.count('class="eye" data-olho="l_senha"'), 1)
        self.assertEqual(HTML.count('class="eye" data-olho="l_senha2"'), 1)
        self.assertIn("campo.type = mostrar ? 'text' : 'password'", JS)


class LoginPorNomeOuEmail(unittest.TestCase):
    def test_painel_manda_o_identificador_digitado(self):
        trecho = JS[JS.index("async function entrar("):JS.index("async function entrar(") + 2200]
        self.assertIn("const ident = $('#l_nome').value.trim();", trecho)
        self.assertIn("TikMusicAuth.entrar(ident, senha)", trecho)
        self.assertNotIn("TikMusicAuth.entrar(email, senha)", trecho)

    def test_email_nao_sobrescreve_o_nome_do_perfil(self):
        self.assertIn("const corpo = cadastro || !ehEmail(ident) ? {nome: ident, senha} : {senha};", JS)

    def test_confirmacao_de_senha_e_obrigatoria_no_cadastro(self):
        self.assertIn("if (cadastro && $('#l_senha2').value !== senha)", JS)
        self.assertIn("As senhas não conferem.", JS)

    def test_kotlin_aceita_handle_e_email(self):
        self.assertIn("if (v.contains('@'))", KOTLIN)
        self.assertIn("entrarComHandle(handle, senha)", KOTLIN)
        self.assertIn("/functions/v1/login-with-handle", KOTLIN)

    def test_funcao_resolve_o_handle_e_deixa_o_auth_validar(self):
        self.assertIn('from("profiles")', FUNCAO)
        self.assertIn(".eq(\"handle\", handle)", FUNCAO)
        self.assertIn("grant_type=password", FUNCAO)
        # A função não compara senha: quem valida é o Auth.
        self.assertNotIn("password_hash", FUNCAO)


class LoginLocalSemAcento(unittest.TestCase):
    """PC/servidor local: quem digita "CÁSSIO TESTE" acha a conta "cassio_teste"."""

    def test_entrar_normaliza_o_nome_digitado(self):
        import os
        import time

        os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-acesso216-"))
        import bot
        import social
        from fastapi.testclient import TestClient

        nome = social.normalizar_handle("Cássio Teste")
        self.assertEqual(nome, "cassio_teste")
        sal = "00112233445566778899aabbccddeeff"
        cur = bot.db.execute(
            "INSERT INTO usuarios(nome,senha,sal,cfg,overlay,criado) VALUES(?,?,?,?,?,?)",
            (nome, bot.hash_senha("teste12345", sal), sal, "{}", "{}", time.time()))
        bot.db.commit()
        # O player precisa de um loop de verdade (o TestClient roda em outra thread).
        criar_sessao = bot.criar_sessao
        bot.criar_sessao = lambda row: None
        try:
            cliente = TestClient(bot.app)
            r = cliente.post("/api/entrar", json={"nome": "CÁSSIO TESTE", "senha": "teste12345"})
            self.assertEqual(r.status_code, 200, r.text)
            errado = cliente.post("/api/entrar", json={"nome": "cassio_teste", "senha": "outra"})
            self.assertEqual(errado.status_code, 401)
        finally:
            bot.criar_sessao = criar_sessao
            bot.db.execute("DELETE FROM usuarios WHERE id=?", (cur.lastrowid,))
            bot.db.commit()

    def test_cadastro_local_usa_a_mesma_normalizacao(self):
        fonte = (RAIZ / "app" / "src" / "main" / "python" / "bot.py").read_text(encoding="utf-8")
        trecho = fonte[fonte.index('@app.post("/api/registrar")'):]
        trecho = trecho[:trecho.index('@app.post("/api/entrar")')]
        self.assertIn("social.normalizar_handle", trecho)


if __name__ == "__main__":
    unittest.main()
