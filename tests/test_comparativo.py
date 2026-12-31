import json
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from comparativo import (comparativo_periodo, comparativo_segmentos,
                         diferenca_para_meta_pp, meses_comparaveis,
                         semaforo_variacao, semaforo_vs_meta,
                         variacao_pp)

RAIZ = os.path.join(os.path.dirname(__file__), "..")
with open(os.path.join(RAIZ, "docs", "dados.json"),
          encoding="utf-8") as arquivo:
    DADOS = json.load(arquivo)


class TestVariacaoPP(unittest.TestCase):
    def test_diferenca_em_pontos_percentuais(self):
        self.assertEqual(variacao_pp("84.4", "81.58"),
                         Decimal("2.82"))
        self.assertEqual(variacao_pp(80, 85), Decimal("-5.00"))

    def test_sem_dados_nao_inventa_numero(self):
        self.assertIsNone(variacao_pp(None, 80))
        self.assertIsNone(variacao_pp(80, None))
        self.assertIsNone(diferenca_para_meta_pp(None, 92))


class TestSemaforoVsMeta(unittest.TestCase):
    def test_na_meta_ou_acima_e_verde(self):
        self.assertEqual(semaforo_vs_meta(92, 92), "verde")
        self.assertEqual(semaforo_vs_meta("95.5", 92), "verde")

    def test_ate_5pp_abaixo_e_amarelo_com_borda_incluida(self):
        self.assertEqual(semaforo_vs_meta("91.99", 92), "amarelo")
        self.assertEqual(semaforo_vs_meta(87, 92), "amarelo")

    def test_mais_de_5pp_abaixo_e_vermelho(self):
        self.assertEqual(semaforo_vs_meta("86.99", 92), "vermelho")

    def test_sem_realizado_sem_semaforo(self):
        self.assertIsNone(semaforo_vs_meta(None, 92))


class TestSemaforoVariacao(unittest.TestCase):
    def test_melhorou_ou_manteve_e_verde(self):
        self.assertEqual(semaforo_variacao(85, 85), "verde")
        self.assertEqual(semaforo_variacao(86, 85), "verde")

    def test_queda_de_ate_2pp_e_amarelo_com_borda_incluida(self):
        self.assertEqual(semaforo_variacao("84.99", 85), "amarelo")
        self.assertEqual(semaforo_variacao(83, 85), "amarelo")

    def test_queda_maior_que_2pp_e_vermelho(self):
        self.assertEqual(semaforo_variacao("82.99", 85), "vermelho")

    def test_menor_melhor_inverte_o_sinal(self):
        # Custo/km caindo e melhora; subindo mais de 2 e piora.
        self.assertEqual(
            semaforo_variacao("8.12", "8.58", maior_melhor=False),
            "verde")
        self.assertEqual(
            semaforo_variacao("11.00", "8.50", maior_melhor=False),
            "vermelho")

    def test_sem_dados_sem_semaforo(self):
        self.assertIsNone(semaforo_variacao(None, 85))

    def test_tolerancia_zero_sem_faixa_amarela(self):
        # Custo/km em R$/km: qualquer piora e vermelho.
        self.assertEqual(
            semaforo_variacao("8.60", "8.58", maior_melhor=False,
                              tolerancia_pp=0), "vermelho")
        self.assertEqual(
            semaforo_variacao("8.58", "8.58", maior_melhor=False,
                              tolerancia_pp=0), "verde")


class TestComparativoPeriodoSeed(unittest.TestCase):
    """Sobre o seed ficticio exportado em docs/dados.json."""

    def setUp(self):
        self.resultado = comparativo_periodo(
            DADOS["resumo_periodo"],
            [("otif_percentual", True), ("otd_percentual", True),
             ("margem_media_pct", True),
             ("custo_por_km_medio", False, 0)])
        self.linhas = {l["campo"]: l
                       for l in self.resultado["linhas"]}

    def test_mes_atual_e_o_ultimo_mes_comparavel(self):
        # nov/2026 tem so os 4 cenarios de validacao e fica fora.
        self.assertEqual(self.resultado["mes_atual"], "2026-10-01")
        self.assertEqual(self.resultado["mes_anterior"],
                         "2026-09-01")
        self.assertEqual(self.resultado["meses_excluidos"],
                         ["2026-11-01"])

    def test_variacoes_e_semaforos_do_seed(self):
        otif = self.linhas["otif_percentual"]
        self.assertEqual(otif["variacao_pp"], Decimal("2.82"))
        self.assertEqual(otif["semaforo"], "verde")
        otd = self.linhas["otd_percentual"]
        self.assertEqual(otd["variacao_pp"], Decimal("-0.32"))
        self.assertEqual(otd["semaforo"], "amarelo")
        margem = self.linhas["margem_media_pct"]
        self.assertEqual(margem["variacao_pp"], Decimal("-0.68"))
        self.assertEqual(margem["semaforo"], "amarelo")
        custo = self.linhas["custo_por_km_medio"]
        self.assertEqual(custo["variacao_pp"], Decimal("-0.46"))
        self.assertEqual(custo["semaforo"], "verde")

    def test_sem_dois_meses_comparaveis_nao_inventa(self):
        resultado = comparativo_periodo(
            [{"mes": "2026-11-01", "viagens_entregues": 4,
              "otif_percentual": 50.0}],
            [("otif_percentual", True)])
        self.assertIsNone(resultado["mes_atual"])
        self.assertEqual(resultado["linhas"], [])

    def test_minimo_de_entregas_e_parametro(self):
        meses = meses_comparaveis(DADOS["resumo_periodo"],
                                  min_entregas=4)
        self.assertEqual(meses[-1]["mes"], "2026-11-01")


class TestComparativoSegmentosSeed(unittest.TestCase):
    def setUp(self):
        self.resultado = comparativo_segmentos(
            DADOS["segmento_mes"], DADOS["segmentos"])
        self.linhas = {l["codigo_segmento"]: l
                       for l in self.resultado["linhas"]}

    def test_mesmos_meses_do_comparativo_geral(self):
        self.assertEqual(self.resultado["mes_atual"], "2026-10-01")
        self.assertEqual(self.resultado["mes_anterior"],
                         "2026-09-01")
        self.assertEqual(len(self.resultado["linhas"]), 12)

    def test_carga_geral_piorou_e_esta_longe_da_meta(self):
        linha = self.linhas["carga_geral"]
        self.assertEqual(linha["otif_percentual_variacao_pp"],
                         Decimal("-4.76"))
        self.assertEqual(linha["otif_percentual_semaforo"],
                         "vermelho")
        self.assertEqual(linha["otif_vs_meta_pp"],
                         Decimal("-11.05"))
        self.assertEqual(linha["otif_semaforo_meta"], "vermelho")

    def test_tac_melhorou_e_superou_a_meta(self):
        linha = self.linhas["tac_agregado"]
        self.assertEqual(linha["otif_percentual_variacao_pp"],
                         Decimal("28.57"))
        self.assertEqual(linha["otif_percentual_semaforo"], "verde")
        self.assertEqual(linha["otif_vs_meta_pp"], Decimal("8.00"))
        self.assertEqual(linha["otif_semaforo_meta"], "verde")

    def test_segmento_sem_mes_entra_sem_numero_inventado(self):
        segmento_mes = [l for l in DADOS["segmento_mes"]
                        if not (l["codigo_segmento"] == "mudancas"
                                and l["mes"] == "2026-10-01")]
        resultado = comparativo_segmentos(segmento_mes,
                                          DADOS["segmentos"])
        linha = {l["codigo_segmento"]: l
                 for l in resultado["linhas"]}["mudancas"]
        self.assertIsNone(linha["otif_percentual_atual"])
        self.assertIsNone(linha["otif_percentual_variacao_pp"])
        self.assertIsNone(linha["otif_semaforo_meta"])


if __name__ == "__main__":
    unittest.main()
