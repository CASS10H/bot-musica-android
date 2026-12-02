"""Avaliador do motor (ferramentas/avaliar_recomendador.py) roda e devolve métricas.

Não é um teste de qualidade do motor: é o teste de que o arnês de avaliação continua
funcionando (sintético, sem rede) e de que as métricas ficam no intervalo esperado.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[5]        # raiz do repositório
sys.path.insert(0, str(RAIZ / "ferramentas"))

import avaliar_recomendador as av  # noqa: E402


class TestAvaliador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.faixas = av.catalogo(60, artistas=12, semente=5)
        cls.eventos = av.historico(cls.faixas, contas=6, eventos=40, semente=9)

    def test_catalogo_tem_genero_e_popularidade(self):
        self.assertEqual(len(self.faixas), 60)
        self.assertTrue(all(f["genero"] for f in self.faixas))
        self.assertAlmostEqual(sum(f["popularidade"] for f in self.faixas), 1.0, places=6)

    def test_historico_e_cronologico_e_dentro_do_periodo(self):
        agora = max(ts for lista in self.eventos.values() for ts, _ in lista)
        for lista in self.eventos.values():
            marcas = [ts for ts, _ in lista]
            self.assertEqual(marcas, sorted(marcas), "os eventos precisam estar em ordem")
            self.assertLessEqual(max(marcas), agora)
            self.assertGreater(min(marcas), agora - 31 * 86400)

    def test_separar_nao_vaza_treino_para_teste(self):
        agora = max(ts for lista in self.eventos.values() for ts, _ in lista)
        corte = agora - 7 * 86400
        treino, teste = av.separar(self.eventos[1], corte)
        self.assertTrue(all(ts < corte for ts, _ in treino))
        self.assertTrue(all(ts >= corte for ts, _ in teste))

    def test_metricas_no_intervalo(self):
        r = av.avaliar(self.faixas, self.eventos, "equilibrado", "media", dobras=1, limite=8)
        for chave in ("acerto@8", "recall@8", "cobertura", "repeticao"):
            self.assertGreaterEqual(r[chave], 0.0, chave)
            self.assertLessEqual(r[chave], 1.0, chave)
        self.assertGreater(r["artistas/lista"], 0.0)
        self.assertGreater(r["novidade"], 0.0)

    def test_descobertas_devolve_as_tres_metricas(self):
        r = av.avaliar_descobertas(self.faixas, self.eventos, "explorar", dobras=1, limite=5)
        self.assertEqual(set(r), {"faixa no holdout", "artista no holdout", "artistas novos"})
        for valor in r.values():
            self.assertGreaterEqual(valor, 0.0)

    def test_piso_do_sorteio(self):
        r = av.linha_de_azar(self.faixas, self.eventos, dobras=1, limite=5)
        self.assertIn("acerto@5", r)
        self.assertIn("recall@5", r)

    def test_tabela_tem_cabecalho_e_linhas(self):
        r = av.avaliar(self.faixas, self.eventos, "familiar", "alta", dobras=1, limite=5)
        texto = av.tabela([(("familiar", "alta"), r)])
        self.assertIn("| modo | diversidade |", texto)
        self.assertEqual(len(texto.strip().splitlines()), 3)

    def test_relatorio_markdown_e_gravado(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            destino = Path(tmp) / "sub" / "relatorio.md"
            av.principal(["--usuarios", "4", "--faixas", "40", "--eventos", "24",
                          "--dobras", "1", "--limite", "5", "--relatorio", str(destino)])
            texto = destino.read_text(encoding="utf-8")
        self.assertIn("# Avaliação do motor de recomendações", texto)
        self.assertIn("## Descobertas", texto)


if __name__ == "__main__":
    unittest.main()
