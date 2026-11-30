"""Migrações numeradas do SQLite, controladas por `PRAGMA user_version`.

Cada passo roda uma única vez e é idempotente: um banco criado na 1.8.5 (sem
nenhum `user_version`) e um banco novo terminam com o mesmo esquema, sem perder
usuários, biblioteca, playlists nem histórico.
"""
from __future__ import annotations

VERSAO = 3


def versao(db) -> int:
    return int(db.execute("PRAGMA user_version").fetchone()[0] or 0)


def _colunas(db, tabela) -> set[str]:
    return {linha[1] for linha in db.execute(f"PRAGMA table_info({tabela})")}


def _passo_1(db) -> None:
    """Esquema que a 1.8.5 já tinha: overlay por usuário, conta Supabase, playlists e pedidos."""
    cols = _colunas(db, "usuarios")
    for col in ("ovcfg", "ovmcfg", "supabase_uid"):
        if col not in cols:
            db.execute(f"ALTER TABLE usuarios ADD COLUMN {col} TEXT")
    plcols = _colunas(db, "playlists_local")
    for col in ("shuffle", "repeat_playlist", "repeat_track"):
        if col not in plcols:
            db.execute(f"ALTER TABLE playlists_local ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_usuarios_supabase_uid "
               "ON usuarios(supabase_uid) WHERE supabase_uid IS NOT NULL")
    db.executescript("""
CREATE TABLE IF NOT EXISTS pedidos(
  id INTEGER PRIMARY KEY AUTOINCREMENT, uid INTEGER, vid TEXT, titulo TEXT, artista TEXT,
  por TEXT, tid TEXT, quando REAL);
CREATE INDEX IF NOT EXISTS ix_pedidos_uid ON pedidos(uid, id);
""")


def _passo_2(db) -> None:
    """1.9.1: fila e faixa atual sobrevivem a fechar o app (uma linha por usuário)."""
    db.executescript("""
CREATE TABLE IF NOT EXISTS estado_player(
  uid INTEGER PRIMARY KEY,
  atual TEXT,             -- JSON do item que estava tocando
  fila TEXT,              -- JSON da lista de itens pendentes
  pos REAL NOT NULL DEFAULT 0,
  tocando INTEGER NOT NULL DEFAULT 0,
  pausado INTEGER NOT NULL DEFAULT 0,
  velocidade REAL NOT NULL DEFAULT 1,
  atualizado REAL NOT NULL DEFAULT 0);
""")


def _passo_3(db) -> None:
    """2.0: tempo de escuta por dia (uma linha por faixa ouvida até o fim)."""
    db.executescript("""
CREATE TABLE IF NOT EXISTS escuta(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid INTEGER NOT NULL,
  vid TEXT NOT NULL,
  quando REAL NOT NULL,
  segundos INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_escuta_uid_quando ON escuta(uid, quando);
""")


PASSOS = (_passo_1, _passo_2, _passo_3)


def aplicar(db, extra=None) -> int:
    """Roda só os passos pendentes e grava a versão no próprio banco.

    `extra` roda sempre (esquemas de módulos que se garantem sozinhos, como o
    recomendador); ele não muda o número da versão.
    """
    atual = versao(db)
    for numero, passo in enumerate(PASSOS[atual:], start=atual + 1):
        passo(db)
        db.execute(f"PRAGMA user_version = {int(numero)}")
        db.commit()
    if extra is not None:
        extra(db)
    db.commit()
    return versao(db)
