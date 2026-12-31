"""
=====================================================================
SISTEMA DE CONTROLE LOGÍSTICO & PRECIFICAÇÃO (SCL)
Camada Comercial: Motor de Precificação de Frete Rodoviário & Break-even
=====================================================================
"""

class PrecificacaoFreteRodoviario:
    def __init__(self, distancia_km: float, peso_real_kg: float, cubagem_m3: float, 
                 valor_mercadoria: float, custo_fixo_viagem: float, custo_variavel_km: float):
        self.distancia_km = distancia_km
        self.peso_real_kg = peso_real_kg
        self.cubagem_m3 = cubagem_m3
        self.valor_mercadoria = valor_mercadoria
        self.custo_fixo_viagem = custo_fixo_viagem
        self.custo_variavel_km = custo_variavel_km
        
        # Constantes de Mercado / Regulatórias
        self.FATOR_CUBAGEM = 300.0  # kg/m³
        self.ALIQUOTA_AD_VALOREM = 0.0035  # 0.35% sobre o valor da carga
        self.ALIQUOTA_GRIS = 0.0015  # 0.15% (Gerenciamento de Risco)

    def calcular_peso_taxavel(self) -> float:
        """
        Determina o Peso Taxável (maior entre o peso real e o peso cubado).
        Fórmula: Cubagem (m³) * 300 kg/m³
        """
        peso_cubado = self.cubagem_m3 * self.FATOR_CUBAGEM
        peso_taxavel = max(self.peso_real_kg, peso_cubado)
        return peso_taxavel

    def calcular_custo_total(self, pedagio: float) -> float:
        """Calcula o custo total da operação para a rota."""
        custo_variavel_total = self.distancia_km * self.custo_variavel_km
        return self.custo_fixo_viagem + custo_variavel_total + pedagio

    def calcular_preco_sugerido(self, tarifa_por_ton_km: float, pedagio: float) -> dict:
        """
        Calcula o preço de venda do frete e valida a margem de contribuição 
        frente ao ponto de equilíbrio (Break-even).
        """
        peso_taxavel_ton = self.calcular_peso_taxavel() / 1000.0
        
        # Componentes do Frete
        frete_peso = peso_taxavel_ton * self.distancia_km * tarifa_por_ton_km
        ad_valorem = self.valor_mercadoria * self.ALIQUOTA_AD_VALOREM
        gris = self.valor_mercadoria * self.ALIQUOTA_GRIS
        
        # Receita Bruta Total do Frete
        receita_total = frete_peso + ad_valorem + gris + pedagio
        
        # Custos e Margem
        custo_total = self.calcular_custo_total(pedagio)
        lucro_bruto = receita_total - custo_total
        margem_contribuicao_pct = (lucro_bruto / receita_total) * 100 if receita_total > 0 else 0
        
        # Validação de Viabilidade (Break-even / Margem mínima de 15%)
        status_comercial = "APROVADO - Viabilidade Assegurada" if margem_contribuicao_pct >= 15.0 else "BLOQUEADO - Margem Abaixo do Break-even"

        return {
            "peso_taxavel_kg": self.calcular_peso_taxavel(),
            "frete_peso": round(frete_peso, 2),
            "ad_valorem": round(ad_valorem, 2),
            "gris": round(gris, 2),
            "pedagio": round(pedagio, 2),
            "receita_total_frete": round(receita_total, 2),
            "custo_total_operacional": round(custo_total, 2),
            "lucro_bruto": round(lucro_bruto, 2),
            "margem_contribuicao_percentual": round(margem_contribuicao_pct, 2),
            "status_comercial": status_comercial
        }

# Exemplo de Execução do Motor de Precificação
if __name__ == "__main__":
    # Simulação para uma Carreta LS transportando eletrônicos de Goiânia para São Paulo (950 km)
    motor = PrecificacaoFreteRodoviario(
        distancia_km=950.0,
        peso_real_kg=18000.0,     # 18 toneladas reais
        cubagem_m3=85.0,          # 85 m³ (gerando peso cubado de 25.500 kg -> Peso Taxável)
        valor_mercadoria=350000.00,
        custo_fixo_viagem=2500.00,
        custo_variavel_km=4.80    # Combustível + Manutenção por KM
    )
    
    resultado = motor.calcular_preco_sugerido(tarifa_por_ton_km=0.18, pedagio=850.00)
    
    print("=== RELATÓRIO DE PRECIFICAÇÃO E MARGEM (SCL) ===")
    for chave, valor in resultado.items():
        print(f"{chave}: {valor}")
