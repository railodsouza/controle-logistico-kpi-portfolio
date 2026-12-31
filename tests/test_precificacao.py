"""Testes do motor de precificacao de frete (python/precificacao_frete.py)."""
import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
from precificacao_frete import PrecificacaoFreteRodoviario, ResultadoPrecificacao


def motor(**kw):
    base = dict(
        distancia_km=950,
        peso_real_kg=18000,
        cubagem_m3=85,
        valor_mercadoria=350000,
        custo_fixo_viagem=2500,
        custo_variavel_km="4.80",
    )
    base.update(kw)
    return PrecificacaoFreteRodoviario(**base)


def motor_simples(**kw):
    """1 t taxavel, 100 km, sem mercadoria: frete-peso = 100 x tarifa."""
    base = dict(
        distancia_km=100,
        peso_real_kg=1000,
        cubagem_m3=0,
        valor_mercadoria=0,
        custo_fixo_viagem=0,
        custo_variavel_km=0,
    )
    base.update(kw)
    return PrecificacaoFreteRodoviario(**base)


class TestPesoTaxavel(unittest.TestCase):
    def test_cubagem_vence_peso_real(self):
        # 85 m3 x 300 kg/m3 = 25.500 kg > 18.000 kg
        self.assertEqual(motor().calcular_peso_taxavel(), Decimal("25500"))

    def test_peso_real_vence_cubagem(self):
        self.assertEqual(motor(cubagem_m3=10).calcular_peso_taxavel(), Decimal("18000"))

    def test_fator_cubagem_configuravel(self):
        m = motor(fator_cubagem=200)
        self.assertEqual(m.calcular_peso_taxavel(), Decimal("18000"))  # 85x200=17.000
        # Constante de classe nao e alterada pela instancia
        self.assertEqual(PrecificacaoFreteRodoviario.FATOR_CUBAGEM, Decimal("300"))

    def test_retorna_decimal(self):
        self.assertIsInstance(motor().calcular_peso_taxavel(), Decimal)


class TestCustoEPreco(unittest.TestCase):
    def test_custo_total(self):
        # 2.500 + 950 x 4,80 + 850 = 7.910
        self.assertEqual(motor().calcular_custo_total(pedagio=850), Decimal("7910.00"))

    def test_componentes_do_preco(self):
        r = motor().calcular_preco_sugerido(tarifa_por_ton_km="0.18", pedagio=850)
        self.assertIsInstance(r, ResultadoPrecificacao)
        self.assertEqual(r.peso_taxavel_kg, Decimal("25500"))
        # 25,5 t x 950 km x 0,18 = 4.360,50
        self.assertEqual(r.frete_peso, Decimal("4360.50"))
        self.assertEqual(r.ad_valorem, Decimal("1225.00"))  # 0,35% de 350.000
        self.assertEqual(r.gris, Decimal("525.00"))         # 0,15% de 350.000
        self.assertEqual(r.pedagio, Decimal("850.00"))
        self.assertEqual(r.receita_liquida_repasses, Decimal("6110.50"))
        self.assertEqual(r.receita_total_frete, Decimal("6960.50"))
        self.assertEqual(r.custo_operacional_sem_pedagio, Decimal("7060.00"))
        self.assertEqual(r.custo_total_operacional, Decimal("7910.00"))
        self.assertEqual(r.lucro_bruto, Decimal("-949.50"))
        self.assertEqual(r.status_comercial, "BLOQUEADO")

    def test_margem_baixa_bloqueia(self):
        r = motor().calcular_preco_sugerido(tarifa_por_ton_km="0.01", pedagio=850)
        self.assertEqual(r.status_comercial, "BLOQUEADO")
        self.assertFalse(r.aprovado)

    def test_margem_alta_aprova(self):
        r = motor().calcular_preco_sugerido(tarifa_por_ton_km="1.0", pedagio=850)
        self.assertEqual(r.status_comercial, "APROVADO")
        self.assertTrue(r.aprovado)
        self.assertGreaterEqual(r.margem_contribuicao_percentual, Decimal("15"))

    def test_exemplo_do_modulo_aprova(self):
        # Mesmos numeros do bloco __main__ de precificacao_frete.py
        r = motor(aliquota_imposto="0.10").calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=850
        )
        self.assertEqual(r.status_comercial, "APROVADO")
        self.assertGreater(r.margem_contribuicao_percentual, Decimal("15"))

    def test_as_dict_mantem_chaves_historicas(self):
        d = motor().calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=850
        ).as_dict()
        for chave in (
            "peso_taxavel_kg", "frete_peso", "ad_valorem", "gris", "pedagio",
            "receita_total_frete", "custo_total_operacional", "lucro_bruto",
            "margem_contribuicao_percentual", "status_comercial",
        ):
            self.assertIn(chave, d)

    def test_valores_monetarios_sao_decimal(self):
        r = motor().calcular_preco_sugerido(tarifa_por_ton_km=0.35, pedagio=850.0)
        for campo in (
            r.frete_peso, r.ad_valorem, r.gris, r.pedagio,
            r.receita_liquida_repasses, r.receita_total_frete,
            r.custo_total_operacional, r.imposto, r.lucro_bruto,
            r.margem_contribuicao_percentual,
        ):
            self.assertIsInstance(campo, Decimal)


class TestMargemLiquida(unittest.TestCase):
    def test_pedagio_nao_altera_margem_nem_lucro(self):
        sem = motor().calcular_preco_sugerido(tarifa_por_ton_km="0.35", pedagio=0)
        com = motor().calcular_preco_sugerido(tarifa_por_ton_km="0.35", pedagio=5000)
        self.assertEqual(
            sem.margem_contribuicao_percentual, com.margem_contribuicao_percentual
        )
        self.assertEqual(sem.lucro_bruto, com.lucro_bruto)
        self.assertEqual(com.receita_total_frete - sem.receita_total_frete,
                         Decimal("5000.00"))
        self.assertEqual(com.custo_total_operacional - sem.custo_total_operacional,
                         Decimal("5000.00"))

    def test_imposto_sobre_receita_liquida_reduz_margem(self):
        sem = motor().calcular_preco_sugerido(tarifa_por_ton_km="0.35", pedagio=850)
        com = motor(aliquota_imposto="0.10").calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=850
        )
        # 10% da receita liquida de repasses (sem pedagio na base)
        self.assertEqual(com.imposto, (com.receita_liquida_repasses
                                       * Decimal("0.10")).quantize(Decimal("0.01")))
        self.assertLess(com.margem_contribuicao_percentual,
                        sem.margem_contribuicao_percentual)
        self.assertEqual(sem.lucro_bruto - com.lucro_bruto, com.imposto)

    def test_imposto_pode_ser_sobrescrito_na_cotacao(self):
        r = motor().calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=850, aliquota_imposto="0.05"
        )
        self.assertGreater(r.imposto, Decimal("0"))

    def test_borda_margem_exatamente_15_aprova(self):
        # Receita liquida 100,00 (1 t x 100 km x 1,00), custo 85,00
        r = motor_simples(custo_fixo_viagem=85).calcular_preco_sugerido(
            tarifa_por_ton_km=1, pedagio=0
        )
        self.assertEqual(r.margem_contribuicao_percentual, Decimal("15.0000"))
        self.assertEqual(r.status_comercial, "APROVADO")

    def test_um_centavo_abaixo_da_borda_bloqueia(self):
        r = motor_simples(custo_fixo_viagem="85.01").calcular_preco_sugerido(
            tarifa_por_ton_km=1, pedagio=0
        )
        self.assertEqual(r.margem_contribuicao_percentual, Decimal("14.9900"))
        self.assertEqual(r.status_comercial, "BLOQUEADO")

    def test_margem_minima_configuravel(self):
        m = motor_simples(custo_fixo_viagem=90, margem_minima_pct=5)
        r = m.calcular_preco_sugerido(tarifa_por_ton_km=1, pedagio=0)
        self.assertEqual(r.margem_contribuicao_percentual, Decimal("10.0000"))
        self.assertEqual(r.status_comercial, "APROVADO")


class TestTarifaMinima(unittest.TestCase):
    def test_piso_eleva_frete_peso(self):
        r = motor_simples().calcular_preco_sugerido(
            tarifa_por_ton_km="0.10", pedagio=0, tarifa_minima_por_ton_km="0.20"
        )
        self.assertEqual(r.tarifa_aplicada_por_ton_km, Decimal("0.20"))
        self.assertEqual(r.frete_peso, Decimal("20.00"))  # 1 t x 100 km x 0,20

    def test_tarifa_acima_do_piso_nao_muda(self):
        r = motor_simples().calcular_preco_sugerido(
            tarifa_por_ton_km="0.30", pedagio=0, tarifa_minima_por_ton_km="0.20"
        )
        self.assertEqual(r.tarifa_aplicada_por_ton_km, Decimal("0.30"))
        self.assertEqual(r.frete_peso, Decimal("30.00"))


class TestAliquotasConfiguraveis(unittest.TestCase):
    def test_ad_valorem_e_gris_customizados(self):
        r = motor(aliquota_ad_valorem="0.01", aliquota_gris=0).calcular_preco_sugerido(
            tarifa_por_ton_km="0.35", pedagio=0
        )
        self.assertEqual(r.ad_valorem, Decimal("3500.00"))
        self.assertEqual(r.gris, Decimal("0.00"))


class TestValidacao(unittest.TestCase):
    def test_distancia_zero_ou_negativa(self):
        for valor in (0, -1):
            with self.assertRaises(ValueError):
                motor(distancia_km=valor)

    def test_peso_e_cubagem_negativos(self):
        with self.assertRaises(ValueError):
            motor(peso_real_kg=-1)
        with self.assertRaises(ValueError):
            motor(cubagem_m3=-1)

    def test_peso_taxavel_zero(self):
        with self.assertRaises(ValueError):
            motor(peso_real_kg=0, cubagem_m3=0)

    def test_valores_negativos(self):
        for campo in ("valor_mercadoria", "custo_fixo_viagem", "custo_variavel_km"):
            with self.assertRaises(ValueError, msg=campo):
                motor(**{campo: -1})

    def test_tarifa_zero_ou_negativa(self):
        for valor in (0, "-0.10"):
            with self.assertRaises(ValueError):
                motor().calcular_preco_sugerido(tarifa_por_ton_km=valor, pedagio=0)

    def test_pedagio_negativo(self):
        with self.assertRaises(ValueError):
            motor().calcular_preco_sugerido(tarifa_por_ton_km="0.35", pedagio=-1)
        with self.assertRaises(ValueError):
            motor().calcular_custo_total(pedagio=-1)

    def test_aliquota_imposto_fora_do_intervalo(self):
        for valor in ("-0.01", "1", "1.5"):
            with self.assertRaises(ValueError, msg=valor):
                motor(aliquota_imposto=valor)
            with self.assertRaises(ValueError, msg=valor):
                motor().calcular_preco_sugerido(
                    tarifa_por_ton_km="0.35", pedagio=0, aliquota_imposto=valor
                )

    def test_configuracoes_invalidas(self):
        with self.assertRaises(ValueError):
            motor(fator_cubagem=0)
        with self.assertRaises(ValueError):
            motor(aliquota_ad_valorem="-0.01")
        with self.assertRaises(ValueError):
            motor(aliquota_gris=1)
        with self.assertRaises(ValueError):
            motor(margem_minima_pct=-1)
        with self.assertRaises(ValueError):
            motor(margem_minima_pct=100)
        with self.assertRaises(ValueError):
            motor().calcular_preco_sugerido(
                tarifa_por_ton_km="0.35", pedagio=0, tarifa_minima_por_ton_km=0
            )

    def test_tipos_invalidos(self):
        with self.assertRaises((TypeError, ValueError)):
            motor(distancia_km="abc")
        with self.assertRaises((TypeError, ValueError)):
            motor(distancia_km=None)
        with self.assertRaises((TypeError, ValueError)):
            motor(distancia_km=True)
        with self.assertRaises((TypeError, ValueError)):
            motor(distancia_km=float("inf"))

    def test_float_e_str_sao_convertidos_sem_erro_binario(self):
        # 0.1 float viraria 0.1000000000000000055... sem passar por str
        m = motor_simples(custo_fixo_viagem=0.1)
        self.assertEqual(m.custo_fixo_viagem, Decimal("0.1"))
        m2 = motor_simples(custo_fixo_viagem="0,10")
        self.assertEqual(m2.custo_fixo_viagem, Decimal("0.10"))


if __name__ == "__main__":
    unittest.main()
