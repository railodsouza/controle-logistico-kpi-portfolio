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
- Segmentos: cada tipo de transporte (carga geral, fracionado,
  graneis, refrigerado, conteiner, perigosa, cegonha, mudancas,
  e-commerce/last mile, frota propria, TAC/agregado) tem parametros
  proprios em SEGMENTOS: unidade predominante (kg/m3/litros/unidades),
  fator de cubagem, margem minima, aliquotas, tarifa minima e
  coeficientes de referencia do piso minimo. Passar segmento=...
  aplica esses padroes; qualquer parametro pode ser sobrescrito.
- Piso minimo: a comparacao usa coeficientes CONFIGURAVEIS
  (piso = distancia x coef. por eixo-km x eixos + carga/descarga),
  estrutura inspirada na formula do piso minimo de frete. NAO e a
  tabela oficial vigente da ANTT: atualize os coeficientes.
- Pedagio pode ser informado fechado ou por eixo x pracas.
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


UNIDADES = ("kg", "m3", "litros", "unidades")


@dataclass(frozen=True)
class ParametrosSegmento:
    """Parametros comerciais de um segmento de transporte.

    tarifa_minima_por_unidade_km e na unidade predominante:
    kg -> R$/ton-km, m3 -> R$/m3-km, litros -> R$/litro-km,
    unidades -> R$/unidade-km. Os coeficientes de piso sao
    referencias configuraveis, nao a tabela oficial da ANTT.
    """

    codigo: str
    nome: str
    unidade_predominante: str
    fator_cubagem_kg_m3: Decimal
    margem_minima_pct: Decimal
    meta_otif_pct: Decimal
    meta_otd_pct: Decimal
    aliquota_ad_valorem: Decimal
    aliquota_gris: Decimal
    tarifa_minima_por_unidade_km: Decimal
    piso_coef_deslocamento_km_eixo: Decimal
    piso_custo_carga_descarga: Decimal


def _seg(codigo, nome, unidade, fator, margem, meta_otif, meta_otd,
         ad_valorem, gris, tarifa_minima, piso_coef, piso_cc):
    return ParametrosSegmento(
        codigo=codigo, nome=nome, unidade_predominante=unidade,
        fator_cubagem_kg_m3=Decimal(fator),
        margem_minima_pct=Decimal(margem),
        meta_otif_pct=Decimal(meta_otif), meta_otd_pct=Decimal(meta_otd),
        aliquota_ad_valorem=Decimal(ad_valorem),
        aliquota_gris=Decimal(gris),
        tarifa_minima_por_unidade_km=Decimal(tarifa_minima),
        piso_coef_deslocamento_km_eixo=Decimal(piso_coef),
        piso_custo_carga_descarga=Decimal(piso_cc),
    )


# Espelho de logistica.segmento (sql/02_seed_dados.sql). Valores
# ILUSTRATIVOS de partida: ajuste a sua operacao e a tabela vigente.
SEGMENTOS = {
    s.codigo: s
    for s in (
        _seg("carga_geral", "Carga geral", "kg", "300", "15", "92", "95",
             "0.0035", "0.0015", "0.12", "0.85", "300"),
        _seg("fracionado", "Carga fracionada", "kg", "300", "18", "90", "94",
             "0.0040", "0.0020", "0.35", "0.80", "250"),
        _seg("granel_solido", "Granel sólido", "kg", "750", "12", "94", "96",
             "0.0015", "0.0008", "0.09", "0.88", "280"),
        _seg("granel_liquido", "Granel líquido / combustíveis", "litros",
             "850", "14", "95", "97", "0.0020", "0.0010", "0.00035",
             "0.95", "350"),
        _seg("refrigerado", "Carga refrigerada", "kg", "250", "18", "93",
             "96", "0.0045", "0.0025", "0.18", "0.98", "320"),
        _seg("conteiner", "Contêiner", "unidades", "300", "14", "90", "93",
             "0.0030", "0.0015", "6.50", "1.00", "400"),
        _seg("carga_perigosa", "Carga perigosa", "kg", "300", "20", "95",
             "97", "0.0050", "0.0040", "0.22", "1.10", "380"),
        _seg("veiculos_cegonha", "Veículos / cegonha", "unidades", "300",
             "16", "92", "95", "0.0035", "0.0020", "1.10", "1.00", "350"),
        _seg("mudancas", "Mudanças", "m3", "200", "22", "90", "92",
             "0.0040", "0.0020", "0.45", "0.85", "500"),
        _seg("ecommerce_last_mile", "E-commerce / last mile", "unidades",
             "200", "15", "94", "96", "0.0050", "0.0025", "0.012",
             "0.45", "120"),
        _seg("frota_propria", "Frota própria", "kg", "300", "10", "93",
             "96", "0", "0", "0.10", "0.85", "300"),
        _seg("tac_agregado", "TAC / agregado", "kg", "300", "12", "92",
             "95", "0.0020", "0.0010", "0.11", "0.85", "300"),
    )
}


def parametros_segmento(codigo):
    """Retorna os parametros do segmento ou levanta ValueError."""
    try:
        return SEGMENTOS[codigo]
    except (KeyError, TypeError):
        raise ValueError(
            f"segmento desconhecido: {codigo!r}; "
            f"opcoes: {', '.join(sorted(SEGMENTOS))}"
        ) from None


def calcular_pedagio_por_eixo(pedagio_por_eixo, eixos, pracas=1):
    """Pedagio total = valor por eixo x eixos x numero de pracas."""
    valor = _validar(
        "pedagio_por_eixo",
        _para_decimal(pedagio_por_eixo, "pedagio_por_eixo"),
        minimo=Decimal("0"),
    )
    eixos = _validar_eixos(eixos)
    pracas = _validar_inteiro_positivo(pracas, "pracas_pedagio")
    return _moeda(valor * eixos * pracas)


def _validar_eixos(eixos):
    return _validar_inteiro_positivo(eixos, "eixos", maximo=12)


def _validar_inteiro_positivo(valor, nome, maximo=None):
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError(f"{nome} deve ser inteiro, nao {type(valor).__name__}")
    if valor < 1 or (maximo is not None and valor > maximo):
        limite = f" entre 1 e {maximo}" if maximo else " >= 1"
        raise ValueError(f"{nome} deve ser{limite}, nao {valor}")
    return valor


def calcular_piso_referencia(distancia_km, eixos, *,
                             coef_deslocamento_km_eixo,
                             custo_carga_descarga):
    """Piso minimo de REFERENCIA (coeficientes configuraveis).

    piso = distancia_km x coef. por eixo-km x eixos + carga/descarga.
    Estrutura inspirada na formula do piso minimo de frete; nao
    substitui a tabela oficial vigente da ANTT.
    """
    distancia = _validar(
        "distancia_km", _para_decimal(distancia_km, "distancia_km"),
        minimo=Decimal("0"), minimo_exclusivo=True,
    )
    coef = _validar(
        "coef_deslocamento_km_eixo",
        _para_decimal(coef_deslocamento_km_eixo, "coef_deslocamento_km_eixo"),
        minimo=Decimal("0"),
    )
    cc = _validar(
        "custo_carga_descarga",
        _para_decimal(custo_carga_descarga, "custo_carga_descarga"),
        minimo=Decimal("0"),
    )
    return _moeda(distancia * coef * _validar_eixos(eixos) + cc)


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
    # Dimensao de segmento/unidade e comparacao com o piso de referencia
    segmento: str = "carga_geral"
    unidade_medida: str = "kg"
    quantidade_taxavel: Decimal = Decimal("0")  # ton, m3, litros ou un.
    tarifa_minima_aplicada: bool = False
    eixos: int = None
    pedagio_por_eixo: Decimal = None
    pracas_pedagio: int = None
    piso_minimo_referencia: Decimal = None
    diferenca_para_piso: Decimal = None       # receita liquida - piso
    percentual_sobre_piso: Decimal = None     # receita liquida / piso %
    status_piso: str = "SEM_REFERENCIA"       # ACIMA/ABAIXO/SEM_REFERENCIA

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
            "segmento": self.segmento,
            "unidade_medida": self.unidade_medida,
            "quantidade_taxavel": self.quantidade_taxavel,
            "tarifa_minima_aplicada": self.tarifa_minima_aplicada,
            "eixos": self.eixos,
            "pedagio_por_eixo": self.pedagio_por_eixo,
            "pracas_pedagio": self.pracas_pedagio,
            "piso_minimo_referencia": self.piso_minimo_referencia,
            "diferenca_para_piso": self.diferenca_para_piso,
            "percentual_sobre_piso": self.percentual_sobre_piso,
            "status_piso": self.status_piso,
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
        segmento=None,
        quantidade=None,
        unidade_medida=None,
        eixos=None,
        fator_cubagem=None,
        aliquota_ad_valorem=None,
        aliquota_gris=None,
        margem_minima_pct=None,
        aliquota_imposto=Decimal("0"),
    ):
        # segmento=... aplica os padroes do segmento (fator de cubagem,
        # margem, aliquotas, unidade); parametros explicitos vencem.
        # Sem segmento, vale o comportamento historico (carga geral).
        self.parametros_segmento = (
            parametros_segmento(segmento) if segmento is not None else None
        )
        self.segmento = (
            self.parametros_segmento.codigo
            if self.parametros_segmento else "carga_geral"
        )
        if unidade_medida is None:
            unidade_medida = (
                self.parametros_segmento.unidade_predominante
                if self.parametros_segmento else "kg"
            )
        if unidade_medida not in UNIDADES:
            raise ValueError(
                f"unidade_medida deve ser uma de {UNIDADES}, "
                f"nao {unidade_medida!r}"
            )
        self.unidade_medida = unidade_medida
        self.quantidade = None
        if quantidade is not None:
            self.quantidade = _validar(
                "quantidade", _para_decimal(quantidade, "quantidade"),
                minimo=Decimal("0"), minimo_exclusivo=True,
            )
        self.eixos = _validar_eixos(eixos) if eixos is not None else None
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
                fator_cubagem if fator_cubagem is not None
                else (self.parametros_segmento.fator_cubagem_kg_m3
                      if self.parametros_segmento else self.FATOR_CUBAGEM),
                "fator_cubagem",
            ),
            minimo=Decimal("0"), minimo_exclusivo=True,
        )
        self.aliquota_ad_valorem = _validar(
            "aliquota_ad_valorem",
            _para_decimal(
                aliquota_ad_valorem if aliquota_ad_valorem is not None
                else (self.parametros_segmento.aliquota_ad_valorem
                      if self.parametros_segmento
                      else self.ALIQUOTA_AD_VALOREM),
                "aliquota_ad_valorem",
            ),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )
        self.aliquota_gris = _validar(
            "aliquota_gris",
            _para_decimal(
                aliquota_gris if aliquota_gris is not None
                else (self.parametros_segmento.aliquota_gris
                      if self.parametros_segmento else self.ALIQUOTA_GRIS),
                "aliquota_gris",
            ),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )
        self.margem_minima_pct = _validar(
            "margem_minima_pct",
            _para_decimal(
                margem_minima_pct if margem_minima_pct is not None
                else (self.parametros_segmento.margem_minima_pct
                      if self.parametros_segmento
                      else self.MARGEM_MINIMA_PCT),
                "margem_minima_pct",
            ),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("100"),
        )
        self.aliquota_imposto = _validar(
            "aliquota_imposto",
            _para_decimal(aliquota_imposto, "aliquota_imposto"),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )

        if self.calcular_peso_taxavel() <= 0 and self.quantidade is None:
            raise ValueError(
                "peso taxavel deve ser > 0: informe peso_real_kg ou cubagem_m3"
            )
        if self.calcular_quantidade_taxavel() <= 0:
            raise ValueError(
                "quantidade taxavel deve ser > 0 na unidade "
                f"{self.unidade_medida}: informe quantidade, peso ou cubagem"
            )

    def calcular_peso_taxavel(self):
        """Maior entre peso real e peso cubado (cubagem x fator de cubagem)."""
        peso_cubado = self.cubagem_m3 * self.fator_cubagem
        return max(self.peso_real_kg, peso_cubado)

    def calcular_quantidade_taxavel(self):
        """Quantidade taxavel na unidade predominante do segmento.

        kg -> toneladas taxaveis; m3 -> maior entre cubagem, peso
        convertido pelo fator e quantidade informada; litros ->
        quantidade informada ou cubagem x 1.000; unidades ->
        quantidade informada (conteineres, veiculos, pacotes).
        """
        if self.unidade_medida == "kg":
            return self.calcular_peso_taxavel() / Decimal("1000")
        if self.unidade_medida == "m3":
            candidatos = [self.cubagem_m3,
                          self.peso_real_kg / self.fator_cubagem]
            if self.quantidade is not None:
                candidatos.append(self.quantidade)
            return max(candidatos)
        if self.unidade_medida == "litros":
            if self.quantidade is not None:
                return self.quantidade
            return self.cubagem_m3 * Decimal("1000")
        # unidades
        return self.quantidade if self.quantidade is not None else Decimal("0")

    def calcular_piso_minimo_referencia(self, eixos=None, *,
                                        coef_deslocamento_km_eixo=None,
                                        custo_carga_descarga=None):
        """Piso de referencia com os coeficientes do segmento.

        Coeficientes configuraveis (sobrescreviveis aqui); nao e a
        tabela oficial vigente da ANTT. Sem eixos conhecidos, retorna
        None (sem referencia, em vez de chutar um numero).
        """
        eixos = self.eixos if eixos is None else _validar_eixos(eixos)
        if eixos is None:
            return None
        seg = self.parametros_segmento or SEGMENTOS["carga_geral"]
        coef = (seg.piso_coef_deslocamento_km_eixo
                if coef_deslocamento_km_eixo is None
                else coef_deslocamento_km_eixo)
        cc = (seg.piso_custo_carga_descarga
              if custo_carga_descarga is None else custo_carga_descarga)
        return calcular_piso_referencia(
            self.distancia_km, eixos,
            coef_deslocamento_km_eixo=coef, custo_carga_descarga=cc,
        )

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
        tarifa_por_ton_km=None,
        pedagio=Decimal("0"),
        *,
        tarifa_por_unidade_km=None,
        tarifa_minima_por_ton_km=None,
        tarifa_minima_por_unidade_km=None,
        pedagio_por_eixo=None,
        eixos=None,
        pracas_pedagio=1,
        comparar_piso_referencia=True,
        piso_coef_deslocamento_km_eixo=None,
        piso_custo_carga_descarga=None,
        aliquota_imposto=None,
    ):
        """
        Calcula o preco do frete e trava pela margem minima.

        tarifa_por_ton_km: tarifa historica (unidade kg). Para
        m3/litros/unidades use tarifa_por_unidade_km (R$ por
        unidade-km). tarifa_minima_*: piso da tarifa; sem informar,
        vale a tarifa minima do segmento (quando segmento foi dado).
        pedagio: valor fechado, OU pedagio_por_eixo x eixos x
        pracas_pedagio (nao os dois). eixos tambem alimenta a
        comparacao com o piso minimo de referencia configuravel.
        aliquota_imposto: sobrescreve a do construtor nesta cotacao;
        incide sobre a receita liquida de repasses.
        """
        if tarifa_por_ton_km is not None and tarifa_por_unidade_km is not None:
            raise ValueError(
                "informe tarifa_por_ton_km OU tarifa_por_unidade_km, nao as duas"
            )
        tarifa_bruta = (tarifa_por_unidade_km
                        if tarifa_por_unidade_km is not None
                        else tarifa_por_ton_km)
        if tarifa_bruta is None:
            raise ValueError(
                "informe tarifa_por_ton_km ou tarifa_por_unidade_km"
            )
        tarifa = _validar(
            "tarifa_por_unidade_km",
            _para_decimal(tarifa_bruta, "tarifa_por_unidade_km"),
            minimo=Decimal("0"), minimo_exclusivo=True,
        )
        tarifa_minima_bruta = (
            tarifa_minima_por_unidade_km
            if tarifa_minima_por_unidade_km is not None
            else tarifa_minima_por_ton_km
        )
        if tarifa_minima_bruta is None and self.parametros_segmento:
            tarifa_minima_bruta = (
                self.parametros_segmento.tarifa_minima_por_unidade_km
            )
        tarifa_minima_aplicada = False
        if tarifa_minima_bruta is not None:
            # Explicita: deve ser > 0 (comportamento historico).
            # Vinda do segmento: 0 significa "sem tarifa minima".
            explicita = (tarifa_minima_por_unidade_km is not None
                         or tarifa_minima_por_ton_km is not None)
            tarifa_minima = _validar(
                "tarifa_minima_por_unidade_km",
                _para_decimal(tarifa_minima_bruta,
                              "tarifa_minima_por_unidade_km"),
                minimo=Decimal("0"), minimo_exclusivo=explicita,
            )
            if tarifa_minima > tarifa:
                tarifa = tarifa_minima
                tarifa_minima_aplicada = True
        eixos_cotacao = self.eixos if eixos is None else _validar_eixos(eixos)
        pedagio_por_eixo_decimal = None
        pracas = None
        if pedagio_por_eixo is not None:
            pedagio_fechado = _validar(
                "pedagio", _para_decimal(pedagio, "pedagio"),
                minimo=Decimal("0"),
            )
            if pedagio_fechado > 0:
                raise ValueError(
                    "informe pedagio fechado OU pedagio_por_eixo, nao os dois"
                )
            if eixos_cotacao is None:
                raise ValueError(
                    "pedagio_por_eixo exige eixos (no construtor ou aqui)"
                )
            pracas = _validar_inteiro_positivo(pracas_pedagio,
                                               "pracas_pedagio")
            pedagio_por_eixo_decimal = _para_decimal(
                pedagio_por_eixo, "pedagio_por_eixo"
            )
            pedagio = calcular_pedagio_por_eixo(
                pedagio_por_eixo_decimal, eixos_cotacao, pracas
            )
        else:
            pedagio = _moeda(_validar(
                "pedagio", _para_decimal(pedagio, "pedagio"),
                minimo=Decimal("0")
            ))
        aliquota = self.aliquota_imposto if aliquota_imposto is None else _validar(
            "aliquota_imposto",
            _para_decimal(aliquota_imposto, "aliquota_imposto"),
            minimo=Decimal("0"), maximo_exclusivo=Decimal("1"),
        )

        peso_taxavel_kg = self.calcular_peso_taxavel()
        quantidade_taxavel = self.calcular_quantidade_taxavel()

        # Componentes arredondados em centavos; os totais somam os
        # componentes, entao o relatorio fecha no centavo.
        frete_peso = _moeda(quantidade_taxavel * self.distancia_km * tarifa)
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

        # Comparacao com o piso minimo de referencia (configuravel).
        # A base e a receita liquida de repasses (sem pedagio), que e
        # o valor do frete comparavel ao piso.
        piso = None
        if comparar_piso_referencia:
            piso = self.calcular_piso_minimo_referencia(
                eixos_cotacao,
                coef_deslocamento_km_eixo=piso_coef_deslocamento_km_eixo,
                custo_carga_descarga=piso_custo_carga_descarga,
            )
        if piso is not None and piso > 0:
            diferenca_piso = receita_liquida - piso
            percentual_piso = (receita_liquida / piso * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            status_piso = ("ACIMA_DO_PISO_REFERENCIA"
                           if receita_liquida >= piso
                           else "ABAIXO_DO_PISO_REFERENCIA")
        else:
            diferenca_piso = None
            percentual_piso = None
            status_piso = "SEM_REFERENCIA"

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
            segmento=self.segmento,
            unidade_medida=self.unidade_medida,
            quantidade_taxavel=quantidade_taxavel,
            tarifa_minima_aplicada=tarifa_minima_aplicada,
            eixos=eixos_cotacao,
            pedagio_por_eixo=pedagio_por_eixo_decimal,
            pracas_pedagio=pracas,
            piso_minimo_referencia=piso,
            diferenca_para_piso=diferenca_piso,
            percentual_sobre_piso=percentual_piso,
            status_piso=status_piso,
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
        segmento="carga_geral",    # parametros do segmento
        eixos=6,                   # carreta: pedagio e piso por eixo
    )

    resultado = motor.calcular_preco_sugerido(
        tarifa_por_ton_km="0.35",
        pedagio_por_eixo="28.33",  # x 6 eixos x 5 pracas = R$ 849,90
        pracas_pedagio=5,
    )

    print("=== RELATORIO DE PRECIFICACAO E MARGEM (SCL) ===")
    for chave, valor in resultado.as_dict().items():
        print(f"{chave}: {valor}")
