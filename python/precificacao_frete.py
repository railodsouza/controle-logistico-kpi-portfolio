"""
=====================================================================
SISTEMA DE CONTROLE LOGISTICO & PRECIFICACAO (SCL)
Camada Comercial: motor de precificacao de frete rodoviario

Regras centrais:
- Dinheiro e sempre Decimal (nunca float). Entradas float/str/int sao
  convertidas via str, para nao herdar erro binario de float.
- Pedagio e repasse: entra na receita bruta e no custo total pelo
  mesmo valor e se cancela no lucro. A margem e calculada sobre a
  receita LIQUIDA de repasses (frete-peso + ad valorem + GRIS), sem
  pedagio no denominador nem no custo. Assim, pedagio maior nao
  "dilui" a margem percentual.
- aliquota_imposto incide sobre a receita liquida de repasses
  (simplificacao: regime real varia; ajuste a aliquota efetiva).
- A trava comercial e margem minima de contribuicao (padrao 15%).
  Isso NAO e break-even: break-even seria margem de 0%.
- Status e decidido pela margem sem arredondamento; margem de
  exatamente 15% aprova.
=====================================================================
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

_CENTAVOS = Decimal("0.01")
_MARGEM_CASAS = Decimal("0.0001")


def _para_decimal(valor, nome):
    """Converte int/float/str/Decimal para Decimal, rejeitando o resto."""
    if isinstance(valor, bool) or valor is None:
        raise TypeError(f"{nome} deve ser numerico, nao {type(valor).__name__}")
    if isinstance(valor, Decimal):
        resultado = valor
    elif isinstance(valor, int):
        resultado = Decimal(valor)
    elif isinstance(valor, float):
        resultado = Decimal(str(valor))
    elif isinstance(valor, str):
        texto = valor.strip().replace(",", ".")
        try:
            resultado = Decimal(texto)
        except InvalidOperation:
            raise ValueError(f"{nome} nao e um numero valido: {valor!r}") from None
    else:
        raise TypeError(f"{nome} deve ser numerico, nao {type(valor).__name__}")
    if not resultado.is_finite():
        raise ValueError(f"{nome} deve ser finito, nao {valor!r}")
    return resultado


def _validar(nome, valor, *, minimo=None, minimo_exclusivo=False, maximo_exclusivo=None):
    if minimo is not None:
        if minimo_exclusivo and valor <= minimo:
            raise ValueError(f"{nome} deve ser > {minimo}, nao {valor}")
        if not minimo_exclusivo and valor < minimo:
            raise ValueError(f"{nome} deve ser >= {minimo}, nao {valor}")
    if maximo_exclusivo is not None and valor >= maximo_exclusivo:
        raise ValueError(f"{nome} deve ser < {maximo_exclusivo}, nao {valor}")
    return valor


def _moeda(valor):
    """Arredonda um componente monetario para centavos (meio para cima)."""
    return valor.quantize(_CENTAVOS, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class ResultadoPrecificacao:
    """Resultado imutavel da precificacao. Valores monetarios em Decimal."""

    peso_taxavel_kg: Decimal
    tarifa_aplicada_por_ton_km: Decimal
    frete_peso: Decimal
    ad_valorem: Decimal
    gris: Decimal
    pedagio: Decimal
    receita_liquida_repasses: Decimal  # frete-peso + ad valorem + GRIS
    receita_total_frete: Decimal       # receita liquida + pedagio (bruta)
    custo_operacional_sem_pedagio: Decimal
    custo_total_operacional: Decimal   # custo sem pedagio + pedagio
    imposto: Decimal
    lucro_bruto: Decimal               # receita bruta - custo total - imposto
    margem_contribuicao_percentual: Decimal  # sobre a receita liquida
    margem_minima_percentual: Decimal
    status_comercial: str              # "APROVADO" ou "BLOQUEADO"

    @property
    def aprovado(self):
        return self.status_comercial == "APROVADO"

    def as_dict(self):
        """Dict com as chaves historicas do motor, para relatorios/JSON."""
        return {
            "peso_taxavel_kg": self.peso_taxavel_kg,
            "tarifa_aplicada_por_ton_km": self.tarifa_aplicada_por_ton_km,
            "frete_peso": self.frete_peso,
            "ad_valorem": self.ad_valorem,
            "gris": self.gris,
            "pedagio": self.pedagio,
            "receita_liquida_repasses": self.receita_liquida_repasses,
            "receita_total_frete": self.receita_total_frete,
            "custo_operacional_sem_pedagio": self.custo_operacional_sem_pedagio,
            "custo_total_operacional": self.custo_total_operacional,
            "imposto": self.imposto,
            "lucro_bruto": self.lucro_bruto,
            "margem_contribuicao_percentual": self.margem_contribuicao_percentual,
            "margem_minima_percentual": self.margem_minima_percentual,
            "status_comercial": self.status_comercial,
        }


class PrecificacaoFreteRodoviario:
    # Constantes de mercado/regulatorias (imutaveis na classe).
    # Sobrescreva por instancia pelos parametros do construtor.
    FATOR_CUBAGEM = Decimal("300")            # kg/m3
    ALIQUOTA_AD_VALOREM = Decimal("0.0035")   # 0,35% sobre o valor da carga
    ALIQUOTA_GRIS = Decimal("0.0015")         # 0,15% (gerenciamento de risco)
    MARGEM_MINIMA_PCT = Decimal("15")         # margem minima de contribuicao

    def __init__(
        self,
        distancia_km,
        peso_real_kg,
        cubagem_m3,
        valor_mercadoria,
        custo_fixo_viagem,
        custo_variavel_km,
        *,
        fator_cubagem=None,
        aliquota_ad_valorem=None,
        aliquota_gris=None,
        margem_minima_pct=None,
        aliquota_imposto=Decimal("0"),
    ):
        self.distancia_km = _validar(
            "distancia_km", _para_decimal(distancia_km, "distancia_km"),
            minimo=Decimal("0"), minimo_exclusivo=True,
        )
        self.peso_real_kg = _validar(
            "peso_real_kg", _para_decimal(peso_real_kg, "peso_real_kg"),
            minimo=Decimal("0"),
        )
        self.cubagem_m3 = _validar(
            "cubagem_m3", _para_decimal(cubagem_m3, "cubagem_m3"),
            minimo=Decimal("0"),
        )
        self.valor_mercadoria = _validar(
            "valor_mercadoria", _para_decimal(valor_mercadoria, "valor_mercadoria"),
            minimo=Decimal("0"),
        )
        self.custo_fixo_viagem = _validar(
            "custo_fixo_viagem", _para_decimal(custo_fixo_viagem, "custo_fixo_viagem"),
            minimo=Decimal("0"),
        )
        self.custo_variavel_km = _validar(
            "custo_variavel_km", _para_decimal(custo_variavel_km, "custo_variavel_km"),
            minimo=Decimal("0"),
        )

        self.fator_cubagem = _validar(
            "fator_cubagem",
            _para_decimal(
                self.FATOR_CUBAGEM if fator_cubagem is None else fator_cubagem,
                "fator_cubagem",
            ),
            minimo=Decimal("0"), minimo_exclusivo=True,
        )
        self.aliquota_ad_valorem = _validar(
            "aliquota_ad_valorem",
            _para_decimal(
                self.ALIQUOTA_AD_VALOREM if aliquota_ad_valorem is None
                else aliquota_ad_valorem,
                "aliquota_ad_valorem",
            ),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )
        self.aliquota_gris = _validar(
            "aliquota_gris",
            _para_decimal(
                self.ALIQUOTA_GRIS if aliquota_gris is None else aliquota_gris,
                "aliquota_gris",
            ),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )
        self.margem_minima_pct = _validar(
            "margem_minima_pct",
            _para_decimal(
                self.MARGEM_MINIMA_PCT if margem_minima_pct is None
                else margem_minima_pct,
                "margem_minima_pct",
            ),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("100"),
        )
        self.aliquota_imposto = _validar(
            "aliquota_imposto",
            _para_decimal(aliquota_imposto, "aliquota_imposto"),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )

        if self.calcular_peso_taxavel() <= 0:
            raise ValueError(
                "peso taxavel deve ser > 0: informe peso_real_kg ou cubagem_m3"
            )

    def calcular_peso_taxavel(self):
        """Maior entre peso real e peso cubado (cubagem x fator de cubagem)."""
        peso_cubado = self.cubagem_m3 * self.fator_cubagem
        return max(self.peso_real_kg, peso_cubado)

    def _custo_sem_pedagio(self):
        return _moeda(self.custo_fixo_viagem + self.distancia_km * self.custo_variavel_km)

    def calcular_custo_total(self, pedagio):
        """Custo operacional total da rota, incluindo o pedagio repassado."""
        pedagio = _validar(
            "pedagio", _para_decimal(pedagio, "pedagio"), minimo=Decimal("0")
        )
        return self._custo_sem_pedagio() + _moeda(pedagio)

    def calcular_preco_sugerido(
        self,
        tarifa_por_ton_km,
        pedagio,
        *,
        tarifa_minima_por_ton_km=None,
        aliquota_imposto=None,
    ):
        """
        Calcula o preco do frete e trava pela margem minima.

        tarifa_minima_por_ton_km: piso opcional da tarifa; o frete-peso
        usa a maior entre a tarifa negociada e esse piso.
        aliquota_imposto: sobrescreve a do construtor nesta cotacao;
        incide sobre a receita liquida de repasses.
        """
        tarifa = _validar(
            "tarifa_por_ton_km",
            _para_decimal(tarifa_por_ton_km, "tarifa_por_ton_km"),
            minimo=Decimal("0"), minimo_exclusivo=True,
        )
        if tarifa_minima_por_ton_km is not None:
            tarifa_minima = _validar(
                "tarifa_minima_por_ton_km",
                _para_decimal(tarifa_minima_por_ton_km, "tarifa_minima_por_ton_km"),
                minimo=Decimal("0"), minimo_exclusivo=True,
            )
            tarifa = max(tarifa, tarifa_minima)
        pedagio = _moeda(_validar(
            "pedagio", _para_decimal(pedagio, "pedagio"), minimo=Decimal("0")
        ))
        aliquota = self.aliquota_imposto if aliquota_imposto is None else _validar(
            "aliquota_imposto",
            _para_decimal(aliquota_imposto, "aliquota_imposto"),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )

        peso_taxavel_kg = self.calcular_peso_taxavel()
        peso_taxavel_ton = peso_taxavel_kg / Decimal("1000")

        # Componentes arredondados em centavos; os totais somam os
        # componentes, entao o relatorio fecha no centavo.
        frete_peso = _moeda(peso_taxavel_ton * self.distancia_km * tarifa)
        ad_valorem = _moeda(self.valor_mercadoria * self.aliquota_ad_valorem)
        gris = _moeda(self.valor_mercadoria * self.aliquota_gris)

        receita_liquida = frete_peso + ad_valorem + gris
        receita_total = receita_liquida + pedagio

        custo_sem_pedagio = self._custo_sem_pedagio()
        custo_total = custo_sem_pedagio + pedagio
        imposto = _moeda(receita_liquida * aliquota)

        # Pedagio aparece dos dois lados e se cancela no lucro.
        lucro_bruto = receita_total - custo_total - imposto

        # Margem sobre a receita liquida de repasses. Receita liquida
        # zero so ocorre com tarifa positiva e peso taxavel positivo se
        # o frete-peso arredondar para 0,00; nesse caso nao ha margem.
        if receita_liquida > 0:
            margem_pct = (lucro_bruto / receita_liquida) * Decimal("100")
        else:
            margem_pct = Decimal("-100")

        status = "APROVADO" if margem_pct >= self.margem_minima_pct else "BLOQUEADO"

        return ResultadoPrecificacao(
            peso_taxavel_kg=peso_taxavel_kg,
            tarifa_aplicada_por_ton_km=tarifa,
            frete_peso=frete_peso,
            ad_valorem=ad_valorem,
            gris=gris,
            pedagio=pedagio,
            receita_liquida_repasses=receita_liquida,
            receita_total_frete=receita_total,
            custo_operacional_sem_pedagio=custo_sem_pedagio,
            custo_total_operacional=custo_total,
            imposto=imposto,
            lucro_bruto=lucro_bruto,
            margem_contribuicao_percentual=margem_pct.quantize(
                _MARGEM_CASAS, rounding=ROUND_HALF_UP
            ),
            margem_minima_percentual=self.margem_minima_pct,
            status_comercial=status,
        )


if __name__ == "__main__":
    # Exemplo executavel: carreta com eletronicos, Goiania -> Sao Paulo
    # (950 km). Cubagem vence: 85 m3 x 300 kg/m3 = 25.500 kg taxaveis.
    # Tarifa e aliquota de imposto sao ilustrativas. Resultado esperado:
    # APROVADO, margem acima dos 15% mesmo com imposto de 10% sobre a
    # receita liquida de repasses.
    motor = PrecificacaoFreteRodoviario(
        distancia_km=950,
        peso_real_kg=18000,        # 18 t reais
        cubagem_m3=85,             # 85 m3 -> 25.500 kg cubados (taxavel)
        valor_mercadoria=350000,
        custo_fixo_viagem=2500,
        custo_variavel_km="4.80",  # combustivel + manutencao por km
        aliquota_imposto="0.10",   # ilustrativo; varia por regime/UF
    )

    resultado = motor.calcular_preco_sugerido(tarifa_por_ton_km="0.35", pedagio=850)

    print("=== RELATORIO DE PRECIFICACAO E MARGEM (SCL) ===")
    for chave, valor in resultado.as_dict().items():
        print(f"{chave}: {valor}")
