-- =====================================================================
-- SISTEMA DE CONTROLE LOGISTICO & PRECIFICACAO (SCL)
-- Camada de Dados: massa de dados ficticia para validacao (seed)
-- Todos os CPFs/CNPJs/placas abaixo sao FICTICIOS, com digitos
-- verificadores validos para passar nos CHECKs do schema.
-- Cenarios cobertos:
--   001 entregue no prazo e completa        -> OTD 1, OTIF 1
--   002 entregue atrasada e completa        -> OTD 0, OTIF 0
--   003 VUC cheio em volume (18/18 m3)      -> load factor 100%
--   004 no prazo com avaria/falta parcial   -> OTD 1, OTIF 0
--   005 em transito (sem data_realizada)    -> flags NULL, fora dos KPIs
-- Resumo esperado das entregues: OTD 75%, OTIF 50%.
-- =====================================================================

-- 1. Veiculos (placas nos formatos Mercosul e antigo)
INSERT INTO logistica.veiculo
    (placa, tipo_veiculo, capacidade_peso_kg, capacidade_cubagem_m3, consumo_medio_km_l)
VALUES
    ('ABC1D23',  'Carreta LS',      28000.00,  95.00, 2.50),
    ('XYZ-5678', 'Truck',           14000.00,  48.00, 3.80),
    ('DEF2E34',  'VUC',              3500.00,  18.00, 6.50),
    ('GHI-3456', 'Carreta 4 Eixos', 35000.00, 110.00, 2.10);

-- 2. Motoristas (CPFs ficticios, digitos verificadores validos)
INSERT INTO logistica.motorista (nome, cpf, cnh, categoria_cnh) VALUES
    ('Carlos Silva',   '111.222.333-96', '12345678900', 'E'),
    ('Roberto Santos', '222.333.444-05', '23456789001', 'D'),
    ('Marcos Oliveira','333.444.555-08', '34567890012', 'C'),
    ('João Pereira',   '444.555.666-19', '45678900123', 'E');

-- 3. Clientes / CDs (CNPJs ficticios, digitos verificadores validos)
INSERT INTO logistica.cliente (razao_social, cnpj, cidade, estado) VALUES
    ('Comércio de Alimentos Brasil S.A.', '11.222.333/0001-81', 'Goiânia',    'GO'),
    ('Distribuidora Centro-Oeste Ltda',   '22.333.444/0001-81', 'Brasília',   'DF'),
    ('Supermercados Alvorada S.A.',       '33.444.555/0001-81', 'Uberlândia', 'MG');

-- 4. Viagens
INSERT INTO logistica.viagem (
    codigo_viagem, id_veiculo, id_motorista, id_cliente,
    peso_transportado_kg, cubagem_transportada_m3, distancia_km,
    qtd_pedida, qtd_entregue,
    data_prevista, data_realizada, status_entrega, avaria_ou_falta
) VALUES
    -- 001: no prazo, completa
    ('VIG-2026-001', 1, 1, 1, 25000.00, 85.00, 950.00,
     1000, 1000,
     '2026-11-10 18:00:00-03', '2026-11-10 16:30:00-03', 'No Prazo', FALSE),
    -- 002: atrasada, completa
    ('VIG-2026-002', 2, 2, 2, 12000.00, 42.00, 210.00,
     500, 500,
     '2026-11-12 12:00:00-03', '2026-11-12 14:15:00-03', 'Atrasado', FALSE),
    -- 003: VUC cheio em volume (18,00 m3 de 18,00 m3), no prazo, completa
    ('VIG-2026-003', 3, 3, 3, 3100.00, 18.00, 450.00,
     200, 200,
     '2026-11-14 10:00:00-03', '2026-11-14 09:45:00-03', 'No Prazo', FALSE),
    -- 004: no prazo, mas com avaria/falta e entrega parcial (920 de 1000)
    ('VIG-2026-004', 4, 4, 1, 34000.00, 105.00, 1200.00,
     1000, 920,
     '2026-11-18 20:00:00-03', '2026-11-18 19:00:00-03', 'No Prazo', TRUE),
    -- 005: em transito, ainda nao entregue (flags OTD/OTIF = NULL)
    ('VIG-2026-005', 2, 2, 3, 10000.00, 30.00, 620.00,
     800, NULL,
     '2026-11-20 18:00:00-03', NULL, 'Em Trânsito', FALSE);

-- 5. Custos operacionais (viagem 005 ainda sem lancamento: custo NULL
--    nas views, em vez de zero fingido)
INSERT INTO logistica.custo_frota
    (id_viagem, valor_combustivel, valor_pedagio, valor_manutencao, custo_fixo_alocado)
VALUES
    (1, 4500.00,  850.00, 1200.00, 2500.00),
    (2,  850.00,  140.00,  300.00,  800.00),
    (3,  460.00,   95.00,  150.00,  500.00),
    (4, 7200.00, 1450.00, 1800.00, 3200.00);
