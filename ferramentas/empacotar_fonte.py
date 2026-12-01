"""Monta o `VYBE-<versao>-fonte.zip` de um release só com o código do app.

As anotações (`*.md`: README, ALTERACOES, ETAPA-*, AGENTS...) ficam no
repositório, mas não vão para o pacote de fontes publicado no release.

Uso:
    python ferramentas/empacotar_fonte.py --versao 1.0.1 --ref HEAD \
        --saida /workspace/public/APKs/VYBE-1.0.1-fonte.zip
"""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
IGNORAR = (".md", ".MD")


def arquivos(ref: str) -> list[tuple[str, bytes, int]]:
    """Conteúdo do ref no git, sem as anotações."""
    tar = subprocess.run(["git", "-C", str(RAIZ), "archive", "--format=tar", ref],
                         check=True, capture_output=True).stdout
    itens = []
    with tarfile.open(fileobj=io.BytesIO(tar)) as pacote:
        for membro in pacote.getmembers():
            if not membro.isfile() or membro.name.endswith(IGNORAR):
                continue
            itens.append((membro.name, pacote.extractfile(membro).read(), membro.mode))
    return itens


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--versao", required=True)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--saida", required=True)
    args = parser.parse_args()

    destino = Path(args.saida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    itens = arquivos(args.ref)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zipado:
        zipado.writestr(f"VYBE-{args.versao}/", b"")
        for nome, dados, modo in itens:
            info = zipfile.ZipInfo(f"VYBE-{args.versao}/{nome}")
            info.external_attr = (modo & 0o777) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zipado.writestr(info, dados)
    print(f"{destino} ({len(itens)} arquivos, {destino.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
