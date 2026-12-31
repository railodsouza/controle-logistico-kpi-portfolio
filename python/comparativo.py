"""
Comparativo de periodo e meta: mes atual contra mes anterior e
realizado contra meta por segmento, com variacao em pontos
percentuais (pp) e semaforo.

Regras (as mesmas refletidas no dashboard, docs/index.html):

1. Mes comparavel: um mes so entra no comparativo se tiver pelo
   menos MIN_ENTREGAS_MES_COMPARAVEL (30) viagens entregues. O mes
   atual e o ultimo mes comparavel dos dados e o mes anterior e o
   comparavel imediatamente antes dele. Meses abaixo do minimo
   (ex.: nov/2026 do seed, so os 4 cenarios de validacao) ficam
   fora para nao comparar uma amostra de validacao com um mes
   cheio de operacao; eles continuam no resumo mensal.
2. Variacao em pontos percentuais: variacao_pp = atual - anterior,
   para indicadores ja expressos em percentual (OTIF, OTD, load
   factor, margem). Nao e variacao percentual relativa.
3. Semaforo contra a meta (realizado - meta, em pp):
   - "verde":    realizado >= meta (diferenca >= 0 pp);
   - "amarelo":  ate 5 pp abaixo da meta (-5 <= diferenca < 0);
   - "vermelho": mais de 5 pp abaixo da meta (diferenca < -5).
4. Semaforo de variacao no periodo (atual - anterior, em pp),
   para indicador em que maior e melhor (OTIF, OTD, load factor,
   margem):
   - "verde":    variacao >= 0 pp (melhorou ou manteve);
   - "amarelo":  queda de ate 2 pp (-2 <= variacao < 0);
   - "vermelho": queda maior que 2 pp (variacao < -2).
   Para indicador em que menor e melhor, o sinal e invertido
   antes de aplicar as mesmas faixas. Indicador que nao e
   percentual (custo/km, em R$/km) usa tolerancia zero: qualquer
   piora e vermelho, melhora ou manutencao e verde, sem faixa
   amarela, porque a faixa de 2 pp so faz sentido em percentual.
5. Valor ausente (None) nao inventa numero: variacao e semaforo
   retornam None ("sem dados").

Os dados de entrada sao os ja exportados das views SQL
(docs/dados.json: resumo_periodo, segmentos e segmento_mes), do
seed ficticio declarado do repositorio. Este modulo nao cria
numero novo: so subtrai e classifica o que as views entregam.
"""

from decimal import Decimal, ROUND_HALF_UP

MIN_ENTREGAS_MES_COMPARAVEL = 30
TOLERANCIA_META_PP = Decimal("5")
TOLERANCIA_VARIACAO_PP = Decimal("2")
CENTESIMO = Decimal("0.01")


def _decimal_ou_none(valor):
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise TypeError("valor booleano nao e indicador")
    resultado = valor if isinstance(valor, Decimal) else Decimal(
        str(valor).replace(",", "."))
    if not resultado.is_finite():
        raise ValueError("indicador deve ser finito")
    return resultado


def _pp(valor):
    return valor.quantize(CENTESIMO, rounding=ROUND_HALF_UP)


def variacao_pp(atual, anterior):
    """Variacao em pontos percentuais (atual - anterior) ou None."""
    atual = _decimal_ou_none(atual)
    anterior = _decimal_ou_none(anterior)
    if atual is None or anterior is None:
        return None
    return _pp(atual - anterior)


def diferenca_para_meta_pp(realizado, meta):
    """Realizado menos meta, em pp, ou None sem realizado/meta."""
    return variacao_pp(realizado, meta)


def semaforo_vs_meta(realizado, meta):
    """verde/amarelo/vermelho pela distancia ate a meta (regra 3)."""
    diferenca = diferenca_para_meta_pp(realizado, meta)
    if diferenca is None:
        return None
    if diferenca >= 0:
        return "verde"
    if diferenca >= -TOLERANCIA_META_PP:
        return "amarelo"
    return "vermelho"


def semaforo_variacao(atual, anterior, *, maior_melhor=True,
                      tolerancia_pp=TOLERANCIA_VARIACAO_PP):
    """verde/amarelo/vermelho pela variacao no periodo (regra 4)."""
    variacao = variacao_pp(atual, anterior)
    if variacao is None:
        return None
    if not maior_melhor:
        variacao = -variacao
    if variacao >= 0:
        return "verde"
    if variacao >= -_decimal_ou_none(tolerancia_pp):
        return "amarelo"
    return "vermelho"


def meses_comparaveis(resumo_periodo,
                      min_entregas=MIN_ENTREGAS_MES_COMPARAVEL):
    """Meses com entregas suficientes, em ordem cronologica."""
    meses = [m for m in resumo_periodo
             if (m.get("viagens_entregues") or 0) >= min_entregas]
    return sorted(meses, key=lambda m: m["mes"])


def comparativo_periodo(resumo_periodo, indicadores, *,
                        min_entregas=MIN_ENTREGAS_MES_COMPARAVEL):
    """Mes atual contra mes anterior para cada indicador.

    indicadores: iteravel de (campo, maior_melhor) ou
    (campo, maior_melhor, tolerancia_pp). Retorna dict
    com mes_atual, mes_anterior, meses_excluidos (abaixo do minimo
    de entregas) e linhas {campo, atual, anterior, variacao_pp,
    semaforo}. Sem dois meses comparaveis, mes_atual/mes_anterior
    sao None e linhas vem vazia: nenhum numero e inventado.
    """
    ordenados = sorted(resumo_periodo, key=lambda m: m["mes"])
    comparaveis = meses_comparaveis(ordenados, min_entregas)
    excluidos = [m["mes"] for m in ordenados
                 if m not in comparaveis]
    if len(comparaveis) < 2:
        return {"mes_atual": None, "mes_anterior": None,
                "meses_excluidos": excluidos, "linhas": []}
    atual, anterior = comparaveis[-1], comparaveis[-2]
    linhas = []
    for indicador in indicadores:
        campo, maior_melhor = indicador[0], indicador[1]
        tolerancia = (indicador[2] if len(indicador) > 2
                      else TOLERANCIA_VARIACAO_PP)
        linhas.append({
            "campo": campo,
            "atual": _decimal_ou_none(atual.get(campo)),
            "anterior": _decimal_ou_none(anterior.get(campo)),
            "variacao_pp": variacao_pp(atual.get(campo),
                                       anterior.get(campo)),
            "semaforo": semaforo_variacao(
                atual.get(campo), anterior.get(campo),
                maior_melhor=maior_melhor,
                tolerancia_pp=tolerancia),
        })
    return {"mes_atual": atual["mes"],
            "mes_anterior": anterior["mes"],
            "meses_excluidos": excluidos, "linhas": linhas}


def comparativo_segmentos(segmento_mes, segmentos, *,
                          min_entregas=MIN_ENTREGAS_MES_COMPARAVEL):
    """Por segmento: mes atual vs anterior e realizado vs meta.

    segmento_mes: linhas de vw_kpi_segmento_mes exportadas
    (codigo_segmento, mes, viagens_entregues, otif_percentual,
    otd_percentual, margem_media_pct). segmentos: linhas de
    vw_kpi_segmento com meta_otif_pct/meta_otd_pct e o realizado
    do periodo. Os dois meses comparados sao os mesmos do
    comparativo geral: ultimos dois meses em que o conjunto da
    operacao e comparavel, derivados das entregas somadas por mes
    em segmento_mes. Segmento sem linha em um dos meses entra com
    valores None, sem numero inventado.
    """
    entregas_por_mes = {}
    for linha in segmento_mes:
        mes = linha["mes"]
        entregas_por_mes[mes] = (entregas_por_mes.get(mes, 0)
                                 + (linha.get("viagens_entregues")
                                    or 0))
    resumo = [{"mes": mes, "viagens_entregues": total}
              for mes, total in entregas_por_mes.items()]
    comparaveis = meses_comparaveis(resumo, min_entregas)
    if len(comparaveis) < 2:
        return {"mes_atual": None, "mes_anterior": None, "linhas": []}
    mes_atual = comparaveis[-1]["mes"]
    mes_anterior = comparaveis[-2]["mes"]
    por_segmento_mes = {(l["codigo_segmento"], l["mes"]): l
                        for l in segmento_mes}
    linhas = []
    for segmento in segmentos:
        codigo = segmento["codigo_segmento"]
        atual = por_segmento_mes.get((codigo, mes_atual), {})
        anterior = por_segmento_mes.get((codigo, mes_anterior), {})
        linha = {
            "codigo_segmento": codigo,
            "segmento": segmento.get("segmento"),
            "viagens_entregues_atual":
                atual.get("viagens_entregues"),
            "viagens_entregues_anterior":
                anterior.get("viagens_entregues"),
        }
        for campo in ("otif_percentual", "otd_percentual",
                      "margem_media_pct"):
            linha[campo + "_atual"] = _decimal_ou_none(
                atual.get(campo))
            linha[campo + "_anterior"] = _decimal_ou_none(
                anterior.get(campo))
            linha[campo + "_variacao_pp"] = variacao_pp(
                atual.get(campo), anterior.get(campo))
            linha[campo + "_semaforo"] = semaforo_variacao(
                atual.get(campo), anterior.get(campo))
        for indicador, campo_meta in (("otif", "meta_otif_pct"),
                                      ("otd", "meta_otd_pct")):
            realizado_mes = atual.get(indicador + "_percentual")
            meta = segmento.get(campo_meta)
            linha[indicador + "_meta"] = _decimal_ou_none(meta)
            linha[indicador + "_vs_meta_pp"] = \
                diferenca_para_meta_pp(realizado_mes, meta)
            linha[indicador + "_semaforo_meta"] = semaforo_vs_meta(
                realizado_mes, meta)
        linhas.append(linha)
    return {"mes_atual": mes_atual, "mes_anterior": mes_anterior,
            "linhas": linhas}
