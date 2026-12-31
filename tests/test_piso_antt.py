"""Testes do piso oficial ANTT (python/piso_antt.py).

Coeficientes da Resolucao ANTT 6.097/2026 (DOU 31/12/2026),
versao vigente no projeto; SUROC 22/2026 como versao anterior. Exemplos conferidos por
calculo manual da tabela oficial e cruzados com calculadora
secundaria que reproduz a mesma portaria.
"""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
from piso_antt import (
    COEFICIENTES,
    EIXOS_TABELA,
    MAPEAMENTO_SEGMENTO_ANTT,
    TIPOS_CARGA_ANTT,
    VERSAO_CODIGO,
    calcular_piso_antt,
    eixos_da_tabela,
    obter_coeficientes,
)


class TestCoberturaTabelaOficial(unittest.TestCase):
    def test_quatro_tabelas_doze_cargas_sete_colunas(self):
        self.assertEqual(set(COEFICIENTES), {"A", "B", "C", "D"})
        for tabela in COEFICIENTES.values():
            self.assertEqual(set(tabela), set(TIPOS_CARGA_ANTT))
            for valores in tabela.values():
                self.assertEqual(len(valores), len(EIXOS_TABELA))
        # Celulas preenchidas na portaria (brancos sao combinacoes
        # nao utilizadas, nao zeros).
        preenchidas = sum(
            v is not None
            for tabela in COEFICIENTES.values()
            for valores in tabela.values()
            for v in valores
        )
        self.assertEqual(preenchidas, 272)
        self.assertEqual(VERSAO_CODIGO, "RES-6097-2026")

    def test_mapeamento_dos_doze_segmentos(self):
        self.assertEqual(len(MAPEAMENTO_SEGMENTO_ANTT), 12)
        sem_piso = {s for s, t in MAPEAMENTO_SEGMENTO_ANTT.items()
                    if t is None}
        self.assertEqual(
            sem_piso,
            {"fracionado", "ecommerce_last_mile", "frota_propria",
             "tac_agregado"},
        )


class TestExemplosConferidos(unittest.TestCase):
    def test_carga_geral_5_eixos_408_km(self):
        # 408 x 6,7515 + 665,65 = 3.420,26
        r = calcular_piso_antt(408, 5, tipo_carga_antt="carga_geral")
        self.assertEqual(r.piso_minimo_antt, Decimal("3420.26"))
        self.assertEqual(r.ccd, Decimal("6.7515"))
        self.assertEqual(r.cc, Decimal("665.65"))

    def test_carga_geral_5_eixos_620_km(self):
        # 620 x 6,7515 + 665,65 = 4.851,58
        r = calcular_piso_antt(620, 5, segmento="carga_geral")
        self.assertEqual(r.piso_minimo_antt, Decimal("4851.58"))

    def test_tabelas_b_c_d(self):
        # B, granel solido, 6 eixos, 100 km: 100 x 6,6848 + 616,48
        self.assertEqual(
            calcular_piso_antt(100, 6, tabela="B",
                               tipo_carga_antt="granel_solido")
            .piso_minimo_antt, Decimal("1284.96"))
        # C, frigorificada, 6 eixos, 100 km: 100 x 7,6111 + 278,01
        self.assertEqual(
            calcular_piso_antt(100, 6, tabela="C",
                               tipo_carga_antt="frigorificada_ou_aquecida")
            .piso_minimo_antt, Decimal("1039.12"))
        # D, perigosa carga geral, 9 eixos, 100 km:
        # 100 x 7,0310 + 316,48
        self.assertEqual(
            calcular_piso_antt(100, 9, tabela="D",
                               tipo_carga_antt="perigosa_carga_geral")
            .piso_minimo_antt, Decimal("1019.58"))

    def test_retorno_vazio_obrigatorio_conteiner(self):
        # A, conteinerizada, 6 eixos: CCD 7,4059, CC 670,15.
        # Ida 600 km + retorno obrigatorio de 600 km:
        # 600 x 7,4059 + 670,15 + 0,92 x 600 x 7,4059 = 9.201,75
        r = calcular_piso_antt(
            600, 6, segmento="conteiner",
            distancia_retorno_vazio_km=600,
            retorno_vazio_obrigatorio=True)
        self.assertEqual(r.valor_retorno_vazio, Decimal("4088.06"))
        self.assertEqual(r.piso_minimo_antt, Decimal("9201.75"))
        # Sem obrigatoriedade, a distancia de retorno nao entra.
        sem = calcular_piso_antt(
            600, 6, segmento="conteiner",
            distancia_retorno_vazio_km=600,
            retorno_vazio_obrigatorio=False)
        self.assertEqual(sem.piso_minimo_antt, Decimal("5113.69"))

    def test_combinacao_sem_coeficiente_oficial(self):
        for tabela, tipo, eixos in (
                ("A", "conteinerizada", 2),
                ("A", "granel_pressurizada", 7),
                ("B", "carga_geral", 3),
                ("D", "granel_pressurizada", 4)):
            r = calcular_piso_antt(100, eixos, tabela=tabela,
                                   tipo_carga_antt=tipo)
            self.assertIsNone(r.piso_minimo_antt, (tabela, tipo, eixos))
            self.assertEqual(r.status, "SEM_COEFICIENTE_OFICIAL")

    def test_eixos_sem_coluna_usa_inferior_ou_superior(self):
        self.assertEqual(eixos_da_tabela(8), 7)
        self.assertEqual(eixos_da_tabela(10), 9)
        self.assertEqual(eixos_da_tabela(1), 2)
        ccd, cc, eixos_tabela = obter_coeficientes(
            "A", "carga_geral", 8)
        self.assertEqual((ccd, cc, eixos_tabela),
                         (Decimal("8.1896"), Decimal("841.89"), 7))

    def test_versao_anterior_preservada_e_exemplo_antt(self):
        # Exemplo divulgado pela ANTT: carga geral, 6 eixos, 500 km
        # cai de R$ 4.439,28 (SUROC 22/2026) para R$ 4.401,39.
        novo = calcular_piso_antt(500, 6, segmento="carga_geral")
        antigo = calcular_piso_antt(500, 6, segmento="carga_geral",
                                    versao="SUROC-22-2026")
        self.assertEqual(novo.piso_minimo_antt, Decimal("4401.39"))
        self.assertEqual(antigo.piso_minimo_antt, Decimal("4439.28"))
        with self.assertRaises(ValueError):
            calcular_piso_antt(100, 6, segmento="carga_geral",
                               versao="INEXISTENTE")

    def test_segmento_sem_piso_e_validacoes(self):
        r = calcular_piso_antt(100, 6, segmento="frota_propria")
        self.assertIsNone(r.piso_minimo_antt)
        self.assertEqual(r.status, "SEM_PISO_ANTT_APLICAVEL")
        with self.assertRaises(ValueError):
            calcular_piso_antt(100, 6, tabela="E",
                               tipo_carga_antt="carga_geral")
        with self.assertRaises(ValueError):
            calcular_piso_antt(100, 6, tipo_carga_antt="aerea")
        with self.assertRaises(ValueError):
            calcular_piso_antt(0, 6, tipo_carga_antt="carga_geral")
        with self.assertRaises(ValueError):
            calcular_piso_antt(100, 6, segmento="conteiner",
                               retorno_vazio_obrigatorio=True)


if __name__ == "__main__":
    unittest.main()
