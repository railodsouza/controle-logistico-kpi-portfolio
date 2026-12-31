"""Testes do motor de precificacao de frete (python/precificacao_frete.py)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
from precificacao_frete import PrecificacaoFreteRodoviario


def motor(**kw):
    base = dict(
        distancia_km=950.0,
        peso_real_kg=18000.0,
        cubagem_m3=85.0,
        valor_mercadoria=350000.0,
        custo_fixo_viagem=2500.0,
        custo_variavel_km=4.80,
    )
    base.update(kw)
    return PrecificacaoFreteRodoviario(**base)


class TestPesoTaxavel(unittest.TestCase):
    def test_cubagem_vence_peso_real(self):
        # 85 m3 x 300 kg/m3 = 25.500 kg > 18.000 kg
        self.assertEqual(motor().calcular_peso_taxavel(), 25500.0)

    def test_peso_real_vence_cubagem(self):
        self.assertEqual(motor(cubagem_m3=10.0).calcular_peso_taxavel(), 18000.0)


class TestCustoEPreco(unittest.TestCase):
    def test_custo_total(self):
        # 2.500 + 950 x 4,80 + 850 = 7.910
        self.assertEqual(motor().calcular_custo_total(pedagio=850.0), 7910.0)

    def test_componentes_do_preco(self):
        r = motor().calcular_preco_sugerido(tarifa_por_ton_km=0.18, pedagio=850.0)
        self.assertEqual(r["peso_taxavel_kg"], 25500.0)
        self.assertEqual(r["ad_valorem"], 1225.0)   # 0,35% de 350.000
        self.assertEqual(r["gris"], 525.0)           # 0,15% de 350.000
        self.assertEqual(r["pedagio"], 850.0)
        self.assertEqual(r["custo_total_operacional"], 7910.0)

    def test_margem_baixa_bloqueia(self):
        r = motor().calcular_preco_sugerido(tarifa_por_ton_km=0.01, pedagio=850.0)
        self.assertTrue(r["status_comercial"].startswith("BLOQUEADO"))

    def test_margem_alta_aprova(self):
        r = motor().calcular_preco_sugerido(tarifa_por_ton_km=1.0, pedagio=850.0)
        self.assertTrue(r["status_comercial"].startswith("APROVADO"))
        self.assertGreaterEqual(r["margem_contribuicao_percentual"], 15.0)


if __name__ == "__main__":
    unittest.main()
