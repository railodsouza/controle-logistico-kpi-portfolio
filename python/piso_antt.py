"""
Piso minimo de frete da ANTT (PNPM-TRC), coeficientes oficiais.

Fonte: Resolucao ANTT n. 5.867/2020, Anexo II, coeficientes
reajustados pela Portaria SUROC n. 22, de 28/09/2026, em vigor desde
30/09/2026 (diesel S10 de referencia: R$ 7,33/litro). Texto oficial:
https://anttlegis.antt.gov.br/action/UrlPublicasAction.php?acao=abrirAtoPublico&sgl_tipo=POR&num_ato=00000022&seq_ato=000&vlr_ano=2026&sgl_orgao=SUROC/ANTT/MT

Formula oficial (art. 5o da Resolucao 5.867/2020):
    piso = distancia_km x CCD + CC
    retorno vazio obrigatorio = 0,92 x distancia_retorno_km x CCD
Pedagio nao integra o piso: e acrescido por fora, como repasse
(art. 3o, paragrafos 1o e 3o). Lucro, tributos, taxas e despesas de
administracao tambem nao integram o piso.

Tabelas: A = composicao veicular ou caminhao simples; B = apenas
unidade de tracao; C = A em operacao de alto desempenho; D = B em
alto desempenho. Eixos sao os da composicao, suspensos ou nao.
Numero de eixos sem coluna usa a coluna imediatamente inferior ou,
se nao houver, a superior (art. 5o, paragrafo 5o). Celula em branco
na portaria significa combinacao nao utilizada para aquele tipo de
carga: aqui ela retorna explicitamente SEM coeficiente, nunca um
valor inventado ou interpolado.

A PNPM-TRC vale para carga lotacao e nao se aplica a transporte de
carga propria nem a contratos de TAC-agregado (art. 7o, paragrafo
unico). Por isso fracionado, e-commerce/last mile, frota propria e
TAC/agregado nao tem tipo de carga padrao no mapeamento abaixo: o
calculo so acontece se o usuario informar tipo_carga_antt
explicitamente, assumindo que a operacao concreta e lotacao
remunerada enquadrada na norma.

Para atualizar na proxima portaria: substitua COEFICIENTES e os
metadados VERSAO_* abaixo (e rode scripts/gerar_seed.py para o SQL
acompanhar). Confira sempre a calculadora oficial antes de
contratar: https://calculadorafrete.antt.gov.br/
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

VERSAO_CODIGO = "SUROC-22-2026"
VERSAO_RESOLUCAO = "Resolução ANTT nº 5.867/2020, Anexo II"
VERSAO_PORTARIA = "Portaria SUROC nº 22, de 28 de setembro de 2026"
VERSAO_VIGENCIA_INICIO = "2026-09-30"
VERSAO_DIESEL_REFERENCIA = Decimal("7.33")
VERSAO_FONTE_URL = (
    "https://anttlegis.antt.gov.br/action/UrlPublicasAction.php"
    "?acao=abrirAtoPublico&sgl_tipo=POR&num_ato=00000022&seq_ato=000"
    "&vlr_ano=2026&sgl_orgao=SUROC/ANTT/MT"
)
CALCULADORA_OFICIAL_URL = "https://calculadorafrete.antt.gov.br/"

EIXOS_TABELA = (2, 3, 4, 5, 6, 7, 9)
TABELAS = ("A", "B", "C", "D")

TIPOS_CARGA_ANTT = {
    "granel_solido": "Granel sólido",
    "granel_liquido": "Granel líquido",
    "frigorificada_ou_aquecida": "Frigorificada ou aquecida",
    "conteinerizada": "Conteinerizada",
    "carga_geral": "Carga geral",
    "neogranel": "Neogranel",
    "perigosa_granel_solido": "Perigosa (granel sólido)",
    "perigosa_granel_liquido": "Perigosa (granel líquido)",
    "perigosa_frigorificada_ou_aquecida":
        "Perigosa (frigorificada ou aquecida)",
    "perigosa_conteinerizada": "Perigosa (conteinerizada)",
    "perigosa_carga_geral": "Perigosa (carga geral)",
    "granel_pressurizada": "Carga granel pressurizada",
}

# Mapeamento segmento do projeto -> tipo de carga oficial padrao.
# None = sem correspondencia direta / fora do ambito padrao da
# PNPM-TRC; nesses casos nao ha piso automatico.
MAPEAMENTO_SEGMENTO_ANTT = {
    "carga_geral": "carga_geral",
    "fracionado": None,
    "granel_solido": "granel_solido",
    "granel_liquido": "perigosa_granel_liquido",
    "refrigerado": "frigorificada_ou_aquecida",
    "conteiner": "conteinerizada",
    "carga_perigosa": "perigosa_carga_geral",
    "veiculos_cegonha": "neogranel",
    "mudancas": "carga_geral",
    "ecommerce_last_mile": None,
    "frota_propria": None,
    "tac_agregado": None,
}

OBSERVACOES_MAPEAMENTO = {
    "carga_geral": "Correspondência direta, em carga lotação.",
    "fracionado": "Sem piso automático: a PNPM-TRC vale para carga "
                  "lotação, não para carga fracionada.",
    "granel_solido": "Correspondência direta; se perigoso, use "
                     "perigosa_granel_solido.",
    "granel_liquido": "Padrão de combustíveis/perigoso; líquido não "
                      "perigoso deve usar granel_liquido.",
    "refrigerado": "Correspondência direta; se perigoso, use "
                   "perigosa_frigorificada_ou_aquecida.",
    "conteiner": "Correspondência direta; retorno vazio é obrigatório "
                 "no transporte de contêineres.",
    "carga_perigosa": "Padrão perigosa (carga geral); ajuste o subtipo "
                      "conforme a apresentação da carga.",
    "veiculos_cegonha": "Veículos em lote homogêneo, sem acondicionamento "
                        "específico: neogranel.",
    "mudancas": "Bens acondicionados e contados em lotação exclusiva: "
                "carga geral.",
    "ecommerce_last_mile": "Sem piso automático: em regra fracionado/"
                           "urbano, fora da carga lotação da PNPM-TRC.",
    "frota_propria": "Sem piso: a PNPM-TRC não se aplica ao transporte "
                     "de carga própria.",
    "tac_agregado": "Sem piso automático: contratos de TAC-agregado são "
                    "excluídos; TAC independente em lotação deve informar "
                    "o tipo de carga da operação.",
}

# Coeficientes oficiais (CCD R$/km, CC R$) por tabela e tipo de
# carga, na ordem de EIXOS_TABELA. None = celula em branco na
# Portaria SUROC 22/2026 (combinacao nao utilizada).
_COEFICIENTES_TEXTO = {'A': {'granel_solido': (('4.1056', '460.59'),
                         ('5.2555', '552.24'),
                         ('5.9476', '597.00'),
                         ('6.8548', '664.83'),
                         ('7.5641', '680.01'),
                         ('8.2316', '820.34'),
                         ('9.4318', '908.91')),
       'granel_liquido': (('4.1796', '471.98'),
                          ('5.3511', '569.57'),
                          ('6.1019', '621.52'),
                          ('7.0226', '693.08'),
                          ('7.7372', '709.72'),
                          ('8.3700', '840.50'),
                          ('9.5909', '934.76')),
       'frigorificada_ou_aquecida': (('4.8234', '520.07'),
                                     ('6.1659', '623.27'),
                                     ('7.0345', '686.63'),
                                     ('8.0623', '757.98'),
                                     ('8.8911', '772.35'),
                                     ('9.8134', '982.76'),
                                     ('11.1479', '1067.06')),
       'conteinerizada': (None,
                          ('5.2282', '544.75'),
                          ('5.8755', '577.15'),
                          ('6.7910', '647.29'),
                          ('7.4986', '662.01'),
                          ('8.2292', '819.69'),
                          ('9.3486', '886.05')),
       'carga_geral': (('4.0738', '451.84'),
                       ('5.2177', '541.86'),
                       ('5.9180', '588.86'),
                       ('6.8284', '657.56'),
                       ('7.5347', '671.93'),
                       ('8.2727', '831.66'),
                       ('9.4114', '903.32')),
       'neogranel': (('3.6743', '451.84'),
                     ('5.2162', '541.44'),
                     ('5.9453', '596.35'),
                     ('6.8284', '657.56'),
                     ('7.5347', '671.93'),
                     ('8.2727', '831.66'),
                     ('9.4114', '903.32')),
       'perigosa_granel_solido': (('4.8756', '608.79'),
                                  ('6.0354', '703.16'),
                                  ('6.7644', '753.03'),
                                  ('7.6715', '820.86'),
                                  ('8.3808', '836.04'),
                                  ('9.0666', '981.39'),
                                  ('10.2747', '1072.15')),
       'perigosa_granel_liquido': (('4.9621', '632.58'),
                                   ('6.1436', '732.90'),
                                   ('6.8986', '789.96'),
                                   ('7.8193', '861.51'),
                                   ('8.5339', '878.16'),
                                   ('9.1849', '1013.95'),
                                   ('10.4138', '1110.41')),
       'perigosa_frigorificada_ou_aquecida': (('5.4315', '630.88'),
                                              ('6.7869', '737.63'),
                                              ('7.6718', '807.63'),
                                              ('8.6996', '878.98'),
                                              ('9.5284', '893.35'),
                                              ('10.4745', '1110.28'),
                                              ('11.8192', '1197.43')),
       'perigosa_conteinerizada': (None,
                                   ('5.6126', '645.45'),
                                   ('6.2966', '682.95'),
                                   ('7.2121', '753.10'),
                                   ('7.9198', '767.81'),
                                   ('8.6686', '930.51'),
                                   ('9.7960', '999.06')),
       'perigosa_carga_geral': (('4.4482', '549.81'),
                                ('5.6021', '642.55'),
                                ('6.3392', '694.66'),
                                ('7.2495', '763.36'),
                                ('7.9558', '777.73'),
                                ('8.7121', '942.48'),
                                ('9.8588', '1016.33')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('7.1929', '757.81'),
                               ('7.9452', '784.82'),
                               None,
                               ('9.9531', '1052.26'))},
 'B': {'granel_solido': (None,
                         None,
                         ('5.3538', '533.40'),
                         ('6.0900', '594.62'),
                         ('6.7863', '608.99'),
                         ('7.2181', '720.31'),
                         ('8.0379', '773.22')),
       'granel_liquido': (None,
                          None,
                          ('5.4189', '533.40'),
                          ('6.1551', '594.62'),
                          ('6.8514', '608.99'),
                          ('7.2832', '720.31'),
                          ('8.1030', '773.22')),
       'frigorificada_ou_aquecida': (None,
                                     None,
                                     ('6.2988', '584.04'),
                                     ('7.1428', '645.26'),
                                     ('7.9617', '659.62'),
                                     ('8.4117', '775.96'),
                                     ('9.3892', '831.06')),
       'conteinerizada': (None,
                          None,
                          ('5.3538', '533.40'),
                          ('6.0900', '594.62'),
                          ('6.7863', '608.99'),
                          ('7.2181', '720.31'),
                          ('8.0379', '773.22')),
       'carga_geral': (None,
                       None,
                       ('5.3538', '533.40'),
                       ('6.0900', '594.62'),
                       ('6.7863', '608.99'),
                       ('7.2181', '720.31'),
                       ('8.0379', '773.22')),
       'neogranel': (None,
                     None,
                     ('5.3538', '533.40'),
                     ('6.0900', '594.62'),
                     ('6.7863', '608.99'),
                     ('7.2181', '720.31'),
                     ('8.0379', '773.22')),
       'perigosa_granel_solido': (None,
                                  None,
                                  ('6.1705', '689.44'),
                                  ('6.9067', '750.65'),
                                  ('7.6030', '765.02'),
                                  ('8.0530', '881.36'),
                                  ('8.8808', '936.46')),
       'perigosa_granel_liquido': (None,
                                   None,
                                   ('6.2156', '701.84'),
                                   ('6.9518', '763.06'),
                                   ('7.6481', '777.43'),
                                   ('8.0981', '893.76'),
                                   ('8.9259', '948.87')),
       'perigosa_frigorificada_ou_aquecida': (None,
                                              None,
                                              ('6.9361', '705.04'),
                                              ('7.7801', '766.25'),
                                              ('8.5990', '780.62'),
                                              ('9.0727', '903.48'),
                                              ('10.0606', '961.43')),
       'perigosa_conteinerizada': (None,
                                   None,
                                   ('5.7749', '639.21'),
                                   ('6.5111', '700.42'),
                                   ('7.2074', '714.79'),
                                   ('7.6574', '831.13'),
                                   ('8.4853', '886.23')),
       'perigosa_carga_geral': (None,
                                None,
                                ('5.7749', '639.21'),
                                ('6.5111', '700.42'),
                                ('7.2074', '714.79'),
                                ('7.6574', '831.13'),
                                ('8.4853', '886.23')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('6.0900', '594.62'),
                               ('6.7863', '608.99'),
                               None,
                               ('8.0379', '773.22'))},
 'C': {'granel_solido': (('3.4876', '174.38'),
                         ('4.4476', '198.05'),
                         ('5.0799', '215.03'),
                         ('5.8290', '229.64'),
                         ('6.5029', '232.91'),
                         ('6.8871', '270.36'),
                         ('7.8999', '292.59')),
       'granel_liquido': (('3.5350', '176.84'),
                          ('4.5028', '201.78'),
                          ('5.1771', '220.31'),
                          ('5.9310', '235.73'),
                          ('6.6068', '239.32'),
                          ('6.9785', '274.70'),
                          ('7.9988', '298.16')),
       'frigorificada_ou_aquecida': (('4.1786', '205.65'),
                                     ('5.3115', '232.97'),
                                     ('6.0901', '256.16'),
                                     ('6.9516', '271.54'),
                                     ('7.7470', '274.63'),
                                     ('8.2358', '329.34'),
                                     ('9.3985', '351.60')),
       'conteinerizada': (None,
                          ('4.4378', '196.43'),
                          ('5.0540', '210.75'),
                          ('5.8061', '225.87'),
                          ('6.4794', '229.04'),
                          ('6.8862', '270.22'),
                          ('7.8701', '287.67')),
       'carga_geral': (('3.4762', '172.50'),
                       ('4.4341', '195.81'),
                       ('5.0693', '213.27'),
                       ('5.8195', '228.08'),
                       ('6.4924', '231.17'),
                       ('6.9018', '272.80'),
                       ('7.8926', '291.39')),
       'neogranel': (('3.0767', '172.50'),
                     ('4.4335', '195.72'),
                     ('5.0791', '214.89'),
                     ('5.8195', '228.08'),
                     ('6.4924', '231.17'),
                     ('6.9018', '272.80'),
                     ('7.8926', '291.39')),
       'perigosa_granel_solido': (('4.0241', '224.77'),
                                  ('4.9948', '250.19'),
                                  ('5.6653', '270.47'),
                                  ('6.4144', '285.09'),
                                  ('7.0883', '288.36'),
                                  ('7.4921', '329.05'),
                                  ('8.5135', '352.70')),
       'perigosa_granel_liquido': (('4.0551', '229.89'),
                                   ('5.0336', '256.60'),
                                   ('5.7135', '278.43'),
                                   ('6.4674', '293.85'),
                                   ('7.1433', '297.43'),
                                   ('7.5346', '336.06'),
                                   ('8.5635', '360.94')),
       'perigosa_frigorificada_ou_aquecida': (('4.6738', '253.51'),
                                              ('5.8205', '283.12'),
                                              ('6.6174', '310.60'),
                                              ('7.4789', '325.98'),
                                              ('8.2743', '329.07'),
                                              ('8.7886', '388.00'),
                                              ('9.9625', '412.10')),
       'perigosa_conteinerizada': (None,
                                   ('4.7065', '237.75'),
                                   ('5.3608', '255.37'),
                                   ('6.1129', '270.49'),
                                   ('6.7862', '273.66'),
                                   ('7.2127', '318.08'),
                                   ('8.2051', '336.95')),
       'perigosa_carga_geral': (('3.7341', '212.06'),
                                ('4.7027', '237.13'),
                                ('5.3761', '257.89'),
                                ('6.1263', '272.70'),
                                ('6.7992', '275.79'),
                                ('7.2283', '320.66'),
                                ('8.2277', '340.67')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('5.9504', '249.68'),
                               ('6.6398', '255.50'),
                               None,
                               ('8.0871', '323.48'))},
 'D': {'granel_solido': (None,
                         None,
                         ('4.6343', '201.32'),
                         ('5.2278', '214.52'),
                         ('5.8907', '217.61'),
                         ('6.1067', '248.80'),
                         ('6.8223', '263.35')),
       'granel_liquido': (None,
                          None,
                          ('4.6994', '201.32'),
                          ('5.2929', '214.52'),
                          ('5.9558', '217.61'),
                          ('6.1718', '248.80'),
                          ('6.8874', '263.35')),
       'frigorificada_ou_aquecida': (None,
                                     None,
                                     ('5.5936', '234.06'),
                                     ('6.2949', '247.25'),
                                     ('7.0803', '250.34'),
                                     ('7.3160', '284.78'),
                                     ('8.1899', '300.75')),
       'conteinerizada': (None,
                          None,
                          ('4.6343', '201.32'),
                          ('5.2278', '214.52'),
                          ('5.8907', '217.61'),
                          ('6.1067', '248.80'),
                          ('6.8223', '263.35')),
       'carga_geral': (None,
                       None,
                       ('4.6343', '201.32'),
                       ('5.2278', '214.52'),
                       ('5.8907', '217.61'),
                       ('6.1067', '248.80'),
                       ('6.8223', '263.35')),
       'neogranel': (None,
                     None,
                     ('4.6343', '201.32'),
                     ('5.2278', '214.52'),
                     ('5.8907', '217.61'),
                     ('6.1067', '248.80'),
                     ('6.8223', '263.35')),
       'perigosa_granel_solido': (None,
                                  None,
                                  ('5.2197', '256.77'),
                                  ('5.8131', '269.96'),
                                  ('6.4760', '273.05'),
                                  ('6.7117', '307.49'),
                                  ('7.4359', '323.46')),
       'perigosa_granel_liquido': (None,
                                   None,
                                   ('5.2359', '259.44'),
                                   ('5.8293', '272.63'),
                                   ('6.4922', '275.73'),
                                   ('6.7279', '307.49'),
                                   ('7.4521', '326.13')),
       'perigosa_frigorificada_ou_aquecida': (None,
                                              None,
                                              ('6.1208', '288.50'),
                                              ('6.8222', '301.69'),
                                              ('7.6076', '304.78'),
                                              ('7.8688', '343.44'),
                                              ('8.7539', '361.25')),
       'perigosa_conteinerizada': (None,
                                   None,
                                   ('4.9411', '245.95'),
                                   ('5.5346', '259.14'),
                                   ('6.1975', '262.23'),
                                   ('6.4332', '296.67'),
                                   ('7.1574', '312.64')),
       'perigosa_carga_geral': (None,
                                None,
                                ('4.9411', '245.95'),
                                ('5.5346', '259.14'),
                                ('6.1975', '262.23'),
                                ('6.4332', '296.67'),
                                ('7.1574', '312.64')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('5.2278', '214.52'),
                               ('5.8907', '217.61'),
                               None,
                               ('6.8223', '263.35'))}}

COEFICIENTES = {
    tabela: {
        tipo: tuple(
            None if par is None else (Decimal(par[0]), Decimal(par[1]))
            for par in valores
        )
        for tipo, valores in cargas.items()
    }
    for tabela, cargas in _COEFICIENTES_TEXTO.items()
}


@dataclass(frozen=True)
class ResultadoPisoANTT:
    """Resultado do piso oficial; piso None quando nao aplicavel."""

    piso_minimo_antt: Decimal = None
    tabela: str = "A"
    tipo_carga_antt: str = None
    eixos_informados: int = None
    eixos_tabela: int = None
    ccd: Decimal = None
    cc: Decimal = None
    distancia_km: Decimal = None
    distancia_retorno_vazio_km: Decimal = Decimal("0")
    retorno_vazio_obrigatorio: bool = False
    valor_retorno_vazio: Decimal = Decimal("0.00")
    status: str = "SEM_PISO_ANTT_APLICAVEL"
    versao: str = VERSAO_CODIGO
    fonte: str = VERSAO_PORTARIA
    vigencia_inicio: str = VERSAO_VIGENCIA_INICIO


def _decimal(valor, nome):
    if isinstance(valor, bool) or valor is None:
        raise TypeError(f"{nome} deve ser numerico")
    try:
        resultado = valor if isinstance(valor, Decimal) else Decimal(str(valor).replace(",", "."))
    except InvalidOperation:
        raise ValueError(f"{nome} nao e um numero valido: {valor!r}") from None
    if not resultado.is_finite():
        raise ValueError(f"{nome} deve ser finito")
    return resultado


def _validar_tabela(tabela):
    tabela = str(tabela).strip().upper()
    if tabela not in TABELAS:
        raise ValueError(f"tabela_piso_antt deve ser A, B, C ou D, nao {tabela!r}")
    return tabela


def _validar_tipo_carga(tipo_carga):
    if tipo_carga not in TIPOS_CARGA_ANTT:
        raise ValueError(
            f"tipo_carga_antt desconhecido: {tipo_carga!r}; "
            f"opcoes: {', '.join(sorted(TIPOS_CARGA_ANTT))}"
        )
    return tipo_carga


def _validar_eixos(eixos):
    if isinstance(eixos, bool) or not isinstance(eixos, int):
        raise TypeError("eixos deve ser inteiro")
    if eixos < 1 or eixos > 12:
        raise ValueError(f"eixos deve ser entre 1 e 12, nao {eixos}")
    return eixos


def eixos_da_tabela(eixos):
    """Coluna oficial: exata, senao inferior, senao superior."""
    eixos = _validar_eixos(eixos)
    if eixos in EIXOS_TABELA:
        return eixos
    inferiores = [e for e in EIXOS_TABELA if e < eixos]
    return max(inferiores) if inferiores else min(EIXOS_TABELA)


def obter_coeficientes(tabela, tipo_carga_antt, eixos):
    """(ccd, cc, eixos_tabela) ou (None, None, eixos_tabela) se a
    celula oficial estiver em branco."""
    tabela = _validar_tabela(tabela)
    tipo = _validar_tipo_carga(tipo_carga_antt)
    eixos_tabela = eixos_da_tabela(eixos)
    par = COEFICIENTES[tabela][tipo][EIXOS_TABELA.index(eixos_tabela)]
    if par is None:
        return None, None, eixos_tabela
    return par[0], par[1], eixos_tabela


def tipo_carga_padrao(segmento):
    """Tipo oficial padrao do segmento, ou None sem correspondencia."""
    if segmento not in MAPEAMENTO_SEGMENTO_ANTT:
        raise ValueError(f"segmento desconhecido: {segmento!r}")
    return MAPEAMENTO_SEGMENTO_ANTT[segmento]


def calcular_piso_antt(distancia_km, eixos, *, tabela="A",
                       tipo_carga_antt=None, segmento=None,
                       distancia_retorno_vazio_km=0,
                       retorno_vazio_obrigatorio=False):
    """Calcula o piso oficial, ou explica por que nao ha piso.

    Informe tipo_carga_antt ou segmento (usa o mapeamento padrao).
    Retorno vazio so entra se retorno_vazio_obrigatorio=True; nesse
    caso distancia_retorno_vazio_km deve ser a distancia de retorno
    fixada em contrato.
    """
    tabela = _validar_tabela(tabela)
    distancia = _decimal(distancia_km, "distancia_km")
    if distancia <= 0:
        raise ValueError("distancia_km deve ser > 0")
    distancia_retorno = _decimal(
        distancia_retorno_vazio_km, "distancia_retorno_vazio_km")
    if distancia_retorno < 0:
        raise ValueError("distancia_retorno_vazio_km deve ser >= 0")
    if retorno_vazio_obrigatorio and distancia_retorno <= 0:
        raise ValueError(
            "retorno_vazio_obrigatorio exige distancia_retorno_vazio_km > 0")
    tipo = tipo_carga_antt
    if tipo is None and segmento is not None:
        tipo = tipo_carga_padrao(segmento)
    base = dict(tabela=tabela, tipo_carga_antt=tipo,
                eixos_informados=eixos, distancia_km=distancia,
                distancia_retorno_vazio_km=distancia_retorno,
                retorno_vazio_obrigatorio=bool(retorno_vazio_obrigatorio))
    if tipo is None:
        return ResultadoPisoANTT(status="SEM_PISO_ANTT_APLICAVEL", **base)
    _validar_tipo_carga(tipo)
    if eixos is None:
        return ResultadoPisoANTT(status="SEM_EIXOS_PARA_PISO", **base)
    ccd, cc, eixos_tabela = obter_coeficientes(tabela, tipo, eixos)
    base["eixos_tabela"] = eixos_tabela
    if ccd is None:
        return ResultadoPisoANTT(status="SEM_COEFICIENTE_OFICIAL", **base)
    retorno = (Decimal("0.92") * distancia_retorno * ccd
               if retorno_vazio_obrigatorio else Decimal("0"))
    piso = (distancia * ccd + cc + retorno).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    return ResultadoPisoANTT(
        piso_minimo_antt=piso, ccd=ccd, cc=cc,
        valor_retorno_vazio=retorno.quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP),
        status="PISO_ANTT_CALCULADO", **base)
