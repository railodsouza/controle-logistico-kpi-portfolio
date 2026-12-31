-- =====================================================================
-- SISTEMA DE CONTROLE LOGISTICO & PRECIFICACAO (SCL)
-- Camada de Dados: views analiticas (OTIF, OTD, Load Factor, Custo/KM)
-- Banco alvo: PostgreSQL. Views nao expoem CPF/CNPJ/CNH (LGPD).
--
-- Regras:
-- - Viagem em transito (data_realizada NULL) tem flag_otd/flag_otif
--   NULL: ela nao e sucesso nem falha, e sai do denominador dos KPIs.
-- - OTIF (in-full) exige entrega no prazo, sem avaria/falta e com
--   qtd_entregue = qtd_pedida. Sem quantidades lancadas (ambas NULL,
--   legado), vale apenas a flag avaria_ou_falta. Se houve pedido e a
--   quantidade entregue nao foi lancada, nao da para confirmar o
--   in-full: flag 0.
-- - Load factor = GREATEST(peso/capacidade_peso,
--                          cubagem/capacidade_cubagem,
--                          quantidade/capacidade da unidade) * 100.
--   Cada dimensao e comparada com a SUA capacidade; dimensao sem
--   capacidade cadastrada (ex.: litros em bau seco) e ignorada.
-- - Sem lancamento em custo_frota, custo_total/custo_por_km = NULL
--   (desconhecido), nunca zero.
-- - Segmento: metas e tolerancias vem de logistica.segmento.
--   flag_otd/flag_otif sao ESTRITAS (prazo exato, quantidade exata);
--   flag_otd_tolerancia/flag_otif_tolerancia aplicam a tolerancia de
--   atraso (horas) e de falta (%) configurada para o segmento.
-- - piso_antt usa os coeficientes OFICIAIS vigentes em
--   logistica.piso_antt_coeficiente (seed: Portaria SUROC 22/2026):
--   distancia x CCD + CC + 0,92 x retorno obrigatorio x CCD.
--   Pedagio fora do piso. Sem tipo aplicavel ou sem coeficiente
--   oficial para a combinacao, piso_antt e NULL com status explicito.
--   Eixos sem coluna usam a inferior, ou a superior se nao houver.
-- =====================================================================

-- 1. View consolidada por viagem
CREATE OR REPLACE VIEW logistica.vw_kpi_viagens AS
SELECT
    v.id_viagem,
    v.codigo_viagem,
    c.razao_social AS cliente,
    c.cidade       AS destino_cidade,
    c.estado       AS destino_estado,
    ve.placa,
    ve.tipo_veiculo,
    m.nome         AS motorista,
    v.peso_transportado_kg,
    v.cubagem_transportada_m3,
    v.distancia_km,
    v.qtd_pedida,
    v.qtd_entregue,
    v.data_prevista,
    v.data_realizada,
    v.status_entrega,
    -- Status derivado das datas, para conferir o status manual
    CASE
        WHEN v.data_realizada IS NULL THEN 'Em Trânsito'
        WHEN v.data_realizada <= v.data_prevista THEN 'No Prazo'
        ELSE 'Atrasado'
    END AS status_conferido,
    v.avaria_ou_falta,

    -- OTD (on-time): NULL enquanto nao entregue
    CASE
        WHEN v.data_realizada IS NULL THEN NULL
        WHEN v.data_realizada <= v.data_prevista THEN 1
        ELSE 0
    END AS flag_otd,

    -- OTIF (on-time in-full): NULL enquanto nao entregue
    CASE
        WHEN v.data_realizada IS NULL THEN NULL
        WHEN v.data_realizada <= v.data_prevista
             AND NOT v.avaria_ou_falta
             AND (
                 (v.qtd_pedida IS NULL AND v.qtd_entregue IS NULL)
                 OR v.qtd_entregue = v.qtd_pedida
             )
        THEN 1
        ELSE 0
    END AS flag_otif,

    -- Desvio de prazo em horas (negativo = adiantado, NULL = em transito)
    CASE
        WHEN v.data_realizada IS NULL THEN NULL
        ELSE ROUND(
            (EXTRACT(EPOCH FROM (v.data_realizada - v.data_prevista)) / 3600.0)::numeric,
            2
        )
    END AS horas_desvio_prazo,

    -- Ocupacao por dimensao e load factor (a dimensao que limita)
    ROUND(v.peso_transportado_kg / ve.capacidade_peso_kg * 100, 2)
        AS ocupacao_peso_percentual,
    ROUND(v.cubagem_transportada_m3 / ve.capacidade_cubagem_m3 * 100, 2)
        AS ocupacao_cubagem_percentual,
    ROUND(
        GREATEST(
            v.peso_transportado_kg / ve.capacidade_peso_kg,
            v.cubagem_transportada_m3 / ve.capacidade_cubagem_m3,
            CASE
                WHEN v.unidade_medida = 'litros'
                     AND ve.capacidade_litros IS NOT NULL
                    THEN v.quantidade_unidade / ve.capacidade_litros
                WHEN v.unidade_medida = 'unidades'
                     AND ve.capacidade_unidades IS NOT NULL
                    THEN v.quantidade_unidade / ve.capacidade_unidades
            END
        ) * 100,
        2
    ) AS load_factor_percentual,

    -- Custos: NULL quando ainda nao ha lancamento para a viagem
    CASE
        WHEN cf.id_custo IS NULL THEN NULL
        ELSE cf.valor_combustivel + cf.valor_pedagio
             + cf.valor_manutencao + cf.custo_fixo_alocado
    END AS custo_total_viagem,
    CASE
        WHEN cf.id_custo IS NULL THEN NULL
        ELSE ROUND(
            (cf.valor_combustivel + cf.valor_pedagio
             + cf.valor_manutencao + cf.custo_fixo_alocado)
            / v.distancia_km,
            4
        )
    END AS custo_por_km,

    -- Dimensao de segmento/operacao e parametros vigentes
    v.codigo_segmento,
    seg.nome AS segmento,
    seg.unidade_predominante,
    v.codigo_tipo_operacao,
    op.nome AS tipo_operacao,
    ve.codigo_tipo_veiculo,
    COALESCE(ve.eixos, tv.eixos) AS eixos,
    ve.vinculo,
    v.quantidade_unidade,
    v.unidade_medida,
    v.valor_mercadoria,
    v.receita_frete,
    seg.meta_otif_pct,
    seg.meta_otd_pct,
    seg.margem_minima_pct AS margem_minima_segmento_pct,
    seg.tolerancia_atraso_horas,
    seg.tolerancia_falta_pct,

    -- OTD/OTIF com a tolerancia do segmento (NULL em transito)
    CASE
        WHEN v.data_realizada IS NULL THEN NULL
        WHEN v.data_realizada
             <= v.data_prevista
                + seg.tolerancia_atraso_horas * INTERVAL '1 hour'
        THEN 1
        ELSE 0
    END AS flag_otd_tolerancia,
    CASE
        WHEN v.data_realizada IS NULL THEN NULL
        WHEN v.data_realizada
             <= v.data_prevista
                + seg.tolerancia_atraso_horas * INTERVAL '1 hour'
             AND NOT v.avaria_ou_falta
             AND (
                 (v.qtd_pedida IS NULL AND v.qtd_entregue IS NULL)
                 OR v.qtd_entregue
                    >= v.qtd_pedida * (1 - seg.tolerancia_falta_pct / 100)
             )
        THEN 1
        ELSE 0
    END AS flag_otif_tolerancia,

    -- Ocupacao na unidade predominante (litros/unidades), quando houver
    CASE
        WHEN v.unidade_medida = 'litros' AND ve.capacidade_litros IS NOT NULL
            THEN ROUND(v.quantidade_unidade / ve.capacidade_litros * 100, 2)
        WHEN v.unidade_medida = 'unidades'
             AND ve.capacidade_unidades IS NOT NULL
            THEN ROUND(v.quantidade_unidade / ve.capacidade_unidades * 100, 2)
    END AS ocupacao_unidade_percentual,

    -- Peso taxavel com o fator de cubagem DO SEGMENTO
    GREATEST(v.peso_transportado_kg,
             v.cubagem_transportada_m3 * seg.fator_cubagem_kg_m3)
        AS peso_taxavel_kg,

    -- Margem realizada (receita - custo) / receita; NULL sem os dois
    CASE
        WHEN cf.id_custo IS NULL OR v.receita_frete IS NULL
             OR v.receita_frete = 0 THEN NULL
        ELSE ROUND(
            (v.receita_frete
             - (cf.valor_combustivel + cf.valor_pedagio
                + cf.valor_manutencao + cf.custo_fixo_alocado))
            / v.receita_frete * 100, 2)
    END AS margem_realizada_pct,

    -- Piso minimo OFICIAL da ANTT e posicao da receita (sem pedagio,
    -- que nao integra o piso). Receita do seed e simulada.
    v.tabela_piso_antt,
    COALESCE(v.tipo_carga_antt, mapa.tipo_carga) AS tipo_carga_antt,
    coef.eixos AS eixos_tabela_antt,
    coef.ccd AS ccd_antt,
    coef.cc AS cc_antt,
    versao.codigo_versao AS versao_piso_antt,
    versao.portaria AS fonte_piso_antt,
    versao.vigencia_inicio AS vigencia_piso_antt,
    CASE WHEN coef.ccd IS NULL THEN NULL
         ELSE ROUND(CASE WHEN v.retorno_vazio_obrigatorio
                         THEN 0.92 * v.distancia_retorno_vazio_km * coef.ccd
                         ELSE 0 END, 2)
    END AS valor_retorno_vazio_antt,
    CASE WHEN coef.ccd IS NULL THEN NULL
         ELSE ROUND(v.distancia_km * coef.ccd + coef.cc
                    + CASE WHEN v.retorno_vazio_obrigatorio
                           THEN 0.92 * v.distancia_retorno_vazio_km * coef.ccd
                           ELSE 0 END, 2)
    END AS piso_antt,
    CASE WHEN coef.ccd IS NULL OR v.receita_frete IS NULL THEN NULL
         ELSE ROUND(v.receita_frete
                    - (v.distancia_km * coef.ccd + coef.cc
                       + CASE WHEN v.retorno_vazio_obrigatorio
                              THEN 0.92 * v.distancia_retorno_vazio_km
                                   * coef.ccd
                              ELSE 0 END), 2)
    END AS diferenca_para_piso_antt,
    CASE WHEN coef.ccd IS NULL OR v.receita_frete IS NULL THEN NULL
         ELSE ROUND(v.receita_frete
                    / (v.distancia_km * coef.ccd + coef.cc
                       + CASE WHEN v.retorno_vazio_obrigatorio
                              THEN 0.92 * v.distancia_retorno_vazio_km
                                   * coef.ccd
                              ELSE 0 END) * 100, 2)
    END AS percentual_sobre_piso_antt,
    CASE
        WHEN COALESCE(v.tipo_carga_antt, mapa.tipo_carga) IS NULL
            THEN 'SEM_PISO_ANTT_APLICAVEL'
        WHEN COALESCE(ve.eixos, tv.eixos) IS NULL
            THEN 'SEM_EIXOS_PARA_PISO'
        WHEN coef.ccd IS NULL THEN 'SEM_COEFICIENTE_OFICIAL'
        WHEN v.receita_frete IS NULL THEN 'SEM_RECEITA_PARA_COMPARAR'
        WHEN v.receita_frete >= v.distancia_km * coef.ccd + coef.cc
             + CASE WHEN v.retorno_vazio_obrigatorio
                    THEN 0.92 * v.distancia_retorno_vazio_km * coef.ccd
                    ELSE 0 END
            THEN 'ACIMA_DO_PISO_ANTT'
        ELSE 'ABAIXO_DO_PISO_ANTT'
    END AS status_piso_antt

FROM logistica.viagem v
JOIN logistica.cliente   c   ON c.id_cliente   = v.id_cliente
JOIN logistica.veiculo   ve  ON ve.id_veiculo  = v.id_veiculo
JOIN logistica.motorista m   ON m.id_motorista = v.id_motorista
JOIN logistica.segmento  seg ON seg.codigo_segmento = v.codigo_segmento
JOIN logistica.tipo_operacao op
     ON op.codigo_tipo_operacao = v.codigo_tipo_operacao
LEFT JOIN logistica.tipo_veiculo_ref tv
     ON tv.codigo_tipo_veiculo = ve.codigo_tipo_veiculo
LEFT JOIN logistica.custo_frota cf ON cf.id_viagem = v.id_viagem
LEFT JOIN logistica.segmento_piso_antt mapa
     ON mapa.codigo_segmento = v.codigo_segmento
LEFT JOIN logistica.piso_antt_versao versao ON versao.vigente
LEFT JOIN LATERAL (
    SELECT c.eixos, c.ccd, c.cc
    FROM logistica.piso_antt_coeficiente c
    WHERE c.codigo_versao = versao.codigo_versao
      AND c.tabela = v.tabela_piso_antt
      AND c.tipo_carga = COALESCE(v.tipo_carga_antt, mapa.tipo_carga)
      AND c.eixos = CASE
          WHEN COALESCE(ve.eixos, tv.eixos) IN (2, 3, 4, 5, 6, 7, 9)
              THEN COALESCE(ve.eixos, tv.eixos)
          WHEN COALESCE(ve.eixos, tv.eixos) > 9 THEN 9
          WHEN COALESCE(ve.eixos, tv.eixos) = 8 THEN 7
          WHEN COALESCE(ve.eixos, tv.eixos) < 2 THEN 2
      END
) coef ON TRUE;

-- 2. Resumo mensal (mes da ENTREGA). So viagens entregues entram;
--    AVG ignora NULLs, entao custo medio usa so viagens com custo.
CREATE OR REPLACE VIEW logistica.vw_kpi_resumo_periodo AS
SELECT
    date_trunc('month', data_realizada)::date AS mes,
    COUNT(*)                                  AS viagens_entregues,
    ROUND(AVG(flag_otif) * 100, 2)            AS otif_percentual,
    ROUND(AVG(flag_otd) * 100, 2)             AS otd_percentual,
    ROUND(AVG(load_factor_percentual), 2)     AS load_factor_medio_percentual,
    ROUND(AVG(custo_por_km), 4)               AS custo_por_km_medio,
    COUNT(custo_por_km)                       AS viagens_com_custo,
    ROUND(AVG(flag_otif_tolerancia) * 100, 2) AS otif_tolerancia_percentual,
    ROUND(AVG(flag_otd_tolerancia) * 100, 2)  AS otd_tolerancia_percentual,
    SUM(receita_frete)                        AS receita_frete_total,
    SUM(custo_total_viagem)                   AS custo_total,
    ROUND(AVG(margem_realizada_pct), 2)       AS margem_media_pct,
    COUNT(DISTINCT codigo_segmento)           AS segmentos_ativos
FROM logistica.vw_kpi_viagens
WHERE data_realizada IS NOT NULL
GROUP BY date_trunc('month', data_realizada)::date;

-- 3. KPIs por segmento, contra as metas configuradas do segmento.
--    Inclui segmentos sem viagem (LEFT JOIN) para a matriz ficar
--    completa; nesses casos os percentuais vem NULL, nunca zero.
CREATE OR REPLACE VIEW logistica.vw_kpi_segmento AS
SELECT
    seg.codigo_segmento,
    seg.nome AS segmento,
    seg.unidade_predominante,
    seg.meta_otif_pct,
    seg.meta_otd_pct,
    seg.margem_minima_pct,
    COUNT(k.id_viagem)                        AS viagens,
    COUNT(k.data_realizada)                   AS viagens_entregues,
    COUNT(*) FILTER (WHERE k.id_viagem IS NOT NULL
                     AND k.data_realizada IS NULL) AS viagens_em_transito,
    ROUND(AVG(k.flag_otif) * 100, 2)          AS otif_percentual,
    ROUND(AVG(k.flag_otd) * 100, 2)           AS otd_percentual,
    ROUND(AVG(k.flag_otif_tolerancia) * 100, 2)
                                              AS otif_tolerancia_percentual,
    ROUND(AVG(k.flag_otd_tolerancia) * 100, 2)
                                              AS otd_tolerancia_percentual,
    ROUND(AVG(k.flag_otif) * 100 - seg.meta_otif_pct, 2)
                                              AS otif_vs_meta_pp,
    ROUND(AVG(k.flag_otd) * 100 - seg.meta_otd_pct, 2)
                                              AS otd_vs_meta_pp,
    ROUND(AVG(k.load_factor_percentual), 2)   AS load_factor_medio_percentual,
    ROUND(AVG(k.custo_por_km), 4)             AS custo_por_km_medio,
    ROUND(AVG(k.margem_realizada_pct), 2)     AS margem_media_pct,
    -- Receita/custo somam so entregues, igual ao resumo mensal
    SUM(k.receita_frete) FILTER (WHERE k.data_realizada IS NOT NULL)
                                              AS receita_frete_total,
    SUM(k.custo_total_viagem) FILTER (WHERE k.data_realizada IS NOT NULL)
                                              AS custo_total,
    SUM(k.distancia_km)                       AS distancia_total_km,
    COUNT(*) FILTER (WHERE k.status_piso_antt = 'ABAIXO_DO_PISO_ANTT')
                                              AS viagens_abaixo_piso_antt
FROM logistica.segmento seg
LEFT JOIN logistica.vw_kpi_viagens k
       ON k.codigo_segmento = seg.codigo_segmento
WHERE seg.ativo
GROUP BY seg.codigo_segmento, seg.nome, seg.unidade_predominante,
         seg.meta_otif_pct, seg.meta_otd_pct, seg.margem_minima_pct;

-- 4. KPIs por segmento e mes (serie para dashboard/BI)
CREATE OR REPLACE VIEW logistica.vw_kpi_segmento_mes AS
SELECT
    codigo_segmento,
    segmento,
    date_trunc('month', data_realizada)::date AS mes,
    COUNT(*)                                  AS viagens_entregues,
    ROUND(AVG(flag_otif) * 100, 2)            AS otif_percentual,
    ROUND(AVG(flag_otd) * 100, 2)             AS otd_percentual,
    ROUND(AVG(load_factor_percentual), 2)     AS load_factor_medio_percentual,
    ROUND(AVG(custo_por_km), 4)               AS custo_por_km_medio,
    ROUND(AVG(margem_realizada_pct), 2)       AS margem_media_pct,
    SUM(receita_frete)                        AS receita_frete_total
FROM logistica.vw_kpi_viagens
WHERE data_realizada IS NOT NULL
GROUP BY codigo_segmento, segmento,
         date_trunc('month', data_realizada)::date;

-- 5. KPIs por tipo de veiculo parametrizavel (eixos do cadastro)
CREATE OR REPLACE VIEW logistica.vw_kpi_tipo_veiculo AS
SELECT
    tv.codigo_tipo_veiculo,
    tv.nome AS tipo_veiculo,
    tv.eixos,
    COUNT(k.id_viagem)                        AS viagens,
    COUNT(k.data_realizada)                   AS viagens_entregues,
    ROUND(AVG(k.flag_otif) * 100, 2)          AS otif_percentual,
    ROUND(AVG(k.flag_otd) * 100, 2)           AS otd_percentual,
    ROUND(AVG(k.load_factor_percentual), 2)   AS load_factor_medio_percentual,
    ROUND(AVG(k.custo_por_km), 4)             AS custo_por_km_medio,
    SUM(k.distancia_km)                       AS distancia_total_km
FROM logistica.tipo_veiculo_ref tv
LEFT JOIN logistica.vw_kpi_viagens k
       ON k.codigo_tipo_veiculo = tv.codigo_tipo_veiculo
GROUP BY tv.codigo_tipo_veiculo, tv.nome, tv.eixos;

-- 6. KPIs por tipo de operacao (lotacao, fracionado, transferencia,
--    distribuicao, coleta)
CREATE OR REPLACE VIEW logistica.vw_kpi_operacao AS
SELECT
    op.codigo_tipo_operacao,
    op.nome AS tipo_operacao,
    COUNT(k.id_viagem)                        AS viagens,
    COUNT(k.data_realizada)                   AS viagens_entregues,
    ROUND(AVG(k.flag_otif) * 100, 2)          AS otif_percentual,
    ROUND(AVG(k.flag_otd) * 100, 2)           AS otd_percentual,
    ROUND(AVG(k.load_factor_percentual), 2)   AS load_factor_medio_percentual,
    ROUND(AVG(k.custo_por_km), 4)             AS custo_por_km_medio,
    ROUND(AVG(k.margem_realizada_pct), 2)     AS margem_media_pct
FROM logistica.tipo_operacao op
LEFT JOIN logistica.vw_kpi_viagens k
       ON k.codigo_tipo_operacao = op.codigo_tipo_operacao
GROUP BY op.codigo_tipo_operacao, op.nome;
