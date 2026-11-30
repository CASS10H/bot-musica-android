#!/usr/bin/env python3
"""Gera ícones e capa do VYBE a partir da arte em `tools/icone-vybe.png`.

Uso:  python3 tools/gerar-icone.py            # grava em app/src/main/res e assets
      python3 tools/gerar-icone.py preview    # só imagens de conferência em /tmp
Requer Pillow (pip install pillow).

A arte é um "V" verde-água sobre preto, dentro de um cartão de cantos arredondados
(contorno fino cinza). Daí saem três derivados:

- ícone comum/redondo: a arte inteira (sem recorte, para o glifo não crescer);
- ícone adaptativo/temático: só o glifo, recortado do fundo preto pelo domínio do verde.
  O launcher mostra só 72 dos 108dp, então o glifo ocupa 40% do canvas = 60% do visível;
- capa: a arte inteira, sem alteração.
"""
from __future__ import annotations

import pathlib
import sys

from PIL import Image, ImageChops, ImageDraw

RAIZ = pathlib.Path(__file__).resolve().parent.parent
RES = RAIZ / "app/src/main/res"
ASSETS = RAIZ / "app/src/main/assets"
FONTE = RAIZ / "tools/icone-vybe.png"

FUNDO = (0, 0, 0, 255)
BRANCO = (255, 255, 255, 255)
SUPER = 4

# Proporções medidas na arte (1254x1254): cartão de 961px centrado, glifo com 62% da
# largura total e 41,5% da altura. O laço dobrado fica à direita do centro.
CARTAO = (146, 144, 1107, 1107)
CARTAO_RAIO = 0.22
LEGADO = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
ADAPTATIVO = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}


def _fonte():
    return Image.open(FONTE).convert("RGB")


def _glifo(arte):
    """Recorta o glifo do fundo preto: alfa pelo quanto o verde domina o vermelho."""
    vermelho, verde = arte.getchannel("R"), arte.getchannel("G")
    dominio = ImageChops.subtract(verde, vermelho)
    # 0 até 4 (preto/ruído), 255 a partir de 26 (verde cheio, inclusive as sombras do
    # laço, que são escuras mas continuam sendo verde); rampa no meio para a borda.
    alfa = dominio.point(lambda v: 0 if v <= 4 else min(255, round((v - 4) * 255 / 22)))
    glifo = arte.convert("RGBA")
    glifo.putalpha(alfa)
    return glifo.crop(alfa.getbbox())


def _cartao(lado, raio_rel=CARTAO_RAIO, forma="quadrado"):
    n = lado * SUPER
    mascara = Image.new("L", (n, n), 0)
    d = ImageDraw.Draw(mascara)
    if forma == "circulo":
        d.ellipse((0, 0, n - 1, n - 1), fill=255)
    else:
        d.rounded_rectangle((0, 0, n - 1, n - 1), radius=int(n * raio_rel), fill=255)
    return mascara.resize((lado, lado), Image.LANCZOS)


def _icone_legado(arte, lado):
    """A arte inteira, apenas reduzida: mantém o glifo nos 62% de largura do original.

    Recortar o cartão e escalá-lo ao ícone aumentava o glifo para 82% e parecia zoom.
    """
    return arte.convert("RGBA").resize((lado, lado), Image.LANCZOS)


def _icone_redondo(glifo, lado, largura_rel=0.55):
    quadro = Image.new("RGBA", (lado, lado), FUNDO)
    quadro.putalpha(_cartao(lado, forma="circulo"))
    return _com_glifo(quadro, glifo, largura_rel)


def _com_glifo(fundo, glifo, largura_rel):
    lado = fundo.size[0]
    escala = (lado * largura_rel) / glifo.size[0]
    alvo = glifo.resize((max(1, round(glifo.size[0] * escala)),
                         max(1, round(glifo.size[1] * escala))), Image.LANCZOS)
    fundo.alpha_composite(alvo, ((lado - alvo.size[0]) // 2, (lado - alvo.size[1]) // 2))
    return fundo


def _adaptativo(glifo, lado, largura_rel=0.40):
    return _com_glifo(Image.new("RGBA", (lado, lado), (0, 0, 0, 0)), glifo, largura_rel)


def _monocromatico(glifo, lado, largura_rel=0.40):
    preenchido = _adaptativo(glifo, lado, largura_rel)
    silhueta = Image.new("RGBA", preenchido.size, BRANCO[:3] + (0,))
    silhueta.putalpha(preenchido.getchannel("A"))
    return silhueta


def _pwa(arte, glifo):
    """Ícones da tela de início (Safari/iOS e Android)."""
    pasta = ASSETS / "bot-musica/icons"
    inteira = arte.convert("RGBA")
    saida = [
        _salvar(inteira.resize((180, 180), Image.LANCZOS), pasta, "apple-touch-icon.png"),
        _salvar(inteira.resize((192, 192), Image.LANCZOS), pasta, "icon-192.png"),
        _salvar(inteira.resize((512, 512), Image.LANCZOS), pasta, "icon-512.png"),
    ]
    # maskable: o Android recorta em círculo, então o glifo fica dentro dos 80% seguros
    redondo = Image.new("RGBA", (512, 512), FUNDO)
    saida.append(_salvar(_com_glifo(redondo, glifo, 0.45), pasta, "icon-maskable-512.png"))
    return saida


def _salvar(img, pasta, nome):
    destino = pasta / nome
    destino.parent.mkdir(parents=True, exist_ok=True)
    img.save(destino, "PNG", optimize=True)
    return destino


def main():
    arte = _fonte()
    glifo = _glifo(arte)
    gerados = []

    for densidade, lado in LEGADO.items():
        pasta = RES / f"mipmap-{densidade}"
        gerados.append(_salvar(_icone_legado(arte, lado), pasta, "ic_launcher.png"))
        gerados.append(_salvar(_icone_redondo(glifo, lado), pasta, "ic_launcher_round.png"))

    for densidade, lado in ADAPTATIVO.items():
        pasta = RES / f"mipmap-{densidade}"
        gerados.append(_salvar(_adaptativo(glifo, lado), pasta, "ic_launcher_foreground.png"))
        gerados.append(_salvar(_monocromatico(glifo, lado), pasta, "ic_launcher_monochrome.png"))

    gerados.extend(_pwa(arte, glifo))

    capa = ASSETS / "vybe-cover.png"
    capa.parent.mkdir(parents=True, exist_ok=True)
    arte.save(capa, "PNG", optimize=True)
    gerados.append(capa)

    print(f"glifo recortado: {glifo.size[0]}x{glifo.size[1]} px")
    for caminho in gerados:
        print(f"{caminho.relative_to(RAIZ)}  {caminho.stat().st_size} bytes")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "preview":
        arte = _fonte()
        glifo = _glifo(arte)
        _icone_legado(arte, 512).save("/tmp/icone-preview.png")
        _icone_redondo(glifo, 512).save("/tmp/icone-preview-round.png")
        _adaptativo(glifo, 512).save("/tmp/icone-preview-foreground.png")
        _monocromatico(glifo, 512).save("/tmp/icone-preview-mono.png")
        print("preview: /tmp/icone-preview*.png")
    else:
        main()
