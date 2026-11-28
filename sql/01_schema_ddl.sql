-- =====================================================================
-- SISTEMA DE CONTROLE LOGÍSTICO & PRECIFICAÇÃO (SCL)
-- Camada de Dados: DDL (Schema Relacional e Restrições de Integridade)
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS logistica;

-- 1. Tabela de Veículos (Frota Própria e Agregada)
CREATE TABLE logistica.veiculo (
    id_veiculo SERIAL PRIMARY KEY,
    placa VARCHAR(10) UNIQUE NOT NULL,
    tipo_veiculo VARCHAR(30) NOT NULL, -- Ex: Carreta LS, Truck, VUC, Carreta 4 Eixos
    capacidade_peso_kg NUMERIC(10,2) NOT NULL,
    capacidade_cubagem_m3 NUMERIC(10,2) NOT NULL,
    consumo_medio_km_l NUMERIC(5,2) NOT NULL,
    status_operacional VARCHAR(20) DEFAULT 'Disponível',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Tabela de Motoristas
CREATE TABLE logistica.motorista (
    id_motorista SERIAL PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    cpf VARCHAR(14) UNIQUE NOT NULL,
    cnh VARCHAR(20) NOT NULL,
    categoria_cnh VARCHAR(5) NOT NULL,
    status VARCHAR(20) DEFAULT 'Ativo',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Tabela de Clientes / Centros de Distribuição
CREATE TABLE logistica.cliente (
    id_cliente SERIAL PRIMARY KEY,
    razao_social VARCHAR(150) NOT NULL,
    cnpj VARCHAR(18) UNIQUE NOT NULL,
    cidade VARCHAR(100) NOT NULL,
    estado VARCHAR(2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Tabela de Viagens (Operação e Execução de SLA)
CREATE TABLE logistica.viagem (
    id_viagem SERIAL PRIMARY KEY,
    codigo_viagem VARCHAR(30) UNIQUE NOT NULL,
    id_veiculo INT REFERENCES logistica.veiculo(id_veiculo),
    id_motorista INT REFERENCES logistica.motorista(id_motorista),
    id_cliente INT REFERENCES logistica.cliente(id_cliente),
    peso_transportado_kg NUMERIC(10,2) NOT NULL,
    cubagem_transportada_m3 NUMERIC(10,2) NOT NULL,
    distancia_km NUMERIC(10,2) NOT NULL,
    data_prevista TIMESTAMP NOT NULL,
    data_realizada TIMESTAMP, -- Preenchido automaticamente via App Script / baixa
    status_entrega VARCHAR(30) DEFAULT 'Em Trânsito', -- No Prazo, Atrasado, Avariado, Falta
    avaria_ou_falta BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. Tabela de Custos Operacionais da Frota
CREATE TABLE logistica.custo_frota (
    id_custo SERIAL PRIMARY KEY,
    id_viagem INT REFERENCES logistica.viagem(id_viagem),
    valor_combustivel NUMERIC(10,2) NOT NULL,
    valor_pedagio NUMERIC(10,2) NOT NULL,
    valor_manutencao NUMERIC(10,2) NOT NULL,
    custo_fixo_alocado NUMERIC(10,2) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
