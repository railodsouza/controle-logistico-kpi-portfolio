-- =====================================================================
-- SISTEMA DE CONTROLE LOGÍSTICO & PRECIFICAÇÃO (SCL)
-- Camada de Dados: Massa de Dados Iniciais (Seed)
-- =====================================================================

-- 1. Inserir Veículos
INSERT INTO logistica.veiculo (placa, tipo_veiculo, capacidade_peso_kg, capacidade_cubagem_m3, consumo_medio_km_l) VALUES
('ABC-1234', 'Carreta LS', 28000.00, 95.00, 2.50),
('XYZ-5678', 'Truck', 14000.00, 48.00, 3.80),
('DEF-9012', 'VUC', 3500.00, 18.00, 6.50),
('GHI-3456', 'Carreta 4 Eixos', 35000.00, 110.00, 2.10);

-- 2. Inserir Motoristas
INSERT INTO logistica.motorista (nome, cpf, cnh, categoria_cnh) VALUES
('Carlos Silva', '123.456.789-01', '12345678900', 'E'),
('Roberto Santos', '234.567.890-12', '23456789001', 'D'),
('Marcos Oliveira', '345.678.901-23', '3456789002', 'C'),
('João Pereira', '456.789.012-34', '456789003', 'E');

-- 3. Inserir Clientes / CD's
INSERT INTO logistica.cliente (razao_social, cnpj, cidade, estado) VALUES
('Comércio de Alimentos Brasil S.A.', '11.222.333/0001-44', 'Goiânia', 'GO'),
('Distribuidora Centro-Oeste Ltda', '22.333.444/0001-55', 'Brasília', 'DF'),
('Supermercados Alvorada S.A.', '33.444.555/0001-66', 'Uberlândia', 'MG');

-- 4. Inserir Viagens (Com diferentes cenários de SLA e Avarias)
INSERT INTO logistica.viagem (codigo_viagem, id_veiculo, id_motorista, id_cliente, peso_transportado_kg, cubagem_transportada_m3, distancia_km, data_prevista, data_realizada, status_entrega, avaria_ou_falta) VALUES
('VIG-2026-001', 1, 1, 1, 25000.00, 85.00, 950.00, '2026-11-10 18:00:00', '2026-11-10 16:30:00', 'No Prazo', FALSE),
('VIG-2026-002', 2, 2, 2, 12000.00, 42.00, 210.00, '2026-11-12 12:00:00', '2026-11-12 14:15:00', 'Atrasado', FALSE),
('VIG-2026-003', 3, 3, 3, 3100.00, 15.00, 450.00, '2026-11-14 10:00:00', '2026-11-14 09:45:00', 'No Prazo', FALSE),
('VIG-2026-004', 4, 4, 1, 34000.00, 105.00, 1200.00, '2026-11-18 20:00:00', '2026-11-18 19:00:00', 'No Prazo', TRUE); -- Entregue no prazo, mas com avaria/falta (afeta o OTIF)

-- 5. Inserir Custos Operacionais da Frota
INSERT INTO logistica.custo_frota (id_viagem, valor_combustivel, valor_pedagio, valor_manutencao, custo_fixo_alocado) VALUES
(1, 4500.00, 850.00, 1200.00, 2500.00),
(2, 850.00, 140.00, 300.00, 800.00),
(3, 460.00, 95.00, 150.00, 500.00),
(4, 7200.00, 1450.00, 1800.00, 3200.00);
