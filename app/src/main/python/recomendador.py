"""Recomendação híbrida das músicas do VYBE.

Cada faixa ganha uma nota para o usuário a partir de sinais reais: tocou, terminou, pulou,
favoritou, baixou, pediu. Tudo com decaimento no tempo — o que você ouviu ontem vale mais
que o que ouviu no mês passado. Em cima disso o ranking mistura

  + afinidade sua pela faixa        (o que você repete)
  + similaridade com o que tocou    (artista, título, playlist, sessão)
  + força do artista                (afinidade agregada)
  + popularidade geral              (o que a casa toda ouve)
  + novidade                        (UCB1: faixa pouco ouvida ganha espaço)
  - repetição recente               (não repete o que acabou de tocar)

O resultado sai diversificado (no máximo 2 faixas por artista) e com o motivo de cada
sugestão, para o painel explicar de onde veio.
"""
from __future__ import annotations

import math
import re
import sqlite3
import time
from collections import defaultdict

# Meia-vida dos sinais: a cada 21 dias um evento vale metade.
MEIA_VIDA_DIAS = 21.0
# Eventos mais antigos que isso não entram na conta (o banco também é podado).
JANELA_EVENTOS_DIAS = 180
# Faixa tocada nesse intervalo não é recomendada de novo (a não ser que a biblioteca seja mínima).
REPETICAO_HORAS = 1.5
# No máximo duas faixas do mesmo artista na lista.
COTA_ARTISTA = 2
# Quantas músicas recentes servem de âncora para a similaridade.
ANCORAS = 6
# O mesmo resultado é reaproveitado por 45 s (o painel atualiza com frequência).
CACHE_SEG = 45.0

# Peso de cada tipo de sinal. "fim" e "pulou" ainda são multiplicados pela conclusão.
PESOS = {
    "play": 1.0,
    "fim": 1.6,
    "pulou": -1.3,
    "favor": 3.0,
    "desfavor": -2.0,
    "pediu": 0.8,
    "baixou": 1.5,
}

PESOS_RANKING = {
    "afinidade": 0.45,
    "similaridade": 0.20,
    "artista": 0.15,
    "popularidade": 0.10,
    "novidade": 0.10,
}

_PARADAS = {
    "the", "a", "o", "e", "de", "da", "do", "das", "dos", "feat", "ft", "official",
    "video", "audio", "lyrics", "lyric", "remastered", "version", "edit", "radio",
    "with", "and", "in", "of", "ao", "vivo", "live", "hd", "hq", "mv", "clip",
}

_cache: dict[int, tuple[float, list[dict]]] = {}
_ultima_poda = 0.0


def garantir_schema(conn: sqlite3.Connection) -> None:
    """Cria a tabela de eventos (idempotente) e poda o que já envelheceu."""
    conn.executescript(
        """
CREATE TABLE IF NOT EXISTS eventos(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid INTEGER NOT NULL, vid TEXT NOT NULL, tipo TEXT NOT NULL,
  valor REAL DEFAULT 1.0, ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_eventos_uid ON eventos(uid, ts);
CREATE INDEX IF NOT EXISTS ix_eventos_vid ON eventos(vid, ts);
"""
    )
    conn.commit()
    podar(conn)


def podar(conn: sqlite3.Connection, agora: float | None = None) -> int:
    """Remove eventos fora da janela. Roda no máximo uma vez por hora."""
    global _ultima_poda
    agora = time.time() if agora is None else agora
    if agora - _ultima_poda < 3600:
        return 0
    corte = agora - JANELA_EVENTOS_DIAS * 86400
    cur = conn.execute("DELETE FROM eventos WHERE ts < ?", (corte,))
    conn.commit()
    _ultima_poda = agora
    return cur.rowcount or 0


def registrar(conn: sqlite3.Connection, uid: int, vid: str, tipo: str,
              valor: float = 1.0, ts: float | None = None) -> None:
    """Anota um sinal de uso. Ignora tipo desconhecido e faixa sem id válido."""
    if tipo not in PESOS or not vid:
        return
    agora = time.time() if ts is None else ts
    try:
        conn.execute(
            "INSERT INTO eventos(uid, vid, tipo, valor, ts) VALUES(?,?,?,?,?)",
            (int(uid), str(vid), tipo, float(valor), agora),
        )
        conn.commit()
    except sqlite3.Error:
        return
    _cache.pop(int(uid), None)
    podar(conn, agora)


# ---------------------------------------------------------------- utilidades

def _decaimento(ts: float | None, agora: float) -> float:
    if not ts:
        return 0.0
    dias = max(0.0, agora - ts) / 86400.0
    return 0.5 ** (dias / MEIA_VIDA_DIAS)


def _tokens(titulo: str) -> set[str]:
    limpo = "".join(c if c.isalnum() else " " for c in (titulo or "").lower())
    return {p for p in limpo.split() if len(p) > 2 and p not in _PARADAS}


def _artista_base(artista: str) -> str:
    """'Daft Punk feat. Pharrell' → 'daft punk': o artista principal é quem manda."""
    a = (artista or "").lower()
    for corte in (" feat", " ft.", " ft ", " featuring ", " & ", " x ", ",", ";"):
        a = a.split(corte)[0]
    return " ".join(a.split())


def _normalizar(valores: dict[str, float]) -> dict[str, float]:
    """Leva cada componente para 0..1 (sem isso um sinal dominaria o outro)."""
    if not valores:
        return {}
    maior = max(valores.values())
    if maior <= 0:
        return {k: 0.0 for k in valores}
    return {k: max(0.0, v) / maior for k, v in valores.items()}


# ---------------------------------------------------------------- sinais

def afinidades(conn: sqlite3.Connection, uid: int, agora: float | None = None) -> dict[str, float]:
    """Nota por faixa: histórico do banco (suave) + eventos dos últimos meses (fino)."""
    agora = time.time() if agora is None else agora
    notas: dict[str, float] = defaultdict(float)

    for r in conn.execute(
        "SELECT vid, tocadas, favorita, ultima FROM biblioteca WHERE uid=?", (int(uid),)
    ):
        tocadas = int(r["tocadas"] or 0)
        base = math.log1p(tocadas)
        if r["favorita"]:
            base += 1.8
        if tocadas:
            base *= 0.4 + 0.6 * _decaimento(r["ultima"], agora)
        notas[r["vid"]] += base

    corte = agora - JANELA_EVENTOS_DIAS * 86400
    for r in conn.execute(
        "SELECT vid, tipo, valor, ts FROM eventos WHERE uid=? AND ts>=?", (int(uid), corte)
    ):
        peso = PESOS.get(r["tipo"], 0.0)
        if not peso:
            continue
        notas[r["vid"]] += peso * float(r["valor"] or 1.0) * _decaimento(r["ts"], agora)
    return dict(notas)


def _playlists(conn: sqlite3.Connection, uid: int) -> dict[str, set[str]]:
    mapa: dict[str, set[str]] = defaultdict(set)
    for r in conn.execute(
        "SELECT playlist_id, vid FROM playlist_tracks_local WHERE uid=?", (int(uid),)
    ):
        mapa[r["vid"]].add(r["playlist_id"])
    return mapa


def _sessoes(conn: sqlite3.Connection, uid: int, agora: float, janela_min: float = 40.0):
    """Faixas tocadas na mesma sessão (sequência de plays com menos de 40 min entre elas)."""
    pares: dict[str, set[str]] = defaultdict(set)
    corte = agora - 7 * 86400
    historico = [(r["vid"], r["ts"]) for r in conn.execute(
        "SELECT vid, ts FROM eventos WHERE uid=? AND tipo='play' AND ts>=? ORDER BY ts, id",
        (int(uid), corte),
    )]
    if len(historico) < 2:
        return pares
    sessao: list[str] = []
    anterior = None
    for vid, t in historico:
        if anterior is not None and t - anterior > janela_min * 60:
            for a in sessao:
                for b in sessao:
                    if a != b:
                        pares[a].add(b)
            sessao = []
        sessao.append(vid)
        anterior = t
    for a in sessao:
        for b in sessao:
            if a != b:
                pares[a].add(b)
    return pares


def similaridade(a: dict, b: dict, playlist_a: set[str], playlist_b: set[str],
                 mesma_sessao: bool) -> float:
    """0..1. Artista manda, título ajuda, playlist e sessão confirmam."""
    va, vb = _artista_base(a.get("artista")), _artista_base(b.get("artista"))
    s = 0.0
    if va and va == vb:
        s += 1.0
    elif va and vb and set(va.split()) & set(vb.split()):
        s += 0.35
    ta, tb = _tokens(a.get("titulo")), _tokens(b.get("titulo"))
    if ta and tb:
        s += 0.25 * len(ta & tb) / len(ta | tb)
    if playlist_a and playlist_b and (playlist_a & playlist_b):
        s += 0.5
    if mesma_sessao:
        s += 0.45
    return min(1.0, s)


def _motivo(item: dict, componentes: dict[str, float], vizinho: str | None) -> str:
    """Explica a sugestão pelo componente que mais pesou (é o que o usuário entende)."""
    if item.get("favorita") and componentes["afinidade"] >= 0.5:
        return "Favorita sua"
    if componentes["afinidade"] >= 0.75 and int(item.get("tocadas") or 0) >= 3:
        return "Você ouve sempre"
    pesos = {
        "similaridade": componentes["similaridade"] * PESOS_RANKING["similaridade"],
        "artista": componentes["artista"] * PESOS_RANKING["artista"],
        "afinidade": componentes["afinidade"] * PESOS_RANKING["afinidade"],
        "popularidade": componentes["popularidade"] * PESOS_RANKING["popularidade"],
        "novidade": componentes["novidade"] * PESOS_RANKING["novidade"],
    }
    maior = max(pesos, key=pesos.get)
    if pesos[maior] <= 0.02:
        return "Sugestão do VYBE"
    if maior == "similaridade" and vizinho:
        curto = vizinho if len(vizinho) <= 28 else vizinho[:27].rstrip() + "…"
        return f"Parecido com {curto}"
    if maior == "artista":
        return f"Mais de {item.get('artista') or 'um artista que você ouve'}"
    if maior == "afinidade":
        return "Você ouve bastante"
    if maior == "popularidade":
        return "Popular no VYBE"
    return "Nova para você"


# ---------------------------------------------------------------- ranking

def recomendar(conn: sqlite3.Connection, uid: int, limite: int = 16,
               excluir: set[str] | tuple[str, ...] = (), agora: float | None = None,
               diversificar: bool = True, usar_cache: bool = True) -> list[dict]:
    """Lista de faixas recomendadas, da maior nota para a menor.

    Cada item traz id/titulo/artista/duracao (formato antigo, o painel já usa) mais
    `motivo`, `score` e os componentes, para depurar.
    """
    agora = time.time() if agora is None else agora
    chave_cache = (int(uid), limite, tuple(sorted(excluir)), bool(diversificar))
    if usar_cache:
        guardado = _cache.get(int(uid))
        if guardado and agora - guardado[0] < CACHE_SEG and guardado[1].get("chave") == chave_cache:
            return guardado[1]["itens"]

    catalogo = [
        dict(r) for r in conn.execute(
            "SELECT f.id,f.titulo,f.artista,f.duracao,b.tocadas,b.favorita,b.ultima "
            "FROM biblioteca b JOIN faixas f ON f.id=b.vid WHERE b.uid=?", (int(uid),)
        )
    ]
    if not catalogo:
        return []

    por_id = {f["id"]: f for f in catalogo}
    afin = afinidades(conn, uid, agora)
    listas = _playlists(conn, uid)
    sessoes = _sessoes(conn, uid, agora)

    popularidade_bruta = {
        r["vid"]: math.log1p(r["tot"] or 0) * (0.5 + 0.5 * _decaimento(r["ultima"], agora))
        for r in conn.execute(
            "SELECT vid, SUM(tocadas) AS tot, MAX(ultima) AS ultima FROM biblioteca GROUP BY vid"
        )
    }

    # Afinidade por artista: quem você ouve muito puxa o resto do repertório.
    artista_nota: dict[str, float] = defaultdict(float)
    for vid, nota in afin.items():
        if vid in por_id and nota > 0:
            artista_nota[_artista_base(por_id[vid].get("artista"))] += nota

    # Âncoras: o que tocou por último serve de referência de "parecido com".
    recentes = sorted(
        (f for f in catalogo if (f.get("ultima") or 0) > 0),
        key=lambda f: f.get("ultima") or 0, reverse=True,
    )[:ANCORAS]

    tocadas_usuario = sum(int(f.get("tocadas") or 0) for f in catalogo)
    excluidos = {str(x) for x in excluir}
    recentes_bloqueados = {
        f["id"] for f in catalogo
        if (f.get("ultima") or 0) and (agora - f["ultima"]) < REPETICAO_HORAS * 3600
    }

    candidatos = []
    for f in catalogo:
        vid = f["id"]
        if vid in excluidos:
            continue
        bloqueado = vid in recentes_bloqueados
        if bloqueado and len(catalogo) > 8:
            continue

        vizinho, melhor_sim = None, 0.0
        for ancora in recentes:
            if ancora["id"] == vid:
                continue
            s = similaridade(f, ancora, listas.get(vid, set()), listas.get(ancora["id"], set()),
                             vid in sessoes.get(ancora["id"], set()))
            if s > melhor_sim:
                melhor_sim, vizinho = s, ancora.get("titulo")
                if melhor_sim >= 1.0:
                    break

        componentes = {
            "afinidade": afin.get(vid, 0.0),
            "similaridade": melhor_sim,
            "artista": artista_nota.get(_artista_base(f.get("artista")), 0.0),
            "popularidade": popularidade_bruta.get(vid, 0.0),
            "novidade": math.sqrt(2 * math.log(tocadas_usuario + 2) / (int(f.get("tocadas") or 0) + 1)),
        }
        candidatos.append({"faixa": f, "componentes": componentes, "vizinho": vizinho})

    if not candidatos:
        return []

    # Normaliza cada componente para 0..1 antes de somar (escalas muito diferentes).
    for nome in PESOS_RANKING:
        normal = _normalizar({c["faixa"]["id"]: c["componentes"][nome] for c in candidatos})
        for c in candidatos:
            c["componentes"][nome] = normal.get(c["faixa"]["id"], 0.0)

    for c in candidatos:
        f = c["faixa"]
        nota = sum(PESOS_RANKING[nome] * c["componentes"][nome] for nome in PESOS_RANKING)
        ultima = f.get("ultima") or 0
        if ultima:
            horas = (agora - ultima) / 3600.0
            if horas < 6:
                nota *= 0.55 + 0.075 * max(0.0, horas)  # castigo por repetição recente
        c["score"] = nota
        c["motivo"] = _motivo(f, c["componentes"], c["vizinho"])

    candidatos.sort(key=lambda c: c["score"], reverse=True)

    if diversificar:
        escolhidos, por_artista = [], defaultdict(int)
        for c in candidatos:
            artista = _artista_base(c["faixa"].get("artista"))
            if por_artista[artista] >= COTA_ARTISTA:
                continue
            escolhidos.append(c)
            por_artista[artista] += 1
            if len(escolhidos) >= limite:
                break
        if len(escolhidos) < limite:  # biblioteca pequena: completa sem a cota
            ja = {c["faixa"]["id"] for c in escolhidos}
            for c in candidatos:
                if c["faixa"]["id"] in ja:
                    continue
                escolhidos.append(c)
                if len(escolhidos) >= limite:
                    break
    else:
        escolhidos = candidatos[:limite]

    itens = [{
        "id": c["faixa"]["id"],
        "titulo": c["faixa"].get("titulo"),
        "artista": c["faixa"].get("artista") or "",
        "duracao": c["faixa"].get("duracao") or 0,
        "tocadas": int(c["faixa"].get("tocadas") or 0),
        "favorita": int(c["faixa"].get("favorita") or 0),
        "motivo": c["motivo"],
        "score": round(c["score"], 5),
        "sinais": {k: round(v, 4) for k, v in c["componentes"].items()},
    } for c in escolhidos]

    if usar_cache:
        _cache[int(uid)] = (agora, {"chave": chave_cache, "itens": itens})
    return itens


# ------------------------------------------------- descobertas fora da biblioteca

def _titulo_base(titulo) -> str:
    """"Get Lucky (feat. …)" e "Get Lucky - Radio Edit" contam como a mesma música."""
    t = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", str(titulo or ""))
    t = re.split(r"\s[-–—]\s", t)[0]
    return t


def _chave(titulo, artista) -> tuple[str, str]:
    """(artista, título) sem acento, caixa, versão ou pontuação — para não repetir."""
    def limpa(t):
        t = "".join(c for c in str(t or "").lower() if c.isalnum() or c.isspace())
        return " ".join(t.split())
    return (_artista_base(limpa(artista)).replace(" ", ""),
            limpa(_titulo_base(titulo)).replace(" ", ""))


def perfil_artistas(conn: sqlite3.Connection, uid: int, limite: int = 3,
                    agora: float | None = None) -> list[tuple[str, float]]:
    """Artistas que mais pesam na sua escuta, do maior para o menor (nome + nota)."""
    agora = time.time() if agora is None else agora
    notas = afinidades(conn, uid, agora)
    acumulado: dict[str, float] = defaultdict(float)
    nome_bonito: dict[str, str] = {}
    for r in conn.execute(
        "SELECT f.id AS vid, f.artista FROM biblioteca b JOIN faixas f ON f.id=b.vid WHERE b.uid=?",
        (int(uid),),
    ):
        base = _artista_base(r["artista"])
        if not base:
            continue
        nota = notas.get(r["vid"], 0.0)
        if nota <= 0:
            continue
        acumulado[base] += nota
        nome_bonito.setdefault(base, str(r["artista"] or "").strip())
    ordenado = sorted(acumulado.items(), key=lambda kv: kv[1], reverse=True)[:max(1, limite)]
    return [(nome_bonito.get(base) or base, round(nota, 4)) for base, nota in ordenado]


def artistas_da_biblioteca(conn: sqlite3.Connection, uid: int) -> dict[str, int]:
    """Quantas faixas de cada artista você já tem (para medir saturação)."""
    contagem: dict[str, int] = defaultdict(int)
    for r in conn.execute(
        "SELECT f.artista FROM biblioteca b JOIN faixas f ON f.id=b.vid WHERE b.uid=?", (int(uid),)
    ):
        base = _artista_base(r["artista"])
        if base:
            contagem[base] += 1
    return dict(contagem)


def _pulados(conn: sqlite3.Connection, uid: int, agora: float, dias: int = 45) -> set[tuple[str, str]]:
    """Faixas que você descartou cedo de propósito — não voltam como descoberta."""
    corte = agora - dias * 86400
    chaves = set()
    for r in conn.execute(
        "SELECT f.titulo, f.artista FROM eventos e JOIN faixas f ON f.id=e.vid "
        "WHERE e.uid=? AND e.tipo='pulou' AND e.valor>=0.4 AND e.ts>=?", (int(uid), corte)
    ):
        chaves.add(_chave(r["titulo"], r["artista"]))
    return chaves


def descobertas(conn: sqlite3.Connection, uid: int, candidatos: list[dict],
                limite: int = 8, agora: float | None = None) -> list[dict]:
    """Ranqueia faixas de fora da biblioteca.

    Cada candidato vem do catálogo com `titulo`, `artista`, `duracao`, `popularidade`
    (rank do Deezer), `origem` ("artista", "relacionado" ou "popular") e `via` (o artista
    seu que puxou a sugestão). Devolve os escolhidos com `motivo` e `score`.
    """
    agora = time.time() if agora is None else agora
    if not candidatos:
        return []

    perfil = perfil_artistas(conn, uid, 12, agora)
    topo = max((nota for _, nota in perfil), default=0.0) or 1.0
    afinidade = {_artista_base(nome): nota / topo for nome, nota in perfil}
    conhecidos = artistas_da_biblioteca(conn, uid)
    na_biblioteca = {_chave(r["titulo"], r["artista"]) for r in conn.execute(
        "SELECT f.titulo, f.artista FROM biblioteca b JOIN faixas f ON f.id=b.vid WHERE b.uid=?",
        (int(uid),))}
    pulados = _pulados(conn, uid, agora)

    vistos: set[tuple[str, str]] = set()
    notas = []
    for c in candidatos:
        chave = _chave(c.get("titulo"), c.get("artista"))
        if not chave[1] or chave in na_biblioteca or chave in pulados or chave in vistos:
            continue
        vistos.add(chave)

        base = _artista_base(c.get("artista"))
        via = _artista_base(c.get("via"))
        origem = c.get("origem") or "relacionado"
        conhecido = conhecidos.get(base, 0)

        afin = afinidade.get(base, 0.0)
        if origem == "artista":
            relacao = 1.0
        elif origem == "popular":
            relacao = 0.5
        else:
            relacao = 0.45 + 0.55 * afinidade.get(via, 0.0)
        novidade = 1.0 if not conhecido else max(0.0, 0.45 - 0.07 * conhecido)
        # Artista que já ocupa a biblioteca rende menos descoberta: a curva sobe rápido.
        saturacao = min(1.0, (conhecido / 4.0) ** 1.5)
        popularidade = min(1.0, math.log1p(max(0, int(c.get("popularidade") or 0))) / 12.0)

        nota = (0.35 * afin + 0.25 * relacao + 0.20 * novidade
                + 0.15 * popularidade - 0.30 * saturacao)
        if origem == "artista":
            motivo = f"Mais de {c.get('artista')}" if conhecido else f"Novo: {c.get('artista')}"
        elif origem == "popular":
            motivo = "Popular no VYBE"
        else:
            motivo = f"Porque você ouve {c.get('via')}"
        notas.append({"candidato": c, "score": nota, "motivo": motivo, "base": base})

    notas.sort(key=lambda x: x["score"], reverse=True)

    escolhidos, por_artista = [], defaultdict(int)
    for item in notas:
        if por_artista[item["base"]] >= COTA_ARTISTA:
            continue
        por_artista[item["base"]] += 1
        escolhidos.append(item)
        if len(escolhidos) >= limite:
            break
    if len(escolhidos) < limite:      # poucos artistas: completa o que sobrou
        ja = {id(x) for x in escolhidos}
        for item in notas:
            if id(item) in ja:
                continue
            escolhidos.append(item)
            if len(escolhidos) >= limite:
                break

    return [{**item["candidato"], "motivo": item["motivo"], "score": round(item["score"], 5)}
            for item in escolhidos]


def escolher_autoplay(conn: sqlite3.Connection, uid: int,
                      excluir: set[str] | tuple[str, ...] = ()) -> dict | None:
    """Melhor próxima faixa para o autoplay (mesmo ranking, só o topo)."""
    itens = recomendar(conn, uid, limite=1, excluir=excluir)
    return itens[0] if itens else None


def invalida_cache(uid: int | None = None) -> None:
    if uid is None:
        _cache.clear()
    else:
        _cache.pop(int(uid), None)
