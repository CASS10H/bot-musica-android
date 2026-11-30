"""Seções 3 e 4 do Supabase sem clicar no Dashboard.

Precisa de **um** Access Token (sbp_…) da sua conta Supabase, nunca da key do app:

    export SUPABASE_ACCESS_TOKEN=sbp_...
    python ferramentas/supabase_admin.py tudo --email voce@exemplo.com

O token fica só em memória (lido do ambiente); nada é gravado em disco.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import httpx

REF = "fpqzxqkgkpkbykfceihb"
API = "https://api.supabase.com/v1"
RAIZ = Path(__file__).resolve().parent.parent
SUPABASE = RAIZ / "supabase"
FUNCOES = SUPABASE / "functions"


def _token() -> str:
    token = os.getenv("SUPABASE_ACCESS_TOKEN", "").strip()
    if not token:
        raise SystemExit(
            "Defina SUPABASE_ACCESS_TOKEN (sbp_…, de supabase.com/dashboard/account/tokens).\n"
            "Sem ele a API de administração responde 401 — a publishable do app não serve aqui."
        )
    return token


def _cliente() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(300, connect=30),
                        headers={"Authorization": f"Bearer {_token()}",
                                 "Content-Type": "application/json"})


def executar_sql(caminho: Path, cliente: httpx.Client) -> list:
    sql = caminho.read_text(encoding="utf-8")
    resposta = cliente.post(f"{API}/projects/{REF}/database/query", json={"query": sql})
    if resposta.status_code >= 400:
        raise SystemExit(f"{caminho.name} falhou ({resposta.status_code}): {resposta.text[:400]}")
    print(f"  {caminho.name}: ok")
    try:
        return resposta.json() or []
    except ValueError:
        return []


def papel_admin(email: str, cliente: httpx.Client) -> None:
    sql = ("update auth.users set raw_app_meta_data = "
           "coalesce(raw_app_meta_data, '{}'::jsonb) || '{\"role\":\"admin\"}'::jsonb "
           f"where email = {json.dumps(email)} returning email, "
           "raw_app_meta_data ->> 'role' as papel;")
    resposta = cliente.post(f"{API}/projects/{REF}/database/query", json={"query": sql})
    if resposta.status_code >= 400:
        raise SystemExit(f"marcar admin falhou ({resposta.status_code}): {resposta.text[:400]}")
    linhas = resposta.json() or []
    if not linhas:
        raise SystemExit(f"Nenhuma conta com o e-mail {email}. Confira o endereço.")
    print(f"  admin: {linhas[0].get('email')} -> {linhas[0].get('papel')}")


def funcoes_publicadas(cliente: httpx.Client) -> list[dict]:
    resposta = cliente.get(f"{API}/projects/{REF}/functions")
    if resposta.status_code >= 400:
        raise SystemExit(f"listar funções falhou ({resposta.status_code}): {resposta.text[:300]}")
    return resposta.json() or []


def deploy(slug: str) -> None:
    if not (FUNCOES / slug / "index.ts").exists():
        raise SystemExit(f"não existe {FUNCOES / slug / 'index.ts'}")
    ambiente = {**os.environ, "SUPABASE_ACCESS_TOKEN": _token()}
    comando = ["npx", "--yes", "supabase@latest", "functions", "deploy", slug,
               "--project-ref", REF, "--yes"]
    print(f"  deploy {slug}: {' '.join(comando[:4])} …")
    saida = subprocess.run(comando, cwd=FUNCOES, env=ambiente, capture_output=True, text=True)
    if saida.returncode != 0:
        raise SystemExit(f"deploy {slug} falhou:\n{saida.stdout[-1500:]}\n{saida.stderr[-1500:]}")
    print(f"  deploy {slug}: ok")


def verificar(cliente: httpx.Client | None) -> None:
    print("produção:")
    for funcao in (funcoes_publicadas(cliente) if cliente else []):
        print(f"  função {funcao.get('slug')} (status {funcao.get('status')}, "
              f"verify_jwt {funcao.get('verify_jwt')})")
    if not cliente:
        print("  (sem token: só isso dá para listar)")
        return
    linhas = executar_sql(SUPABASE / "verificacoes.sql", cliente)
    if isinstance(linhas, list):
        for bloco in linhas:
            print(f"  {bloco}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acao", choices=["verificar", "aplicar", "admin", "deploy", "tudo"])
    parser.add_argument("--email", help="e-mail da conta que vira admin")
    parser.add_argument("--sql", default=str(SUPABASE / "admin_politicas.sql"))
    parser.add_argument("--funcao", default="delete-account")
    args = parser.parse_args()

    if args.acao == "verificar":
        sem_token = not os.getenv("SUPABASE_ACCESS_TOKEN")
        with (httpx.Client(timeout=30) if sem_token else _cliente()) as cliente:
            if sem_token:
                print("sem SUPABASE_ACCESS_TOKEN: pulando banco")
                return 0
            verificar(cliente)
        return 0

    with _cliente() as cliente:
        if args.acao == "deploy":
            deploy(args.funcao)
        elif args.acao == "aplicar":
            executar_sql(Path(args.sql), cliente)
        elif args.acao == "admin":
            if not args.email:
                raise SystemExit("Use --email para marcar o administrador.")
            papel_admin(args.email, cliente)
        else:
            if not args.email:
                raise SystemExit("Use --email para marcar o administrador.")
            print("1/4 deploy da função")
            deploy(args.funcao)
            print("2/4 papel admin")
            papel_admin(args.email, cliente)
            print("3/4 políticas de leitura")
            executar_sql(Path(args.sql), cliente)
            print("4/4 conferência")
            verificar(cliente)
    print("concluído")
    return 0


if __name__ == "__main__":
    sys.exit(main())
