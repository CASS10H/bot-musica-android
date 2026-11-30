"""Gera o zip do código do VYBE para entrega ou para abrir em outra conversa.

Nunca inclui segredos: `.chaves/` (keystore de assinatura), `local.properties`,
`*.jks`, `*.keystore` e saídas de build. Sem `--so-codigo` leva o projeto todo;
com a opção, deixa de fora docs e imagens de relatório.
"""
from __future__ import annotations

import argparse
import pathlib
import zipfile


RAIZ = pathlib.Path(__file__).resolve().parents[1]
DIRETORIOS_IGNORADOS = ("/build/", "/.gradle/", "/__pycache__/", "/.idea/",
                        "/.agent_tmp/", "/pc/build/", "/pc/dist/", "/.chaves/")
SUFIXOS_IGNORADOS = {".pyc", ".apk", ".aab", ".zip", ".jks", ".keystore"}
ARQUIVOS_IGNORADOS = {"local.properties", "keystore.properties"}


def _incluir(caminho: pathlib.Path, so_codigo: bool) -> bool:
    texto = caminho.as_posix()
    if any(ignorado in texto for ignorado in DIRETORIOS_IGNORADOS):
        return False
    if caminho.name in ARQUIVOS_IGNORADOS:
        return False
    if caminho.suffix in SUFIXOS_IGNORADOS and "gradle/wrapper" not in texto:
        return False
    if so_codigo:
        relativo = caminho.relative_to(RAIZ).as_posix()
        if relativo.startswith("docs/") or relativo.startswith("ETAPA-"):
            return False
    return True


def empacotar(destino: pathlib.Path, so_codigo: bool = False) -> tuple[int, int]:
    arquivos = sorted(a for a in RAIZ.rglob("*") if a.is_file() and _incluir(a, so_codigo))
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for arquivo in arquivos:
            z.write(arquivo, arquivo.relative_to(RAIZ).as_posix())
    return len(arquivos), destino.stat().st_size


def main() -> None:
    parser = argparse.ArgumentParser(description="Empacota o código do VYBE.")
    parser.add_argument("destino", type=pathlib.Path)
    parser.add_argument("--so-codigo", action="store_true")
    args = parser.parse_args()
    total, tamanho = empacotar(args.destino, args.so_codigo)
    print(f"{args.destino.name}: {total} arquivos, {tamanho / 1024 / 1024:.2f} MB")


if __name__ == "__main__":
    main()
