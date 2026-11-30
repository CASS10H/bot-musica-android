"""Nome de exibição do perfil.

O nome é a identidade local do usuário (chave única em `usuarios.nome`) e o que a
interface mostra. Por isso ele é normalizado antes de gravar: minúsculo, sem acento e
sem espaço, para que "João Silva" e "joaosilva" não virem duas pessoas diferentes.
"""
from __future__ import annotations

import re
import sqlite3
import unicodedata

MAX = 20
MIN = 2


class NomeInvalido(ValueError):
    """Nome vazio ou curto demais."""


class NomeEmUso(ValueError):
    """Outro perfil já usa esse nome."""


def normalizar(valor) -> str:
    # dobra acentos em ASCII ("João" -> "joao") em vez de apagar a letra
    texto = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9_.-]", "", texto.strip().lower())[:MAX]


def renomear(conn: sqlite3.Connection, uid: int, valor) -> str:
    """Grava o nome novo e devolve o nome salvo."""
    nome = normalizar(valor)
    if len(nome) < MIN:
        raise NomeInvalido(f"Escolha um nome com pelo menos {MIN} letras ou números.")
    dono = conn.execute("SELECT id FROM usuarios WHERE nome=?", (nome,)).fetchone()
    if dono and dono["id"] != uid:
        raise NomeEmUso("Esse nome já está em uso. Escolha outro.")
    conn.execute("UPDATE usuarios SET nome=? WHERE id=?", (nome, uid))
    conn.commit()
    return nome
