#!/usr/bin/env python3
"""
Gera sql/02_seed_dados.sql de forma reprodutivel (semente fixa).

Conteudo gerado:
1. Dimensoes configuraveis: 12 segmentos, tipos de veiculo e tipos de
   operacao, com parametros ILUSTRATIVOS (unidade predominante, fator
   de cubagem, margem minima, metas OTIF/OTD, tolerancias, tarifa
   minima) e coeficientes OFICIAIS do piso minimo ANTT
   (Resolucao ANTT 6.097/2026 vigente e SUROC 22/2026 anterior),
vindos de python/piso_antt.py.
2. Os 5 cenarios de validacao historicos (VIG-2026-001..005, nov/2026),
   preservados exatamente: OTD 75%, OTIF 50%, VUC com load factor
   100% e viagem em transito com flags NULL.
3. Cerca de 90 dias de operacao SIMULADA (01/08/2026 a 29/10/2026)
   em todos os segmentos, com frota, motoristas e clientes ficticios.
   Nos segmentos com piso ANTT aplicavel, receita e custo simulados
   sao ancorados no piso oficial vigente (maioria acima, minoria
   abaixo de proposito, para o KPI de conformidade ser demonstrável);
   a versao vigente e a regua de demonstracao de todo o seed, sem
   conclusao juridica retroativa para viagens anteriores a vigencia.

Todos os dados sao FICTICIOS. CPFs/CNPJs/placas sao gerados com
digitos verificadores validos apenas para passar nos CHECKs.

Uso:
    python3 scripts/gerar_seed.py            # regrava o seed
    python3 scripts/gerar_seed.py --saida /tmp/seed.sql
"""
import argparse
import os
import random
import sys
from datetime import date, datetime, time, timedelta

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "python")
)
from precificacao_frete import SEGMENTOS  # noqa: E402
from piso_antt import (  # noqa: E402
    COEFICIENTES_POR_VERSAO, EIXOS_TABELA, MAPEAMENTO_SEGMENTO_ANTT,
    VERSOES_PISO_ANTT, calcular_piso_antt,
    OBSERVACOES_MAPEAMENTO, TIPOS_CARGA_ANTT,
)

SEMENTE = 42
INICIO_SIMULACAO = date(2026, 8, 1)
DIAS_SIMULACAO = 90  # 01/08/2026 a 29/10/2026

# Tolerancias por segmento (horas de atraso; % de falta) e descricao.
# Os demais parametros vem de SEGMENTOS (python/precificacao_frete.py),
# a mesma fonte usada pelo motor de precificacao.
TOLERANCIAS = {
    "carga_geral": ("2", "0.5", "Lotação e carga seca geral"),
    "fracionado": ("4", "0.5", "Coleta, consolidação e distribuição fracionada"),
    "granel_solido": ("6", "1.0", "Grãos, minérios e sólidos a granel"),
    "granel_liquido": ("4", "0.3", "Combustíveis e líquidos em tanque"),
    "refrigerado": ("1", "0.2", "Carga refrigerada/congelada com temperatura controlada"),
    "conteiner": ("12", "0", "Transporte de contêineres (porto/terminal)"),
    "carga_perigosa": ("2", "0", "Produtos perigosos (classes ONU)"),
    "veiculos_cegonha": ("6", "0", "Veículos novos/usados em cegonha"),
    "mudancas": ("8", "0.5", "Mudanças residenciais e comerciais"),
    "ecommerce_last_mile": ("2", "0.1", "Entregas urbanas e last mile"),
    "frota_propria": ("2", "0.5", "Recorte de contratação: frota própria"),
    "tac_agregado": ("2", "0.5", "Recorte de contratação: TAC/agregado"),
}

TIPOS_VEICULO = [
    # codigo, nome, eixos, cap. peso kg, cap. cubagem m3, litros, unidades
    ("utilitario", "Utilitário", 2, 1000, 6, None, 200),
    ("van", "Van / furgão", 2, 1500, 12, None, 600),
    ("vuc", "VUC", 2, 3500, 18, None, 900),
    ("truck", "Truck", 3, 14000, 48, 15000, None),
    ("carreta", "Carreta", 6, 28000, 95, 30000, 10),
    ("bitrem", "Bitrem", 7, 38000, 120, 40000, 11),
    ("rodotrem", "Rodotrem", 9, 48000, 150, 50000, None),
]

TIPOS_OPERACAO = [
    ("lotacao", "Lotação", "Veículo dedicado a um único embarque/cliente"),
    ("fracionado", "Fracionado", "Vários embarques consolidados no mesmo veículo"),
    ("transferencia", "Transferência", "Entre CDs/filiais da mesma rede"),
    ("distribuicao", "Distribuição", "Entregas em múltiplos pontos (milk run/roteiro)"),
    ("coleta", "Coleta", "Coleta em fornecedores/clientes para o CD"),
]

# Perfil de geracao por segmento:
# peso relativo, tipos de veiculo compativeis, distancia (km),
# probabilidade de atraso, de avaria/falta, operacoes provaveis,
# valor da mercadoria (R$) e margem alvo sobre o custo (%).
PERFIS = {
    "carga_geral": dict(peso=16, veiculos=["truck", "carreta", "bitrem"],
                        dist=(250, 1400), atraso=0.10, avaria=0.03,
                        operacoes=["lotacao", "transferencia"],
                        valor=(40000, 400000), margem=(8, 26)),
    "fracionado": dict(peso=12, veiculos=["vuc", "truck", "carreta"],
                       dist=(80, 700), atraso=0.14, avaria=0.04,
                       operacoes=["fracionado", "distribuicao", "coleta"],
                       valor=(15000, 180000), margem=(10, 30)),
    "granel_solido": dict(peso=9, veiculos=["carreta", "bitrem", "rodotrem"],
                          dist=(300, 1200), atraso=0.08, avaria=0.02,
                          operacoes=["lotacao"],
                          valor=(30000, 150000), margem=(5, 20)),
    "granel_liquido": dict(peso=9, veiculos=["truck_tanque", "carreta_tanque",
                                             "bitrem_tanque"],
                           dist=(120, 900), atraso=0.07, avaria=0.01,
                           operacoes=["lotacao", "distribuicao"],
                           valor=(60000, 220000), margem=(7, 22)),
    "refrigerado": dict(peso=9, veiculos=["truck", "carreta", "vuc"],
                        dist=(150, 1100), atraso=0.11, avaria=0.03,
                        operacoes=["lotacao", "distribuicao"],
                        valor=(50000, 350000), margem=(10, 30)),
    "conteiner": dict(peso=6, veiculos=["carreta", "bitrem"],
                      dist=(200, 1000), atraso=0.16, avaria=0.01,
                      operacoes=["lotacao", "transferencia"],
                      valor=(80000, 600000), margem=(7, 24)),
    "carga_perigosa": dict(peso=6, veiculos=["truck", "carreta"],
                           dist=(200, 1000), atraso=0.08, avaria=0.01,
                           operacoes=["lotacao"],
                           valor=(60000, 450000), margem=(12, 32)),
    "veiculos_cegonha": dict(peso=5, veiculos=["carreta_cegonha",
                                               "bitrem_cegonha"],
                             dist=(300, 1500), atraso=0.12, avaria=0.02,
                             operacoes=["lotacao", "distribuicao"],
                             valor=(300000, 900000), margem=(9, 26)),
    "mudancas": dict(peso=4, veiculos=["vuc", "truck"],
                     dist=(30, 800), atraso=0.15, avaria=0.05,
                     operacoes=["lotacao", "coleta"],
                     valor=(20000, 120000), margem=(14, 36)),
    "ecommerce_last_mile": dict(peso=12, veiculos=["utilitario", "van", "vuc"],
                                dist=(15, 180), atraso=0.10, avaria=0.02,
                                operacoes=["distribuicao", "coleta"],
                                valor=(8000, 90000), margem=(6, 26)),
    "frota_propria": dict(peso=6, veiculos=["truck", "carreta", "vuc"],
                          dist=(100, 900), atraso=0.09, avaria=0.02,
                          operacoes=["transferencia", "distribuicao"],
                          valor=(30000, 250000), margem=(3, 16)),
    "tac_agregado": dict(peso=6, veiculos=["carreta", "bitrem", "truck"],
                         dist=(250, 1300), atraso=0.12, avaria=0.03,
                         operacoes=["lotacao"],
                         valor=(40000, 300000), margem=(5, 20)),
}

CIDADES = [
    ("Goiânia", "GO"), ("Aparecida de Goiânia", "GO"), ("Anápolis", "GO"),
    ("Brasília", "DF"), ("Uberlândia", "MG"), ("São Paulo", "SP"),
    ("Campinas", "SP"), ("Belo Horizonte", "MG"), ("Cuiabá", "MT"),
    ("Campo Grande", "MS"), ("Palmas", "TO"), ("Rio Verde", "GO"),
    ("Itumbiara", "GO"), ("Rondonópolis", "MT"), ("Uberaba", "MG"),
    ("São José do Rio Preto", "SP"),
]

NOMES_MOTORISTAS = [
    "Carlos Silva", "Roberto Santos", "Marcos Oliveira", "João Pereira",
    "Ana Souza", "Paulo Ferreira", "Ricardo Almeida", "Fernanda Costa",
    "Bruno Rocha", "Diego Martins", "Lucas Carvalho", "Rafael Gomes",
    "Tiago Ribeiro", "André Barbosa", "Felipe Cardoso", "Gustavo Teixeira",
    "Henrique Moreira", "Igor Nascimento", "Jorge Vieira", "Kleber Duarte",
    "Leandro Freitas", "Márcio Pinto", "Nelson Correia", "Otávio Mendes",
]

EMPRESAS = [
    "Comércio de Alimentos Brasil S.A.", "Distribuidora Centro-Oeste Ltda",
    "Supermercados Alvorada S.A.", "Agro Grãos do Cerrado Ltda",
    "Petro Distribuidora Vale S.A.", "Frios e Congelados Serra Ltda",
    "Importadora Porto Seco Ltda", "Química Industrial Planalto S.A.",
    "Montadora Veículos Horizonte S.A.", "Mudanças Express Lar Ltda",
    "E-commerce Vende Mais Ltda", "Indústria de Bebidas Rio Claro S.A.",
    "Cooperativa Agropecuária Sul Goiano", "Farmacêutica Vida Nova Ltda",
    "Construção e Materiais Alicerce Ltda", "Papel e Celulose Três Rios S.A.",
    "Autopeças Rodovia Ltda", "Têxtil Fio de Ouro Ltda",
]


def _digito_cpf(digitos, pesos):
    resto = (sum(d * p for d, p in zip(digitos, pesos)) * 10) % 11
    return 0 if resto == 10 else resto


def gerar_cpf(rng):
    while True:
        base = [rng.randint(0, 9) for _ in range(9)]
        if len(set(base)) == 1:
            continue
        d1 = _digito_cpf(base, range(10, 1, -1))
        d2 = _digito_cpf(base + [d1], range(11, 1, -1))
        digitos = "".join(map(str, base + [d1, d2]))
        return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def _digito_cnpj(digitos, pesos):
    resto = sum(d * p for d, p in zip(digitos, pesos)) % 11
    return 0 if resto < 2 else 11 - resto


def gerar_cnpj(rng):
    while True:
        base = [rng.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
        if len(set(base)) == 1:
            continue
        pesos = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        d1 = _digito_cnpj(base, pesos[1:])
        d2 = _digito_cnpj(base + [d1], pesos)
        digitos = "".join(map(str, base + [d1, d2]))
        return (f"{digitos[:2]}.{digitos[2:5]}.{digitos[5:8]}"
                f"/{digitos[8:12]}-{digitos[12:]}")


def gerar_placa(rng, usadas):
    letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    while True:
        placa = ("".join(rng.choice(letras) for _ in range(3))
                 + str(rng.randint(0, 9)) + rng.choice(letras)
                 + "".join(str(rng.randint(0, 9)) for _ in range(2)))
        if placa not in usadas:
            usadas.add(placa)
            return placa


def sql_str(valor):
    if valor is None:
        return "NULL"
    return "'" + str(valor).replace("'", "''") + "'"


def sql_num(valor, casas=2):
    if valor is None:
        return "NULL"
    return f"{valor:.{casas}f}"


def insert_em_lotes(tabela, colunas, linhas, lote=50):
    partes = []
    for i in range(0, len(linhas), lote):
        bloco = linhas[i:i + lote]
        partes.append(
            f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES\n"
            + ",\n".join("    (" + ", ".join(linha) + ")" for linha in bloco)
            + ";\n"
        )
    return "".join(partes)


def gerar_frota_simulada(rng, placas_usadas):
    """Veiculos ficticios alem dos 4 historicos (ids a partir de 5)."""
    plano = [  # (tipo, especialidade, quantidade)
        ("utilitario", None, 3), ("van", None, 4), ("vuc", None, 4),
        ("truck", None, 4), ("truck", "tanque", 2),
        ("carreta", None, 6), ("carreta", "tanque", 3),
        ("carreta", "cegonha", 2),
        ("bitrem", None, 2), ("bitrem", "tanque", 1),
        ("bitrem", "cegonha", 1), ("rodotrem", None, 2),
    ]
    tipos = {t[0]: t for t in TIPOS_VEICULO}
    frota = []
    for codigo_tipo, especialidade, quantidade in plano:
        _, nome, eixos, cap_peso, cap_cub, cap_litros, cap_un = tipos[codigo_tipo]
        for _ in range(quantidade):
            vinculo = rng.choices(
                ["frota_propria", "tac_agregado", "terceiro"],
                weights=[55, 30, 15],
            )[0]
            rotulo = nome + (f" {especialidade}" if especialidade else "")
            frota.append(dict(
                placa=gerar_placa(rng, placas_usadas),
                tipo_veiculo=rotulo,
                codigo_tipo_veiculo=codigo_tipo,
                eixos=eixos,
                vinculo=vinculo,
                capacidade_peso_kg=round(cap_peso * rng.uniform(0.92, 1.0), 2),
                capacidade_cubagem_m3=round(cap_cub * rng.uniform(0.9, 1.0), 2),
                capacidade_litros=(cap_litros if especialidade == "tanque"
                                   else None),
                capacidade_unidades=(cap_un if especialidade == "cegonha"
                                     or codigo_tipo in ("utilitario", "van",
                                                        "vuc") else None),
                consumo_medio_km_l=round(
                    {"utilitario": 11.0, "van": 9.5, "vuc": 6.5,
                     "truck": 3.8, "carreta": 2.6, "bitrem": 2.3,
                     "rodotrem": 2.0}[codigo_tipo] * rng.uniform(0.9, 1.1), 2),
                especialidade=especialidade,
            ))
    return frota


def veiculos_compativeis(frota, perfil):
    compativeis = []
    for veiculo in frota:
        for aceito in perfil["veiculos"]:
            if "_" in aceito:
                tipo, especialidade = aceito.rsplit("_", 1)
                if (veiculo["codigo_tipo_veiculo"] == tipo
                        and veiculo["especialidade"] == especialidade):
                    compativeis.append(veiculo)
                    break
            elif veiculo["codigo_tipo_veiculo"] == aceito:
                compativeis.append(veiculo)
                break
    return compativeis


def gerar_carga(rng, codigo_segmento, veiculo):
    """Peso, cubagem e quantidade na unidade predominante do segmento."""
    seg = SEGMENTOS[codigo_segmento]
    lf = rng.uniform(0.55, 0.98)
    cap_peso = veiculo["capacidade_peso_kg"]
    cap_cub = veiculo["capacidade_cubagem_m3"]
    peso = cap_peso * lf * rng.uniform(0.85, 1.0)
    cubagem = cap_cub * lf * rng.uniform(0.7, 1.0)
    quantidade = None
    if seg.unidade_predominante == "litros":
        quantidade = veiculo["capacidade_litros"] * lf
        peso = quantidade * 0.84  # densidade media ilustrativa
        cubagem = quantidade / 1000
    elif codigo_segmento == "veiculos_cegonha":
        quantidade = max(1, round(veiculo["capacidade_unidades"] * lf))
        peso = quantidade * rng.uniform(1200, 1700)
        cubagem = cap_cub * lf
    elif codigo_segmento == "conteiner":
        quantidade = 2 if veiculo["codigo_tipo_veiculo"] == "bitrem" \
            and rng.random() < 0.4 else 1
        peso = quantidade * rng.uniform(14000, 24000)
        cubagem = quantidade * rng.uniform(33, 67)
    elif codigo_segmento == "ecommerce_last_mile":
        quantidade = round(veiculo["capacidade_unidades"] * lf)
        peso = quantidade * rng.uniform(1.5, 4.0)
        cubagem = cap_cub * lf * rng.uniform(0.8, 1.0)
    elif seg.unidade_predominante == "m3":
        quantidade = round(cubagem, 2)
        peso = cubagem * rng.uniform(120, 220)
    peso = min(peso, cap_peso * 0.99)
    cubagem = min(cubagem, cap_cub * 0.99)
    return round(peso, 2), round(cubagem, 2), (
        round(quantidade, 3) if quantidade is not None else None
    )


def gerar_seed():
    rng = random.Random(SEMENTE)
    linhas = []
    linhas.append(
        "-- =====================================================================\n"
        "-- SISTEMA DE CONTROLE LOGISTICO & PRECIFICACAO (SCL)\n"
        "-- Camada de Dados: massa de dados FICTICIA para validacao (seed)\n"
        "-- GERADO por scripts/gerar_seed.py (semente fixa 42): nao edite\n"
        "-- a mao; ajuste o gerador e rode de novo. Executar em banco limpo\n"
        "-- depois de 01_schema_ddl.sql e antes de 03_views_analiticas.sql.\n"
        "--\n"
        "-- Conteudo:\n"
        "--   1. Dimensoes: 12 segmentos parametrizaveis, tipos de veiculo\n"
        "--      e tipos de operacao (parametros comerciais ILUSTRATIVOS;\n"
        "--      coeficientes do piso sao os OFICIAIS da ANTT, Portaria\n"
        "--      Resolucao ANTT 6.097/2026 vigente no projeto; SUROC 22/2026 anterior).\n"
        "--   2. Cenarios de validacao VIG-2026-001..005 (nov/2026):\n"
        "--      001 no prazo completa, 002 atrasada, 003 VUC cheio em\n"
        "--      volume (load factor 100%), 004 avaria/falta parcial,\n"
        "--      005 em transito (flags NULL). Resumo de nov/2026:\n"
        "--      4 entregues, OTD 75%, OTIF 50%.\n"
        "--   3. Operacao SIMULADA de 90 dias (01/08 a 29/10/2026) em\n"
        "--      todos os segmentos. Dados ficticios declarados.\n"
        "-- CPFs/CNPJs/placas ficticios, com digitos verificadores\n"
        "-- validos para passar nos CHECKs do schema.\n"
        "-- =====================================================================\n"
    )

    # 1. Dimensoes -----------------------------------------------------
    seg_linhas = []
    for codigo, seg in SEGMENTOS.items():
        tol_atraso, tol_falta, descricao = TOLERANCIAS[codigo]
        seg_linhas.append([
            sql_str(codigo), sql_str(seg.nome), sql_str(descricao),
            sql_str(seg.unidade_predominante),
            str(seg.fator_cubagem_kg_m3), str(seg.margem_minima_pct),
            str(seg.meta_otif_pct), str(seg.meta_otd_pct),
            tol_atraso, tol_falta,
            str(seg.aliquota_ad_valorem), str(seg.aliquota_gris),
            str(seg.tarifa_minima_por_unidade_km),
        ])
    linhas.append("\n-- 1a. Segmentos parametrizaveis\n")
    linhas.append(insert_em_lotes(
        "logistica.segmento",
        ["codigo_segmento", "nome", "descricao", "unidade_predominante",
         "fator_cubagem_kg_m3", "margem_minima_pct", "meta_otif_pct",
         "meta_otd_pct", "tolerancia_atraso_horas", "tolerancia_falta_pct",
         "aliquota_ad_valorem", "aliquota_gris",
         "tarifa_minima_por_unidade_km"],
        seg_linhas,
    ))
    linhas.append("\n-- 1b. Tipos de veiculo parametrizaveis\n")
    linhas.append(insert_em_lotes(
        "logistica.tipo_veiculo_ref",
        ["codigo_tipo_veiculo", "nome", "eixos", "capacidade_peso_kg",
         "capacidade_cubagem_m3", "capacidade_litros", "capacidade_unidades"],
        [[sql_str(c), sql_str(n), str(e), sql_num(p), sql_num(cub),
          sql_num(lit), sql_num(un)]
         for c, n, e, p, cub, lit, un in TIPOS_VEICULO],
    ))
    linhas.append("\n-- 1c. Tipos de operacao\n")
    linhas.append(insert_em_lotes(
        "logistica.tipo_operacao",
        ["codigo_tipo_operacao", "nome", "descricao"],
        [[sql_str(c), sql_str(n), sql_str(d)] for c, n, d in TIPOS_OPERACAO],
    ))

    # 1d. Piso minimo ANTT: versao oficial, coeficientes e mapeamento
    linhas.append("\n-- 1d. Piso minimo ANTT (coeficientes oficiais)\n")
    linhas.append(insert_em_lotes(
        "logistica.piso_antt_versao",
        ["codigo_versao", "resolucao", "portaria", "vigencia_inicio",
         "vigencia_fim", "diesel_referencia", "fonte_url", "vigente"],
        [[sql_str(v["codigo"]), sql_str(v["resolucao"]),
          sql_str(v["portaria"]), sql_str(v["vigencia_inicio"]),
          sql_str(v["vigencia_fim"]) if v["vigencia_fim"] else "NULL",
          str(v["diesel_referencia"]), sql_str(v["fonte_url"]),
          "TRUE" if v["vigente"] else "FALSE"]
         for v in VERSOES_PISO_ANTT.values()],
    ))
    coef_linhas = []
    for codigo_versao, coeficientes in COEFICIENTES_POR_VERSAO.items():
        for tabela, cargas in coeficientes.items():
            for tipo_carga, valores in cargas.items():
                for eixos, par in zip(EIXOS_TABELA, valores):
                    if par is None:
                        continue  # celula em branco no ato oficial
                    coef_linhas.append([
                        sql_str(codigo_versao), sql_str(tabela),
                        sql_str(tipo_carga),
                        sql_str(TIPOS_CARGA_ANTT[tipo_carga]), str(eixos),
                        str(par[0]), str(par[1]),
                    ])
    linhas.append(insert_em_lotes(
        "logistica.piso_antt_coeficiente",
        ["codigo_versao", "tabela", "tipo_carga", "nome_tipo_carga",
         "eixos", "ccd", "cc"],
        coef_linhas,
    ))
    linhas.append(insert_em_lotes(
        "logistica.segmento_piso_antt",
        ["codigo_segmento", "tipo_carga", "observacao"],
        [[sql_str(codigo),
          sql_str(MAPEAMENTO_SEGMENTO_ANTT[codigo])
          if MAPEAMENTO_SEGMENTO_ANTT[codigo] else "NULL",
          sql_str(OBSERVACOES_MAPEAMENTO[codigo])]
         for codigo in SEGMENTOS],
    ))

    # 2. Frota, motoristas e clientes ---------------------------------
    placas_usadas = {"ABC1D23", "XYZ-5678", "DEF2E34", "GHI-3456"}
    frota_simulada = gerar_frota_simulada(rng, placas_usadas)
    veiculos_base = [
        dict(placa="ABC1D23", tipo_veiculo="Carreta LS",
             codigo_tipo_veiculo="carreta", eixos=6,
             vinculo="frota_propria", capacidade_peso_kg=28000,
             capacidade_cubagem_m3=95, capacidade_litros=None,
             capacidade_unidades=None, consumo_medio_km_l=2.50,
             especialidade=None),
        dict(placa="XYZ-5678", tipo_veiculo="Truck",
             codigo_tipo_veiculo="truck", eixos=3, vinculo="frota_propria",
             capacidade_peso_kg=14000, capacidade_cubagem_m3=48,
             capacidade_litros=None, capacidade_unidades=None,
             consumo_medio_km_l=3.80, especialidade=None),
        dict(placa="DEF2E34", tipo_veiculo="VUC",
             codigo_tipo_veiculo="vuc", eixos=2, vinculo="tac_agregado",
             capacidade_peso_kg=3500, capacidade_cubagem_m3=18,
             capacidade_litros=None, capacidade_unidades=900,
             consumo_medio_km_l=6.50, especialidade=None),
        dict(placa="GHI-3456", tipo_veiculo="Carreta 4 Eixos",
             codigo_tipo_veiculo="bitrem", eixos=7, vinculo="tac_agregado",
             capacidade_peso_kg=35000, capacidade_cubagem_m3=110,
             capacidade_litros=None, capacidade_unidades=None,
             consumo_medio_km_l=2.10, especialidade=None),
    ]
    frota = veiculos_base + frota_simulada
    for i, veiculo in enumerate(frota, start=1):
        veiculo["id"] = i
    linhas.append("\n-- 2a. Veiculos (4 historicos + frota simulada)\n")
    linhas.append(insert_em_lotes(
        "logistica.veiculo",
        ["placa", "tipo_veiculo", "codigo_tipo_veiculo", "eixos",
         "vinculo", "capacidade_peso_kg", "capacidade_cubagem_m3",
         "capacidade_litros", "capacidade_unidades", "consumo_medio_km_l"],
        [[sql_str(v["placa"]), sql_str(v["tipo_veiculo"]),
          sql_str(v["codigo_tipo_veiculo"]), str(v["eixos"]),
          sql_str(v["vinculo"]), sql_num(v["capacidade_peso_kg"]),
          sql_num(v["capacidade_cubagem_m3"]),
          sql_num(v["capacidade_litros"]),
          sql_num(v["capacidade_unidades"]),
          sql_num(v["consumo_medio_km_l"])] for v in frota],
    ))

    cpfs = ["111.222.333-96", "222.333.444-05", "333.444.555-08",
            "444.555.666-19"]
    while len(cpfs) < len(NOMES_MOTORISTAS):
        cpf = gerar_cpf(rng)
        if cpf not in cpfs:
            cpfs.append(cpf)
    linhas.append("\n-- 2b. Motoristas (CPFs ficticios)\n")
    linhas.append(insert_em_lotes(
        "logistica.motorista", ["nome", "cpf", "cnh", "categoria_cnh"],
        [[sql_str(nome), sql_str(cpfs[i]),
          sql_str(str(12345678900 + i * 111111111)[:11]),
          sql_str(rng.choice(["C", "D", "E", "E"]))]
         for i, nome in enumerate(NOMES_MOTORISTAS)],
    ))
    total_motoristas = len(NOMES_MOTORISTAS)

    cnpjs = ["11.222.333/0001-81", "22.333.444/0001-81",
             "33.444.555/0001-81"]
    while len(cnpjs) < len(EMPRESAS):
        cnpj = gerar_cnpj(rng)
        if cnpj not in cnpjs:
            cnpjs.append(cnpj)
    segmentos_lista = list(SEGMENTOS)
    linhas.append("\n-- 2c. Clientes / CDs (CNPJs ficticios)\n")
    linhas.append(insert_em_lotes(
        "logistica.cliente",
        ["razao_social", "cnpj", "cidade", "estado",
         "codigo_segmento_principal"],
        [[sql_str(empresa), sql_str(cnpjs[i]),
          sql_str(CIDADES[i % len(CIDADES)][0]),
          sql_str(CIDADES[i % len(CIDADES)][1]),
          sql_str(segmentos_lista[i % len(segmentos_lista)])]
         for i, empresa in enumerate(EMPRESAS)],
    ))
    total_clientes = len(EMPRESAS)

    # 3. Viagens --------------------------------------------------------
    viagens = []  # dicts; id sequencial na ordem de insercao
    custos = []

    def adicionar_viagem(**kw):
        kw["id"] = len(viagens) + 1
        viagens.append(kw)
        return kw

    # 3a. Cenarios de validacao historicos (nov/2026, valores exatos)
    base = [
        # codigo, veiculo, motorista, cliente, segmento, operacao,
        # peso, cubagem, dist, qtd_pedida, qtd_entregue,
        # prevista, realizada, status, avaria, custo ou None
        ("VIG-2026-001", 1, 1, 1, "carga_geral", "lotacao",
         25000, 85, 950, 1000, 1000,
         "2026-11-10 18:00:00-03", "2026-11-10 16:30:00-03",
         "No Prazo", False, (4500, 850, 1200, 2500)),
        ("VIG-2026-002", 2, 2, 2, "fracionado", "distribuicao",
         12000, 42, 210, 500, 500,
         "2026-11-12 12:00:00-03", "2026-11-12 14:15:00-03",
         "Atrasado", False, (850, 140, 300, 800)),
        ("VIG-2026-003", 3, 3, 3, "fracionado", "distribuicao",
         3100, 18, 450, 200, 200,
         "2026-11-14 10:00:00-03", "2026-11-14 09:45:00-03",
         "No Prazo", False, (460, 95, 150, 500)),
        ("VIG-2026-004", 4, 4, 1, "carga_geral", "lotacao",
         34000, 105, 1200, 1000, 920,
         "2026-11-18 20:00:00-03", "2026-11-18 19:00:00-03",
         "No Prazo", True, (7200, 1450, 1800, 3200)),
        ("VIG-2026-005", 2, 2, 3, "carga_geral", "transferencia",
         10000, 30, 620, 800, None,
         "2026-11-20 18:00:00-03", None,
         "Em Trânsito", False, None),
    ]
    for (codigo, id_veiculo, id_motorista, id_cliente, segmento,
         operacao, peso, cubagem, dist, qtd_pedida, qtd_entregue,
         prevista, realizada, status, avaria, custo) in base:
        viagem = adicionar_viagem(
            codigo_viagem=codigo, id_veiculo=id_veiculo,
            id_motorista=id_motorista, id_cliente=id_cliente,
            codigo_segmento=segmento, codigo_tipo_operacao=operacao,
            peso_transportado_kg=peso, cubagem_transportada_m3=cubagem,
            quantidade_unidade=peso, unidade_medida="kg",
            distancia_km=dist, valor_mercadoria=None, receita_frete=None,
            qtd_pedida=qtd_pedida, qtd_entregue=qtd_entregue,
            data_prevista=prevista, data_realizada=realizada,
            status_entrega=status, avaria_ou_falta=avaria,
        )
        if custo:
            custos.append((viagem["id"],) + custo)

    # 3b. Operacao simulada de 90 dias
    codigos_segmentos = list(PERFIS)
    pesos_segmentos = [PERFIS[c]["peso"] for c in codigos_segmentos]
    contador = 0
    contagem_segmento = {c: 0 for c in codigos_segmentos}
    # RNG separado: ancorar receita/custo no piso nao desloca a
    # sequencia principal que gera atrasos, avarias e cargas.
    rng_piso = random.Random(SEMENTE + 2026)
    for dia in range(DIAS_SIMULACAO):
        data_dia = INICIO_SIMULACAO + timedelta(days=dia)
        # Fim de semana opera menos (last mile e distribuicao seguem)
        viagens_dia = rng.randint(2, 4) if data_dia.weekday() >= 5 \
            else rng.randint(4, 7)
        for _ in range(viagens_dia):
            contador += 1
            codigo_segmento = rng.choices(codigos_segmentos,
                                          weights=pesos_segmentos)[0]
            perfil = PERFIS[codigo_segmento]
            contagem_segmento[codigo_segmento] += 1
            compativeis = veiculos_compativeis(frota_simulada, perfil)
            # Segmentos de contratacao preferem veiculo do mesmo vinculo
            if codigo_segmento in ("frota_propria", "tac_agregado"):
                mesmo_vinculo = [v for v in compativeis
                                 if v["vinculo"] == codigo_segmento]
                if mesmo_vinculo:
                    compativeis = mesmo_vinculo
            veiculo = rng.choice(compativeis)
            peso, cubagem, quantidade = gerar_carga(
                rng, codigo_segmento, veiculo)
            seg = SEGMENTOS[codigo_segmento]
            distancia = round(rng.uniform(*perfil["dist"]), 2)
            prevista = datetime.combine(
                data_dia, time(rng.randint(6, 20), rng.choice([0, 15, 30, 45]))
            )
            # Ultimos dias: algumas viagens ainda em transito
            em_transito = dia >= DIAS_SIMULACAO - 2 and rng.random() < 0.35
            avaria = rng.random() < perfil["avaria"]
            if em_transito:
                realizada = None
                status = "Em Trânsito"
            else:
                if rng.random() < perfil["atraso"]:
                    desvio_h = rng.uniform(0.5, 30)
                else:
                    desvio_h = -rng.uniform(0.2, 8)
                realizada_dt = prevista + timedelta(hours=desvio_h)
                realizada = realizada_dt.strftime("%Y-%m-%d %H:%M:%S-03")
                status = "No Prazo" if desvio_h <= 0 else "Atrasado"
            # Quantidade pedida/entregue na unidade predominante
            if seg.unidade_predominante == "kg":
                qtd_pedida = peso
            else:
                qtd_pedida = quantidade
            if em_transito:
                qtd_entregue = None
            elif avaria:
                qtd_entregue = round(qtd_pedida * rng.uniform(0.92, 0.995), 3)
            else:
                qtd_entregue = qtd_pedida
            valor_mercadoria = round(rng.uniform(*perfil["valor"]), 2)

            # Custos simulados e receita com margem em torno do alvo
            combustivel = distancia / veiculo["consumo_medio_km_l"] * 6.10 \
                * rng.uniform(0.92, 1.08)
            pracas = max(0, round(distancia / rng.uniform(90, 160)))
            pedagio = pracas * veiculo["eixos"] * rng.uniform(9, 16)
            manutencao = distancia * rng.uniform(0.35, 0.75)
            custo_fixo = rng.uniform(250, 600) + veiculo["eixos"] \
                * rng.uniform(80, 220)
            custo_total = combustivel + pedagio + manutencao + custo_fixo
            margem_alvo = rng.uniform(*perfil["margem"]) / 100
            receita = custo_total * (1 + margem_alvo)

            # Segmento com piso oficial aplicavel: ancora a receita
            # simulada no piso ANTT vigente (tabela A, mapeamento do
            # segmento, retorno vazio do conteiner). Cerca de 15% das
            # viagens ficam abaixo de proposito, para demonstrar o
            # KPI; o custo acompanha a margem alvo e a diferenca vai
            # para o custo fixo alocado (motorista, depreciacao,
            # seguros e demais custos nao modelados item a item).
            piso = calcular_piso_antt(
                distancia, veiculo["eixos"], tabela="A",
                segmento=codigo_segmento,
                distancia_retorno_vazio_km=(
                    distancia if codigo_segmento == "conteiner" else 0),
                retorno_vazio_obrigatorio=(
                    codigo_segmento == "conteiner"),
            ).piso_minimo_antt
            if piso is not None:
                if rng_piso.random() < 0.15:
                    fator_piso = rng_piso.uniform(0.90, 0.995)
                else:
                    fator_piso = rng_piso.uniform(1.00, 1.28)
                receita = float(piso) * fator_piso
                custo_alvo = receita / (1 + margem_alvo)
                custo_fixo = max(
                    50.0,
                    custo_fixo + (custo_alvo - custo_total),
                )
                custo_total = (combustivel + pedagio + manutencao
                               + custo_fixo)

            viagem = adicionar_viagem(
                codigo_viagem=f"SIM-2026-{contador:04d}",
                id_veiculo=veiculo["id"],
                id_motorista=rng.randint(1, total_motoristas),
                id_cliente=rng.randint(1, total_clientes),
                codigo_segmento=codigo_segmento,
                codigo_tipo_operacao=rng.choice(perfil["operacoes"]),
                peso_transportado_kg=peso,
                cubagem_transportada_m3=cubagem,
                quantidade_unidade=(quantidade
                                    if quantidade is not None else peso),
                unidade_medida=seg.unidade_predominante,
                distancia_km=distancia,
                valor_mercadoria=valor_mercadoria,
                receita_frete=round(receita, 2),
                qtd_pedida=qtd_pedida, qtd_entregue=qtd_entregue,
                data_prevista=prevista.strftime("%Y-%m-%d %H:%M:%S-03"),
                data_realizada=realizada,
                status_entrega=status, avaria_ou_falta=avaria,
            )
            if not em_transito:
                custos.append((
                    viagem["id"], round(combustivel, 2), round(pedagio, 2),
                    round(manutencao, 2), round(custo_fixo, 2),
                ))

    linhas.append(
        "\n-- 3. Viagens: 5 cenarios de validacao (nov/2026) + operacao\n"
        f"--    simulada de {DIAS_SIMULACAO} dias ({contador} viagens, "
        "ago-out/2026)\n"
    )
    linhas.append(insert_em_lotes(
        "logistica.viagem",
        ["codigo_viagem", "id_veiculo", "id_motorista", "id_cliente",
         "codigo_segmento", "codigo_tipo_operacao", "tabela_piso_antt",
         "tipo_carga_antt", "distancia_retorno_vazio_km",
         "retorno_vazio_obrigatorio", "peso_transportado_kg",
         "cubagem_transportada_m3", "quantidade_unidade", "unidade_medida",
         "distancia_km", "valor_mercadoria", "receita_frete",
         "qtd_pedida", "qtd_entregue", "data_prevista", "data_realizada",
         "status_entrega", "avaria_ou_falta"],
        [[sql_str(v["codigo_viagem"]), str(v["id_veiculo"]),
          str(v["id_motorista"]), str(v["id_cliente"]),
          sql_str(v["codigo_segmento"]), sql_str(v["codigo_tipo_operacao"]),
          sql_str("A"), "NULL",
          sql_num(v["distancia_km"]
                  if v["codigo_segmento"] == "conteiner" else 0),
          "TRUE" if v["codigo_segmento"] == "conteiner" else "FALSE",
          sql_num(v["peso_transportado_kg"]),
          sql_num(v["cubagem_transportada_m3"]),
          sql_num(v["quantidade_unidade"], 3), sql_str(v["unidade_medida"]),
          sql_num(v["distancia_km"]), sql_num(v["valor_mercadoria"]),
          sql_num(v["receita_frete"]), sql_num(v["qtd_pedida"], 3),
          sql_num(v["qtd_entregue"], 3), sql_str(v["data_prevista"]),
          sql_str(v["data_realizada"]), sql_str(v["status_entrega"]),
          "TRUE" if v["avaria_ou_falta"] else "FALSE"] for v in viagens],
    ))
    linhas.append("\n-- 4. Custos operacionais por viagem\n")
    linhas.append(insert_em_lotes(
        "logistica.custo_frota",
        ["id_viagem", "valor_combustivel", "valor_pedagio",
         "valor_manutencao", "custo_fixo_alocado"],
        [[str(c[0]), sql_num(c[1]), sql_num(c[2]), sql_num(c[3]),
          sql_num(c[4])] for c in custos],
    ))
    resumo = {
        "viagens_simuladas": contador,
        "viagens_total": len(viagens),
        "veiculos": len(frota),
        "motoristas": total_motoristas,
        "clientes": total_clientes,
        "por_segmento": contagem_segmento,
    }
    return "".join(linhas), resumo


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--saida",
        default=os.path.join(os.path.dirname(__file__), "..",
                             "sql", "02_seed_dados.sql"),
        help="arquivo SQL de destino",
    )
    args = parser.parse_args()
    sql, resumo = gerar_seed()
    with open(args.saida, "w", encoding="utf-8") as arquivo:
        arquivo.write(sql)
    print(f"seed gravado em {args.saida}")
    for chave, valor in resumo.items():
        print(f"  {chave}: {valor}")


if __name__ == "__main__":
    main()
