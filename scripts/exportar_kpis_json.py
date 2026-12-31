#!/usr/bin/env python3
"""
Exporta os KPIs das views SQL para o dashboard estatico (docs/).

Le vw_kpi_resumo_periodo, vw_kpi_segmento, vw_kpi_segmento_mes,
vw_kpi_tipo_veiculo, vw_kpi_operacao, a tabela segmento e as tabelas
versionadas do piso minimo oficial da ANTT via psql
(sem dependencias Python), grava docs/dados.json e injeta o mesmo
JSON em docs/index.html entre os marcadores DADOS_INICIO/DADOS_FIM,
para a pagina funcionar tambem aberta como arquivo local.

Uso:
    DATABASE_URL=postgresql://usuario:senha@localhost:5432/scl \
        python3 scripts/exportar_kpis_json.py

Variaveis: DATABASE_URL (obrigatoria), PSQL (caminho do psql,
padrao "psql" no PATH).
"""
import json
import os
import re
import subprocess
import sys

CONSULTAS = {
    "resumo_periodo": (
        "SELECT coalesce(json_agg(row_to_json(t) ORDER BY mes), '[]') "
        "FROM logistica.vw_kpi_resumo_periodo t"
    ),
    "segmentos": (
        "SELECT coalesce(json_agg(row_to_json(t) ORDER BY viagens DESC), '[]') "
        "FROM logistica.vw_kpi_segmento t"
    ),
    "segmento_mes": (
        "SELECT coalesce(json_agg(row_to_json(t) "
        "ORDER BY mes, codigo_segmento), '[]') "
        "FROM logistica.vw_kpi_segmento_mes t"
    ),
    "tipos_veiculo": (
        "SELECT coalesce(json_agg(row_to_json(t) ORDER BY eixos), '[]') "
        "FROM logistica.vw_kpi_tipo_veiculo t"
    ),
    "operacoes": (
        "SELECT coalesce(json_agg(row_to_json(t) ORDER BY viagens DESC), '[]') "
        "FROM logistica.vw_kpi_operacao t"
    ),
    "parametros_segmento": (
        "SELECT coalesce(json_agg(row_to_json(t) "
        "ORDER BY codigo_segmento), '[]') FROM logistica.segmento t"
    ),
    "piso_antt_versao": (
        "SELECT coalesce(json_agg(row_to_json(t) "
        "ORDER BY vigencia_inicio DESC), '[]') "
        "FROM logistica.piso_antt_versao t WHERE vigente"
    ),
    "piso_antt_coeficientes": (
        "SELECT coalesce(json_agg(row_to_json(t) "
        "ORDER BY tabela, tipo_carga, eixos), '[]') "
        "FROM logistica.piso_antt_coeficiente t "
        "JOIN logistica.piso_antt_versao v "
        "ON v.codigo_versao = t.codigo_versao AND v.vigente"
    ),
    "piso_antt_mapeamento": (
        "SELECT coalesce(json_agg(row_to_json(t) "
        "ORDER BY codigo_segmento), '[]') "
        "FROM logistica.segmento_piso_antt t"
    ),
}


def consultar(psql, database_url, sql):
    resultado = subprocess.run(
        [psql, database_url, "-v", "ON_ERROR_STOP=1", "-t", "-A", "-c", sql],
        capture_output=True, text=True,
    )
    if resultado.returncode != 0:
        sys.exit(f"psql falhou: {resultado.stderr.strip()}")
    return json.loads(resultado.stdout)


def main():
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        sys.exit("defina DATABASE_URL (ex.: postgresql://.../scl)")
    psql = os.environ.get("PSQL", "psql")
    dados = {
        chave: consultar(psql, database_url, sql)
        for chave, sql in CONSULTAS.items()
    }
    docs = os.path.join(os.path.dirname(__file__), "..", "docs")
    caminho_json = os.path.join(docs, "dados.json")
    with open(caminho_json, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")
    print(f"gravado {caminho_json}: "
          + ", ".join(f"{k}={len(v)}" for k, v in dados.items()))

    caminho_html = os.path.join(docs, "index.html")
    if os.path.exists(caminho_html):
        with open(caminho_html, encoding="utf-8") as arquivo:
            html = arquivo.read()
        embutido = json.dumps(dados, ensure_ascii=False)
        novo, trocas = re.subn(
            r"(/\*DADOS_INICIO\*/).*?(/\*DADOS_FIM\*/)",
            lambda m: m.group(1) + embutido + m.group(2),
            html, flags=re.DOTALL,
        )
        if trocas:
            with open(caminho_html, "w", encoding="utf-8") as arquivo:
                arquivo.write(novo)
            print(f"JSON embutido atualizado em {caminho_html}")
        else:
            print("marcadores DADOS_INICIO/FIM nao encontrados no HTML")


if __name__ == "__main__":
    main()
