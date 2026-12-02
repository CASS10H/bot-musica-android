#!/usr/bin/env python3
"""Compara o motor atual com uma versão anterior, no mesmo holdout sintético.

A versão anterior sai do próprio git (por padrão `HEAD`), então não é preciso
guardar cópia à mão:

    python ferramentas/comparar_baseline.py
    python ferramentas/comparar_baseline.py --ref v1.0.1 --usuarios 40

O relatório mostra hit@10, cobertura, novidade e repetição de artista dos dois
motores, além do piso de sorteio. Serve para responder "o motor novo é melhor?"
sem depender de impressão.
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "ferramentas"))

import avaliar_recomendador as av  # noqa: E402
import recomendador as motor_novo  # noqa: E402

CAMINHO = "app/src/main/python/recomendador.py"


def carregar_antigo(ref: str):
    """Materializa `recomendador.py` de `ref` num módulo importável."""
    fonte = subprocess.run(["git", "show", f"{ref}:{CAMINHO}"], cwd=RAIZ,
                           capture_output=True, text=True, check=True).stdout
    destino = Path(tempfile.mkdtemp(prefix="vybe-baseline-")) / "recomendador_base.py"
    destino.write_text(fonte, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("recomendador_base", destino)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def medir_antigo(modulo, faixas, eventos, dobras, limite):
    """Mesmas métricas do avaliador, com a assinatura do motor antigo."""
    agora = max(ts for lista in eventos.values() for ts, _ in lista)
    largura = (7 * av.DIA) / dobras
    pop = {f["id"]: f["popularidade"] for f in faixas}
    contas = com_acerto = repetidas = 0
    recall = artistas = novidade = 0.0
    cobertura = set()
    for dobra in range(dobras):
        corte = agora - (dobras - dobra) * largura
        fim = corte + largura
        db = av.montar_banco(faixas, eventos, corte)
        modulo.garantir_schema(db)
        for uid, lista in eventos.items():
            _treino, teste = av.separar(lista, corte, fim)
            if len(teste) < 3:
                continue
            itens = modulo.recomendar(db, uid, limite=limite, usar_cache=False)
            ids = [i["id"] for i in itens]
            nomes = [i.get("artista") or "" for i in itens]
            alvo = {vid for _ts, vid in teste}
            contas += 1
            com_acerto += 1 if set(ids) & alvo else 0
            recall += len(set(ids) & alvo) / len(alvo)
            artistas += len({n for n in nomes if n})
            repetidas += 1 if len(nomes) != len(set(nomes)) else 0
            novidade += (sum(-__import__("math").log2(max(pop.get(v, 1e-9), 1e-9))
                             for v in ids) / len(ids)) if ids else 0.0
            cobertura.update(ids)
        db.close()
    n = max(1, contas)
    return {"acerto@%d" % limite: com_acerto / n, "recall@%d" % limite: recall / n,
            "cobertura": len(cobertura) / max(1, len(faixas)),
            "artistas/lista": artistas / n, "novidade": novidade / n,
            "repeticao": repetidas / n}


def principal(argv=None):
    p = argparse.ArgumentParser(description="Compara o motor atual com o de uma ref do git.")
    p.add_argument("--ref", default="HEAD", help="tag, branch ou commit do motor anterior")
    p.add_argument("--usuarios", type=int, default=30)
    p.add_argument("--faixas", type=int, default=420)
    p.add_argument("--eventos", type=int, default=150)
    p.add_argument("--dobras", type=int, default=3)
    p.add_argument("--limite", type=int, default=10)
    p.add_argument("--semente", type=int, default=7)
    p.add_argument("--modo", default="equilibrado", choices=list(motor_novo.MODOS))
    p.add_argument("--diversidade", default="media", choices=list(motor_novo.DIVERSIDADES))
    args = p.parse_args(argv)

    antigo = carregar_antigo(args.ref)
    faixas = av.catalogo(args.faixas, semente=args.semente)
    eventos = av.historico(faixas, args.usuarios, args.eventos, semente=args.semente + 4)

    base = medir_antigo(antigo, faixas, eventos, args.dobras, args.limite)
    novo = av.avaliar(faixas, eventos, args.modo, args.diversidade, args.dobras, args.limite)
    azar = av.linha_de_azar(faixas, eventos, args.dobras, args.limite)

    linhas = ["| métrica | %s | 1.0.2 (%s/%s) | sorteio |"
              % (args.ref, args.modo, args.diversidade),
              "|---|---|---|---|"]
    for chave in ("acerto@%d" % args.limite, "recall@%d" % args.limite, "cobertura",
                  "artistas/lista", "novidade", "repeticao"):
        if chave in azar:
            piso = f"{azar[chave]:.3f}"
        elif chave == "artistas/lista":
            piso = "—"
        elif chave == "repeticao":
            piso = "—"
        else:
            piso = "—"
        linhas.append(f"| {chave} | {base[chave]:.3f} | {novo[chave]:.3f} | {piso} |")
    print("\n".join(linhas))
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
