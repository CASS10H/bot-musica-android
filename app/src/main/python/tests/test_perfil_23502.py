"""Perfil na nuvem sem 23502: criação, atualização e login.

O Supabase de verdade não entra aqui: um servidor HTTP local responde o subconjunto
do PostgREST que `social` usa e **aplica as mesmas constraints** da tabela
`public.profiles` — `handle` NOT NULL sem valor padrão, índice único em `lower(handle)`
e chave primária em `id`. Foi exatamente essa combinação que produzia o erro 23502.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-perfil23502-"))

import bot  # noqa: E402
import social  # noqa: E402

CAMPOS_NULOS_PROIBIDOS = ("is_public", "share_activity", "handle_editado")


def _uuid() -> str:
    return str(uuid.uuid4())


class Nuvem:
    """`profiles` em memória com as constraints reais da tabela."""

    def __init__(self):
        self.profiles: dict[str, dict] = {}
        self.tokens: dict[str, str] = {}
        self.metas: dict[str, str] = {}
        # @ ocupados por linhas que o RLS esconde do usuário (o SELECT não as vê).
        self.reservados: set[str] = set()
        # Linhas que o GET não devolve (simula o perfil criado por outro aparelho
        # entre a consulta e o INSERT).
        self.esconder: set[str] = set()
        self.chamadas: list[tuple] = []
        self.erros: list[tuple[str, str]] = []

    def conta(self, handle, nome=None, **extra) -> str:
        uid = _uuid()
        self.profiles[uid] = {
            "id": uid, "handle": handle, "display_name": nome or handle.title(),
            "bio": None, "avatar_url": None, "is_public": False,
            "share_activity": False, "handle_editado": False,
            "updated_at": "2026-11-01T00:00:00+00:00", **extra,
        }
        self.tokens["tok-" + handle] = uid
        self.metas[uid] = nome or handle.title()
        return uid


class _Handler(BaseHTTPRequestHandler):
    nuvem: Nuvem = None

    def log_message(self, *a):
        pass

    # ---------------------------------------------------------------- utilidades
    def _usuario(self) -> str:
        token = self.headers.get("Authorization", "").replace("Bearer ", "", 1)
        return self.nuvem.tokens.get(token) or ""

    def _corpo(self) -> dict:
        tamanho = int(self.headers.get("Content-Length") or 0)
        if not tamanho:
            return {}
        try:
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
        except ValueError:
            return {}
        return dados if isinstance(dados, dict) else {}

    def _responder(self, dados, status=200):
        corpo = json.dumps(dados).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _erro(self, status, code, message):
        self.nuvem.erros.append((code, message))
        self._responder({"code": code, "message": message}, status)

    def _filtros(self) -> dict:
        consulta = parse_qs(urlparse(self.path).query)
        return {k: v[0] for k, v in consulta.items()}

    def _handle_tomado(self, handle, uid) -> bool:
        if str(handle).lower() in self.nuvem.reservados:
            return True
        return any(str(p.get("handle") or "").lower() == str(handle).lower()
                   for p in self.nuvem.profiles.values() if p["id"] != uid)

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        caminho = urlparse(self.path).path
        if caminho.endswith("/auth/v1/user"):
            uid = self._usuario()
            if not uid:
                return self._responder({"message": "invalid token"}, 401)
            nome = self.nuvem.metas.get(uid) or (self.nuvem.profiles.get(uid) or {}).get("display_name")
            return self._responder({"id": uid, "email": f"{uid[:8]}@exemplo.com",
                                    "user_metadata": {"name": nome}})
        filtros = self._filtros()
        tabela = caminho.split("/rest/v1/", 1)[-1].split("?")[0]
        self.nuvem.chamadas.append(("GET", tabela, filtros))
        if tabela == "profiles":
            linhas = [l for l in self.nuvem.profiles.values()
                      if l["id"] not in self.nuvem.esconder]
            if filtros.get("id", "").startswith("eq."):
                alvo = filtros["id"][3:]
                linhas = [l for l in linhas if l["id"] == alvo]
            if filtros.get("handle", "").startswith("ilike."):
                prefixo = filtros["handle"][6:].rstrip("*").lower()
                linhas = [l for l in linhas if str(l["handle"]).lower().startswith(prefixo)]
            if filtros.get("limit", "").isdigit():
                linhas = linhas[:int(filtros["limit"])]
            return self._responder([dict(l) for l in linhas])
        if tabela == "user_tags":
            return self._responder([])
        return self._erro(404, "PGRST205", "tabela desconhecida: " + tabela)

    # ---------------------------------------------------------------- POST
    def do_POST(self):
        caminho = urlparse(self.path).path.split("/rest/v1/", 1)[-1].split("?")[0]
        corpo = self._corpo()
        prefer = self.headers.get("Prefer") or ""
        eu = self._usuario()
        self.nuvem.chamadas.append(("POST", caminho, corpo))
        if caminho.startswith("rpc/"):
            return self._responder([])
        if caminho != "profiles":
            return self._erro(404, "PGRST205", "tabela desconhecida: " + caminho)
        # Depois do INSERT a própria linha passa a ser visível para o dono.
        self.nuvem.esconder.discard(corpo.get("id"))
        if corpo.get("id") != eu:
            return self._erro(403, "42501", "new row violates row-level security policy")
        if not str(corpo.get("handle") or "").strip():
            # A constraint real: handle é NOT NULL e não tem valor padrão.
            return self._erro(400, "23502",
                              'null value in column "handle" of relation "profiles" '
                              'violates not-null constraint')
        for campo in CAMPOS_NULOS_PROIBIDOS:
            if campo in corpo and corpo[campo] is None:
                return self._erro(400, "23502",
                                  f'null value in column "{campo}" violates not-null constraint')
        if corpo["id"] in self.nuvem.profiles:
            if "ignore-duplicates" in prefer:
                return self._responder({}, 201)
            if "merge-duplicates" in prefer:
                self.nuvem.profiles[corpo["id"]].update(corpo)
                return self._responder({}, 201)
            return self._erro(409, "23505", 'duplicate key value violates unique constraint "profiles_pkey"')
        if self._handle_tomado(corpo["handle"], corpo["id"]):
            return self._erro(409, "23505",
                              'duplicate key value violates unique constraint "profiles_handle_key"')
        self.nuvem.profiles[corpo["id"]] = {
            "bio": None, "avatar_url": None, "updated_at": "2026-11-02T00:00:00+00:00", **corpo,
        }
        return self._responder({}, 201)

    # ---------------------------------------------------------------- PATCH
    def do_PATCH(self):
        tabela = urlparse(self.path).path.split("/rest/v1/", 1)[-1].split("?")[0]
        filtros = self._filtros()
        corpo = self._corpo()
        self.nuvem.chamadas.append(("PATCH", tabela, corpo))
        if tabela != "profiles":
            return self._erro(404, "PGRST205", "tabela desconhecida: " + tabela)
        alvo = filtros.get("id", "")[3:]
        perfil = self.nuvem.profiles.get(alvo)
        if not perfil:
            return self._responder({}, 204)  # PostgREST: 204 sem tocar em nada
        if "handle" in corpo and not str(corpo["handle"] or "").strip():
            return self._erro(400, "23502",
                              'null value in column "handle" violates not-null constraint')
        if "handle" in corpo and corpo["handle"] != perfil["handle"]:
            if perfil["handle_editado"]:
                return self._erro(400, "22023", "O @handle já foi alterado uma vez.")
            if self._handle_tomado(corpo["handle"], alvo):
                return self._erro(409, "23505", "profiles_handle_key")
            perfil["handle"] = corpo["handle"]
            perfil["handle_editado"] = True
        for chave in ("display_name", "bio", "avatar_url", "is_public", "share_activity"):
            if chave in corpo:
                perfil[chave] = corpo[chave]
        return self._responder({}, 204)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nuvem = Nuvem()
        _Handler.nuvem = cls.nuvem
        cls.servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.servidor.server_address[1]}"
        cls._orig_url = os.environ.get("VYBE_SUPABASE_URL")
        cls._orig_bot_url = bot.SUPABASE_URL
        os.environ["VYBE_SUPABASE_URL"] = cls.url
        bot.SUPABASE_URL = cls.url

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()
        bot.SUPABASE_URL = cls._orig_bot_url
        if cls._orig_url is None:
            os.environ.pop("VYBE_SUPABASE_URL", None)
        else:
            os.environ["VYBE_SUPABASE_URL"] = cls._orig_url

    def setUp(self):
        self.nuvem.profiles.clear()
        self.nuvem.tokens.clear()
        self.nuvem.metas.clear()
        self.nuvem.reservados.clear()
        self.nuvem.esconder.clear()
        self.nuvem.chamadas.clear()
        self.nuvem.erros.clear()

    def _posts(self):
        return [c for c in self.nuvem.chamadas if c[0] == "POST" and c[1] == "profiles"]

    def _patches(self):
        return [c for c in self.nuvem.chamadas if c[0] == "PATCH" and c[1] == "profiles"]


class CriacaoTests(Base):
    def test_cria_perfil_com_todos_os_campos_obrigatorios(self):
        uid = _uuid()
        self.nuvem.tokens["tok-novo"] = uid
        perfil = asyncio_run(social.garantir_perfil("tok-novo", uid, "João Vitor"))
        self.assertEqual(perfil["handle"], "joao_vitor")
        self.assertFalse(self.nuvem.erros, "nenhuma constraint pode ser violada")
        corpo = self._posts()[0][2]
        self.assertEqual(set(corpo), {"id", "display_name", "handle",
                                      "is_public", "share_activity", "handle_editado"})
        self.assertEqual(corpo["id"], uid)
        self.assertEqual(corpo["handle"], "joao_vitor")

    def test_payload_antigo_do_sync_era_o_23502(self):
        """Regressão: o upsert antigo mandava só id + display_name."""
        uid = _uuid()
        self.nuvem.tokens["tok-antigo"] = uid
        with self.assertRaises(social.SocialError) as erro:
            asyncio_run(social._pedido("tok-antigo", "POST", "profiles?on_conflict=id",
                                       corpo={"id": uid, "display_name": "Antigo"},
                                       prefer="resolution=merge-duplicates,return=minimal"))
        self.assertEqual(erro.exception.status, 502)
        self.assertIn("23502", [codigo for codigo, _ in self.nuvem.erros])
        self.assertNotIn(uid, self.nuvem.profiles)

    def test_handle_e_deterministico_e_recebe_sufixo(self):
        primeiro = _uuid()
        self.nuvem.tokens["tok-1"] = primeiro
        self.assertEqual(asyncio_run(social.garantir_perfil("tok-1", primeiro, "Ana Maria"))["handle"],
                         "ana_maria")
        segundo = _uuid()
        self.nuvem.tokens["tok-2"] = segundo
        self.assertEqual(asyncio_run(social.garantir_perfil("tok-2", segundo, "Ana Maria"))["handle"],
                         "ana_maria_2")
        terceiro = _uuid()
        self.nuvem.tokens["tok-3"] = terceiro
        self.assertEqual(asyncio_run(social.garantir_perfil("tok-3", terceiro, "Ana Maria"))["handle"],
                         "ana_maria_3")
        # O mesmo usuário nunca troca de @ ao rodar de novo.
        self.assertEqual(asyncio_run(social.garantir_perfil("tok-1", primeiro, "Ana Maria"))["handle"],
                         "ana_maria")
        self.assertEqual(len(self.nuvem.profiles), 3)

    def test_nome_sem_letras_usa_uuid(self):
        uid = "abcdef01-2345-4678-9abc-def012345678"
        self.nuvem.tokens["tok-x"] = uid
        perfil = asyncio_run(social.garantir_perfil("tok-x", uid, "★ ★ ★"))
        self.assertEqual(perfil["handle"], "userabcdef")
        self.assertRegex(perfil["handle"], social.HANDLE_RE)

    def test_corrida_de_criacao_nao_duplica(self):
        uid = _uuid()
        self.nuvem.tokens["tok-r"] = uid
        # Outro aparelho criou o perfil com outro @ e, para este, a linha ainda
        # não aparece na consulta: o INSERT não pode duplicar nem falhar.
        self.nuvem.profiles[uid] = {
            "id": uid, "handle": "outro_aparelho", "display_name": "Outro",
            "bio": None, "avatar_url": None, "is_public": False,
            "share_activity": False, "handle_editado": False,
            "updated_at": "2026-11-02T00:00:00+00:00"}
        self.nuvem.esconder.add(uid)

        perfil = asyncio_run(social.garantir_perfil("tok-r", uid, "Outro"))

        self.assertEqual(perfil["handle"], "outro_aparelho")
        self.assertEqual(len(self.nuvem.profiles), 1)
        self.assertEqual(self.nuvem.erros, [])

    def test_handle_tomado_por_perfil_privado_tenta_o_proximo(self):
        uid = _uuid()
        self.nuvem.tokens["tok-c"] = uid
        # "carla" pertence a um perfil privado: o SELECT do usuário não enxerga a
        # linha, mas o índice único recusa o INSERT. Tem que virar "carla_2".
        self.nuvem.reservados.add("carla")

        perfil = asyncio_run(social.garantir_perfil("tok-c", uid, "Carla"))

        self.assertEqual(perfil["handle"], "carla_2")
        self.assertEqual(self.nuvem.profiles[uid]["handle"], "carla_2")

    def test_serie_de_candidatos_e_deterministica(self):
        base = social.handle_base("Ana Maria", "abcdef01-2345-4678-9abc-def012345678")
        serie = list(social.candidatos_handle(base, "abcdef01-2345-4678-9abc-def012345678"))
        self.assertEqual(serie[:3], ["ana_maria", "ana_maria_2", "ana_maria_3"])
        self.assertEqual(serie[-3:], ["ana_maria_abcd", "ana_maria_abcdef", "ana_maria_abcdef01"])
        self.assertTrue(all(social.HANDLE_RE.fullmatch(c) for c in serie))
        self.assertEqual(serie, list(social.candidatos_handle(base, "abcdef01-2345-4678-9abc-def012345678")))


class AtualizacaoTests(Base):
    def _perfil(self, handle="bia", nome="Bia", **extra):
        uid = self.nuvem.conta(handle, nome, **extra)
        self.nuvem.tokens["tok-" + handle] = uid
        return uid

    def test_nome_novo_preserva_o_handle(self):
        uid = self._perfil(handle="bia_original", nome="Bia")
        perfil = asyncio_run(social.garantir_perfil("tok-bia_original", uid, "Bia Nova"))
        self.assertEqual(perfil["handle"], "bia_original")
        self.assertEqual(self.nuvem.profiles[uid]["display_name"], "Bia Nova")
        self.assertEqual(self._posts(), [])
        self.assertNotIn("handle", self._patches()[0][2])

    def test_bio_foto_e_privacidade(self):
        uid = self._perfil(handle="caio", nome="Caio")
        foto = "data:image/png;base64," + "A" * 40
        perfil = asyncio_run(social.atualizar_perfil("tok-caio", uid, {
            "bio": "  ouço   tudo  ", "avatar": foto,
            "publico": True, "compartilha": True,
        }))
        self.assertEqual(perfil["bio"], "ouço tudo")
        self.assertEqual(perfil["avatar"], foto)
        self.assertTrue(perfil["publico"])
        self.assertTrue(perfil["compartilha"])
        self.assertEqual(perfil["handle"], "caio")
        self.assertEqual(self._posts(), [])

    def test_salvar_perfil_sem_perfil_na_nuvem_cria_antes(self):
        uid = _uuid()
        self.nuvem.tokens["tok-novo"] = uid
        self.nuvem.metas[uid] = "Novato"
        perfil = asyncio_run(social.atualizar_perfil("tok-novo", uid, {"bio": "cheguei"}, "Novato"))
        self.assertEqual(perfil["bio"], "cheguei")
        self.assertEqual(perfil["handle"], "novato")
        self.assertEqual(len(self._posts()), 1)

    def test_handle_continua_unico_ao_trocar_uma_vez(self):
        uid = self._perfil(handle="davi", nome="Davi")
        self.nuvem.profiles[_uuid()] = {"id": _uuid(), "handle": "davi_2", "display_name": "Outro",
                                        "bio": None, "avatar_url": None, "is_public": False,
                                        "share_activity": False, "handle_editado": False,
                                        "updated_at": "2026-11-02T00:00:00+00:00"}
        with self.assertRaises(social.SocialError) as erro:
            asyncio_run(social.atualizar_perfil("tok-davi", uid, {"handle": "davi_2"}))
        self.assertEqual(erro.exception.status, 409)
        self.assertEqual(self.nuvem.profiles[uid]["handle"], "davi")
        perfil = asyncio_run(social.atualizar_perfil("tok-davi", uid, {"handle": "davi_novo"}))
        self.assertEqual(perfil["handle"], "davi_novo")
        self.assertTrue(perfil["handle_editado"])
        with self.assertRaises(social.SocialError) as erro:
            asyncio_run(social.atualizar_perfil("tok-davi", uid, {"handle": "outro_handle"}))
        self.assertEqual(erro.exception.status, 409)


class LoginTests(Base):
    """O perfil nasce no login, sem depender da tela de sincronização."""

    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient
        self.cliente = TestClient(bot.app)

    def _login(self, handle, nome):
        uid = self.nuvem.conta(handle, nome)
        resposta = self.cliente.post("/api/auth/supabase",
                                     headers={"Authorization": "Bearer tok-" + handle})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        return uid

    def test_primeiro_login_cria_o_perfil(self):
        uid = _uuid()
        self.nuvem.tokens["tok-estreante"] = uid
        self.nuvem.metas[uid] = "Estreante"
        resposta = self.cliente.post("/api/auth/supabase",
                                     headers={"Authorization": "Bearer tok-estreante"})
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIn(uid, self.nuvem.profiles)
        self.assertEqual(self.nuvem.profiles[uid]["handle"], "estreante")
        self.assertEqual(str(self.nuvem.profiles[uid]["display_name"]).lower(), "estreante")
        self.assertEqual(self.nuvem.erros, [])

    def test_reentrada_mantem_o_handle(self):
        uid = self._login("eva", "Eva Lima")
        handle = self.nuvem.profiles[uid]["handle"]
        self.cliente.post("/api/auth/supabase", headers={"Authorization": "Bearer tok-eva"})
        self.assertEqual(self.nuvem.profiles[uid]["handle"], handle)
        self.assertEqual(len([p for p in self.nuvem.profiles.values()
                              if p["id"] == uid]), 1)
        self.assertEqual(self.nuvem.erros, [])


def asyncio_run(coro):
    import asyncio
    laco = asyncio.new_event_loop()
    try:
        return laco.run_until_complete(coro)
    finally:
        laco.close()


if __name__ == "__main__":
    unittest.main()
