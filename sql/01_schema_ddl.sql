-- =====================================================================
-- SISTEMA DE CONTROLE LOGISTICO & PRECIFICACAO (SCL)
-- Camada de Dados: DDL (schema relacional e restricoes de integridade)
-- Banco alvo: PostgreSQL 13+
-- Executar uma unica vez em banco limpo, antes de 02 e 03.
-- =====================================================================

CREATE SCHEMA IF NOT EXISTS logistica;

-- ---------------------------------------------------------------------
-- Validacao de documentos: formato E digitos verificadores (modulo 11).
-- Rejeita sequencias de digitos repetidos (111.111.111-11 etc.), que
-- passariam no calculo mas nao sao documentos validos.
-- ---------------------------------------------------------------------
CREATE OR REPLACE FUNCTION logistica.valida_cpf(p_cpf TEXT)
RETURNS BOOLEAN
LANGUAGE plpgsql IMMUTABLE STRICT
AS $$
DECLARE
    d TEXT := regexp_replace(p_cpf, '[^0-9]', '', 'g');
    soma INT;
    resto INT;
    i INT;
BEGIN
    IF length(d) <> 11 OR d ~ '^(.)\1{10}$' THEN
        RETURN FALSE;
    END IF;
    soma := 0;
    FOR i IN 1..9 LOOP
        soma := soma + substr(d, i, 1)::INT * (11 - i);
    END LOOP;
    resto := (soma * 10) % 11;
    IF resto = 10 THEN resto := 0; END IF;
    IF resto <> substr(d, 10, 1)::INT THEN RETURN FALSE; END IF;
    soma := 0;
    FOR i IN 1..10 LOOP
        soma := soma + substr(d, i, 1)::INT * (12 - i);
    END LOOP;
    resto := (soma * 10) % 11;
    IF resto = 10 THEN resto := 0; END IF;
    RETURN resto = substr(d, 11, 1)::INT;
END;
$$;

CREATE OR REPLACE FUNCTION logistica.valida_cnpj(p_cnpj TEXT)
RETURNS BOOLEAN
LANGUAGE plpgsql IMMUTABLE STRICT
AS $$
DECLARE
    d TEXT := regexp_replace(p_cnpj, '[^0-9]', '', 'g');
    pesos CONSTANT INT[] := ARRAY[6,5,4,3,2,9,8,7,6,5,4,3,2];
    soma INT;
    resto INT;
    i INT;
BEGIN
    IF length(d) <> 14 OR d ~ '^(.)\1{13}$' THEN
        RETURN FALSE;
    END IF;
    soma := 0;
    FOR i IN 1..12 LOOP
        soma := soma + substr(d, i, 1)::INT * pesos[i + 1];
    END LOOP;
    resto := soma % 11;
    IF (CASE WHEN resto < 2 THEN 0 ELSE 11 - resto END)
       <> substr(d, 13, 1)::INT THEN
        RETURN FALSE;
    END IF;
    soma := 0;
    FOR i IN 1..13 LOOP
        soma := soma + substr(d, i, 1)::INT * pesos[i];
    END LOOP;
    resto := soma % 11;
    RETURN (CASE WHEN resto < 2 THEN 0 ELSE 11 - resto END)
           = substr(d, 14, 1)::INT;
END;
$$;

-- ---------------------------------------------------------------------
-- 0. Dimensoes configuraveis: segmento, tipo de veiculo e operacao
-- O modelo nao fixa um unico tipo de transporte: cada segmento carrega
-- seus parametros (unidade predominante, fator de cubagem, margem
-- minima, metas OTIF/OTD, tolerancias, aliquotas, tarifa minima e
-- tipo de carga oficial padrao do piso minimo). Alterar o comportamento
-- de um segmento e um UPDATE nesta tabela, nao uma mudanca de codigo.
-- Os parametros comerciais do seed sao ILUSTRATIVOS. Ja os coeficientes
-- do piso minimo sao os OFICIAIS da ANTT (Resolucao 5.867/2020,
-- Anexo II, Portaria Resolucao ANTT 6.097/2026 vigente no projeto; SUROC 22/2026 anterior), nas
-- tabelas piso_antt_* abaixo, versionados com fonte e vigencia.
-- ---------------------------------------------------------------------
CREATE TABLE logistica.segmento (
    codigo_segmento               VARCHAR(40) PRIMARY KEY,
    nome                          VARCHAR(80) NOT NULL,
    descricao                     VARCHAR(300) NOT NULL,
    unidade_predominante          VARCHAR(10) NOT NULL,
    fator_cubagem_kg_m3           NUMERIC(10, 2) NOT NULL,
    margem_minima_pct             NUMERIC(6, 2) NOT NULL,
    meta_otif_pct                 NUMERIC(6, 2) NOT NULL,
    meta_otd_pct                  NUMERIC(6, 2) NOT NULL,
    tolerancia_atraso_horas       NUMERIC(8, 2) NOT NULL DEFAULT 0,
    tolerancia_falta_pct          NUMERIC(6, 3) NOT NULL DEFAULT 0,
    aliquota_ad_valorem           NUMERIC(8, 6) NOT NULL DEFAULT 0,
    aliquota_gris                 NUMERIC(8, 6) NOT NULL DEFAULT 0,
    -- Tarifa minima na unidade predominante (kg = R$/ton-km;
    -- m3 = R$/m3-km; litros = R$/litro-km; unidades = R$/unidade-km)
    tarifa_minima_por_unidade_km  NUMERIC(14, 6) NOT NULL DEFAULT 0,
    ativo                         BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_segmento_unidade
        CHECK (unidade_predominante IN ('kg', 'm3', 'litros', 'unidades')),
    CONSTRAINT ck_segmento_fator_cubagem CHECK (fator_cubagem_kg_m3 > 0),
    CONSTRAINT ck_segmento_margem
        CHECK (margem_minima_pct >= 0 AND margem_minima_pct < 100),
    CONSTRAINT ck_segmento_metas
        CHECK (meta_otif_pct BETWEEN 0 AND 100
               AND meta_otd_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_segmento_tolerancias
        CHECK (tolerancia_atraso_horas >= 0 AND tolerancia_falta_pct >= 0),
    CONSTRAINT ck_segmento_aliquotas
        CHECK (aliquota_ad_valorem >= 0 AND aliquota_ad_valorem < 1
               AND aliquota_gris >= 0 AND aliquota_gris < 1),
    CONSTRAINT ck_segmento_tarifa_minima
        CHECK (tarifa_minima_por_unidade_km >= 0)
);

CREATE TABLE logistica.tipo_veiculo_ref (
    codigo_tipo_veiculo    VARCHAR(30) PRIMARY KEY,
    nome                   VARCHAR(60) NOT NULL,
    eixos                  INTEGER NOT NULL,
    capacidade_peso_kg     NUMERIC(10, 2) NOT NULL,
    capacidade_cubagem_m3  NUMERIC(10, 2) NOT NULL,
    capacidade_litros      NUMERIC(12, 2),
    capacidade_unidades    NUMERIC(10, 2),
    CONSTRAINT ck_tipo_veiculo_eixos CHECK (eixos BETWEEN 2 AND 12),
    CONSTRAINT ck_tipo_veiculo_capacidades
        CHECK (capacidade_peso_kg > 0 AND capacidade_cubagem_m3 > 0
               AND (capacidade_litros IS NULL OR capacidade_litros > 0)
               AND (capacidade_unidades IS NULL OR capacidade_unidades > 0))
);

CREATE TABLE logistica.tipo_operacao (
    codigo_tipo_operacao VARCHAR(30) PRIMARY KEY,
    nome                 VARCHAR(60) NOT NULL,
    descricao            VARCHAR(300) NOT NULL
);

-- ---------------------------------------------------------------------
-- Piso minimo de frete ANTT (PNPM-TRC), coeficientes OFICIAIS
-- versionados. Fonte da versao do seed: Resolucao ANTT 5.867/2020,
-- Anexo II, Portaria Resolucao ANTT 6.097/2026 vigente no projeto; SUROC 22/2026 anterior.
-- Formula: piso = distancia_km x CCD + CC; retorno vazio
-- obrigatorio = 0,92 x distancia_retorno_km x CCD; pedagio fora do
-- piso, acrescido como repasse. Tabelas A/B/C/D por contratacao e
-- alto desempenho. Celula em branco na portaria nao vira linha aqui:
-- combinacao sem coeficiente retorna piso NULL, nunca interpolado.
-- Para atualizar: insira nova versao + coeficientes e marque-a como
-- vigente (apenas uma vigente por vez, indice parcial abaixo).
-- ---------------------------------------------------------------------
CREATE TABLE logistica.piso_antt_versao (
    codigo_versao       VARCHAR(40) PRIMARY KEY,
    resolucao           VARCHAR(120) NOT NULL,
    portaria            VARCHAR(120) NOT NULL,
    vigencia_inicio     DATE NOT NULL,
    vigencia_fim        DATE,
    diesel_referencia   NUMERIC(8, 2),
    fonte_url           TEXT NOT NULL,
    vigente             BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT ck_piso_versao_vigencia
        CHECK (vigencia_fim IS NULL OR vigencia_fim >= vigencia_inicio)
);
CREATE UNIQUE INDEX uq_piso_antt_versao_vigente
    ON logistica.piso_antt_versao (vigente) WHERE vigente;

CREATE TABLE logistica.piso_antt_coeficiente (
    codigo_versao VARCHAR(40) NOT NULL
        REFERENCES logistica.piso_antt_versao (codigo_versao)
        ON DELETE RESTRICT,
    tabela        CHAR(1) NOT NULL,
    tipo_carga    VARCHAR(50) NOT NULL,
    nome_tipo_carga VARCHAR(80) NOT NULL,
    eixos         INTEGER NOT NULL,
    ccd           NUMERIC(10, 4) NOT NULL,
    cc            NUMERIC(12, 2) NOT NULL,
    PRIMARY KEY (codigo_versao, tabela, tipo_carga, eixos),
    CONSTRAINT ck_piso_coef_tabela CHECK (tabela IN ('A', 'B', 'C', 'D')),
    CONSTRAINT ck_piso_coef_eixos CHECK (eixos IN (2, 3, 4, 5, 6, 7, 9)),
    CONSTRAINT ck_piso_coef_valores CHECK (ccd > 0 AND cc > 0)
);

-- Mapeamento segmento -> tipo de carga oficial padrao. tipo_carga
-- NULL = sem correspondencia direta / fora do ambito padrao da
-- PNPM-TRC (fracionado, last mile, frota propria, TAC-agregado):
-- sem piso automatico, salvo tipo informado na viagem.
CREATE TABLE logistica.segmento_piso_antt (
    codigo_segmento VARCHAR(40) PRIMARY KEY
        REFERENCES logistica.segmento (codigo_segmento) ON DELETE RESTRICT,
    tipo_carga      VARCHAR(50),
    observacao      VARCHAR(300) NOT NULL
);

-- ---------------------------------------------------------------------
-- 1. Veiculos (frota propria, TAC/agregado e terceiros)
-- tipo_veiculo (texto livre) e mantido por compatibilidade; o tipo
-- parametrizavel e codigo_tipo_veiculo (FK para tipo_veiculo_ref),
-- de onde vem o numero de eixos usado em pedagio e no piso ANTT.
-- ---------------------------------------------------------------------
CREATE TABLE logistica.veiculo (
    id_veiculo             INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    placa                  VARCHAR(8) NOT NULL UNIQUE,
    tipo_veiculo           VARCHAR(30) NOT NULL,
    codigo_tipo_veiculo    VARCHAR(30)
        REFERENCES logistica.tipo_veiculo_ref (codigo_tipo_veiculo)
        ON DELETE RESTRICT,
    eixos                  INTEGER,
    vinculo                VARCHAR(20) NOT NULL DEFAULT 'frota_propria',
    capacidade_peso_kg     NUMERIC(10, 2) NOT NULL,
    capacidade_cubagem_m3  NUMERIC(10, 2) NOT NULL,
    capacidade_litros      NUMERIC(12, 2),
    capacidade_unidades    NUMERIC(10, 2),
    consumo_medio_km_l     NUMERIC(6, 2) NOT NULL,
    status_operacional     VARCHAR(20) NOT NULL DEFAULT 'Disponível',
    CONSTRAINT ck_veiculo_eixos
        CHECK (eixos IS NULL OR eixos BETWEEN 2 AND 12),
    CONSTRAINT ck_veiculo_vinculo
        CHECK (vinculo IN ('frota_propria', 'tac_agregado', 'terceiro')),
    CONSTRAINT ck_veiculo_capacidade_litros
        CHECK (capacidade_litros IS NULL OR capacidade_litros > 0),
    CONSTRAINT ck_veiculo_capacidade_unidades
        CHECK (capacidade_unidades IS NULL OR capacidade_unidades > 0),
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_veiculo_capacidade_peso
        CHECK (capacidade_peso_kg > 0),
    CONSTRAINT ck_veiculo_capacidade_cubagem
        CHECK (capacidade_cubagem_m3 > 0),
    CONSTRAINT ck_veiculo_consumo
        CHECK (consumo_medio_km_l > 0),
    CONSTRAINT ck_veiculo_status
        CHECK (status_operacional IN ('Disponível', 'Em Viagem', 'Manutenção', 'Inativo')),
    -- Placa antiga (ABC-1234 ou ABC1234) ou Mercosul (ABC1D23)
    CONSTRAINT ck_veiculo_placa_formato
        CHECK (placa ~ '^([A-Z]{3}-?[0-9]{4}|[A-Z]{3}[0-9][A-Z][0-9]{2})$')
);

-- ---------------------------------------------------------------------
-- 2. Motoristas
-- LGPD: cpf e cnh sao dados pessoais. Acesso restrito a quem opera a
-- frota; nao expor em views analiticas/BI nem em logs. Em producao,
-- avaliar mascaramento, criptografia em repouso, RLS e prazo de
-- retencao. O CHECK abaixo valida formato E digitos verificadores
-- (funcao logistica.valida_cpf, modulo 11).
-- ---------------------------------------------------------------------
CREATE TABLE logistica.motorista (
    id_motorista   INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    nome           VARCHAR(100) NOT NULL,
    cpf            VARCHAR(14) NOT NULL UNIQUE,
    cnh            VARCHAR(11) NOT NULL UNIQUE,
    categoria_cnh  VARCHAR(2) NOT NULL,
    status         VARCHAR(20) NOT NULL DEFAULT 'Ativo',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_motorista_cpf_valido
        CHECK (cpf ~ '^[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}$'
               AND logistica.valida_cpf(cpf)),
    CONSTRAINT ck_motorista_cnh_formato
        CHECK (cnh ~ '^[0-9]{9,11}$'),
    CONSTRAINT ck_motorista_categoria_cnh
        CHECK (categoria_cnh IN ('A', 'B', 'C', 'D', 'E', 'AB', 'AC', 'AD', 'AE')),
    CONSTRAINT ck_motorista_status
        CHECK (status IN ('Ativo', 'Inativo', 'Férias', 'Afastado'))
);

COMMENT ON COLUMN logistica.motorista.cpf IS
    'Dado pessoal (LGPD): acesso restrito, nao expor em views/BI/logs. '
    'CHECK valida formato 000.000.000-00 E digitos verificadores.';
COMMENT ON COLUMN logistica.motorista.cnh IS
    'Dado pessoal (LGPD): acesso restrito, nao expor em views/BI/logs.';

-- ---------------------------------------------------------------------
-- 3. Clientes / centros de distribuicao
-- ---------------------------------------------------------------------
CREATE TABLE logistica.cliente (
    id_cliente    INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    razao_social  VARCHAR(150) NOT NULL,
    cnpj          VARCHAR(18) NOT NULL UNIQUE,
    cidade        VARCHAR(100) NOT NULL,
    estado        VARCHAR(2) NOT NULL,
    -- Segmento predominante do cliente (opcional; a viagem manda)
    codigo_segmento_principal VARCHAR(40)
        REFERENCES logistica.segmento (codigo_segmento) ON DELETE RESTRICT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_cliente_cnpj_valido
        CHECK (cnpj ~ '^[0-9]{2}\.[0-9]{3}\.[0-9]{3}/[0-9]{4}-[0-9]{2}$'
               AND logistica.valida_cnpj(cnpj)),
    CONSTRAINT ck_cliente_estado_uf
        CHECK (estado IN (
            'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA',
            'MT', 'MS', 'MG', 'PA', 'PB', 'PR', 'PE', 'PI', 'RJ', 'RN',
            'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO'
        ))
);

COMMENT ON COLUMN logistica.cliente.cnpj IS
    'Identificador da empresa: acesso restrito, nao expor sem necessidade. '
    'CHECK valida formato 00.000.000/0000-00 E digitos verificadores.';

-- ---------------------------------------------------------------------
-- 4. Viagens (operacao e execucao de SLA)
-- status_entrega e manual, mas o CHECK composto o amarra as datas:
--   'Em Trânsito' exige data_realizada NULL
--   'No Prazo'    exige data_realizada <= data_prevista
--   'Atrasado'    exige data_realizada >  data_prevista
-- Avaria/falta NAO e status: e a flag avaria_ou_falta + quantidades.
-- qtd_pedida/qtd_entregue sao opcionais (legado sem conferencia de
-- quantidade), mas quando presentes sustentam o OTIF "in-full" real.
-- ---------------------------------------------------------------------
CREATE TABLE logistica.viagem (
    id_viagem               INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    codigo_viagem           VARCHAR(30) NOT NULL UNIQUE,
    id_veiculo              INTEGER NOT NULL
        REFERENCES logistica.veiculo (id_veiculo) ON DELETE RESTRICT,
    id_motorista            INTEGER NOT NULL
        REFERENCES logistica.motorista (id_motorista) ON DELETE RESTRICT,
    id_cliente              INTEGER NOT NULL
        REFERENCES logistica.cliente (id_cliente) ON DELETE RESTRICT,
    -- Dimensao de segmento/operacao: os defaults mantem inserts
    -- antigos (sem segmento) validos como carga geral em lotacao.
    codigo_segmento         VARCHAR(40) NOT NULL DEFAULT 'carga_geral'
        REFERENCES logistica.segmento (codigo_segmento) ON DELETE RESTRICT,
    codigo_tipo_operacao    VARCHAR(30) NOT NULL DEFAULT 'lotacao'
        REFERENCES logistica.tipo_operacao (codigo_tipo_operacao)
        ON DELETE RESTRICT,
    -- Piso ANTT: tabela de contratacao (A/B/C/D), tipo de carga
    -- oficial (NULL = usa o mapeamento padrao do segmento) e retorno
    -- vazio obrigatorio com a distancia fixada em contrato.
    tabela_piso_antt        CHAR(1) NOT NULL DEFAULT 'A',
    tipo_carga_antt         VARCHAR(50),
    distancia_retorno_vazio_km NUMERIC(10, 2) NOT NULL DEFAULT 0,
    retorno_vazio_obrigatorio  BOOLEAN NOT NULL DEFAULT FALSE,
    peso_transportado_kg    NUMERIC(10, 2) NOT NULL,
    cubagem_transportada_m3 NUMERIC(10, 2) NOT NULL,
    -- Quantidade na unidade predominante do segmento (litros em
    -- granel liquido, unidades em cegonha/e-commerce, m3 em mudancas).
    quantidade_unidade      NUMERIC(14, 3),
    unidade_medida          VARCHAR(10),
    distancia_km            NUMERIC(10, 2) NOT NULL,
    valor_mercadoria        NUMERIC(14, 2),
    receita_frete           NUMERIC(14, 2),
    qtd_pedida              NUMERIC(12, 3),
    qtd_entregue            NUMERIC(12, 3),
    data_prevista           TIMESTAMPTZ NOT NULL,
    data_realizada          TIMESTAMPTZ,
    status_entrega          VARCHAR(20) NOT NULL DEFAULT 'Em Trânsito',
    avaria_ou_falta         BOOLEAN NOT NULL DEFAULT FALSE,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_viagem_tabela_piso_antt
        CHECK (tabela_piso_antt IN ('A', 'B', 'C', 'D')),
    CONSTRAINT ck_viagem_retorno_vazio
        CHECK (distancia_retorno_vazio_km >= 0
               AND (NOT retorno_vazio_obrigatorio
                    OR distancia_retorno_vazio_km > 0)),
    CONSTRAINT ck_viagem_peso
        CHECK (peso_transportado_kg >= 0),
    CONSTRAINT ck_viagem_cubagem
        CHECK (cubagem_transportada_m3 >= 0),
    CONSTRAINT ck_viagem_distancia
        CHECK (distancia_km > 0),
    CONSTRAINT ck_viagem_quantidade_unidade
        CHECK (quantidade_unidade IS NULL OR quantidade_unidade >= 0),
    CONSTRAINT ck_viagem_unidade_medida
        CHECK (unidade_medida IS NULL
               OR unidade_medida IN ('kg', 'm3', 'litros', 'unidades')),
    CONSTRAINT ck_viagem_valores
        CHECK ((valor_mercadoria IS NULL OR valor_mercadoria >= 0)
               AND (receita_frete IS NULL OR receita_frete >= 0)),
    CONSTRAINT ck_viagem_qtd_pedida
        CHECK (qtd_pedida IS NULL OR qtd_pedida > 0),
    CONSTRAINT ck_viagem_qtd_entregue
        CHECK (qtd_entregue IS NULL OR qtd_entregue >= 0),
    CONSTRAINT ck_viagem_qtd_entregue_lte_pedida
        CHECK (qtd_pedida IS NULL OR qtd_entregue IS NULL
               OR qtd_entregue <= qtd_pedida),
    CONSTRAINT ck_viagem_status
        CHECK (status_entrega IN ('Em Trânsito', 'No Prazo', 'Atrasado')),
    CONSTRAINT ck_viagem_status_datas CHECK (
        (status_entrega = 'Em Trânsito' AND data_realizada IS NULL)
        OR (status_entrega = 'No Prazo' AND data_realizada IS NOT NULL
            AND data_realizada <= data_prevista)
        OR (status_entrega = 'Atrasado' AND data_realizada IS NOT NULL
            AND data_realizada > data_prevista)
    )
);

-- ---------------------------------------------------------------------
-- 5. Custos operacionais da frota (um lancamento consolidado por viagem)
-- UNIQUE(id_viagem) impede duplicidade que inflaria custo/km nas views.
-- ---------------------------------------------------------------------
CREATE TABLE logistica.custo_frota (
    id_custo            INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    id_viagem           INTEGER NOT NULL UNIQUE
        REFERENCES logistica.viagem (id_viagem) ON DELETE RESTRICT,
    valor_combustivel   NUMERIC(12, 2) NOT NULL,
    valor_pedagio       NUMERIC(12, 2) NOT NULL,
    valor_manutencao    NUMERIC(12, 2) NOT NULL,
    custo_fixo_alocado  NUMERIC(12, 2) NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_custo_combustivel CHECK (valor_combustivel >= 0),
    CONSTRAINT ck_custo_pedagio     CHECK (valor_pedagio >= 0),
    CONSTRAINT ck_custo_manutencao  CHECK (valor_manutencao >= 0),
    CONSTRAINT ck_custo_fixo        CHECK (custo_fixo_alocado >= 0)
);

-- Indices das FKs e das consultas operacionais mais comuns
CREATE INDEX idx_viagem_veiculo    ON logistica.viagem (id_veiculo);
CREATE INDEX idx_viagem_motorista  ON logistica.viagem (id_motorista);
CREATE INDEX idx_viagem_cliente    ON logistica.viagem (id_cliente);
CREATE INDEX idx_viagem_status_prevista
    ON logistica.viagem (status_entrega, data_prevista);
CREATE INDEX idx_viagem_data_realizada
    ON logistica.viagem (data_realizada);
CREATE INDEX idx_viagem_segmento    ON logistica.viagem (codigo_segmento);
CREATE INDEX idx_viagem_operacao    ON logistica.viagem (codigo_tipo_operacao);
CREATE INDEX idx_veiculo_tipo       ON logistica.veiculo (codigo_tipo_veiculo);
-- custo_frota(id_viagem) ja tem indice pelo UNIQUE.
