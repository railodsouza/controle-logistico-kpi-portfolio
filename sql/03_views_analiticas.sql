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
--                          cubagem/capacidade_cubagem) * 100.
--   Cada dimensao e comparada com a SUA capacidade.
-- - Sem lancamento em custo_frota, custo_total/custo_por_km = NULL
--   (desconhecido), nunca zero.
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
            v.cubagem_transportada_m3 / ve.capacidade_cubagem_m3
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
    END AS custo_por_km

FROM logistica.viagem v
JOIN logistica.cliente   c  ON c.id_cliente   = v.id_cliente
JOIN logistica.veiculo   ve ON ve.id_veiculo  = v.id_veiculo
JOIN logistica.motorista m  ON m.id_motorista = v.id_motorista
LEFT JOIN logistica.custo_frota cf ON cf.id_viagem = v.id_viagem;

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
    COUNT(custo_por_km)                       AS viagens_com_custo
FROM logistica.vw_kpi_viagens
WHERE data_realizada IS NOT NULL
GROUP BY date_trunc('month', data_realizada)::date;
