"""Migrações numeradas do SQLite, controladas por `PRAGMA user_version`.

Cada passo roda uma única vez e é idempotente: um banco criado na 1.8.5 (sem
nenhum `user_version`) e um banco novo terminam com o mesmo esquema, sem perder
usuários, biblioteca, playlists nem histórico.
"""
from __future__ import annotations

VERSAO = 4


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


def _passo_4(db) -> None:
    """1.0.2: memória do recomendador v2 (metadados, preferências, bans, impressões e cache).

    Metadados são públicos (Deezer) e ficam sem `uid`; o resto é por conta. Nada aqui é
    obrigatório para recomendar: o motor cai em heurística quando a tabela está vazia.
    """
    db.executescript("""
CREATE TABLE IF NOT EXISTS faixas_meta(
  vid TEXT PRIMARY KEY,
  album TEXT,
  ano INTEGER,
  popularidade INTEGER NOT NULL DEFAULT 0,
  atualizado REAL NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS artistas_meta(
  artista_norm TEXT PRIMARY KEY,
  artista_id TEXT,
  genero TEXT,
  genero_id TEXT,
  atualizado REAL NOT NULL DEFAULT 0);

CREATE TABLE IF NOT EXISTS preferencias_reco(
  uid INTEGER NOT NULL,
  chave TEXT NOT NULL,
  valor TEXT,
  ts REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(uid, chave));

CREATE TABLE IF NOT EXISTS artistas_banidos(
  uid INTEGER NOT NULL,
  artista_norm TEXT NOT NULL,
  ts REAL NOT NULL DEFAULT 0,
  PRIMARY KEY(uid, artista_norm));

CREATE TABLE IF NOT EXISTS impressoes_reco(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid INTEGER NOT NULL,
  vid TEXT NOT NULL,
  superficie TEXT,
  ts REAL NOT NULL,
  clique INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_impressoes_uid_ts ON impressoes_reco(uid, ts);
CREATE INDEX IF NOT EXISTS ix_impressoes_vid_ts ON impressoes_reco(vid, ts);

CREATE TABLE IF NOT EXISTS resolucoes_catalogo(
  chave TEXT PRIMARY KEY,
  youtube_id TEXT,
  titulo TEXT,
  artista TEXT,
  duracao INTEGER NOT NULL DEFAULT 0,
  status TEXT,
  ts REAL NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS ix_resolucoes_ts ON resolucoes_catalogo(ts);
""")


PASSOS = (_passo_1, _passo_2, _passo_3, _passo_4)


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
