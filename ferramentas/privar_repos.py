"""Deixa repositórios do dono como privados.

Uso:
    GITHUB_TOKEN=... python ferramentas/privar_repos.py --conferir
    GITHUB_TOKEN=... python ferramentas/privar_repos.py --aplicar

`--conferir` só lista o que mudaria. `--aplicar` altera a visibilidade.
O repositório do canal de atualização fica de fora por padrão: se ele virar
privado, os assets de release passam a exigir login e o app não consegue baixar
a atualização.
"""
from __future__ import annotations

import argparse
import os
import sys

import httpx

API = "https://api.github.com"
PROTEGIDOS = {"bot-musica-android"}


def listar(cliente: httpx.Client) -> list[dict]:
    repos, pagina = [], 1
    while True:
        resposta = cliente.get(f"{API}/user/repos",
                               params={"per_page": 100, "page": pagina, "affiliation": "owner"})
        resposta.raise_for_status()
        lote = resposta.json()
        if not lote:
            return repos
        repos += [r for r in lote if not r.get("fork")]
        pagina += 1


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--aplicar", action="store_true")
    parser.add_argument("--conferir", action="store_true")
    parser.add_argument("--incluir", default="", help="nomes extras separados por vírgula")
    args = parser.parse_args()

    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not token:
        raise SystemExit("Defina GITHUB_TOKEN com permissão de Administration: write.")

    incluir = {nome.strip() for nome in args.incluir.split(",") if nome.strip()}
    with httpx.Client(timeout=30, headers={"Authorization": f"Bearer {token}",
                                           "Accept": "application/vnd.github+json"}) as cliente:
        for repo in listar(cliente):
            nome = repo["name"]
            if repo["private"]:
                print(f"  já privado: {nome}")
                continue
            if nome in PROTEGIDOS and nome not in incluir:
                print(f"  MANTIDO PÚBLICO: {nome} (canal de atualização)")
                continue
            if not args.aplicar:
                print(f"  ficaria privado: {nome}")
                continue
            resposta = cliente.patch(f"{API}/repos/{repo['full_name']}", json={"private": True})
            if resposta.status_code >= 400:
                print(f"  FALHOU {nome} ({resposta.status_code}): {resposta.text[:160]}")
                continue
            print(f"  agora privado: {nome}")
    if not args.aplicar:
        print("modo conferência: use --aplicar para mudar")
    return 0


if __name__ == "__main__":
    sys.exit(main())
