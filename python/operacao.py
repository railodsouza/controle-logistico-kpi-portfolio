"""
Conta completa da operacao: origem/destino -> distancia, pedagio,
piso ANTT, frete, ICMS, total ao cliente e margem.

ICMS do frete, parametrizavel e explicado:
- Operacao interna (mesma UF): aliquota interna da UF, parametro.
- Interestadual: aliquota interestadual aplicavel, parametro
  (em regra 12%, 7% para Norte/Nordeste/Centro-Oeste/ES ou 4% para
  importado, conforme origem, destino e mercadoria; confirme).
- Credito presumido opcional reduz o ICMS efetivo quando o regime
  do transportador permite (ex.: 20% do debito em alguns estados).
- Gross-up: quando o preco combinado e liquido de ICMS, o valor
  bruto e liquido / (1 - aliquota efetiva).
Regime do transportador (Simples, presumido, real), do tomador,
substituicao tributaria, isencoes e a Reforma Tributaria mudam a
conta. Isto e simulacao parametrizavel, nao orientacao fiscal.
Nenhuma tabela de aliquotas aqui e oficial: sao parametros com
exemplos documentados, para o usuario configurar a sua operacao.
"""

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

try:
    from pedagio import ProvedorPedagioManual
    from piso_antt import calcular_piso_antt
except ImportError:  # uso como pacote python.*
    from python.pedagio import ProvedorPedagioManual
    from python.piso_antt import calcular_piso_antt

CENTAVO = Decimal("0.01")
UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA",
    "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN",
    "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}


def _decimal(valor, nome):
    if isinstance(valor, bool) or valor is None:
        raise TypeError(f"{nome} deve ser numerico")
    resultado = valor if isinstance(valor, Decimal) else Decimal(
        str(valor).replace(",", "."))
    if not resultado.is_finite():
        raise ValueError(f"{nome} deve ser finito")
    return resultado


def _moeda(valor):
    return _decimal(valor, "valor").quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _uf(valor, nome):
    uf = str(valor).strip().upper()
    if uf not in UFS:
        raise ValueError(f"{nome} invalida: {valor!r}")
    return uf


@dataclass(frozen=True)
class ParametrosICMS:
    """Aliquotas como fracao (0.12 = 12%). Exemplos, nao tabela oficial."""

    aliquota_interna: Decimal = Decimal("0.17")
    aliquota_interestadual: Decimal = Decimal("0.12")
    credito_presumido_percentual: Decimal = Decimal("0")
    preco_liquido_de_icms: bool = False
    icms_sobre_pedagio: bool = False

    def __post_init__(self):
        for nome in ("aliquota_interna", "aliquota_interestadual",
                     "credito_presumido_percentual"):
            valor = _decimal(getattr(self, nome), nome)
            if valor < 0 or valor >= 1:
                raise ValueError(f"{nome} deve estar entre 0 e 1")
            object.__setattr__(self, nome, valor)


@dataclass(frozen=True)
class ResultadoICMS:
    tipo_operacao: str  # interna | interestadual
    uf_origem: str
    uf_destino: str
    aliquota_aplicada: Decimal
    aliquota_efetiva: Decimal
    base_calculo: Decimal
    valor_icms: Decimal
    valor_bruto_com_icms: Decimal
    observacao: str


def calcular_icms_frete(valor_frete, uf_origem, uf_destino,
                        parametros=None, *, valor_pedagio=Decimal("0")):
    """ICMS sobre o frete, com credito presumido e gross-up opcionais.

    Sem gross-up, valor_frete e a base e o ICMS e destacado dentro
    dele. Com preco_liquido_de_icms, valor_frete e o liquido desejado
    e o bruto e recomposto. Pedagio so entra na base se
    icms_sobre_pedagio=True (vale-pedagio destacado em regra nao
    integra a base; confirme o seu caso).
    """
    parametros = parametros or ParametrosICMS()
    uf_o = _uf(uf_origem, "uf_origem")
    uf_d = _uf(uf_destino, "uf_destino")
    frete = _decimal(valor_frete, "valor_frete")
    pedagio = _decimal(valor_pedagio, "valor_pedagio")
    if frete < 0 or pedagio < 0:
        raise ValueError("valores nao podem ser negativos")
    interna = uf_o == uf_d
    aliquota = (parametros.aliquota_interna if interna
                else parametros.aliquota_interestadual)
    efetiva = aliquota * (1 - parametros.credito_presumido_percentual)
    base_sem_grossup = frete + (pedagio if parametros.icms_sobre_pedagio
                                else Decimal("0"))
    if parametros.preco_liquido_de_icms and efetiva > 0:
        bruto = base_sem_grossup / (1 - efetiva)
        icms = bruto - base_sem_grossup
        base = bruto
    else:
        base = base_sem_grossup
        icms = base * efetiva
        bruto = base
    return ResultadoICMS(
        tipo_operacao="interna" if interna else "interestadual",
        uf_origem=uf_o, uf_destino=uf_d,
        aliquota_aplicada=aliquota, aliquota_efetiva=efetiva,
        base_calculo=_moeda(base), valor_icms=_moeda(icms),
        valor_bruto_com_icms=_moeda(bruto),
        observacao="Simulacao parametrizavel; regime do transportador "
                   "e do tomador mudam a conta. Nao e orientacao fiscal.")


@dataclass(frozen=True)
class ResultadoOperacao:
    origem: object
    destino: object
    distancia_km: Decimal
    pedagio: object
    piso_antt: object
    frete_liquido_repasses: Decimal
    vale_pedagio: Decimal
    icms: ResultadoICMS
    total_ao_cliente: Decimal
    margem_percentual: Decimal
    status_piso: str


def calcular_operacao(origem, destino, *, eixos, uf_origem, uf_destino,
                      frete_liquido_repasses=None, custo_operacional=None,
                      provedor_pedagio=None, distancia_km=None,
                      segmento=None, tipo_carga_antt=None,
                      tabela_piso_antt="A",
                      retorno_vazio_obrigatorio=False,
                      distancia_retorno_vazio_km=0,
                      parametros_icms=None, versao_piso_antt=None):
    """Fecha a conta: pedagio online/manual, piso, frete, ICMS, total.

    frete_liquido_repasses: receita do transporte sem pedagio e sem
    gross-up de ICMS. Se omitido, usa o piso ANTT como frete minimo
    de referencia. margem_percentual exige custo_operacional (sem
    pedagio); sem custo informado, margem_percentual e None.
    """
    provedor = provedor_pedagio or ProvedorPedagioManual(
        distancia_km=distancia_km)
    pedagio = provedor.consultar(origem, destino, eixos)
    distancia = pedagio.distancia_km
    if distancia is None:
        if distancia_km is None:
            raise ValueError(
                "provedor nao retornou distancia; informe distancia_km")
        distancia = _decimal(distancia_km, "distancia_km")
    piso = calcular_piso_antt(
        distancia, eixos, tabela=tabela_piso_antt,
        tipo_carga_antt=tipo_carga_antt, segmento=segmento,
        distancia_retorno_vazio_km=distancia_retorno_vazio_km,
        retorno_vazio_obrigatorio=retorno_vazio_obrigatorio,
        **({"versao": versao_piso_antt} if versao_piso_antt else {}))
    if frete_liquido_repasses is None:
        if piso.piso_minimo_antt is None:
            raise ValueError(
                "sem frete informado e sem piso aplicavel para usar "
                "como referencia; informe frete_liquido_repasses")
        frete = piso.piso_minimo_antt
    else:
        frete = _moeda(frete_liquido_repasses)
        if frete < 0:
            raise ValueError("frete nao pode ser negativo")
    icms = calcular_icms_frete(frete, uf_origem, uf_destino,
                               parametros_icms,
                               valor_pedagio=pedagio.total)
    # Total: bruto com ICMS (gross-up quando aplicavel) + pedagio
    # destacado. Sem gross-up, o ICMS ja esta dentro do frete.
    total = _moeda(icms.valor_bruto_com_icms + pedagio.total)
    margem = None
    if custo_operacional is not None:
        custo = _decimal(custo_operacional, "custo_operacional")
        if custo < 0:
            raise ValueError("custo nao pode ser negativo")
        if frete > 0:
            margem = ((frete - custo) / frete * 100).quantize(
                CENTAVO, rounding=ROUND_HALF_UP)
    status = "SEM_PISO_ANTT_APLICAVEL"
    if piso.piso_minimo_antt is not None:
        status = ("ACIMA_DO_PISO_ANTT" if frete >= piso.piso_minimo_antt
                  else "ABAIXO_DO_PISO_ANTT")
    return ResultadoOperacao(
        origem=origem, destino=destino, distancia_km=distancia,
        pedagio=pedagio, piso_antt=piso,
        frete_liquido_repasses=frete, vale_pedagio=pedagio.total,
        icms=icms, total_ao_cliente=total,
        margem_percentual=margem, status_piso=status)
