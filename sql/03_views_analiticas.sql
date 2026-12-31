-- =====================================================================
-- SISTEMA DE CONTROLE LOGÍSTICO & PRECIFICAÇÃO (SCL)
-- Camada de Dados: Views Analíticas (OTIF, OTD, Load Factor, Custo/KM)
-- =====================================================================

-- 1. View Consolidada de Viagens com Indicadores de SLA e Custo Total
CREATE OR REPLACE VIEW logistica.vw_kpi_viagens AS
DETERMINISTIC
SELECT 
    v.codigo_viagem,
    c.razao_social AS cliente,
    c.cidade AS destino_cidade,
    c.estado AS destino_estado,
    ve.placa,
    ve.tipo_veiculo,
    m.nome AS motorista,
    v.peso_transportado_kg,
    v.cubagem_transportada_m3,
    v.distancia_km,
    v.data_prevista,
    v.data_realizada,
    v.status_entrega,
    v.avaria_ou_falta,
    
    -- Cálculo do OTD (On-Time Delivery): 1 se entregue no prazo ou antes, 0 caso contrário
    CASE 
        WHEN v.data_realizada <= v.data_prevista THEN 1 
        ELSE 0 
    END AS flag_otd,

    -- Cálculo do OTIF (On-Time In-Full): 1 se no prazo E sem avaria/falta, 0 caso contrário
    CASE 
        WHEN v.data_realizada <= v.data_prevista AND v.avaria_ou_falta = FALSE THEN 1 
        ELSE 0 
    END AS flag_otif,

    -- Cálculo do Load Factor (Maior taxa entre aproveitamento de peso e cubagem padrão de 300 kg/m³)
    ROUND(
        GREATEST(
            (v.peso_transportado_kg / ve.capacidade_peso_kg),
            ((v.cubagem_transportada_m3 * 300.00) / ve.capacidade_peso_kg)
        ) * 100, 2
    ) AS load_factor_percentual,

    -- Custos Operacionais Totais da Viagem
    COALESCE(cf.valor_combustivel, 0) + 
    COALESCE(cf.valor_pedagio, 0) + 
    COALESCE(cf.valor_manutencao, 0) + 
    COALESCE(cf.custo_fixo_alocado, 0) AS custo_total_viagem,

    -- Custo por KM Rodado
    ROUND(
        (
            COALESCE(cf.valor_combustivel, 0) + 
            COALESCE(cf.valor_pedagio, 0) + 
            COALESCE(cf.valor_manutencao, 0) + 
            COALESCE(cf.custo_fixo_alocado, 0)
        ) / NULLIF(v.distancia_km, 0), 2
    ) AS custo_por_km

FROM logistica.viagem v
JOIN logistica.cliente c ON v.id_cliente = c.id_cliente
JOIN logistica.veiculo ve ON v.id_veiculo = ve.id_veiculo
JOIN logistica.motorista m ON v.id_motorista = m.id_motorista
LEFT JOIN logistica.custo_frota cf ON v.id_viagem = cf.id_viagem;
