"""Acessibilidade do painel: rótulos, nomes acessíveis e preferência por menos animação."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

PASTA = Path(__file__).resolve().parents[2] / "assets" / "bot-musica"
HTML = (PASTA / "painel.html").read_text(encoding="utf-8")
CSS = (PASTA / "css" / "painel.css").read_text(encoding="utf-8")


def _dentro_de_label(html: str, posicao: int) -> bool:
    antes = html[:posicao]
    return antes.rfind("<label") > antes.rfind("</label>")


class AcessibilidadeTests(unittest.TestCase):
    def test_idioma_da_pagina(self):
        self.assertRegex(HTML[:400], r'<html[^>]+lang="pt-br"')

    def test_respeita_menos_animacao(self):
        self.assertIn("prefers-reduced-motion", CSS)

    def test_todo_botao_tem_nome_acessivel(self):
        sem_nome = []
        for achado in re.finditer(r"<button\b[^>]*>(.*?)</button>", HTML, re.S):
            inteiro = achado.group(0)
            texto = re.sub(r"<[^>]+>", "", achado.group(1)).strip()
            if texto:
                continue
            if any(m in inteiro for m in ('aria-label', 'aria-labelledby', 'title=')):
                continue
            sem_nome.append(inteiro[:100])
        self.assertEqual(sem_nome, [])

    def test_todo_campo_tem_rotulo(self):
        rotulados = set(re.findall(r'<label[^>]*for="([^"]+)"', HTML))
        sem_rotulo = []
        for achado in re.finditer(r"<(input|select|textarea)\b([^>]*)>", HTML):
            attrs = achado.group(2)
            if 'type="hidden"' in attrs:
                continue
            if 'aria-label' in attrs or 'aria-labelledby' in attrs:
                continue
            ident = re.search(r'id="([^"]+)"', attrs)
            if ident and ident.group(1) in rotulados:
                continue
            if _dentro_de_label(HTML, achado.start()):
                continue
            sem_rotulo.append((achado.group(1) + attrs)[:100])
        self.assertEqual(sem_rotulo, [])

    def test_avisos_usam_aria_live(self):
        for ident in ("toasts", "conexao-aviso", "offline-resumo", "remoto-status"):
            trecho = re.search(r'<[^>]*id="%s"[^>]*>' % ident, HTML)
            self.assertIsNotNone(trecho, ident)
            self.assertIn("aria-live", trecho.group(0), ident)


if __name__ == "__main__":
    unittest.main()
