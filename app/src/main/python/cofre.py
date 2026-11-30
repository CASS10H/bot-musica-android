"""Cofre dos áudios baixados no aplicativo.

O arquivo é gravado pelo lado Android em AES-256/CTR com uma chave que só existe no
Android Keystore (alias `vybe_cofre_v1`, presa ao aparelho e ao app). Este módulo decifra
na hora de servir `/audio/{id}`, sem nunca gravar áudio em claro.

Layout do IV: `nonce(8 bytes) || contador(8 bytes, começa em zero)`. Como o contador é o
sufixo, começar a ler no meio do arquivo é só somar o bloco ao contador — é o que mantém
`Range`/seek do player funcionando sem decifrar tudo antes.

No PC (sem Android) o cofre fica indisponível: nada é cifrado e nada precisa ser decifrado.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

ALIAS = "vybe_cofre_v1"
MARCA = "aes-ctr-v1"
EXTENSAO = ".enc"
BLOCO = 16
PEDACO = 64 * 1024


class CofreIndisponivel(RuntimeError):
    pass


def _jclasses():
    from java import jclass   # só existe no Android (Chaquopy)
    return (jclass("javax.crypto.Cipher"),
            jclass("javax.crypto.spec.IvParameterSpec"),
            jclass("java.security.KeyStore"))


_disponivel = None


def disponivel():
    """Verdadeiro somente no Android, com a ponte Java do Chaquopy ativa."""
    global _disponivel
    if _disponivel is None:
        try:
            _jclasses()
            _disponivel = True
        except Exception:
            _disponivel = False
    return _disponivel


def iv_deslocado(iv, bloco):
    """Devolve o IV com o contador somado de `bloco` blocos (o nonce não muda)."""
    if bloco < 0:
        raise ValueError("bloco inválido")
    if not bloco:
        return iv
    contador = int.from_bytes(iv[8:], "big") + int(bloco)
    if contador >= 1 << 64:
        raise ValueError("deslocamento além do tamanho do arquivo")
    return iv[:8] + contador.to_bytes(8, "big")


def faixa(cabecalho, total):
    """Interpreta `Range: bytes=...` e devolve (inicio, fim_inclusivo) ou None.

    Aceita `bytes=0-`, `bytes=N-`, `bytes=N-M` e `bytes=-N` (últimos N bytes).
    Pedidos múltiplos ou malformados devolvem None, e a resposta é o arquivo inteiro.
    """
    if not cabecalho or total <= 0:
        return None
    texto = str(cabecalho).strip().lower()
    if not texto.startswith("bytes=") or "," in texto:
        return None
    trecho = texto[len("bytes="):].strip()
    if "-" not in trecho:
        return None
    ini, fim = trecho.split("-", 1)
    try:
        if not ini:
            if not fim:
                return None
            ultimos = max(0, int(fim))
            if not ultimos:
                return None
            inicio = max(0, total - ultimos)
            return inicio, total - 1
        inicio = int(ini)
        if inicio < 0 or inicio >= total:
            return None
        limite = total - 1 if not fim else min(int(fim), total - 1)
        if limite < inicio:
            return None
        return inicio, limite
    except ValueError:
        return None


def _chave():
    _Cipher, _Iv, KeyStore = _jclasses()
    ks = KeyStore.getInstance("AndroidKeyStore")
    ks.load(None)
    chave = ks.getKey(ALIAS, None)
    if chave is None:
        raise CofreIndisponivel("chave do cofre ausente; abra o VYBE para recriá-la")
    return chave


def _decifrador(iv, bloco):
    """Cipher AES/CTR posicionado no bloco pedido do arquivo."""
    Cipher, IvParameterSpec, _Ks = _jclasses()
    cifra = Cipher.getInstance("AES/CTR/NoPadding")
    cifra.init(Cipher.DECRYPT_MODE, _chave(), IvParameterSpec(iv_deslocado(iv, bloco)))
    return cifra


def _bytes(valor):
    if valor is None:
        return b""
    return valor.tobytes() if hasattr(valor, "tobytes") else bytes(valor)


def ler(caminho, iv_b64, inicio=0, quantidade=None, pedaco=PEDACO):
    """Gera o áudio em claro de `caminho` a partir de `inicio`, sem carregar tudo na RAM."""
    caminho = Path(caminho)
    total = caminho.stat().st_size
    if total <= 0:
        return
    inicio = max(0, min(int(inicio or 0), total))
    resta = total - inicio if quantidade is None else max(0, min(int(quantidade), total - inicio))
    if not resta:
        return
    if not disponivel():
        raise CofreIndisponivel("cofre disponível apenas no aplicativo Android")
    try:
        iv = base64.b64decode(str(iv_b64 or ""), validate=True)
    except Exception as exc:
        raise ValueError("IV do áudio protegido inválido") from exc
    if len(iv) != BLOCO:
        raise ValueError("IV do áudio protegido inválido")
    bloco, descarte = divmod(inicio, BLOCO)
    cifra = _decifrador(iv, bloco)
    with caminho.open("rb") as arq:
        arq.seek(bloco * BLOCO)
        restante = descarte + resta
        while restante > 0:
            dados = arq.read(min(pedaco, restante))
            if not dados:
                return
            restante -= len(dados)
            saida = _bytes(cifra.update(dados))
            if descarte:
                saida = saida[descarte:]
                descarte = 0
            if saida:
                yield saida[:resta] if len(saida) > resta else saida


def _novo_iv():
    return os.urandom(8) + b"\x00" * 8


def cifrar_arquivo(origem, destino=None):
    """Cifra um arquivo em claro (migração) e devolve o IV em Base64."""
    if not disponivel():
        raise CofreIndisponivel("cofre disponível apenas no aplicativo Android")
    Cipher, IvParameterSpec, _Ks = _jclasses()
    origem, destino = Path(origem), Path(destino or (str(origem) + EXTENSAO))
    iv = _novo_iv()
    cifra = Cipher.getInstance("AES/CTR/NoPadding")
    cifra.init(Cipher.ENCRYPT_MODE, _chave(), IvParameterSpec(iv))
    try:
        with origem.open("rb") as entrada, destino.open("wb") as saida:
            while True:
                dados = entrada.read(PEDACO)
                if not dados:
                    break
                saida.write(_bytes(cifra.update(dados)))
            saida.write(_bytes(cifra.doFinal()))
            saida.flush()
            os.fsync(saida.fileno())
    except Exception:
        try:
            destino.unlink()
        except OSError:
            pass
        raise
    return base64.b64encode(iv).decode("ascii")


def _gravar_meta(meta, dados):
    tmp = meta.with_name(meta.name + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, meta)


def migrar(pasta):
    """Cifra os downloads salvos por versões anteriores (arquivos em claro).

    Também conserta metadados apontando para um `.enc` que já existe. Devolve quantos
    downloads foram convertidos.
    """
    if not disponivel():
        return 0
    pasta = Path(pasta)
    if not pasta.is_dir():
        return 0
    convertidos = 0
    for meta in sorted(pasta.glob("*.json")):
        try:
            dados = json.loads(meta.read_text(encoding="utf-8"))
            nome = str(dados.get("arquivo") or "")
            if not nome or Path(nome).name != nome:
                continue
            if dados.get("cifrado") == MARCA and dados.get("iv"):
                continue
            atual = pasta / nome
            if not atual.is_file() or atual.stat().st_size <= 0:
                continue
            if atual.suffix == EXTENSAO:
                continue   # marcado como cifrado, mas sem os metadados: não dá para decifrar
            destino = atual.with_name(atual.name + EXTENSAO)
            iv = cifrar_arquivo(atual, destino)
            dados.update({"arquivo": destino.name, "cifrado": MARCA, "iv": iv})
            _gravar_meta(meta, dados)
            try:
                atual.unlink()
            except OSError:
                pass
            convertidos += 1
        except Exception as exc:
            print(f"(cofre) falha ao proteger {meta.name}: {str(exc)[:120]}")
    return convertidos
