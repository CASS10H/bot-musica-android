"""2.7.0: Social Music — perfis, seguir, feed, playlists públicas e em alta.

Nada aqui toca o Supabase de verdade: um servidor HTTP local responde o subconjunto
do PostgREST que o módulo `social` usa (filtros, ordem, cursor, embeds e RPCs) e
aplica as mesmas regras de RLS que importam para a interface — perfil privado
invisível, publicação sem consentimento recusada, tag só por admin.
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
from urllib.parse import parse_qs, unquote, urlparse

os.environ.setdefault("BOT_DATA_DIR", tempfile.mkdtemp(prefix="vybe-social27-"))

import bot  # noqa: E402
import social  # noqa: E402


def _uuid() -> str:
    return str(uuid.uuid4())


class Nuvem:
    """Banco mínimo em memória com o mesmo contrato do PostgREST real."""

    def __init__(self):
        self.profiles = {}
        self.follows = set()
        self.posts = []
        self.playlists = {}
        self.tracks = {}
        self.tags = []
        self.tokens = {}
        self.historico = []
        self.chamadas = []
        self.erros_consentimento = 0

    def conta(self, handle, publico=False, compartilha=False, editado=False):
        uid = _uuid()
        self.profiles[uid] = {"id": uid, "handle": handle, "display_name": handle.title(),
                              "bio": "", "avatar_url": None, "is_public": publico,
                              "share_activity": compartilha, "handle_editado": editado,
                              "updated_at": "2026-11-01T00:00:00+00:00"}
        self.tokens["tok-" + handle] = uid
        self.tags.append({"user_id": uid, "tag": "membro", "revoked_at": None})
        return uid

    def publicar(self, uid, kind="track", track="vid1", titulo="Faixa", playlist_id=None, quando=None):
        post = {"id": _uuid(), "user_id": uid, "kind": kind, "track_key": track if kind == "track" else None,
                "title": titulo, "artist": "Artista", "artwork_url": None,
                "playlist_id": playlist_id, "texto": "",
                "created_at": quando or time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime())}
        self.posts.append(post)
        return post


class _Handler(BaseHTTPRequestHandler):
    nuvem: Nuvem = None

    def log_message(self, *a):  # silencioso
        pass

    # ---------------------------------------------------------------- utilidades
    def _usuario(self):
        auth = self.headers.get("Authorization", "")
        token = auth.replace("Bearer ", "", 1)
        return self.nuvem.tokens.get(token)

    def _responder(self, dados, status=200):
        corpo = json.dumps(dados).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _erro(self, status, code, msg):
        self._responder({"code": code, "message": msg}, status)

    def _corpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode() or "{}")
        except ValueError:
            return {}

    @staticmethod
    def _filtros(query):
        return {k: v[0] for k, v in parse_qs(query, keep_blank_values=True).items()}

    @staticmethod
    def _casa(linha, filtros, ignorar=()):
        for chave, valor in filtros.items():
            if chave in ("select", "order", "limit", "on_conflict", "columns") or chave in ignorar:
                continue
            if chave == "or":
                if not _Handler._casa_or(linha, valor):
                    return False
                continue
            atual = linha.get(chave)
            if valor.startswith("eq."):
                if str(atual).lower() != valor[3:].lower():
                    return False
            elif valor.startswith("in.("):
                if str(atual) not in valor[4:-1].split(","):
                    return False
            elif valor == "is.null":
                if atual is not None:
                    return False
            elif valor.startswith("lt."):
                if not atual or str(atual) >= valor[3:]:
                    return False
            elif valor.startswith("ilike."):
                if valor[6:].strip("*").lower() not in str(atual or "").lower():
                    return False
            else:
                return False
        return True

    @staticmethod
    def _pedacos(texto):
        """Separa por vírgula respeitando parênteses: `a.lt.x,and(b.eq.x,c.lt.y)`."""
        pedacos, atual, fundo = [], "", 0
        for letra in texto:
            if letra == "(":
                fundo += 1
            elif letra == ")":
                fundo -= 1
            if letra == "," and fundo == 0:
                pedacos.append(atual)
                atual = ""
                continue
            atual += letra
        if atual:
            pedacos.append(atual)
        return [p.strip() for p in pedacos if p.strip()]

    @staticmethod
    def _casa_or(linha, valor):
        texto = valor.strip()
        if texto.startswith("(") and texto.endswith(")"):
            texto = texto[1:-1]
        for parte in _Handler._pedacos(texto):
            if parte.startswith("and(") and parte.endswith(")"):
                condicoes = {}
                for item in _Handler._pedacos(parte[4:-1]):
                    if "." not in item:
                        return False
                    campo, resto = item.split(".", 1)
                    condicoes[campo] = resto
                if all(_Handler._casa(linha, {campo: (valor if valor.startswith(
                        ("eq.", "lt.", "gt.", "ilike.")) else "eq." + valor)})
                       for campo, valor in condicoes.items()):
                    return True
                continue
            if "." not in parte:
                continue
            campo, resto = parte.split(".", 1)
            if resto.startswith("lt."):
                if str(linha.get(campo) or "") < resto[3:]:
                    return True
            elif resto.startswith("eq."):
                if str(linha.get(campo)).lower() == resto[3:].lower():
                    return True
            elif resto.startswith("ilike."):
                if resto[6:].strip("*").lower() in str(linha.get(campo) or "").lower():
                    return True
        return False

    def _lista(self, linhas, filtros):
        saida = [dict(l) for l in linhas if self._casa(l, filtros)]
        ordem = filtros.get("order")
        if ordem:
            campos = [c.strip() for c in ordem.split(",")]
            for campo in reversed(campos):
                nome, _, direcao = campo.partition(".")
                saida.sort(key=lambda l: str(l.get(nome) or ""), reverse=(direcao == "desc"))
        limite = filtros.get("limit")
        if limite and limite.isdigit():
            saida = saida[:int(limite)]
        return saida

    # ---------------------------------------------------------------- GET
    def do_GET(self):
        partes = urlparse(self.path)
        filtros = self._filtros(partes.query)
        caminho = partes.path.split("/rest/v1/", 1)[-1]
        tabela = caminho.split("?")[0]
        nuvem = self.nuvem
        nuvem.chamadas.append(("GET", tabela, filtros))
        if tabela == "profiles":
            linhas = self._lista(nuvem.profiles.values(), filtros)
            if filtros.get("is_public") == "eq.true":
                linhas = [l for l in linhas if l["is_public"]]
            return self._responder(linhas)
        if tabela == "user_follows":
            linhas = [{"follower": f, "followee": t, "created_at": "2026-11-01T00:00:00+00:00"}
                      for f, t in nuvem.follows]
            return self._responder(self._lista(linhas, filtros))
        if tabela == "user_tags":
            return self._responder(self._lista(nuvem.tags, filtros))
        if tabela == "social_posts":
            linhas = self._lista(nuvem.posts, filtros)
            eu = self._usuario()
            visiveis = []
            for l in linhas:
                autor = nuvem.profiles.get(l["user_id"]) or {}
                if l["user_id"] == eu or (autor.get("is_public") and (
                        (l["kind"] == "track" and autor.get("share_activity"))
                        or (l["kind"] == "playlist" and (nuvem.playlists.get(l["playlist_id"]) or {}).get("is_public")))):
                    visiveis.append(l)
            return self._responder(visiveis)
        if tabela == "playlists":
            linhas = self._lista(nuvem.playlists.values(), filtros)
            linhas = [l for l in linhas if l["is_public"] or l["user_id"] == self._usuario()]
            if "playlist_tracks(track_key)" in (filtros.get("select") or ""):
                for l in linhas:
                    l["playlist_tracks"] = [{"track_key": t[0]} for t in nuvem.tracks.get(l["id"], [])]
            return self._responder(linhas)
        if tabela == "playlist_tracks":
            linhas = []
            for pid, faixas in nuvem.tracks.items():
                playlist = nuvem.playlists.get(pid) or {}
                if not (playlist.get("is_public") or playlist.get("user_id") == self._usuario()):
                    continue
                for pos, (vid, titulo) in enumerate(faixas):
                    linhas.append({"playlist_id": pid, "track_key": vid, "title": titulo, "artist": "Artista",
                                   "album": "", "duration_ms": 180000, "artwork_url": None,
                                   "source_url": None, "position": pos})
            return self._responder(self._lista(linhas, filtros))
        return self._erro(404, "PGRST205", "tabela desconhecida: " + tabela)

    # ---------------------------------------------------------------- escrita
    def do_POST(self):
        partes = urlparse(self.path)
        filtros = self._filtros(partes.query)
        caminho = partes.path.split("/rest/v1/", 1)[-1]
        nuvem = self.nuvem
        eu = self._usuario()
        corpo = self._corpo()
        if caminho.startswith("rpc/"):
            return self._rpc(caminho[4:], corpo, eu)
        tabela = caminho.split("?")[0]
        nuvem.chamadas.append(("POST", tabela, corpo))
        if tabela == "user_follows":
            if corpo.get("follower") != eu:
                return self._erro(403, "42501", "new row violates row-level security policy")
            if corpo.get("followee") == eu:
                return self._erro(400, "23514", "nao_segue_a_si_mesmo")
            alvo = nuvem.profiles.get(corpo.get("followee")) or {}
            if not alvo.get("is_public"):
                return self._erro(403, "42501", "perfil privado")
            chave = (corpo["follower"], corpo["followee"])
            if chave in nuvem.follows:
                return self._erro(409, "23505", "duplicate key value")
            nuvem.follows.add(chave)
            return self._responder({}, 201)
        if tabela == "social_posts":
            if corpo.get("user_id") != eu:
                return self._erro(403, "42501", "new row violates row-level security policy")
            perfil = nuvem.profiles.get(eu) or {}
            if corpo.get("kind") == "track" and not perfil.get("share_activity"):
                nuvem.erros_consentimento += 1
                return self._erro(403, "42501", "compartilhamento desligado")
            if corpo.get("kind") == "playlist":
                playlist = nuvem.playlists.get(corpo.get("playlist_id")) or {}
                if not (playlist.get("is_public") and playlist.get("user_id") == eu):
                    return self._erro(403, "42501", "playlist nao publica")
            post = {"id": _uuid(), "playlist_id": None, "artwork_url": None, "texto": "",
                    "track_key": None, "title": None, "artist": None,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()), **corpo}
            nuvem.posts.append(post)
            if (self.headers.get("Prefer") or "").find("return=representation") >= 0:
                return self._responder([post], 201)
            return self._responder({}, 201)
        return self._erro(404, "PGRST205", "tabela desconhecida: " + tabela)

    def do_PATCH(self):
        partes = urlparse(self.path)
        filtros = self._filtros(partes.query)
        tabela = partes.path.split("/rest/v1/", 1)[-1].split("?")[0]
        nuvem = self.nuvem
        eu = self._usuario()
        corpo = self._corpo()
        nuvem.chamadas.append(("PATCH", tabela, corpo))
        if tabela == "profiles":
            alvo = filtros.get("id", "")[3:]
            if alvo != eu:
                return self._erro(403, "42501", "row-level security")
            perfil = nuvem.profiles[alvo]
            if "handle" in corpo and corpo["handle"] != perfil["handle"]:
                if perfil["handle_editado"]:
                    return self._erro(400, "22023", "O @handle já foi alterado uma vez.")
                perfil["handle"] = corpo["handle"]
                perfil["handle_editado"] = True
            for chave in ("bio", "is_public", "share_activity", "avatar_url"):
                if chave in corpo:
                    perfil[chave] = corpo[chave]
            return self._responder({}, 204)
        if tabela == "playlists":
            for playlist in nuvem.playlists.values():
                if playlist["id"] == filtros.get("id", "")[3:] and playlist["user_id"] == eu:
                    playlist.update({k: v for k, v in corpo.items() if k in ("is_public", "name", "description")})
            return self._responder({}, 204)
        if tabela == "user_tags":
            if eu not in nuvem.profiles:  # admin simulado no teste específico
                return self._erro(403, "42501", "row-level security")
            return self._responder({}, 204)
        return self._erro(404, "PGRST205", "tabela desconhecida: " + tabela)

    def do_DELETE(self):
        partes = urlparse(self.path)
        filtros = self._filtros(partes.query)
        tabela = partes.path.split("/rest/v1/", 1)[-1].split("?")[0]
        nuvem = self.nuvem
        eu = self._usuario()
        if tabela == "user_follows":
            nuvem.follows = {f for f in nuvem.follows if not (
                f[0] == filtros.get("follower", "")[3:] and f[1] == filtros.get("followee", "")[3:])}
            return self._responder({}, 204)
        if tabela == "social_posts":
            alvo = filtros.get("id", "")[3:]
            nuvem.posts = [p for p in nuvem.posts
                           if not (p["id"] == alvo and p["user_id"] == eu)]
            if filtros.get("playlist_id"):
                pid = filtros["playlist_id"][3:]
                nuvem.posts = [p for p in nuvem.posts
                               if not (p["playlist_id"] == pid and p["user_id"] == eu)]
            return self._responder({}, 204)
        return self._responder({}, 204)

    # ---------------------------------------------------------------- RPCs
    def _rpc(self, nome, corpo, eu):
        nuvem = self.nuvem
        if nome == "social_contagens":
            saida = []
            for uid in corpo.get("p_ids") or []:
                perfil = nuvem.profiles.get(uid)
                if not perfil or not (perfil["is_public"] or uid == eu):
                    continue
                saida.append({"user_id": uid,
                              "seguidores": sum(1 for f in nuvem.follows if f[1] == uid),
                              "seguindo": sum(1 for f in nuvem.follows if f[0] == uid),
                              "publicacoes": sum(1 for p in nuvem.posts if p["user_id"] == uid)})
            return self._responder(saida)
        if nome == "social_top_tracks":
            minimo = int(corpo.get("p_min_ouvintes") or 1)
            agrupado = {}
            for linha in nuvem.historico:
                chave = (linha["track_key"], linha["user_id"])
                agrupado.setdefault(linha["track_key"], {})[linha["user_id"]] = True
            saida = [{"track_key": k, "title": "Faixa " + k, "artist": "Artista", "artwork_url": None,
                      "ouvintes": len(v), "escutas": len(v)}
                     for k, v in agrupado.items() if len(v) >= minimo]
            saida.sort(key=lambda x: (-x["ouvintes"], x["track_key"]))
            return self._responder(saida[:int(corpo.get("p_limite") or 20)])
        if nome == "social_top_artistas":
            minimo = int(corpo.get("p_min_ouvintes") or 1)
            agrupado = {}
            for linha in nuvem.historico:
                agrupado.setdefault(linha["artist"], set()).add(linha["user_id"])
            saida = [{"artista": k, "ouvintes": len(v), "faixas": 1, "escutas": len(v)}
                     for k, v in agrupado.items() if len(v) >= minimo]
            saida.sort(key=lambda x: -x["ouvintes"])
            return self._responder(saida[:int(corpo.get("p_limite") or 10)])
        if nome == "social_sugestoes":
            seguidos = {f[1] for f in nuvem.follows if f[0] == eu}
            sugestoes = {}
            for f, t in nuvem.follows:
                if f in seguidos and t != eu and t not in seguidos:
                    sugestoes[t] = ("seguido por quem você segue", sugestoes.get(t, ("", 0))[1] + 1)
            return self._responder([{"user_id": k, "motivo": v[0], "peso": v[1]}
                                    for k, v in sugestoes.items()][:int(corpo.get("p_limite") or 10)])
        return self._erro(404, "PGRST202", "função desconhecida: " + nome)


class _Servidor:
    def __init__(self):
        self.nuvem = Nuvem()
        handler = type("HandlerTeste", (_Handler,), {"nuvem": self.nuvem})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def parar(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class _Base(unittest.TestCase):
    def setUp(self):
        self.servidor = _Servidor()
        self.nuvem = self.servidor.nuvem
        self._url_antiga = os.environ.get("VYBE_SUPABASE_URL")
        os.environ["VYBE_SUPABASE_URL"] = self.servidor.url
        self.eu = self.nuvem.conta("eu")
        self.token = "tok-eu"
        self.outro = self.nuvem.conta("outro", publico=True, compartilha=True)

    def tearDown(self):
        self.servidor.parar()
        if self._url_antiga is None:
            os.environ.pop("VYBE_SUPABASE_URL", None)
        else:
            os.environ["VYBE_SUPABASE_URL"] = self._url_antiga

    def async_(self, coro):
        import asyncio
        return asyncio.run(coro)


class PerfilTests(_Base):
    def test_eu_traz_handle_tags_e_contagens(self):
        perfil = self.async_(social.eu(self.token, self.eu))
        self.assertEqual(perfil["handle"], "eu")
        self.assertFalse(perfil["publico"])
        self.assertFalse(perfil["compartilha"])
        self.assertEqual([t["codigo"] for t in perfil["tags"]], ["membro"])
        self.assertEqual(perfil["tags"][0]["rotulo"], "MEMBRO")
        self.assertEqual(perfil["seguidores"], 0)

    def test_salvar_bio_e_ligar_privacidade(self):
        perfil = self.async_(social.atualizar_perfil(self.token, self.eu,
                                                     {"bio": "  ouço   muito rock  ", "publico": True,
                                                      "compartilha": True}))
        self.assertEqual(perfil["bio"], "ouço muito rock")
        self.assertTrue(perfil["publico"])
        self.assertTrue(perfil["compartilha"])

    def test_handle_muda_uma_vez_so(self):
        perfil = self.async_(social.atualizar_perfil(self.token, self.eu, {"handle": "Novo_Nome"}))
        self.assertEqual(perfil["handle"], "novo_nome")
        self.assertTrue(perfil["handle_editado"])
        with self.assertRaises(social.SocialError) as erro:
            self.async_(social.atualizar_perfil(self.token, self.eu, {"handle": "outro_nome"}))
        self.assertEqual(erro.exception.status, 409)

    def test_handle_invalido_e_recusado(self):
        with self.assertRaises(social.SocialError) as erro:
            social.validar_handle("ab")
        self.assertEqual(erro.exception.status, 400)
        self.assertEqual(social.normalizar_handle("João Vitor"), "joao_vitor")


class PessoasTests(_Base):
    def test_busca_so_acha_perfil_publico(self):
        achados = self.async_(social.buscar_pessoas(self.token, self.eu, "out"))
        self.assertEqual([p["handle"] for p in achados], ["outro"])
        self.assertEqual([p["handle"] for p in self.async_(social.buscar_pessoas(self.token, self.eu, "eu"))], [])

    def test_busca_curta_avisa(self):
        with self.assertRaises(social.SocialError) as erro:
            self.async_(social.buscar_pessoas(self.token, self.eu, "o"))
        self.assertEqual(erro.exception.status, 400)

    def test_sugestao_traz_motivo(self):
        terceiro = self.nuvem.conta("terceiro", publico=True)
        self.nuvem.follows.add((self.outro, terceiro))
        self.nuvem.follows.add((self.eu, self.outro))
        sugestoes = self.async_(social.sugestoes(self.token, self.eu, 5))
        self.assertEqual([s["handle"] for s in sugestoes], ["terceiro"])
        self.assertIn("segue", sugestoes[0]["motivo"])


class SeguirTests(_Base):
    def test_seguir_e_deixar(self):
        r = self.async_(social.seguir(self.token, self.eu, self.outro))
        self.assertTrue(r["eu_sigo"])
        self.assertEqual([p["handle"] for p in self.async_(social.quem_sigo(self.token, self.eu))], ["outro"])
        self.assertEqual(self.async_(social.eu(self.token, self.eu))["seguindo"], 1)
        self.async_(social.deixar_de_seguir(self.token, self.eu, self.outro))
        self.assertEqual(self.async_(social.quem_sigo(self.token, self.eu)), [])

    def test_nao_segue_a_si_mesmo(self):
        with self.assertRaises(social.SocialError) as erro:
            self.async_(social.seguir(self.token, self.eu, self.eu))
        self.assertEqual(erro.exception.status, 400)

    def test_perfil_privado_nao_pode_ser_seguido(self):
        privado = self.nuvem.conta("fechado")
        with self.assertRaises(social.SocialError) as erro:
            self.async_(social.seguir(self.token, self.eu, privado))
        self.assertEqual(erro.exception.status, 403)


class FeedTests(_Base):
    def test_feed_sem_seguir_explica(self):
        r = self.async_(social.feed(self.token, self.eu, "seguindo", 10))
        self.assertEqual(r["posts"], [])
        self.assertIn("não segue ninguém", r["aviso"])

    def test_feed_traz_autor_tags_e_faixa(self):
        self.nuvem.follows.add((self.eu, self.outro))
        self.nuvem.publicar(self.outro, track="k1", titulo="Pedrada")
        r = self.async_(social.feed(self.token, self.eu, "seguindo", 10))
        self.assertEqual(len(r["posts"]), 1)
        post = r["posts"][0]
        self.assertEqual(post["tipo"], "faixa")
        self.assertEqual(post["autor"]["handle"], "outro")
        self.assertEqual(post["faixa"]["titulo"], "Pedrada")
        self.assertEqual([t["codigo"] for t in post["autor"]["tags"]], ["membro"])

    def test_feed_pagina_sem_repetir(self):
        self.nuvem.follows.add((self.eu, self.outro))
        for i in range(3):
            self.nuvem.publicar(self.outro, track=f"k{i}", quando=f"2026-11-0{i + 1}T10:00:00+00:00")
        primeira = self.async_(social.feed(self.token, self.eu, "seguindo", 2))
        self.assertEqual(len(primeira["posts"]), 2)
        self.assertTrue(primeira["proximo"])
        segunda = self.async_(social.feed(self.token, self.eu, "seguindo", 2, primeira["proximo"]))
        vistos = [p["id"] for p in primeira["posts"] + segunda["posts"]]
        self.assertEqual(len(vistos), len(set(vistos)))
        self.assertEqual(len(segunda["posts"]), 1)

    def test_publicar_sem_consentimento_avisa(self):
        with self.assertRaises(social.SocialError) as erro:
            self.async_(social.publicar_faixa(self.token, self.eu, {"id": "k1", "titulo": "X"}))
        self.assertEqual(erro.exception.status, 403)
        self.assertIn("Compartilhar", str(erro.exception))

    def test_publicar_com_consentimento(self):
        self.async_(social.atualizar_perfil(self.token, self.eu, {"compartilha": True}))
        r = self.async_(social.publicar_faixa(self.token, self.eu, {"id": "k9", "titulo": "Agora",
                                                                   "artista": "Banda"}, "texto"))
        self.assertTrue(r["ok"])
        self.assertEqual(len(self.nuvem.posts), 1)

    def test_apagar_publicacao(self):
        self.async_(social.atualizar_perfil(self.token, self.eu, {"compartilha": True}))
        criado = self.async_(social.publicar_faixa(self.token, self.eu, {"id": "k9", "titulo": "Agora"}))
        self.async_(social.apagar_post(self.token, self.eu, criado["id"]))
        self.assertEqual(self.nuvem.posts, [])

    def test_faixa_invalida_recusa(self):
        with self.assertRaises(social.SocialError):
            self.async_(social.publicar_faixa(self.token, self.eu, {"id": "id com espaço"}))


class PlaylistTests(_Base):
    def _playlist(self, publica=True, dono=None):
        pid = _uuid()
        dono = dono or self.outro
        self.nuvem.playlists[pid] = {"id": pid, "user_id": dono, "name": "Minha lista",
                                     "description": "boa", "cover_url": None, "is_public": publica,
                                     "updated_at": "2026-11-01T00:00:00+00:00"}
        self.nuvem.tracks[pid] = [("k1", "Um"), ("k2", "Dois")]
        return pid

    def test_playlist_publica_abre_com_faixas_e_dono(self):
        pid = self._playlist()
        dados = self.async_(social.playlist_compartilhada(self.token, pid))
        self.assertEqual(dados["nome"], "Minha lista")
        self.assertEqual(len(dados["faixas"]), 2)
        self.assertEqual(dados["dono"]["handle"], "outro")

    def test_playlist_privada_nao_abre(self):
        pid = self._playlist(publica=False)
        with self.assertRaises(social.SocialError) as erro:
            self.async_(social.playlist_compartilhada(self.token, pid))
        self.assertEqual(erro.exception.status, 404)

    def test_publicar_minha_playlist(self):
        pid = _uuid()
        self.nuvem.playlists[pid] = {"id": pid, "user_id": self.eu, "name": "Minha",
                                     "description": "", "cover_url": None, "is_public": False,
                                     "updated_at": "2026-11-01T00:00:00+00:00"}
        self.nuvem.tracks[pid] = []
        r = self.async_(social.definir_publica(self.token, self.eu, pid, True))
        self.assertTrue(r["publica"])
        self.assertTrue(any(p["kind"] == "playlist" and p["playlist_id"] == pid for p in self.nuvem.posts))
        self.async_(social.definir_publica(self.token, self.eu, pid, False))
        self.assertFalse(any(p["playlist_id"] == pid for p in self.nuvem.posts))


class EmAltaTests(_Base):
    def test_usa_fallback_e_explica_criterio(self):
        a = self.nuvem.conta("a", publico=True)
        self.nuvem.historico = [{"track_key": "k1", "user_id": a, "artist": "Banda"}]
        dados = self.async_(social.em_alta(self.token, 5))
        self.assertEqual(len(dados["faixas"]), 1)
        self.assertIn("mais dias ouvidos", dados["criterio"])
        self.assertEqual(dados["minimo_ouvintes"], 2)

    def test_ranking_com_duas_contas(self):
        a = self.nuvem.conta("a", publico=True)
        b = self.nuvem.conta("b", publico=True)
        self.nuvem.historico = [{"track_key": "k1", "user_id": a, "artist": "Banda"},
                                {"track_key": "k1", "user_id": b, "artist": "Banda"}]
        dados = self.async_(social.em_alta(self.token, 5))
        self.assertEqual(dados["faixas"][0]["ouvintes"], 2)
        self.assertIn("contas diferentes", dados["criterio"])
        self.assertEqual(dados["artistas"][0]["nome"], "Banda")


class RotasTests(_Base):
    def setUp(self):
        super().setUp()
        from fastapi.testclient import TestClient
        cur = bot.db.execute("INSERT INTO usuarios(nome,senha,sal,cfg,overlay,criado) VALUES(?,?,?,?,?,?)",
                             (f"s{time.time_ns() % 10**9}", "h", "s", "{}", "{}", time.time()))
        bot.db.commit()
        self.sessao = bot.Sessao(bot.db.execute("SELECT * FROM usuarios WHERE id=?", (cur.lastrowid,)).fetchone())
        self.sessao.supabase_uid = self.eu
        self.sessao.supabase_token = self.token
        self._auth = bot.auth
        bot.auth = lambda req: self.sessao
        self.cliente = TestClient(bot.app)

    def tearDown(self):
        bot.auth = self._auth
        super().tearDown()

    def test_eu_responde_perfil(self):
        r = self.cliente.get("/api/social/eu")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["handle"], "eu")

    def test_sem_conta_na_nuvem_avisa_sem_deslogar(self):
        self.sessao.supabase_token = None
        r = self.cliente.get("/api/social/eu")
        self.assertEqual(r.status_code, 409)
        self.assertIn("conta VYBE", r.json()["erro"])

    def test_perfil_inexistente_404(self):
        r = self.cliente.get("/api/social/perfil/naoexiste")
        self.assertEqual(r.status_code, 404)

    def test_publicar_sem_faixa_tocando(self):
        self.sessao.atual = None
        r = self.cliente.post("/api/social/publicar", json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn("tocar", r.json()["erro"].lower())

    def test_salvar_playlist_duas_vezes_nao_duplica(self):
        pid = _uuid()
        self.nuvem.playlists[pid] = {"id": pid, "user_id": self.outro, "name": "Compartilhada",
                                     "description": "", "cover_url": None, "is_public": True,
                                     "updated_at": "2026-11-01T00:00:00+00:00"}
        self.nuvem.tracks[pid] = [("k1", "Um"), ("k2", "Dois")]
        primeira = self.cliente.post("/api/social/salvar-playlist", json={"id": pid}).json()
        self.assertEqual(primeira["novas"], 2)
        segunda = self.cliente.post("/api/social/salvar-playlist", json={"id": pid}).json()
        self.assertEqual(segunda["id"], primeira["id"])
        self.assertEqual(segunda["novas"], 0)
        faixas = bot.db.execute("SELECT COUNT(*) FROM playlist_tracks_local WHERE playlist_id=? AND uid=?",
                                (primeira["id"], self.sessao.uid)).fetchone()[0]
        self.assertEqual(faixas, 2)

    def test_tocar_faixa_do_social_enfileira(self):
        r = self.cliente.post("/api/social/tocar", json={"id": "k7", "titulo": "Do feed", "artista": "Alguém"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.sessao.fila[0]["id"], "k7")
        self.assertEqual(self.sessao.fila[0]["por"], "social")

    def test_tag_so_por_admin(self):
        r = self.cliente.post("/api/admin/tags", json={"handle": "outro", "tag": "staff"})
        self.assertEqual(r.status_code, 403)


class InterfaceTests(unittest.TestCase):
    """Ligações da interface: as novas telas existem e o script é carregado."""

    def _html(self):
        caminho = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "assets", "bot-musica", "painel.html")
        with open(caminho, encoding="utf-8") as arquivo:
            return arquivo.read()

    def test_aba_social_na_barra(self):
        html = self._html()
        self.assertIn('data-tab="social"', html)
        self.assertIn('id="tab-social"', html)
        self.assertEqual(html.count('class="tabs"'), 1)
        self.assertGreaterEqual(html.count("data-tab="), 7)  # 6 destinos + voltar

    def test_script_do_social_depois_do_painel(self):
        html = self._html()
        self.assertLess(html.index("js/painel.js"), html.index("js/social.js"))

    def test_privacidade_explicada_no_perfil(self):
        html = self._html()
        # 2.8.0: a explicação virou escolha explícita entre Público e Privado.
        self.assertIn("Só quem você segue encontra o seu perfil", html)
        self.assertIn("O histórico de escuta continua privado", html)
        self.assertIn("Compartilhar o que estou ouvindo", html)


if __name__ == "__main__":
    unittest.main()
