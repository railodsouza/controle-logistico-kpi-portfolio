import os
import sys
import unittest
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from operacao import ParametrosICMS, calcular_icms_frete, calcular_operacao
from pedagio import (ProvedorPedagioManual, ProvedorProxyGenerico,
                     ProvedorSimplesAPI)


class TestPedagioManual(unittest.TestCase):
    def test_pracas_por_eixo_e_free_flow(self):
        provedor = ProvedorPedagioManual(pracas=[
            {"nome": "Praca A", "tarifa_por_eixo": "10.00"},
            {"nome": "Portico FF", "tarifa": "25.50", "tipo": "free_flow"},
        ], distancia_km=620)
        resultado = provedor.consultar("Goiania/GO", "Sao Paulo/SP", 6)
        self.assertEqual(resultado.total, Decimal("85.50"))
        self.assertEqual(resultado.quantidade_pracas, 2)
        self.assertEqual(resultado.distancia_km, Decimal("620"))

    def test_eixos_invalidos(self):
        with self.assertRaises(ValueError):
            ProvedorPedagioManual().consultar("A", "B", 1)


class TestPedagioOnlineMock(unittest.TestCase):
    def test_simples_api_com_mock(self):
        capturado = {}

        def http_get(url, headers=None):
            capturado["url"] = url
            capturado["headers"] = headers
            return {"distancia_km": 620, "total": "120.00", "pracas": [
                {"nome": "P1", "tarifa": "70.00"},
                {"nome": "P2", "tarifa": "50.00", "tipo": "free_flow"}]}

        provedor = ProvedorSimplesAPI(chave="chave-teste",
                                      http_get=http_get)
        resultado = provedor.consultar((-16.68, -49.25),
                                       (-23.55, -46.63), 6)
        self.assertEqual(resultado.total, Decimal("120.00"))
        self.assertEqual(resultado.modo, "online")
        self.assertIn("eixos=6", capturado["url"])
        self.assertEqual(capturado["headers"]["Authorization"],
                         "Bearer chave-teste")

    def test_sem_chave_erro_claro(self):
        os.environ.pop("SIMPLES_API_KEY", None)
        with self.assertRaises(ValueError):
            ProvedorSimplesAPI()

    def test_proxy_generico_mock_e_divergencia(self):
        provedor = ProvedorProxyGenerico(
            "https://proxy.exemplo/pedagio",
            http_get=lambda url: {"distancia_km": 100, "total": "999.00",
                                  "pracas": [{"nome": "P",
                                              "tarifa": "30.00"}]})
        resultado = provedor.consultar("Goiania/GO", "Anapolis/GO", 5)
        self.assertEqual(resultado.total, Decimal("30.00"))
        self.assertIn("diverge", resultado.observacao)


class TestICMS(unittest.TestCase):
    def test_interna(self):
        resultado = calcular_icms_frete("1000", "GO", "GO")
        self.assertEqual(resultado.tipo_operacao, "interna")
        self.assertEqual(resultado.valor_icms, Decimal("170.00"))

    def test_interestadual_com_credito_presumido(self):
        parametros = ParametrosICMS(
            credito_presumido_percentual=Decimal("0.20"))
        resultado = calcular_icms_frete("1000", "GO", "SP", parametros)
        self.assertEqual(resultado.tipo_operacao, "interestadual")
        self.assertEqual(resultado.valor_icms, Decimal("96.00"))

    def test_gross_up_preco_liquido(self):
        parametros = ParametrosICMS(preco_liquido_de_icms=True)
        resultado = calcular_icms_frete("880", "GO", "SP", parametros)
        self.assertEqual(resultado.valor_bruto_com_icms,
                         Decimal("1000.00"))
        self.assertEqual(resultado.valor_icms, Decimal("120.00"))

    def test_uf_invalida(self):
        with self.assertRaises(ValueError):
            calcular_icms_frete("100", "XX", "SP")


class TestOperacaoCompleta(unittest.TestCase):
    def test_conta_fechada_com_mock(self):
        provedor = ProvedorProxyGenerico(
            "https://proxy.exemplo/pedagio",
            http_get=lambda url: {"distancia_km": 620, "pracas": [
                {"nome": "P1", "tarifa": "100.00"}]})
        resultado = calcular_operacao(
            "Goiania/GO", "Sao Paulo/SP", eixos=6,
            uf_origem="GO", uf_destino="SP",
            frete_liquido_repasses="6000", custo_operacional="4800",
            provedor_pedagio=provedor, segmento="carga_geral")
        self.assertEqual(resultado.vale_pedagio, Decimal("100.00"))
        self.assertEqual(resultado.total_ao_cliente, Decimal("6100.00"))
        self.assertEqual(resultado.margem_percentual, Decimal("20.00"))
        self.assertEqual(resultado.status_piso, "ACIMA_DO_PISO_ANTT")
        self.assertIsNotNone(resultado.piso_antt.piso_minimo_antt)


if __name__ == "__main__":
    unittest.main()
