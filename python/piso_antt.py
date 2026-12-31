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

VERSAO_CODIGO = "RES-6097-2026"
VERSAO_RESOLUCAO = "Resolução ANTT nº 5.867/2020, Anexo II, com redação da Resolução ANTT nº 6.097/2026"
VERSAO_PORTARIA = "Resolução ANTT nº 6.097, de 30 de dezembro de 2026 (DOU 31/12/2026)"
VERSAO_VIGENCIA_INICIO = "2027-01-06"
VERSAO_DIESEL_REFERENCIA = Decimal("7.05")
VERSAO_FONTE_URL = "https://www.in.gov.br/web/dou/-/resolucao-antt-n-6.097-de-30-de-dezembro-de-2026-753676838"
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
_COEFICIENTES_SUROC22_TEXTO = {'A': {'granel_solido': (('4.1056', '460.59'),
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

# Coeficientes oficiais da Resolucao ANTT 6.097/2026 (DOU 31/12/2026,
# edicao 246, secao 1, p. 437). None = celula em branco no DOU.
_COEFICIENTES_RES6097_TEXTO = {'A': {'carga_geral': (('4.0302', '457.40'),
                       ('5.1586', '548.52'),
                       ('5.8513', '596.10'),
                       ('6.7515', '665.65'),
                       ('7.4424', '680.19'),
                       ('8.1896', '841.89'),
                       ('9.3128', '914.43')),
       'conteinerizada': (None,
                          ('5.1692', '551.45'),
                          ('5.8082', '584.25'),
                          ('6.7137', '655.25'),
                          ('7.4059', '670.15'),
                          ('8.1455', '829.77'),
                          ('9.2492', '896.95')),
       'frigorificada_ou_aquecida': (('4.7657', '526.46'),
                                     ('6.0876', '630.94'),
                                     ('6.9465', '695.08'),
                                     ('7.9604', '767.31'),
                                     ('8.7692', '781.85'),
                                     ('9.7030', '994.85'),
                                     ('11.0169', '1080.19')),
       'granel_liquido': (('4.1373', '477.78'),
                          ('5.2936', '576.58'),
                          ('6.0374', '629.16'),
                          ('6.9482', '701.60'),
                          ('7.6474', '718.45'),
                          ('8.2880', '850.83'),
                          ('9.4944', '946.26')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('7.1205', '767.13'),
                               ('7.8579', '794.47'),
                               None,
                               ('9.8611', '1065.21')),
       'granel_solido': (('4.0624', '466.26'),
                         ('5.1968', '559.03'),
                         ('5.8812', '604.34'),
                         ('6.7783', '673.01'),
                         ('7.4721', '688.37'),
                         ('8.1479', '830.43'),
                         ('9.3333', '920.09')),
       'neogranel': (('3.6455', '457.40'),
                     ('5.1570', '548.10'),
                     ('5.8788', '603.68'),
                     ('6.7515', '665.65'),
                     ('7.4424', '680.19'),
                     ('8.1896', '841.89'),
                     ('9.3128', '914.43')),
       'perigosa_carga_geral': (('4.4093', '556.58'),
                                ('5.5477', '650.46'),
                                ('6.2776', '703.21'),
                                ('7.1778', '772.75'),
                                ('7.8687', '787.30'),
                                ('8.6343', '954.07'),
                                ('9.7656', '1028.83')),
       'perigosa_conteinerizada': (None,
                                   ('5.5583', '653.39'),
                                   ('6.2345', '691.35'),
                                   ('7.1400', '762.36'),
                                   ('7.8322', '777.26'),
                                   ('8.5903', '941.96'),
                                   ('9.7021', '1011.35')),
       'perigosa_frigorificada_ou_aquecida': (('5.3813', '638.64'),
                                              ('6.7162', '746.70'),
                                              ('7.5917', '817.56'),
                                              ('8.6055', '889.79'),
                                              ('9.4144', '904.33'),
                                              ('10.3721', '1123.94'),
                                              ('11.6966', '1212.16')),
       'perigosa_granel_liquido': (('4.9295', '640.37'),
                                   ('6.0958', '741.92'),
                                   ('6.8439', '799.67'),
                                   ('7.7547', '872.11'),
                                   ('8.4539', '888.96'),
                                   ('9.1130', '1026.42'),
                                   ('10.3275', '1124.07')),
       'perigosa_granel_solido': (('4.8419', '616.28'),
                                  ('5.9863', '711.81'),
                                  ('6.7080', '762.29'),
                                  ('7.6050', '830.96'),
                                  ('8.2989', '846.32'),
                                  ('8.9931', '993.46'),
                                  ('10.1866', '1085.34'))},
 'B': {'carga_geral': (None,
                       None,
                       ('5.2801', '539.97'),
                       ('6.0040', '601.93'),
                       ('6.6848', '616.48'),
                       ('7.1219', '729.17'),
                       ('7.9223', '782.73')),
       'conteinerizada': (None,
                          None,
                          ('5.2801', '539.97'),
                          ('6.0040', '601.93'),
                          ('6.6848', '616.48'),
                          ('7.1219', '729.17'),
                          ('7.9223', '782.73')),
       'frigorificada_ou_aquecida': (None,
                                     None,
                                     ('6.2018', '591.23'),
                                     ('7.0296', '653.19'),
                                     ('7.8284', '667.74'),
                                     ('8.2840', '785.50'),
                                     ('9.2367', '841.29')),
       'granel_liquido': (None,
                          None,
                          ('5.3460', '539.97'),
                          ('6.0700', '601.93'),
                          ('6.7507', '616.48'),
                          ('7.1878', '729.17'),
                          ('7.9883', '782.73')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('6.0040', '601.93'),
                               ('6.6848', '616.48'),
                               None,
                               ('7.9223', '782.73')),
       'granel_solido': (None,
                         None,
                         ('5.2801', '539.97'),
                         ('6.0040', '601.93'),
                         ('6.6848', '616.48'),
                         ('7.1219', '729.17'),
                         ('7.9223', '782.73')),
       'neogranel': (None,
                     None,
                     ('5.2801', '539.97'),
                     ('6.0040', '601.93'),
                     ('6.6848', '616.48'),
                     ('7.1219', '729.17'),
                     ('7.9223', '782.73')),
       'perigosa_carga_geral': (None,
                                None,
                                ('5.7064', '647.07'),
                                ('6.4303', '709.04'),
                                ('7.1111', '723.58'),
                                ('7.5667', '841.35'),
                                ('8.3752', '897.13')),
       'perigosa_conteinerizada': (None,
                                   None,
                                   ('5.7064', '647.07'),
                                   ('6.4303', '709.04'),
                                   ('7.1111', '723.58'),
                                   ('7.5667', '841.35'),
                                   ('8.3752', '897.13')),
       'perigosa_frigorificada_ou_aquecida': (None,
                                              None,
                                              ('6.8469', '713.71'),
                                              ('7.6748', '775.68'),
                                              ('8.4735', '790.22'),
                                              ('8.9531', '914.59'),
                                              ('9.9163', '973.26')),
       'perigosa_granel_liquido': (None,
                                   None,
                                   ('6.1525', '710.48'),
                                   ('6.8765', '772.44'),
                                   ('7.5572', '786.99'),
                                   ('8.0128', '904.75'),
                                   ('8.8213', '960.54')),
       'perigosa_granel_solido': (None,
                                  None,
                                  ('6.1068', '697.92'),
                                  ('6.8308', '759.89'),
                                  ('7.5116', '774.43'),
                                  ('7.9671', '892.20'),
                                  ('8.7756', '947.98'))},
 'C': {'carga_geral': (('3.4253', '174.62'),
                       ('4.3653', '198.22'),
                       ('4.9921', '215.90'),
                       ('5.7302', '230.88'),
                       ('6.3872', '234.02'),
                       ('6.8018', '276.15'),
                       ('7.7753', '294.97')),
       'conteinerizada': (None,
                          ('4.3691', '198.85'),
                          ('4.9766', '213.34'),
                          ('5.7167', '228.64'),
                          ('6.3741', '231.85'),
                          ('6.7860', '273.54'),
                          ('7.7525', '291.21')),
       'frigorificada_ou_aquecida': (('4.1130', '208.18'),
                                     ('5.2226', '235.84'),
                                     ('5.9906', '259.32'),
                                     ('6.8361', '274.88'),
                                     ('7.6111', '278.01'),
                                     ('8.1059', '333.39'),
                                     ('9.2461', '355.92')),
       'granel_liquido': (('3.4849', '179.01'),
                          ('4.4349', '204.26'),
                          ('5.1012', '223.02'),
                          ('5.8431', '238.63'),
                          ('6.5031', '242.26'),
                          ('6.8794', '278.08'),
                          ('7.8828', '301.83')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('5.8628', '252.75'),
                               ('6.5365', '258.64'),
                               None,
                               ('7.9722', '327.46')),
       'granel_solido': (('3.4368', '176.53'),
                         ('4.3790', '200.48'),
                         ('5.0028', '217.67'),
                         ('5.7399', '232.47'),
                         ('6.3979', '235.78'),
                         ('6.7868', '273.69'),
                         ('7.7827', '296.19')),
       'neogranel': (('3.0405', '174.62'),
                     ('4.3647', '198.13'),
                     ('5.0020', '217.53'),
                     ('5.7302', '230.88'),
                     ('6.3872', '234.02'),
                     ('6.8018', '276.15'),
                     ('7.7753', '294.97')),
       'perigosa_carga_geral': (('3.6864', '214.66'),
                                ('4.6372', '240.04'),
                                ('5.3027', '261.07'),
                                ('6.0408', '276.05'),
                                ('6.6978', '279.19'),
                                ('7.1323', '324.61'),
                                ('8.1145', '344.86')),
       'perigosa_conteinerizada': (None,
                                   ('4.6410', '240.68'),
                                   ('5.2872', '258.51'),
                                   ('6.0273', '273.81'),
                                   ('6.6847', '277.02'),
                                   ('7.1165', '322.00'),
                                   ('8.0916', '341.09')),
       'perigosa_frigorificada_ou_aquecida': (('4.6142', '256.62'),
                                              ('5.7380', '286.60'),
                                              ('6.5243', '314.43'),
                                              ('7.3698', '329.99'),
                                              ('8.1448', '333.12'),
                                              ('8.6655', '392.77'),
                                              ('9.8170', '417.17')),
       'perigosa_granel_liquido': (('4.0114', '232.72'),
                                   ('4.9722', '259.75'),
                                   ('5.6442', '281.85'),
                                   ('6.3861', '297.46'),
                                   ('7.0461', '301.09'),
                                   ('7.4423', '340.20'),
                                   ('8.4544', '365.38')),
       'perigosa_granel_solido': (('3.9799', '227.53'),
                                  ('4.9329', '253.27'),
                                  ('5.5954', '273.80'),
                                  ('6.3324', '288.59'),
                                  ('6.9905', '291.90'),
                                  ('7.3993', '333.09'),
                                  ('8.4038', '357.03'))},
 'D': {'carga_geral': (None,
                       None,
                       ('4.5517', '203.80'),
                       ('5.1313', '217.15'),
                       ('5.7781', '220.29'),
                       ('5.9968', '251.86'),
                       ('6.6918', '266.59')),
       'conteinerizada': (None,
                          None,
                          ('4.5517', '203.80'),
                          ('5.1313', '217.15'),
                          ('5.7781', '220.29'),
                          ('5.9968', '251.86'),
                          ('6.6918', '266.59')),
       'frigorificada_ou_aquecida': (None,
                                     None,
                                     ('5.4879', '236.94'),
                                     ('6.1713', '250.29'),
                                     ('6.9362', '253.42'),
                                     ('7.1748', '288.28'),
                                     ('8.0226', '304.45')),
       'granel_liquido': (None,
                          None,
                          ('4.6177', '203.80'),
                          ('5.1972', '217.15'),
                          ('5.8441', '220.29'),
                          ('6.0628', '251.86'),
                          ('6.7577', '266.59')),
       'granel_pressurizada': (None,
                               None,
                               None,
                               ('5.1313', '217.15'),
                               ('5.7781', '220.29'),
                               None,
                               ('6.6918', '266.59')),
       'granel_solido': (None,
                         None,
                         ('4.5517', '203.80'),
                         ('5.1313', '217.15'),
                         ('5.7781', '220.29'),
                         ('5.9968', '251.86'),
                         ('6.6918', '266.59')),
       'neogranel': (None,
                     None,
                     ('4.5517', '203.80'),
                     ('5.1313', '217.15'),
                     ('5.7781', '220.29'),
                     ('5.9968', '251.86'),
                     ('6.6918', '266.59')),
       'perigosa_carga_geral': (None,
                                None,
                                ('4.8623', '248.97'),
                                ('5.4419', '262.32'),
                                ('6.0887', '265.46'),
                                ('6.3273', '300.32'),
                                ('7.0310', '316.48')),
       'perigosa_conteinerizada': (None,
                                   None,
                                   ('4.8623', '248.97'),
                                   ('5.4419', '262.32'),
                                   ('6.0887', '265.46'),
                                   ('6.3273', '300.32'),
                                   ('7.0310', '316.48')),
       'perigosa_frigorificada_ou_aquecida': (None,
                                              None,
                                              ('6.0216', '292.05'),
                                              ('6.7050', '305.40'),
                                              ('7.4699', '308.53'),
                                              ('7.7344', '347.66'),
                                              ('8.5935', '365.69')),
       'perigosa_granel_liquido': (None,
                                   None,
                                   ('5.1607', '262.63'),
                                   ('5.7402', '275.99'),
                                   ('6.3871', '279.12'),
                                   ('6.6257', '313.98'),
                                   ('7.3293', '330.14')),
       'perigosa_granel_solido': (None,
                                  None,
                                  ('5.1443', '259.93'),
                                  ('5.7238', '273.28'),
                                  ('6.3707', '276.41'),
                                  ('6.6093', '311.27'),
                                  ('7.3129', '327.44'))}}

def _converter(texto):
    return {tabela: {tipo: tuple(None if par is None else (Decimal(par[0]), Decimal(par[1])) for par in valores) for tipo, valores in cargas.items()} for tabela, cargas in texto.items()}


COEFICIENTES_POR_VERSAO = {
    "RES-6097-2026": _converter(_COEFICIENTES_RES6097_TEXTO),
    "SUROC-22-2026": _converter(_COEFICIENTES_SUROC22_TEXTO),
}

# Versao vigente no projeto: Resolucao 6.097/2026, adotada por
# decisao do mantenedor em 31/12/2026. Vigencia legal: apos 3 dias
# uteis da publicacao no DOU de 31/12/2026 (ANTT anunciou
# 06/01/2027; leitura literal aponta 07/01/2027, confirme na
# calculadora oficial). SUROC 22/2026 fica como versao anterior.
VERSOES_PISO_ANTT = {
    "RES-6097-2026": {
        "codigo": "RES-6097-2026",
        "resolucao": "Resolu\u00e7\u00e3o ANTT n\u00ba 5.867/2020, Anexo II, com reda\u00e7\u00e3o da Resolu\u00e7\u00e3o ANTT n\u00ba 6.097, de 30 de dezembro de 2026",
        "portaria": "Resolu\u00e7\u00e3o ANTT n\u00ba 6.097, de 30 de dezembro de 2026 (DOU 31/12/2026)",
        "vigencia_inicio": "2027-01-06",
        "vigencia_fim": None,
        "diesel_referencia": Decimal("7.05"),
        "fonte_url": "https://www.in.gov.br/web/dou/-/resolucao-antt-n-6.097-de-30-de-dezembro-de-2026-753676838",
        "vigente": True,
    },
    "SUROC-22-2026": {
        "codigo": "SUROC-22-2026",
        "resolucao": "Resolu\u00e7\u00e3o ANTT n\u00ba 5.867/2020, Anexo II",
        "portaria": "Portaria SUROC n\u00ba 22, de 28 de setembro de 2026",
        "vigencia_inicio": "2026-09-30",
        "vigencia_fim": "2027-01-05",
        "diesel_referencia": Decimal("7.33"),
        "fonte_url": "https://anttlegis.antt.gov.br/action/UrlPublicasAction.php?acao=abrirAtoPublico&sgl_tipo=POR&num_ato=00000022&seq_ato=000&vlr_ano=2026&sgl_orgao=SUROC/ANTT/MT",
        "vigente": False,
    },
}
VERSAO_VIGENTE = "RES-6097-2026"
COEFICIENTES = COEFICIENTES_POR_VERSAO[VERSAO_VIGENTE]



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


def _validar_versao(versao):
    if versao not in COEFICIENTES_POR_VERSAO:
        raise ValueError(f"versao desconhecida: {versao!r}; opcoes: "
                         f"{', '.join(sorted(COEFICIENTES_POR_VERSAO))}")
    return versao


def obter_coeficientes(tabela, tipo_carga_antt, eixos,
                       versao=VERSAO_VIGENTE):
    """(ccd, cc, eixos_tabela) ou (None, None, eixos_tabela) se a
    celula oficial estiver em branco."""
    tabela = _validar_tabela(tabela)
    tipo = _validar_tipo_carga(tipo_carga_antt)
    eixos_tabela = eixos_da_tabela(eixos)
    par = COEFICIENTES_POR_VERSAO[_validar_versao(versao)][tabela][tipo][EIXOS_TABELA.index(eixos_tabela)]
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
                       retorno_vazio_obrigatorio=False,
                       versao=VERSAO_VIGENTE):
    """Calcula o piso oficial, ou explica por que nao ha piso.

    Informe tipo_carga_antt ou segmento (usa o mapeamento padrao).
    Retorno vazio so entra se retorno_vazio_obrigatorio=True; nesse
    caso distancia_retorno_vazio_km deve ser a distancia de retorno
    fixada em contrato.
    """
    tabela = _validar_tabela(tabela)
    versao = _validar_versao(versao)
    meta = VERSOES_PISO_ANTT[versao]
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
    base = dict(tabela=tabela, tipo_carga_antt=tipo, versao=versao,
                fonte=meta["portaria"],
                vigencia_inicio=meta["vigencia_inicio"],
                eixos_informados=eixos, distancia_km=distancia,
                distancia_retorno_vazio_km=distancia_retorno,
                retorno_vazio_obrigatorio=bool(retorno_vazio_obrigatorio))
    if tipo is None:
        return ResultadoPisoANTT(status="SEM_PISO_ANTT_APLICAVEL", **base)
    _validar_tipo_carga(tipo)
    if eixos is None:
        return ResultadoPisoANTT(status="SEM_EIXOS_PARA_PISO", **base)
    ccd, cc, eixos_tabela = obter_coeficientes(tabela, tipo, eixos, versao=versao)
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
