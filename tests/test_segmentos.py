"""Testes da dimensao de segmento (python/precificacao_frete.py).

Cobrem: parametros por segmento, unidades diferentes (kg/m3/litros/
unidades), pedagio por eixo, tarifa minima do segmento e comparacao
com o piso minimo oficial da ANTT.
"""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
from precificacao_frete import (
    SEGMENTOS,
    PrecificacaoFreteRodoviario,
    calcular_pedagio_por_eixo,
    parametros_segmento,
)

SEGMENTOS_ESPERADOS = {
    "carga_geral", "fracionado", "granel_solido", "granel_liquido",
    "refrigerado", "conteiner", "carga_perigosa", "veiculos_cegonha",
    "mudancas", "ecommerce_last_mile", "frota_propria", "tac_agregado",
}


def motor(**kw):
    base = dict(
        distancia_km=500,
        peso_real_kg=20000,
        cubagem_m3=60,
        valor_mercadoria=100000,
        custo_fixo_viagem=1500,
        custo_variavel_km="4.00",
    )
    base.update(kw)
    return PrecificacaoFreteRodoviario(**base)


class TestCatalogoSegmentos(unittest.TestCase):
    def test_todos_os_segmentos_presentes(self):
        self.assertEqual(set(SEGMENTOS), SEGMENTOS_ESPERADOS)

    def test_unidades_predominantes(self):
        self.assertEqual(SEGMENTOS["granel_liquido"].unidade_predominante,
                         "litros")
        self.assertEqual(SEGMENTOS["mudancas"].unidade_predominante, "m3")
        self.assertEqual(SEGMENTOS["veiculos_cegonha"].unidade_predominante,
                         "unidades")
        self.assertEqual(SEGMENTOS["carga_geral"].unidade_predominante, "kg")

    def test_segmento_desconhecido(self):
        with self.assertRaises(ValueError):
            parametros_segmento("aereo")
        with self.assertRaises(ValueError):
            motor(segmento="ferroviario")


class TestParametrosPorSegmento(unittest.TestCase):
    def test_segmento_aplica_fator_margem_e_aliquotas(self):
        m = motor(segmento="refrigerado")
        self.assertEqual(m.fator_cubagem, Decimal("250"))
        self.assertEqual(m.margem_minima_pct, Decimal("18"))
        self.assertEqual(m.aliquota_ad_valorem, Decimal("0.0045"))
        self.assertEqual(m.aliquota_gris, Decimal("0.0025"))

    def test_parametro_explicito_vence_segmento(self):
        m = motor(segmento="refrigerado", margem_minima_pct=5,
                  fator_cubagem=300)
        self.assertEqual(m.margem_minima_pct, Decimal("5"))
        self.assertEqual(m.fator_cubagem, Decimal("300"))

    def test_sem_segmento_mantem_padrao_historico(self):
        m = motor()
        self.assertEqual(m.segmento, "carga_geral")
        self.assertEqual(m.fator_cubagem, Decimal("300"))
        self.assertEqual(m.margem_minima_pct, Decimal("15"))
        # Sem segmento explicito, tarifa minima nao e imposta:
        r = m.calcular_preco_sugerido(tarifa_por_ton_km="0.01", pedagio=0)
        self.assertEqual(r.tarifa_aplicada_por_ton_km, Decimal("0.01"))
        self.assertFalse(r.tarifa_minima_aplicada)

    def test_tarifa_minima_do_segmento(self):
        # carga_geral: tarifa minima ilustrativa de R$ 0,12/ton-km
        r = motor(segmento="carga_geral").calcular_preco_sugerido(
            tarifa_por_ton_km="0.05", pedagio=0
        )
        self.assertEqual(r.tarifa_aplicada_por_ton_km, Decimal("0.12"))
        self.assertTrue(r.tarifa_minima_aplicada)

    def test_margem_minima_do_segmento_trava(self):
        # Receita liquida 100, custo 85: margem 15% aprova em carga
        # geral (min. 15%) e bloqueia em carga perigosa (min. 20%).
        base = dict(distancia_km=100, peso_real_kg=1000, cubagem_m3=0,
                    valor_mercadoria=0, custo_fixo_viagem=85,
                    custo_variavel_km=0)
        geral = PrecificacaoFreteRodoviario(
            segmento="carga_geral", **base
        ).calcular_preco_sugerido(tarifa_por_ton_km=1, pedagio=0)
        perigosa = PrecificacaoFreteRodoviario(
            segmento="carga_perigosa", **base
        ).calcular_preco_sugerido(tarifa_por_ton_km=1, pedagio=0)
        self.assertEqual(geral.status_comercial, "APROVADO")
        self.assertEqual(perigosa.status_comercial, "BLOQUEADO")
        self.assertEqual(perigosa.margem_minima_percentual, Decimal("20"))


class TestUnidadesDiferentes(unittest.TestCase):
    def test_litros_granel_liquido(self):
        m = motor(segmento="granel_liquido", quantidade=30000,
                  peso_real_kg=25500, cubagem_m3=30, eixos=6)
        self.assertEqual(m.unidade_medida, "litros")
        self.assertEqual(m.calcular_quantidade_taxavel(), Decimal("30000"))
        r = m.calcular_preco_sugerido(tarifa_por_unidade_km="0.0004",
                                      pedagio=0)
        # 30.000 litros x 500 km x 0,0004 = 6.000,00
        self.assertEqual(r.frete_peso, Decimal("6000.00"))
        self.assertEqual(r.quantidade_taxavel, Decimal("30000"))

    def test_litros_derivados_da_cubagem(self):
        m = motor(segmento="granel_liquido", cubagem_m3=28)
        self.assertEqual(m.calcular_quantidade_taxavel(), Decimal("28000"))

    def test_m3_mudancas(self):
        m = motor(segmento="mudancas", quantidade=40, peso_real_kg=6000,
                  cubagem_m3=40)
        self.assertEqual(m.calcular_quantidade_taxavel(), Decimal("40"))
        r = m.calcular_preco_sugerido(tarifa_por_unidade_km="0.50",
                                      pedagio=0)
        # 40 m3 x 500 km x 0,50 = 10.000,00
        self.assertEqual(r.frete_peso, Decimal("10000.00"))

    def test_m3_peso_convertido_pode_vencer(self):
        # fator mudancas 200 kg/m3: 12.000 kg equivalem a 60 m3 > 40 m3
        m = motor(segmento="mudancas", quantidade=40, peso_real_kg=12000,
                  cubagem_m3=40)
        self.assertEqual(m.calcular_quantidade_taxavel(), Decimal("60"))

    def test_unidades_cegonha_e_conteiner(self):
        cegonha = motor(segmento="veiculos_cegonha", quantidade=9,
                        peso_real_kg=13500, cubagem_m3=90)
        r = cegonha.calcular_preco_sugerido(tarifa_por_unidade_km="1.20",
                                            pedagio=0)
        # 9 veiculos x 500 km x 1,20 = 5.400,00
        self.assertEqual(r.frete_peso, Decimal("5400.00"))
        conteiner = motor(segmento="conteiner", quantidade=2,
                          peso_real_kg=40000, cubagem_m3=120)
        self.assertEqual(conteiner.calcular_quantidade_taxavel(),
                         Decimal("2"))

    def test_unidades_sem_quantidade_falha(self):
        with self.assertRaises(ValueError):
            motor(segmento="conteiner", quantidade=None)

    def test_unidade_invalida_e_quantidade_invalida(self):
        with self.assertRaises(ValueError):
            motor(unidade_medida="paletes")
        with self.assertRaises(ValueError):
            motor(segmento="conteiner", quantidade=0)
        with self.assertRaises(ValueError):
            motor(segmento="conteiner", quantidade=-1)


class TestPedagioPorEixo(unittest.TestCase):
    def test_calculo_direto(self):
        # 28,33 x 6 eixos x 5 pracas = 849,90
        self.assertEqual(calcular_pedagio_por_eixo("28.33", 6, 5),
                         Decimal("849.90"))
        self.assertEqual(calcular_pedagio_por_eixo("10", 2),
                         Decimal("20.00"))

    def test_na_cotacao_e_repasse(self):
        m = motor(segmento="carga_geral", eixos=6)
        r = m.calcular_preco_sugerido(tarifa_por_ton_km="0.35",
                                      pedagio_por_eixo="20",
                                      pracas_pedagio=4)
        self.assertEqual(r.pedagio, Decimal("480.00"))  # 20 x 6 x 4
        self.assertEqual(r.eixos, 6)
        self.assertEqual(r.pracas_pedagio, 4)
        # Repasse: pedagio nao entra na receita liquida nem na margem
        sem = m.calcular_preco_sugerido(tarifa_por_ton_km="0.35", pedagio=0)
        self.assertEqual(r.margem_contribuicao_percentual,
                         sem.margem_contribuicao_percentual)
        self.assertEqual(r.lucro_bruto, sem.lucro_bruto)

    def test_conflitos_e_validacoes(self):
        m = motor(eixos=6)
        with self.assertRaises(ValueError):  # fechado + por eixo
            m.calcular_preco_sugerido(tarifa_por_ton_km="0.35", pedagio=100,
                                      pedagio_por_eixo="20")
        with self.assertRaises(ValueError):  # por eixo sem eixos
            motor().calcular_preco_sugerido(tarifa_por_ton_km="0.35",
                                            pedagio_por_eixo="20")
        with self.assertRaises((TypeError, ValueError)):
            calcular_pedagio_por_eixo("10", 0)
        with self.assertRaises((TypeError, ValueError)):
            calcular_pedagio_por_eixo("10", 6, 0)
        with self.assertRaises(ValueError):
            calcular_pedagio_por_eixo("-1", 6)
        with self.assertRaises((TypeError, ValueError)):
            motor(eixos=13)


class TestPisoANTT(unittest.TestCase):
    def test_formula_oficial_carga_geral_6_eixos(self):
        # Tabela A, carga geral, 6 eixos: CCD 7,5347 e CC 671,93.
        # 950 x 7,5347 + 671,93 = 7.829,90 (Portaria SUROC 22/2026).
        m = motor(segmento="carga_geral", eixos=6, distancia_km=950,
                  peso_real_kg=18000, cubagem_m3=85,
                  valor_mercadoria=350000)
        acima = m.calcular_preco_sugerido(tarifa_por_ton_km="0.35",
                                          pedagio=0)
        self.assertEqual(acima.piso_minimo_antt, Decimal("7829.90"))
        self.assertEqual(acima.ccd_antt, Decimal("7.5347"))
        self.assertEqual(acima.cc_antt, Decimal("671.93"))
        self.assertEqual(acima.status_piso, "ACIMA_DO_PISO_ANTT")
        self.assertGreater(acima.percentual_sobre_piso, Decimal("100"))
        self.assertEqual(acima.diferenca_para_piso,
                         acima.receita_liquida_repasses - Decimal("7829.90"))
        abaixo = m.calcular_preco_sugerido(tarifa_por_ton_km="0.12",
                                           pedagio=0)
        self.assertEqual(abaixo.status_piso, "ABAIXO_DO_PISO_ANTT")
        self.assertLess(abaixo.diferenca_para_piso, Decimal("0"))

    def test_tabela_e_tipo_sobrescreviveis(self):
        m = motor(segmento="carga_geral", eixos=6, distancia_km=100)
        r = m.calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=0,
            tabela_piso_antt="C", tipo_carga_antt="neogranel",
        )
        # Tabela C, neogranel, 6 eixos: 100 x 6,4924 + 231,17
        self.assertEqual(r.piso_minimo_antt, Decimal("880.41"))
        self.assertEqual(r.tabela_piso_antt, "C")
        self.assertEqual(r.tipo_carga_antt, "neogranel")

    def test_segmento_fora_da_pnpm_sem_piso_automatico(self):
        for segmento in ("fracionado", "ecommerce_last_mile",
                         "frota_propria", "tac_agregado"):
            kw = dict(segmento=segmento, eixos=6)
            if segmento == "ecommerce_last_mile":
                kw["quantidade"] = 100
            r = motor(**kw).calcular_preco_sugerido(
                tarifa_por_ton_km="0.35",
                tarifa_por_unidade_km=None, pedagio=0) \
                if segmento != "ecommerce_last_mile" else \
                motor(**kw).calcular_preco_sugerido(
                    tarifa_por_unidade_km="0.02", pedagio=0)
            self.assertIsNone(r.piso_minimo_antt, segmento)
            self.assertEqual(r.status_piso, "SEM_PISO_ANTT_APLICAVEL",
                             segmento)

    def test_sem_eixos_sem_piso(self):
        r = motor(segmento="carga_geral").calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=0
        )
        self.assertIsNone(r.piso_minimo_antt)
        self.assertEqual(r.status_piso, "SEM_EIXOS_PARA_PISO")

    def test_comparacao_pode_ser_desligada(self):
        r = motor(segmento="carga_geral", eixos=6).calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=0,
            comparar_piso_antt=False,
        )
        self.assertIsNone(r.piso_minimo_antt)
        self.assertEqual(r.status_piso, "COMPARACAO_PISO_DESLIGADA")

if __name__ == "__main__":
    unittest.main()
