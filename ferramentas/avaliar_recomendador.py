#!/usr/bin/env python3
"""Avaliação offline do motor de recomendações (holdout + backtest).

Monta um catálogo e um público sintéticos (sem rede, sem conta), esconde a parte
final do histórico de cada conta e mede o que o motor acerta com o resto:

* acerto@10    — contas com pelo menos uma música do holdout na lista;
* recall@10    — fatia do holdout que apareceu na lista;
* cobertura    — faixas distintas recomendadas / catálogo;
* artistas     — artistas distintos por lista (diversidade intra-lista);
* novidade     — -log2 da popularidade média das escolhas (maior = menos óbvio);
* repetição    — listas com artista repetido.

Uso:
    python ferramentas/avaliar_recomendador.py
    python ferramentas/avaliar_recomendador.py --usuarios 40 --dobras 4
    python ferramentas/avaliar_recomendador.py --relatorio docs/recomendador.md
"""
from __future__ import annotations

import argparse
import math
import random
import sqlite3
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1] / "app" / "src" / "main" / "python"
sys.path.insert(0, str(RAIZ))

import migracoes          # noqa: E402
import recomendador       # noqa: E402

GENEROS = ("rock", "pop", "hip hop", "eletrônico", "jazz", "mpb", "sertanejo",
           "funk", "clássico", "reggae", "metal", "indie")
DIA = 86400.0

ESQUEMA = """
CREATE TABLE faixas(id TEXT PRIMARY KEY, titulo TEXT, artista TEXT, duracao INTEGER);
CREATE TABLE biblioteca(uid INTEGER, vid TEXT, tocadas INTEGER DEFAULT 0,
                        ultima REAL DEFAULT 0, favorita INTEGER DEFAULT 0,
                        PRIMARY KEY(uid, vid));
CREATE TABLE playlist_tracks_local(id TEXT PRIMARY KEY, playlist_id TEXT, uid INTEGER,
                        vid TEXT, titulo TEXT, artista TEXT);
CREATE TABLE usuarios(id INTEGER PRIMARY KEY, nome TEXT);
"""


# ---------------------------------------------------------------- catálogo e público
def catalogo(quantidade=420, artistas=60, semente=7):
    """Faixas com artista, gênero e popularidade em Zipf (poucas faixas muito tocadas)."""
    rnd = random.Random(semente)
    faixas = []
    for i in range(quantidade):
        artista = f"Artista {i % artistas:02d}"
        faixas.append({
            "id": f"v{i:04d}",
            "titulo": f"Faixa {i:03d}",
            "artista": artista,
            "genero": GENEROS[(i % artistas) % len(GENEROS)],
            "popularidade": 1.0 / (i + 1) ** 1.1,
        })
    rnd.shuffle(faixas)
    total = sum(f["popularidade"] for f in faixas)
    for f in faixas:
        f["popularidade"] /= total
    return faixas


def historico(faixas, contas=30, eventos=150, dias=30, agora=None, semente=11):
    """Um histórico por conta: 75% no gosto dela, 25% de exploração.

    Metade das contas muda de gosto no último terço do período — é isso que separa
    um motor que só repete o passado de um que também arrisca novidade.
    """
    agora = agora or time.time()
    rnd = random.Random(semente)
    pesos = [f["popularidade"] for f in faixas]
    inicio = agora - dias * DIA
    saida = {}
    for uid in range(1, contas + 1):
        gosto = {f["artista"] for f in rnd.sample(faixas, rnd.randint(3, 5))}
        muda = rnd.random() < 0.5
        novos = {f["artista"] for f in rnd.sample(faixas, rnd.randint(1, 2))}
        gosto_novo = (gosto - novos) | novos if muda else gosto
        quando = inicio
        passo = (dias * DIA) / max(1, eventos)
        lista = []
        for _ in range(eventos):
            quando += passo * rnd.uniform(0.25, 1.75)   # espalha por todo o período
            frac = (quando - inicio) / max(1.0, agora - inicio)
            atual = gosto_novo if frac > 0.7 else gosto
            do_gosto = [f for f in faixas if f["artista"] in atual]
            if rnd.random() < 0.75 and do_gosto:
                faixa = rnd.choices(do_gosto, [f["popularidade"] for f in do_gosto])[0]
            else:
                faixa = rnd.choices(faixas, pesos)[0]
            lista.append((min(quando, agora - 60), faixa["id"]))
        saida[uid] = lista
    return saida


# ---------------------------------------------------------------- banco de trabalho
def montar_banco(faixas, eventos, corte, contas=None):
    """Banco com o catálogo inteiro e só os eventos anteriores ao corte."""
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.executescript(ESQUEMA)
    recomendador.garantir_schema(db)
    migracoes._passo_4(db)
    for f in faixas:
        db.execute("INSERT INTO faixas(id,titulo,artista,duracao) VALUES(?,?,?,?)",
                   (f["id"], f["titulo"], f["artista"], 200))
        recomendador.gravar_meta_artista(db, f["artista"], "", f["genero"], "")
    for uid, lista in eventos.items():
        if contas is not None and uid not in contas:
            continue
        for ts, vid in lista:
            if ts >= corte:
                continue
            recomendador.registrar(db, uid, vid, "play", 1.0, ts=ts)
            linha = db.execute("SELECT tocadas,ultima FROM biblioteca WHERE uid=? AND vid=?",
                               (uid, vid)).fetchone()
            if linha:
                db.execute("UPDATE biblioteca SET tocadas=tocadas+1, ultima=MAX(ultima,?) "
                           "WHERE uid=? AND vid=?", (ts, uid, vid))
            else:
                db.execute("INSERT INTO biblioteca(uid,vid,tocadas,ultima,favorita) "
                           "VALUES(?,?,1,?,0)", (uid, vid, ts))
    db.commit()
    return db


def separar(lista, corte, janela_fim=None, recentes_horas=6.0):
    """Treino antes do corte, teste depois.

    O alvo do teste ignora o que a conta tocou nas últimas horas antes do corte:
    nenhum motor sensato recomenda de novo o que está tocando agora, e cobrar isso
    premiava justamente quem ignora a regra anti-repetição.
    """
    treino = [(ts, vid) for ts, vid in lista if ts < corte]
    teste = [(ts, vid) for ts, vid in lista
             if ts >= corte and (janela_fim is None or ts < janela_fim)]
    if recentes_horas:
        limite = corte - recentes_horas * 3600
        quentes = {vid for ts, vid in treino if ts >= limite}
        teste = [(ts, vid) for ts, vid in teste if vid not in quentes]
    return treino, teste


# ---------------------------------------------------------------- métricas
def medir(db, uid, teste, modo, diversidade, limite=10, popularidade=None):
    itens = recomendador.recomendar(db, uid, limite=limite, agora=None,
                                    modo=modo, diversidade=diversidade, usar_cache=False)
    ids = [i["id"] for i in itens]
    artistas = [i.get("artista") or "" for i in itens]
    conhecidos = {r["artista"] for r in db.execute(
        "SELECT DISTINCT f.artista FROM biblioteca b JOIN faixas f ON f.id=b.vid "
        "WHERE b.uid=? AND COALESCE(f.artista,'')<>''", (uid,))}
    alvo = {vid for _ts, vid in teste}
    novidade = 0.0
    if popularidade and ids:
        novidade = sum(-math.log2(max(popularidade.get(v, 1e-9), 1e-9)) for v in ids) / len(ids)
    return {
        "ids": ids,
        "acertos": len(set(ids) & alvo),
        "recall": (len(set(ids) & alvo) / len(alvo)) if alvo else 0.0,
        "artistas": len(set(a for a in artistas if a)),
        "novos": len({a for a in artistas if a and a not in conhecidos}),
        "repetido": len(artistas) != len(set(artistas)),
        "novidade": novidade,
    }


def avaliar(faixas, eventos, modo, diversidade, dobras=3, limite=10, contas=None):
    """Backtest em `dobras` janelas: treina até o corte, mede o que veio depois."""
    agora = max(ts for lista in eventos.values() for ts, _ in lista)
    pop = {f["id"]: f["popularidade"] for f in faixas}
    resumo = {"contas": 0, "com_acerto": 0, "recall": 0.0, "artistas": 0,
              "repetidas": 0, "novidade": 0.0, "cobertura": set(), "novos": 0}
    largura = (7 * DIA) / dobras
    for dobra in range(dobras):
        corte = agora - (dobras - dobra) * largura
        fim = corte + largura
        db = montar_banco(faixas, eventos, corte, contas)
        for uid, lista in eventos.items():
            if contas is not None and uid not in contas:
                continue
            _treino, teste = separar(lista, corte, fim)
            if len(teste) < 3:
                continue
            m = medir(db, uid, teste, modo, diversidade, limite, pop)
            resumo["contas"] += 1
            resumo["com_acerto"] += 1 if m["acertos"] else 0
            resumo["recall"] += m["recall"]
            resumo["artistas"] += m["artistas"]
            resumo["repetidas"] += 1 if m["repetido"] else 0
            resumo["novidade"] += m["novidade"]
            resumo["novos"] += m["novos"]
            resumo["cobertura"].update(m["ids"])
        db.close()
    n = max(1, resumo["contas"])
    return {
        "acerto@%d" % limite: resumo["com_acerto"] / n,
        "recall@%d" % limite: resumo["recall"] / n,
        "cobertura": len(resumo["cobertura"]) / max(1, len(faixas)),
        "artistas/lista": resumo["artistas"] / n,
        "artistas novos": resumo["novos"] / n,
        "novidade": resumo["novidade"] / n,
        "repeticao": resumo["repetidas"] / n,
    }


def avaliar_descobertas(faixas, eventos, modo, diversidade="media", dobras=3, limite=8):
    """O outro lado: acertar faixas que a conta ainda não tinha, mas vai tocar.

    Os candidatos são o catálogo fora da biblioteca de treino (é o que o Deezer
    devolveria); acerto é a faixa escolhida aparecer no holdout, ou o artista dela.
    """
    artista_de = {f["id"]: f["artista"] for f in faixas}
    agora = max(ts for lista in eventos.values() for ts, _ in lista)
    largura = (7 * DIA) / dobras
    contas = faixa_ok = artista_ok = novos = 0
    for dobra in range(dobras):
        corte = agora - (dobras - dobra) * largura
        fim = corte + largura
        db = montar_banco(faixas, eventos, corte)
        for uid, lista in eventos.items():
            treino, teste = separar(lista, corte, fim)
            if len(teste) < 3:
                continue
            na_biblioteca = {vid for _ts, vid in treino}
            futuros = {vid for _ts, vid in teste}
            futuros_artistas = {artista_de[v] for v in futuros}
            candidatos = [{"id": f["id"], "titulo": f["titulo"], "artista": f["artista"],
                           "duracao": 200, "popularidade": int(f["popularidade"] * 10**7),
                           "origem": "artista", "via": f["artista"]}
                          for f in faixas if f["id"] not in na_biblioteca][:120]
            escolhidos = recomendador.descobertas(db, uid, candidatos, limite,
                                                  modo=modo)
            ids = {e["id"] for e in escolhidos}
            contas += 1
            faixa_ok += 1 if ids & futuros else 0
            artista_ok += 1 if {artista_de[i] for i in ids} & futuros_artistas else 0
            novos += len({artista_de[i] for i in ids} - {artista_de[v] for v in na_biblioteca})
        db.close()
    n = max(1, contas)
    return {"faixa no holdout": faixa_ok / n, "artista no holdout": artista_ok / n,
            "artistas novos": novos / n}


COLUNAS_DESCOBERTAS = ("modo", "faixa no holdout", "artista no holdout", "artistas novos")


def tabela_descobertas(resultados):
    linhas = ["| " + " | ".join(COLUNAS_DESCOBERTAS) + " |",
              "|" + "|".join("---" for _ in COLUNAS_DESCOBERTAS) + "|"]
    for modo, r in resultados:
        linhas.append("| " + " | ".join([modo] + [f"{r[c]:.2f}" for c in COLUNAS_DESCOBERTAS[1:]]) + " |")
    return "\n".join(linhas)


def linha_de_azar(faixas, eventos, dobras=3, limite=10, semente=3):
    """Base de comparação: dez faixas sorteadas do histórico de cada conta."""
    rnd = random.Random(semente)
    agora = max(ts for lista in eventos.values() for ts, _ in lista)
    largura = (7 * DIA) / dobras
    contas = com_acerto = 0
    recall = 0.0
    for dobra in range(dobras):
        corte = agora - (dobras - dobra) * largura
        fim = corte + largura
        for uid, lista in eventos.items():
            treino, teste = separar(lista, corte, fim)
            if len(teste) < 3 or len(treino) < limite:
                continue
            escolhidas = rnd.sample(treino, limite)
            ids = {vid for _ts, vid in escolhidas}
            alvo = {vid for _ts, vid in teste}
            contas += 1
            com_acerto += 1 if ids & alvo else 0
            recall += len(ids & alvo) / len(alvo)
    n = max(1, contas)
    return {"acerto@%d" % limite: com_acerto / n, "recall@%d" % limite: recall / n}


# ---------------------------------------------------------------- saída
_CASAS = {"artistas/lista": 1, "artistas novos": 1, "novidade": 1}


def _celula(chave, valor):
    return f"{valor:.{_CASAS.get(chave, 3)}f}"


def tabela(resultados):
    """Tabela Markdown com as métricas que o resultado trouxer (não fixa o limite)."""
    if not resultados:
        return ""
    chaves = list(resultados[0][1])
    colunas = ["modo", "diversidade"] + chaves
    linhas = ["| " + " | ".join(colunas) + " |",
              "|" + "|".join("---" for _ in colunas) + "|"]
    for (modo, diversidade), r in resultados:
        linhas.append("| " + " | ".join([modo, diversidade] + [_celula(c, r[c]) for c in chaves]) + " |")
    return "\n".join(linhas)


def linha_de_azar(faixas, eventos, dobras=3, limite=10, semente=3):
    """Base de comparação: dez faixas sorteadas do histórico de cada conta."""
    rnd = random.Random(semente)
    agora = max(ts for lista in eventos.values() for ts, _ in lista)
    largura = (7 * DIA) / dobras
    contas = com_acerto = 0
    recall = 0.0
    for dobra in range(dobras):
        corte = agora - (dobras - dobra) * largura
        fim = corte + largura
        for uid, lista in eventos.items():
            treino, teste = separar(lista, corte, fim)
            if len(teste) < 3 or len(treino) < limite:
                continue
            escolhidas = rnd.sample(treino, limite)
            ids = {vid for _ts, vid in escolhidas}
            alvo = {vid for _ts, vid in teste}
            contas += 1
            com_acerto += 1 if ids & alvo else 0
            recall += len(ids & alvo) / len(alvo)
    n = max(1, contas)
    return {"acerto@%d" % limite: com_acerto / n, "recall@%d" % limite: recall / n}


# ---------------------------------------------------------------- saída
def principal(argv=None):
    p = argparse.ArgumentParser(description="Avalia o motor de recomendações offline.")
    p.add_argument("--usuarios", type=int, default=30)
    p.add_argument("--faixas", type=int, default=420)
    p.add_argument("--eventos", type=int, default=150)
    p.add_argument("--dobras", type=int, default=3)
    p.add_argument("--limite", type=int, default=10)
    p.add_argument("--semente", type=int, default=7)
    p.add_argument("--relatorio", default="", help="grava o resultado em Markdown")
    args = p.parse_args(argv)

    faixas = catalogo(args.faixas, semente=args.semente)
    eventos = historico(faixas, args.usuarios, args.eventos, semente=args.semente + 4)
    resultados = []
    for modo in recomendador.MODOS:
        for diversidade in recomendador.DIVERSIDADE_PADRAO, "alta":
            resultados.append(((modo, diversidade),
                               avaliar(faixas, eventos, modo, diversidade,
                                       args.dobras, args.limite)))
    descobertas = [(modo, avaliar_descobertas(faixas, eventos, modo, dobras=args.dobras))
                   for modo in recomendador.MODOS]
    azar = linha_de_azar(faixas, eventos, args.dobras, args.limite)
    print(tabela(resultados))
    print()
    print(tabela_descobertas(descobertas))
    chave_acerto, chave_recall = (f"acerto@{args.limite}", f"recall@{args.limite}")
    print(f"\nSorteio do histórico (piso): {chave_acerto} {azar[chave_acerto]:.3f} · "
          f"{chave_recall} {azar[chave_recall]:.3f}")

    if args.relatorio:
        destino = Path(args.relatorio)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(
            "# Avaliação do motor de recomendações\n\n"
            f"Catálogo sintético de {len(faixas)} faixas, {args.usuarios} contas, "
            f"{args.eventos} reproduções por conta, {args.dobras} dobras de backtest.\n"
            "O holdout é o histórico posterior a cada corte; nada é usado no treino.\n\n"
            + tabela(resultados)
            + "\n\n## Descobertas (faixas fora da biblioteca)\n\n"
            + tabela_descobertas(descobertas)
            + f"\n\nPiso (sorteio do próprio histórico): {chave_acerto} "
              f"{azar[chave_acerto]:.3f} · {chave_recall} {azar[chave_recall]:.3f}\n",
            encoding="utf-8")
        print(f"relatório gravado em {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
