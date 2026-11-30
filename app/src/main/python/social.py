"""Social Music: perfis públicos, seguir, feed, playlists compartilhadas e rankings.

Tudo aqui fala com o Supabase usando o JWT do próprio usuário: o RLS é quem decide o
que pode ser lido e escrito (ver `supabase/social/`). O backend nunca usa chave administrativa,
e nenhum contador ou ranking é calculado no cliente — os números vêm do banco.
"""
from __future__ import annotations

import os
import re
import time
import unicodedata
import httpx

from conta_supabase import SUPABASE_KEY, SUPABASE_URL

HANDLE_RE = re.compile(r"^[a-z0-9_.]{3,20}$")
TRACK_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
BIO_MAX = 160
TEXTO_MAX = 140
# Foto e fundo viajam como data URL no próprio perfil: sem bucket de arquivos, o
# `avatar_url` guarda a imagem já reduzida pelo app (192px de lado).
AVATAR_MAX = 120_000
CAPA_MAX = 600_000
IMAGEM_RE = re.compile(r"^data:image/(?:png|jpe?g|webp);base64,[A-Za-z0-9+/]+={0,2}$")
CAPAS_PADRAO = ("aurora", "entardecer", "oceano", "floresta", "vinho", "grafite")
_CAPA_SUPORTADA: dict[str, bool] = {}
JANELA_DIAS = 30
MIN_OUVINTES = 2

# As telas usam a chave da tag para escolher o símbolo e a cor; nenhuma delas depende
# só da cor — o rótulo escrito sempre acompanha.
TAGS_CONHECIDAS = {
    "membro": {"rotulo": "MEMBRO", "simbolo": "user", "classe": "t-membro"},
    "beta": {"rotulo": "BETA TESTER", "simbolo": "flask", "classe": "t-beta"},
    "fundador": {"rotulo": "FUNDADOR", "simbolo": "crown", "classe": "t-fundador"},
    "verificado": {"rotulo": "VERIFICADO", "simbolo": "check", "classe": "t-verificado"},
    "staff": {"rotulo": "STAFF", "simbolo": "shield", "classe": "t-staff"},
}


class SocialError(RuntimeError):
    """Falha ao falar com a nuvem; `status` vira o código HTTP da rota local."""

    def __init__(self, mensagem: str, status: int = 502):
        super().__init__(mensagem)
        self.status = status


def url_base() -> str:
    """Endereço do Supabase; os testes apontam para um servidor local."""
    return os.getenv("VYBE_SUPABASE_URL") or SUPABASE_URL


def normalizar_handle(texto) -> str:
    """Mesma regra do `normalizar_handle` do banco: sem acento, minúsculo, 3–20."""
    bruto = (unicodedata.normalize("NFKD", str(texto or ""))
             .encode("ascii", "ignore").decode().strip().lower())
    limpo = re.sub(r"[^a-z0-9_.]+", "_", bruto)
    return limpo.strip("_")[:20]


def validar_handle(texto) -> str:
    handle = normalizar_handle(texto)
    if not HANDLE_RE.fullmatch(handle):
        raise SocialError("O @ precisa ter de 3 a 20 caracteres: letras, números, ponto ou _.", 400)
    return handle


def handle_base(nome, uid) -> str:
    """Primeiro @ da série: o nome normalizado ou, se ele não servir, o começo do UUID.

    Determinístico de propósito: o mesmo usuário sempre chega ao mesmo candidato, e
    quem resolve empate é `handle_livre`, nunca um sorteio.
    """
    base = normalizar_handle(nome)
    if not HANDLE_RE.fullmatch(base):
        digitos = re.sub(r"[^a-z0-9]", "", str(uid or "").lower())[:6]
        base = "user" + digitos if digitos else "usuario"
    return base


def candidatos_handle(base, uid):
    """Série determinística de @: base, base_2, base_3… e, por fim, base_<uuid>.

    Não consulta os @ de outras contas de propósito: o RLS de `profiles` esconde
    perfil privado, então a lista de ocupados estaria incompleta. Quem diz se o @
    está livre é o índice único, na hora do INSERT.
    """
    yield base
    for numero in range(2, 21):
        sufixo = f"_{numero}"
        yield base[:20 - len(sufixo)] + sufixo
    digitos = re.sub(r"[^a-z0-9]", "", str(uid or "").lower())
    for tamanho in (4, 6, 8):
        sufixo = "_" + (digitos[:tamanho] or "x")
        yield base[:20 - len(sufixo)] + sufixo


def _texto(valor, limite: int) -> str:
    return re.sub(r"\s+", " ", str(valor or "")).strip()[:limite]


def _imagem(valor, limite: int, rotulo: str) -> str:
    """Valida a imagem enviada pelo app; devolve "" para "sem imagem"."""
    texto = str(valor or "").strip()
    if not texto:
        return ""
    if not IMAGEM_RE.fullmatch(texto):
        raise SocialError(f"{rotulo}: envie uma imagem PNG, JPEG ou WebP.", 400)
    if len(texto) > limite:
        raise SocialError(f"{rotulo}: imagem muito grande. Escolha uma menor.", 413)
    return texto


def _capa(valor) -> str:
    """Fundo do perfil: tema padrão (`tema:aurora`), imagem ou vazio."""
    texto = str(valor or "").strip()
    if not texto:
        return ""
    if texto.startswith("tema:"):
        tema = texto[5:]
        if tema not in CAPAS_PADRAO:
            raise SocialError("Fundo desconhecido. Escolha um dos temas do app.", 400)
        return "tema:" + tema
    return _imagem(texto, CAPA_MAX, "Fundo do perfil")


async def _suporta_capa(token) -> bool:
    """O fundo do perfil depende da coluna `profiles.cover`.

    Enquanto ela não existir, o app guarda o fundo só no aparelho — mas a escolha
    nunca se perde, e no dia em que a coluna for criada a sincronização liga sozinha.
    """
    chave = url_base()
    if chave in _CAPA_SUPORTADA:
        return _CAPA_SUPORTADA[chave]
    try:
        await _lista(token, "profiles", select="cover", limit=1)
        ok = True
    except SocialError:
        ok = False
    _CAPA_SUPORTADA[chave] = ok
    return ok


async def _pedido(token, metodo, caminho, params=None, corpo=None, prefer=None):
    """Chamada REST autenticada. `caminho` é relativo ao /rest/v1 ou uma URL completa."""
    url = caminho if caminho.startswith("https://") else f"{url_base()}/rest/v1/{caminho}"
    headers = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {token}",
               "Content-Type": "application/json"}
    if prefer:
        headers["Prefer"] = prefer
    try:
        async with httpx.AsyncClient(timeout=20) as cliente:
            resposta = await cliente.request(metodo, url, params=params, json=corpo, headers=headers)
    except httpx.HTTPError as exc:
        raise SocialError("Sem conexão com a nuvem do VYBE. Tente de novo.", 503) from exc
    if resposta.status_code >= 400:
        raise _erro(resposta)
    if resposta.status_code == 204 or not resposta.text.strip():
        return []
    try:
        dados = resposta.json()
    except ValueError:
        return []
    return dados if dados is not None else []


def _erro(resposta) -> SocialError:
    texto = resposta.text[:400]
    codigo = ""
    try:
        corpo = resposta.json()
        codigo = str(corpo.get("code") or "")
        texto = str(corpo.get("message") or texto)
    except ValueError:
        pass
    if "uma vez" in texto:
        return SocialError("O @ já foi alterado uma vez e não pode mudar de novo.", 409)
    if codigo == "23505":
        return SocialError("Isso já existe.", 409)
    if codigo in ("23514", "22023"):
        return SocialError(texto or "Essa ação não é permitida.", 400)
    if codigo == "42501" or resposta.status_code == 403:
        return SocialError("Você não tem permissão para essa ação.", 403)
    if resposta.status_code == 401:
        return SocialError("Sua sessão da nuvem expirou. Entre novamente para usar o Social.", 401)
    return SocialError(f"A nuvem do VYBE respondeu com erro ({resposta.status_code}).", 502)


async def _lista(token, tabela, **params):
    return await _pedido(token, "GET", tabela, params={k: str(v) for k, v in params.items() if v is not None})


async def _rpc(token, funcao, corpo):
    return await _pedido(token, "POST", f"rpc/{funcao}", corpo=corpo)


# ------------------------------------------------------------------ forma dos dados
def _tag(codigo) -> dict:
    meta = TAGS_CONHECIDAS.get(str(codigo or "").lower())
    if not meta:
        return {"codigo": str(codigo or ""), "rotulo": str(codigo or "").upper(),
                "simbolo": "tag", "classe": "t-outra"}
    return {"codigo": str(codigo).lower(), **meta}


def _perfil(linha, contagens=None, tags=None) -> dict:
    contagem = (contagens or {}).get(str(linha.get("id") or ""), {})
    return {
        "id": str(linha.get("id") or ""),
        "handle": str(linha.get("handle") or ""),
        "nome": str(linha.get("display_name") or linha.get("handle") or "")[:60],
        "bio": str(linha.get("bio") or "")[:BIO_MAX],
        "avatar": str(linha.get("avatar_url") or "")[:AVATAR_MAX],
        "capa": str(linha.get("cover") or "")[:CAPA_MAX],
        "publico": bool(linha.get("is_public")),
        "compartilha": bool(linha.get("share_activity")),
        "handle_editado": bool(linha.get("handle_editado")),
        "seguidores": int(contagem.get("seguidores") or 0),
        "seguindo": int(contagem.get("seguindo") or 0),
        "publicacoes": int(contagem.get("publicacoes") or 0),
        "tags": [_tag(t) for t in (tags or [])],
    }


async def _contagens(token, ids) -> dict:
    ids = [i for i in {str(x or "") for x in ids} if UUID_RE.fullmatch(i)]
    if not ids:
        return {}
    linhas = await _rpc(token, "social_contagens", {"p_ids": ids})
    return {str(x.get("user_id")): x for x in linhas or []}


async def _tags_por_usuario(token, ids) -> dict:
    ids = [i for i in {str(x or "") for x in ids} if UUID_RE.fullmatch(i)]
    if not ids:
        return {}
    linhas = await _lista(token, "user_tags", select="user_id,tag", revoked_at="is.null",
                          user_id=f"in.({','.join(ids)})")
    saida: dict[str, list[str]] = {}
    for linha in linhas or []:
        saida.setdefault(str(linha.get("user_id")), []).append(str(linha.get("tag")))
    for chave in saida:
        saida[chave].sort(key=lambda t: list(TAGS_CONHECIDAS).index(t) if t in TAGS_CONHECIDAS else 99)
    return saida


# ------------------------------------------------------------------ perfil próprio
COLUNAS_PERFIL = "id,handle,display_name,bio,avatar_url,is_public,share_activity,handle_editado"
# Colunas NOT NULL sem valor padrão no banco (`handle`) e as que o PostgREST precisa
# receber explicitamente para o INSERT nunca cair em 23502.
PERFIL_NOVO = {"is_public": False, "share_activity": False, "handle_editado": False}


async def garantir_perfil(token, uid, nome="") -> dict:
    """Cria o perfil na nuvem quando ele não existe; se existe, só acerta o nome.

    É o único caminho de criação: login, sincronização e qualquer gravação de perfil
    passam por aqui, então a criação não depende de uma tela específica. O @ nunca é
    recalculado para quem já tem perfil — só o primeiro cadastro escolhe um.
    """
    uid = str(uid or "")
    if not UUID_RE.fullmatch(uid):
        raise SocialError("Sua sessão da nuvem não tem um usuário válido. Entre novamente.", 401)
    nome = _texto(nome, 60)
    linhas = await _lista(token, "profiles", select=COLUNAS_PERFIL, id=f"eq.{uid}", limit=1)
    if linhas:
        atual = linhas[0]
        if nome and nome != str(atual.get("display_name") or ""):
            await _pedido(token, "PATCH", "profiles", params={"id": f"eq.{uid}"},
                          corpo={"display_name": nome}, prefer="return=minimal")
            atual["display_name"] = nome
        return atual

    base = handle_base(nome or "usuario", uid)
    corpo = {"id": uid, "display_name": nome or "usuario", "handle": base, **PERFIL_NOVO}
    for candidato in list(candidatos_handle(base, uid))[:12]:
        corpo["handle"] = candidato
        try:
            # `ignore-duplicates`: dois aparelhos criando ao mesmo tempo viram um
            # perfil só, sem erro de chave primária.
            await _pedido(token, "POST", "profiles", corpo=corpo,
                          prefer="resolution=ignore-duplicates,return=minimal")
            break
        except SocialError as exc:
            if exc.status != 409:
                raise
            # 409 é @ já usado por outra conta: tenta o próximo da série. Se o
            # perfil já existe (corrida com outro aparelho), ele é a resposta.
            linhas = await _lista(token, "profiles", select=COLUNAS_PERFIL, id=f"eq.{uid}", limit=1)
            if linhas:
                return linhas[0]
    else:
        raise SocialError("Não foi possível criar seu perfil na nuvem agora. Tente de novo.", 409)
    linhas = await _lista(token, "profiles", select=COLUNAS_PERFIL, id=f"eq.{uid}", limit=1)
    return linhas[0] if linhas else {"id": uid, **corpo}


async def eu(token, uid) -> dict:
    com_capa = await _suporta_capa(token)
    linhas = await _lista(token, "profiles",
                          select=COLUNAS_PERFIL + (",cover" if com_capa else ""),
                          id=f"eq.{uid}", limit=1)
    if not linhas:
        raise SocialError("Seu perfil ainda não existe na nuvem. Abra o app conectado e tente de novo.", 404)
    contagens = await _contagens(token, [uid])
    tags = await _tags_por_usuario(token, [uid])
    perfil = _perfil(linhas[0], contagens, tags.get(uid))
    perfil["capa_sync"] = com_capa
    return perfil


async def atualizar_perfil(token, uid, dados, nome="") -> dict:
    # O PATCH do PostgREST em linha inexistente devolve 204 sem criar nada; garantir
    # o perfil antes evita "salvou mas sumiu" para quem nunca sincronizou.
    await garantir_perfil(token, uid, nome)
    corpo = {}
    if "bio" in dados:
        corpo["bio"] = _texto(dados.get("bio"), BIO_MAX)
    if "handle" in dados:
        handle = validar_handle(dados.get("handle"))
        atual = await eu(token, uid)
        if handle != atual["handle"]:
            if atual["handle_editado"]:
                raise SocialError("O @ já foi alterado uma vez e não pode mudar de novo.", 409)
            corpo["handle"] = handle
    for chave in ("publico", "compartilha"):
        if chave in dados:
            corpo["is_public" if chave == "publico" else "share_activity"] = bool(dados[chave])
    if "avatar" in dados:
        foto = _imagem(dados.get("avatar"), AVATAR_MAX, "Foto de perfil")
        corpo["avatar_url"] = foto or None
    if "capa" in dados:
        fundo = _capa(dados.get("capa"))
        if await _suporta_capa(token):
            corpo["cover"] = fundo or None
    if not corpo:
        return await eu(token, uid)
    await _pedido(token, "PATCH", "profiles", params={"id": f"eq.{uid}"}, corpo=corpo,
                  prefer="return=minimal")
    return await eu(token, uid)


# ------------------------------------------------------------------ perfis de terceiros
async def perfil_publico(token, uid, handle) -> dict:
    handle = normalizar_handle(handle)
    if not HANDLE_RE.fullmatch(handle):
        raise SocialError("Perfil não encontrado.", 404)
    linhas = await _lista(token, "profiles",
                          select="id,handle,display_name,bio,avatar_url,is_public,share_activity",
                          handle=f"eq.{handle}", limit=1)
    if not linhas:
        raise SocialError("Perfil não encontrado ou privado.", 404)
    perfil = _perfil(linhas[0], await _contagens(token, [linhas[0]["id"]]),
                     (await _tags_por_usuario(token, [linhas[0]["id"]])).get(str(linhas[0]["id"])))
    alvo = perfil["id"]
    perfil["sou_eu"] = alvo == str(uid)
    perfil["eu_sigo"] = False
    if not perfil["sou_eu"]:
        segue = await _lista(token, "user_follows", select="followee",
                             follower=f"eq.{uid}", followee=f"eq.{alvo}", limit=1)
        perfil["eu_sigo"] = bool(segue)
    perfil["publicacoes_lista"] = await _posts(token, uid, {"user": alvo}, limite=20)
    return perfil


async def buscar_pessoas(token, uid, termo, limite=20) -> list[dict]:
    termo = _texto(termo, 40)
    if len(termo) < 2:
        raise SocialError("Digite pelo menos 2 caracteres para buscar.", 400)
    padrao = f"*{termo}*"   # o httpx codifica uma vez; o PostgREST espera o * cru
    linhas = await _lista(token, "profiles",
                          select="id,handle,display_name,bio,avatar_url,is_public,share_activity",
                          is_public="eq.true",
                          limit=min(max(int(limite), 1), 30),
                          order="handle.asc",
                          **{"or": f"(handle.ilike.{padrao},display_name.ilike.{padrao})"})
    linhas = [l for l in linhas or [] if str(l.get("id")) != str(uid)]
    ids = [l["id"] for l in linhas]
    contagens = await _contagens(token, ids)
    tags = await _tags_por_usuario(token, ids)
    seguindo = await _quem_sigo_ids(token, uid)
    saida = []
    for linha in linhas:
        item = _perfil(linha, contagens, tags.get(str(linha["id"])))
        item["eu_sigo"] = str(linha["id"]) in seguindo
        saida.append(item)
    return saida


async def _quem_sigo_ids(token, uid) -> set[str]:
    linhas = await _lista(token, "user_follows", select="followee", follower=f"eq.{uid}", limit=1000)
    return {str(x.get("followee")) for x in linhas or []}


async def quem_sigo(token, uid) -> list[dict]:
    ids = sorted(await _quem_sigo_ids(token, uid))
    if not ids:
        return []
    linhas = await _lista(token, "profiles",
                          select="id,handle,display_name,bio,avatar_url,is_public",
                          id=f"in.({','.join(ids)})")
    contagens = await _contagens(token, ids)
    tags = await _tags_por_usuario(token, ids)
    saida = [_perfil(l, contagens, tags.get(str(l.get("id")))) for l in linhas or []]
    for item in saida:
        item["eu_sigo"] = True
    return sorted(saida, key=lambda p: p["handle"])


async def sugestoes(token, uid, limite=10) -> list[dict]:
    linhas = await _rpc(token, "social_sugestoes", {"p_limite": min(max(int(limite), 1), 20)})
    motivos = {str(x.get("user_id")): str(x.get("motivo") or "") for x in linhas or []}
    ids = list(motivos)
    if not ids:
        return []
    perfis = await _lista(token, "profiles",
                          select="id,handle,display_name,bio,avatar_url,is_public",
                          id=f"in.({','.join(ids)})")
    contagens = await _contagens(token, ids)
    tags = await _tags_por_usuario(token, ids)
    saida = []
    for linha in perfis or []:
        item = _perfil(linha, contagens, tags.get(str(linha.get("id"))))
        item["motivo"] = motivos.get(str(linha.get("id")), "")
        item["eu_sigo"] = False
        saida.append(item)
    return saida


# ------------------------------------------------------------------ seguir
async def seguir(token, uid, alvo_id) -> dict:
    alvo_id = str(alvo_id or "")
    if not UUID_RE.fullmatch(alvo_id):
        raise SocialError("Perfil inválido.", 400)
    if alvo_id == str(uid):
        raise SocialError("Não dá para seguir você mesmo.", 400)
    try:
        await _pedido(token, "POST", "user_follows",
                      corpo={"follower": uid, "followee": alvo_id}, prefer="return=minimal")
    except SocialError as exc:
        if exc.status == 409:
            return {"ok": True, "eu_sigo": True, "ja_seguia": True}
        if exc.status in (401, 403):
            raise SocialError("Não foi possível seguir: esse perfil pode ser privado.", 403) from exc
        raise
    return {"ok": True, "eu_sigo": True}


async def deixar_de_seguir(token, uid, alvo_id) -> dict:
    alvo_id = str(alvo_id or "")
    if not UUID_RE.fullmatch(alvo_id):
        raise SocialError("Perfil inválido.", 400)
    await _pedido(token, "DELETE", "user_follows",
                  params={"follower": f"eq.{uid}", "followee": f"eq.{alvo_id}"},
                  prefer="return=minimal")
    return {"ok": True, "eu_sigo": False}


# ------------------------------------------------------------------ publicações
async def _autores(token, ids) -> dict:
    ids = [i for i in {str(x or "") for x in ids} if UUID_RE.fullmatch(i)]
    if not ids:
        return {}
    linhas = await _lista(token, "profiles",
                          select="id,handle,display_name,avatar_url,is_public,share_activity",
                          id=f"in.({','.join(ids)})")
    tags = await _tags_por_usuario(token, ids)
    return {str(l.get("id")): _perfil(l, None, tags.get(str(l.get("id")))) for l in linhas or []}


async def _playlists_publicas(token, ids) -> dict:
    ids = [i for i in {str(x or "") for x in ids} if UUID_RE.fullmatch(i)]
    if not ids:
        return {}
    linhas = await _lista(token, "playlists",
                          select="id,name,description,cover_url,is_public,playlist_tracks(track_key)",
                          id=f"in.({','.join(ids)})")
    saida = {}
    for linha in linhas or []:
        faixas = {str(t.get("track_key")) for t in (linha.get("playlist_tracks") or []) if t.get("track_key")}
        saida[str(linha.get("id"))] = {
            "id": str(linha.get("id")),
            "nome": str(linha.get("name") or "Playlist")[:80],
            "descricao": str(linha.get("description") or "")[:200],
            "capa": str(linha.get("cover_url") or "")[:500],
            "publica": bool(linha.get("is_public")),
            "faixas": len(faixas),
        }
    return saida


def _post(linha, autores, playlists) -> dict:
    autor_id = str(linha.get("user_id") or "")
    post = {
        "id": str(linha.get("id") or ""),
        "tipo": "playlist" if linha.get("kind") == "playlist" else "faixa",
        "criado": str(linha.get("created_at") or ""),
        "texto": str(linha.get("texto") or "")[:TEXTO_MAX],
        "autor": autores.get(autor_id) or {"id": autor_id, "handle": "", "nome": "", "tags": []},
    }
    if post["tipo"] == "playlist":
        playlist = playlists.get(str(linha.get("playlist_id")))
        post["playlist"] = playlist or {"id": str(linha.get("playlist_id") or ""),
                                        "nome": "Playlist indisponível", "descricao": "",
                                        "capa": "", "faixas": 0, "publica": False}
        post["faixa"] = None
    else:
        post["faixa"] = {
            "id": str(linha.get("track_key") or ""),
            "titulo": str(linha.get("title") or "Faixa")[:120],
            "artista": str(linha.get("artist") or "")[:120],
            "capa": str(linha.get("artwork_url") or "")[:500],
        }
        post["playlist"] = None
    return post


async def _posts(token, uid, filtro: dict, limite: int = 20, antes: str = "") -> list[dict]:
    params = {"select": "id,user_id,kind,track_key,title,artist,artwork_url,playlist_id,texto,created_at",
              "order": "created_at.desc,id.desc", "limit": min(max(int(limite), 1), 50)}
    if filtro.get("user"):
        params["user_id"] = f"eq.{filtro['user']}"
    if filtro.get("autores"):
        ids = ",".join(filtro["autores"])
        params["user_id"] = f"in.({ids})"
    if antes:
        carimbo, _, ident = antes.partition("|")
        if carimbo:
            if ident and UUID_RE.fullmatch(ident):
                params["or"] = (f"(created_at.lt.{carimbo},"
                                f"and(created_at.eq.{carimbo},id.lt.{ident}))")
            else:
                params["created_at"] = f"lt.{carimbo}"
    linhas = await _lista(token, "social_posts", **params)
    linhas = [l for l in linhas or [] if UUID_RE.fullmatch(str(l.get("id") or ""))]
    autores = await _autores(token, [l.get("user_id") for l in linhas])
    playlists = await _playlists_publicas(token, [l.get("playlist_id") for l in linhas
                                                  if l.get("playlist_id")])
    return [_post(l, autores, playlists) for l in linhas]


async def feed(token, uid, aba="seguindo", limite=20, antes="") -> dict:
    aba = aba if aba in ("seguindo", "voce") else "seguindo"
    if aba == "voce":
        posts = await _posts(token, uid, {"user": str(uid)}, limite=limite, antes=antes)
    else:
        seguindo = sorted(await _quem_sigo_ids(token, uid))
        if not seguindo:
            return {"aba": aba, "posts": [], "proximo": "",
                    "aviso": "Você ainda não segue ninguém. Procure pessoas na aba Pessoas."}
        posts = await _posts(token, uid, {"autores": seguindo}, limite=limite, antes=antes)
    proximo = ""
    if len(posts) >= min(max(int(limite), 1), 50) and posts:
        ultimo = posts[-1]
        proximo = f"{ultimo['criado']}|{ultimo['id']}"
    return {"aba": aba, "posts": posts, "proximo": proximo}


async def publicar_faixa(token, uid, faixa, texto="") -> dict:
    track = str((faixa or {}).get("id") or "")
    if not TRACK_RE.fullmatch(track):
        raise SocialError("Não identifiquei a música que está tocando.", 400)
    corpo = {"user_id": uid, "kind": "track", "track_key": track,
             "title": _texto((faixa or {}).get("titulo"), 120),
             "artist": _texto((faixa or {}).get("artista"), 120),
             "artwork_url": str((faixa or {}).get("artwork_url") or (faixa or {}).get("capa") or "")[:500],
             "texto": _texto(texto, TEXTO_MAX)}
    try:
        criado = await _pedido(token, "POST", "social_posts", corpo=corpo,
                               prefer="return=representation")
    except SocialError as exc:
        if exc.status == 403:
            raise SocialError("Ative 'Compartilhar o que estou ouvindo' no seu perfil social "
                              "para publicar uma música.", 403) from exc
        raise
    return {"ok": True, "id": str(criado[0].get("id") or "") if criado else ""}


async def apagar_post(token, uid, post_id) -> dict:
    post_id = str(post_id or "")
    if not UUID_RE.fullmatch(post_id):
        raise SocialError("Publicação inválida.", 400)
    await _pedido(token, "DELETE", "social_posts",
                  params={"id": f"eq.{post_id}", "user_id": f"eq.{uid}"}, prefer="return=minimal")
    return {"ok": True}


# ------------------------------------------------------------------ playlists sociais
async def definir_publica(token, uid, playlist_id, publica: bool) -> dict:
    playlist_id = str(playlist_id or "")
    if not UUID_RE.fullmatch(playlist_id):
        raise SocialError("Playlist inválida.", 400)
    await _pedido(token, "PATCH", "playlists", params={"id": f"eq.{playlist_id}", "user_id": f"eq.{uid}"},
                  corpo={"is_public": bool(publica)}, prefer="return=minimal")
    if not publica:
        await _pedido(token, "DELETE", "social_posts",
                      params={"user_id": f"eq.{uid}", "playlist_id": f"eq.{playlist_id}"},
                      prefer="return=minimal")
        return {"ok": True, "publica": False}
    existente = await _lista(token, "social_posts", select="id",
                             user_id=f"eq.{uid}", playlist_id=f"eq.{playlist_id}", limit=1)
    if not existente:
        await _pedido(token, "POST", "social_posts",
                      corpo={"user_id": uid, "kind": "playlist", "playlist_id": playlist_id},
                      prefer="return=minimal")
    return {"ok": True, "publica": True}


async def playlist_compartilhada(token, playlist_id) -> dict:
    playlist_id = str(playlist_id or "")
    if not UUID_RE.fullmatch(playlist_id):
        raise SocialError("Playlist inválida.", 400)
    linhas = await _lista(token, "playlists",
                          select="id,user_id,name,description,cover_url,is_public,updated_at",
                          id=f"eq.{playlist_id}", limit=1)
    if not linhas or not linhas[0].get("is_public"):
        raise SocialError("Playlist indisponível: ela foi removida ou voltou a ser privada.", 404)
    lista = linhas[0]
    faixas = await _lista(token, "playlist_tracks",
                          select="track_key,title,artist,album,duration_ms,artwork_url,source_url,position",
                          playlist_id=f"eq.{playlist_id}", order="position.asc", limit=500)
    autor = (await _autores(token, [lista.get("user_id")])).get(str(lista.get("user_id"))) or {}
    return {
        "id": str(lista.get("id")),
        "nome": str(lista.get("name") or "Playlist")[:80],
        "descricao": str(lista.get("description") or "")[:200],
        "capa": str(lista.get("cover_url") or "")[:500],
        "dono": autor,
        "faixas": [{"id": str(f.get("track_key") or ""),
                    "titulo": str(f.get("title") or "")[:120],
                    "artista": str(f.get("artist") or "")[:120],
                    "album": str(f.get("album") or "")[:120],
                    "duracao": int((f.get("duration_ms") or 0)) // 1000,
                    "artwork_url": str(f.get("artwork_url") or "")[:500],
                    "source_url": str(f.get("source_url") or "")[:500],
                    "posicao": int(f.get("position") or 0)}
                   for f in faixas or [] if TRACK_RE.fullmatch(str(f.get("track_key") or ""))],
    }


async def minhas_publicas(token, uid) -> list[dict]:
    linhas = await _lista(token, "playlists",
                          select="id,name,is_public,playlist_tracks(track_key)",
                          user_id=f"eq.{uid}", order="name.asc", limit=200)
    saida = []
    for linha in linhas or []:
        faixas = {str(t.get("track_key")) for t in (linha.get("playlist_tracks") or [])}
        saida.append({"id": str(linha.get("id")), "nome": str(linha.get("name") or ""),
                      "publica": bool(linha.get("is_public")), "faixas": len(faixas)})
    return saida


# ------------------------------------------------------------------ em alta
async def em_alta(token, limite=20) -> dict:
    faixas = await _rpc(token, "social_top_tracks",
                        {"p_dias": JANELA_DIAS, "p_limite": min(max(int(limite), 1), 50),
                         "p_min_ouvintes": MIN_OUVINTES})
    criterio = f"{MIN_OUVINTES}+ contas diferentes ouviram"
    if not faixas:
        faixas = await _rpc(token, "social_top_tracks",
                            {"p_dias": JANELA_DIAS, "p_limite": min(max(int(limite), 1), 50),
                             "p_min_ouvintes": 1})
        criterio = "mais dias ouvidos (o VYBE ainda tem poucas contas com música em comum)"
    artistas = await _rpc(token, "social_top_artistas",
                          {"p_dias": JANELA_DIAS, "p_limite": 10, "p_min_ouvintes": MIN_OUVINTES})
    itens = [{"id": str(f.get("track_key") or ""),
              "titulo": str(f.get("title") or "Faixa")[:120],
              "artista": str(f.get("artist") or "")[:120],
              "artwork_url": str(f.get("artwork_url") or "")[:500],
              "ouvintes": int(f.get("ouvintes") or 0),
              "escutas": int(f.get("escutas") or 0)}
             for f in faixas or [] if TRACK_RE.fullmatch(str(f.get("track_key") or ""))]
    return {
        "janela_dias": JANELA_DIAS,
        "criterio": criterio,
        "minimo_ouvintes": MIN_OUVINTES,
        "faixas": itens,
        "artistas": [{"nome": str(a.get("artista") or "")[:120],
                      "ouvintes": int(a.get("ouvintes") or 0),
                      "faixas": int(a.get("faixas") or 0),
                      "escutas": int(a.get("escutas") or 0)}
                     for a in artistas or [] if str(a.get("artista") or "").strip()],
        "gerado_em": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
