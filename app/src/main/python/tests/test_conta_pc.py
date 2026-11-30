"""Conta VYBE no PC: login, convite obrigatório, renovação de token e exclusão.

A Supabase é substituída por um servidor HTTP local de verdade (nada de mock no
código da aplicação): o teste exercita as mesmas chamadas que o app faz.
"""
from __future__ import annotations

import base64
import json
import stat
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import conta_supabase
from conta_supabase import Conta, ContaError, eh_admin, novo_codigo_convite


def _token(papel: str = "admin", validade: int = 3600) -> str:
    def b64(dados: dict) -> str:
        cru = json.dumps(dados).encode()
        return base64.urlsafe_b64encode(cru).decode().rstrip("=")
    import time
    return ".".join([b64({"alg": "HS256", "typ": "JWT"}),
                     b64({"sub": "u-1", "exp": int(time.time()) + validade,
                          "app_metadata": {"role": papel}}),
                     "assinatura"])


class SupabaseFalsa(BaseHTTPRequestHandler):
    convites: list[dict] = []
    barra_delete = False
    cadastros: list[dict] = []
    renovacoes: list[str] = []

    def log_message(self, *args):  # silencia o log do http.server
        pass

    def _responder(self, status: int, corpo=None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if corpo is not None:
            self.wfile.write(json.dumps(corpo).encode())

    def _corpo(self):
        tamanho = int(self.headers.get("content-length") or 0)
        if not tamanho:
            return {}
        try:
            return json.loads(self.rfile.read(tamanho) or b"{}")
        except ValueError:
            return {}

    def do_POST(self):
        rota = urlparse(self.path)
        query = parse_qs(rota.query)
        corpo = self._corpo()
        if rota.path == "/auth/v1/token":
            if query.get("grant_type") == ["password"]:
                if corpo.get("password") != "senha12345":
                    return self._responder(400, {"error": "invalid_grant",
                                                 "error_description": "Invalid login credentials"})
                return self._responder(200, {"access_token": _token(),
                                             "refresh_token": "r1",
                                             "user": {"id": "u-1", "email": corpo.get("email")}})
            if query.get("grant_type") == ["refresh_token"]:
                SupabaseFalsa.renovacoes.append(str(corpo.get("refresh_token")))
                if corpo.get("refresh_token") != "r1":
                    return self._responder(400, {"error": "invalid_grant"})
                return self._responder(200, {"access_token": _token(validade=7200),
                                             "refresh_token": "r2",
                                             "user": {"id": "u-1", "email": "eu@exemplo.com"}})
            return self._responder(400, {"error": "unsupported_grant_type"})
        if rota.path == "/functions/v1/register-with-invite":
            SupabaseFalsa.cadastros.append(corpo)
            if str(corpo.get("inviteCode") or "") != "ABCD-EFGH":
                return self._responder(403, {"message": "Código de convite inválido, já usado ou expirado."})
            return self._responder(200, {"ok": True})
        if rota.path == "/auth/v1/logout":
            return self._responder(204)
        if rota.path == "/rest/v1/convites":
            if not str(self.headers.get("authorization", "")).startswith("Bearer ey"):
                return self._responder(401, {"message": "JWT ausente"})
            lote = corpo if isinstance(corpo, list) else [corpo]
            return self._responder(201, lote)
        return self._responder(404, {"message": "rota desconhecida"})

    def do_GET(self):
        rota = urlparse(self.path)
        if rota.path == "/rest/v1/convites":
            if not eh_admin(str(self.headers.get("authorization", "")).removeprefix("Bearer ")):
                return self._responder(403, {"message": "sem permissão"})
            return self._responder(200, SupabaseFalsa.convites)
        return self._responder(404, {"message": "rota desconhecida"})

    def do_DELETE(self):
        rota = urlparse(self.path)
        query = parse_qs(rota.query)
        if rota.path != "/rest/v1/convites":
            return self._responder(404, {"message": "rota desconhecida"})
        if SupabaseFalsa.barra_delete:  # RLS barrando: 200 com lista vazia
            return self._responder(200, [])
        if "usado_em" in query:
            restantes = [c for c in SupabaseFalsa.convites if c.get("usado_em") is None]
            apagados = len(SupabaseFalsa.convites) - len(restantes)
            SupabaseFalsa.convites = restantes
            return self._responder(200, [{"codigo": "USADO-01"}] * apagados)
        alvo = str((query.get("codigo") or [""])[0]).removeprefix("eq.")
        achados = [c for c in SupabaseFalsa.convites if c.get("codigo") == alvo]
        SupabaseFalsa.convites = [c for c in SupabaseFalsa.convites if c.get("codigo") != alvo]
        return self._responder(200, achados)


class ContaPCTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), SupabaseFalsa)
        cls.thread = threading.Thread(target=cls.servidor.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.servidor.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        self._url_original = conta_supabase.SUPABASE_URL
        conta_supabase.SUPABASE_URL = self.url
        SupabaseFalsa.convites = [{"codigo": "ABCD-EFGH", "usado_em": None},
                                  {"codigo": "USADO-01", "usado_em": "2026-01-01T00:00:00Z"}]
        SupabaseFalsa.barra_delete = False
        SupabaseFalsa.cadastros = []
        SupabaseFalsa.renovacoes = []
        self.dir = tempfile.TemporaryDirectory()
        self.arquivo = Path(self.dir.name) / "conta.json"
        self.conta = Conta(self.arquivo)

    def tearDown(self):
        conta_supabase.SUPABASE_URL = self._url_original
        self.dir.cleanup()

    # ---------- login ----------
    def test_entrar_guarda_sessao_em_arquivo_privado(self):
        resumo = self.conta._dados
        self.assertEqual(resumo, {})
        import asyncio
        dados = asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        self.assertTrue(dados["ok"])
        self.assertTrue(dados["admin"])
        self.assertEqual(dados["email"], "eu@exemplo.com")
        self.assertEqual(dados["userId"], "u-1")
        self.assertTrue(self.arquivo.is_file())
        self.assertEqual(stat.S_IMODE(self.arquivo.stat().st_mode), 0o600)

    def test_senha_errada_nao_cria_sessao(self):
        import asyncio
        with self.assertRaises(ContaError) as ctx:
            asyncio.run(self.conta.entrar("eu@exemplo.com", "errada"))
        self.assertEqual(ctx.exception.status, 401)
        self.assertEqual(str(ctx.exception), "E-mail ou senha incorretos.")
        self.assertFalse(self.arquivo.exists())

    def test_email_invalido_nao_chama_a_rede(self):
        import asyncio
        with self.assertRaises(ContaError):
            asyncio.run(self.conta.entrar("sem-arroba", "senha12345"))

    # ---------- cadastro ----------
    def test_cadastro_exige_codigo_de_convite(self):
        import asyncio
        with self.assertRaises(ContaError) as ctx:
            asyncio.run(self.conta.registrar("fulano", "fulano@exemplo.com", "senha12345", ""))
        self.assertIn("código de convite", str(ctx.exception))
        self.assertEqual(SupabaseFalsa.cadastros, [])

    def test_cadastro_com_codigo_ruim_e_recusado_pelo_servidor(self):
        import asyncio
        with self.assertRaises(ContaError) as ctx:
            asyncio.run(self.conta.registrar("fulano", "fulano@exemplo.com", "senha12345", "ZZZZ-ZZZZ"))
        self.assertIn("convite", str(ctx.exception).lower())
        self.assertEqual(SupabaseFalsa.cadastros[-1]["inviteCode"], "ZZZZ-ZZZZ")
        self.assertFalse(self.arquivo.exists())

    def test_cadastro_com_codigo_bom_entra_direto(self):
        import asyncio
        dados = asyncio.run(self.conta.registrar("fulano", "fulano@exemplo.com",
                                                 "senha12345", "abcd-efgh"))
        self.assertTrue(dados["ok"])
        self.assertEqual(SupabaseFalsa.cadastros[-1]["inviteCode"], "ABCD-EFGH")

    # ---------- token ----------
    def test_token_renova_quando_esta_vencendo(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        self.conta._dados["expira_em"] = 0
        self.conta._gravar(self.conta._dados)
        token = asyncio.run(self.conta.token())
        self.assertTrue(token.startswith("ey"))
        self.assertEqual(SupabaseFalsa.renovacoes, ["r1"])
        self.assertEqual(self.conta._dados["refresh_token"], "r2")

    def test_sem_sessao_token_falha_com_401(self):
        import asyncio
        with self.assertRaises(ContaError) as ctx:
            asyncio.run(self.conta.token())
        self.assertEqual(ctx.exception.status, 401)

    def test_sair_apaga_arquivo_e_token(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        asyncio.run(self.conta.sair())
        self.assertFalse(self.arquivo.exists())
        self.assertEqual(self.conta.resumo()["token"], "")

    # ---------- convites ----------
    def test_listar_convites(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        dados = asyncio.run(self.conta.listar_convites())
        self.assertEqual([c["codigo"] for c in dados["convites"]], ["ABCD-EFGH", "USADO-01"])

    def test_gerar_convites_no_formato_do_app(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        dados = asyncio.run(self.conta.gerar_convites(2, 0))
        codigos = [c["codigo"] for c in dados["convites"]]
        self.assertEqual(len(codigos), 2)
        for codigo in codigos:
            self.assertRegex(codigo, r"^[A-Z2-9]{4}-[A-Z2-9]{4}$")
        self.assertTrue(all(c["criado_por"] == "u-1" for c in dados["convites"]))

    def test_apagar_convite_usado_funciona_quando_a_politica_permite(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        self.assertTrue(asyncio.run(self.conta.apagar_convite("usado-01"))["ok"])
        self.assertEqual([c["codigo"] for c in SupabaseFalsa.convites], ["ABCD-EFGH"])

    def test_apagar_convite_barrado_pela_rls_avisa_em_vez_de_fingir(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        SupabaseFalsa.barra_delete = True
        with self.assertRaises(ContaError) as ctx:
            asyncio.run(self.conta.apagar_convite("USADO-01"))
        self.assertEqual(ctx.exception.status, 409)
        self.assertIn("política de exclusão", str(ctx.exception))

    def test_apagar_usados_devolve_quantidade(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        dados = asyncio.run(self.conta.apagar_usados())
        self.assertEqual(dados["apagados"], 1)
        self.assertEqual([c["codigo"] for c in SupabaseFalsa.convites], ["ABCD-EFGH"])

    def test_codigo_invalido_nao_chega_na_rede(self):
        import asyncio
        asyncio.run(self.conta.entrar("eu@exemplo.com", "senha12345"))
        with self.assertRaises(ContaError):
            asyncio.run(self.conta.apagar_convite("a"))

    # ---------- utilidades ----------
    def test_eh_admin_le_o_jwt(self):
        self.assertTrue(eh_admin(_token("admin")))
        self.assertFalse(eh_admin(_token("usuario")))
        self.assertFalse(eh_admin("lixo"))

    def test_novo_codigo_evita_letras_ambiguas(self):
        for _ in range(50):
            codigo = novo_codigo_convite()
            self.assertRegex(codigo, r"^[A-Z2-9]{4}-[A-Z2-9]{4}$")
            self.assertNotIn("I", codigo)
            self.assertNotIn("O", codigo)
            self.assertNotIn("0", codigo)
            self.assertNotIn("1", codigo)


if __name__ == "__main__":
    unittest.main()
