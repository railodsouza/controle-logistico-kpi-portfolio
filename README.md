# Sistema de Controle Logístico & Precificação (SCL)

[![CI](https://github.com/railodsouza/controle-logistico-kpi-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/railodsouza/controle-logistico-kpi-portfolio/actions/workflows/ci.yml)

![Painel de KPIs por segmento gerado das views sobre o seed fictício de 90 dias](docs/painel-kpis.svg)

Portfólio de **controladoria logística, governança de SLA e precificação de frete** para **todos os tipos e segmentos do transporte rodoviário**: modelo relacional auditável em PostgreSQL com dimensão de segmento parametrizável, automação de torre de controle em Apps Script, motor de precificação em Python orientado à margem e dashboard estático com simulador. Substitui planilhas operacionais descentralizadas por regras explícitas e testadas.

**Demonstração (dashboard + simulador):** https://railodsouza.github.io/controle-logistico-kpi-portfolio/
(Página estática em `docs/index.html`, publicada no GitHub Pages e também funcional aberta como arquivo local.)

Abas do dashboard, cada uma com endereço próprio:

- [Visão geral](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#visao-geral) - KPIs do período, comparativo mês atual contra mês anterior com semáforo e resumo mensal
- [Por segmento](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#segmentos) - OTIF/OTD contra a meta, comparativo por segmento (mês contra mês e realizado contra meta, em pp) e tabela dos 12 segmentos
- [Simulador de operação](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#simulador) - cotação completa em um clique (origem, destino, pedágio, piso ANTT, ICMS, total e margem) com exportação em CSV e impressão/PDF
- [Tabela ANTT](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#tabela-antt) - coeficientes vigentes, fonte, vigência e mapeamento de segmentos
- [Metodologia](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#metodologia) - fórmulas, premissas e limites

## Segmentos cobertos

Cada segmento é uma linha da tabela `logistica.segmento` (e de `SEGMENTOS` no Python) com unidade predominante, fator de cubagem, margem mínima, metas OTIF/OTD, tolerâncias de atraso e falta, alíquotas e tarifa mínima. O piso mínimo usa coeficientes oficiais versionados da ANTT e um mapeamento segmento -> tipo de carga oficial. Mudar parâmetros comerciais de um segmento é um `UPDATE`, não uma mudança de código.

Matriz com os números reais do seed fictício (90 dias simulados, ago-out/2026, mais os cenários de validação de nov/2026; 455 viagens, 450 entregues):

| Segmento | Unidade | Viagens | OTIF % | Meta OTIF % | OTD % | Margem média % |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Carga geral | kg | 71 | 87,14 | 92 | 91,43 | 14,69 |
| Carga fracionada | kg | 55 | 72,73 | 90 | 76,36 | 16,23 |
| E-commerce / last mile | unidades | 51 | 84,31 | 94 | 88,24 | 12,63 |
| Granel líquido / combustíveis | litros | 49 | 89,80 | 95 | 89,80 | 13,23 |
| Carga refrigerada | kg | 48 | 83,33 | 93 | 83,33 | 17,13 |
| Carga perigosa | kg | 39 | 92,31 | 95 | 94,87 | 18,39 |
| Granel sólido | kg | 30 | 89,66 | 94 | 93,10 | 10,50 |
| Frota própria | kg | 27 | 88,89 | 93 | 88,89 | 8,10 |
| TAC / agregado | kg | 25 | 87,50 | 92 | 95,83 | 10,17 |
| Contêiner | unidades | 24 | 86,36 | 90 | 90,91 | 14,84 |
| Veículos / cegonha | unidades | 19 | 84,21 | 92 | 89,47 | 15,22 |
| Mudanças | m3 | 17 | 70,59 | 90 | 76,47 | 19,50 |

No geral do seed: **OTIF 84,9%**, **OTD 88,0%**, load factor médio **73,7%**, margem média **14,4%** e receita de frete simulada de **R$ 2.204.485,74**. São dados fictícios gerados para demonstrar o cálculo, não resultados de uma operação real - inclusive os segmentos abaixo da meta, que é exatamente o tipo de desvio que a torre precisa enxergar.

Tipos de veículo parametrizáveis (`logistica.tipo_veiculo_ref`, com eixos e capacidades de peso, cubagem, litros e unidades): utilitário, van, VUC, truck, carreta, bitrem e rodotrem. Tipos de operação (`logistica.tipo_operacao`): lotação, fracionado, transferência, distribuição e coleta. O vínculo do veículo (frota própria, TAC/agregado, terceiro) é coluna própria, além dos segmentos de contratação.

## Arquitetura

1. **Camada de dados (`sql/`)** - PostgreSQL
   - Dimensões configuráveis `segmento`, `tipo_veiculo_ref` e `tipo_operacao`; tabelas `veiculo`, `motorista`, `cliente`, `viagem` e `custo_frota`, com FKs obrigatórias (`NOT NULL`, `ON DELETE RESTRICT`), `CHECK`s de domínio e índices nas FKs. A viagem carrega segmento, tipo de operação, quantidade na unidade predominante, valor da mercadoria, receita do frete e os campos do piso ANTT (tabela A/B/C/D, tipo de carga opcional e retorno vazio). Os coeficientes oficiais ficam versionados em `piso_antt_versao` e `piso_antt_coeficiente`; o mapeamento padrão fica em `segmento_piso_antt`.
   - `vw_kpi_viagens`: uma linha por viagem com OTD, OTIF (estritos e com a tolerância do segmento), load factor, custo total, custo/km, peso taxável pelo fator do segmento, margem realizada e posição contra o piso mínimo oficial da ANTT, com CCD, CC, versão, diferença em reais, percentual e status.
   - `vw_kpi_resumo_periodo`: resumo mensal (mês da entrega) com OTIF%, OTD%, load factor médio, custo/km médio, receita, custo e margem.
   - `vw_kpi_segmento`, `vw_kpi_segmento_mes`, `vw_kpi_tipo_veiculo` e `vw_kpi_operacao`: KPIs agregados por segmento (contra as metas configuradas), por segmento e mês, por tipo de veículo e por tipo de operação.
2. **Automação operacional (`apps_script/`)** - Google Sheets + Apps Script
   - `onEdit`: ao baixar uma entrega, grava o timestamp de `data_realizada` uma única vez (nunca sobrescreve), inclusive em colagem de várias linhas.
   - `torreControlePreventiva`: varre viagens em trânsito com SLA vencido ou vencendo e alerta por e-mail, sem realertar a mesma viagem em 24 h.
3. **Precificação (`python/`)** - Python 3, só biblioteca padrão
   - Parâmetros por segmento (`segmento="granel_liquido"` etc.), quantidade taxável na unidade do segmento (toneladas, m³, litros ou unidades), frete-peso, ad valorem, GRIS, pedágio fechado ou **por eixo x praças** como repasse e imposto sobre a receita líquida.
   - Tarifa mínima do segmento e comparação com o **piso mínimo oficial da ANTT** (`python/piso_antt.py`, coeficientes versionados da Resolução ANTT nº 6.097/2026; ver abaixo).
   - Trava comercial por **margem mínima de contribuição do segmento** (ex.: 15% carga geral, 20% carga perigosa): abaixo disso o status é `BLOQUEADO`. Não é break-even - break-even seria margem de 0%.
4. **Dashboard (`docs/`)** - HTML/CSS/JS puro, sem dependência paga
   - `docs/index.html`: dashboard em abas acessíveis com endereço próprio por hash - visão geral (KPIs do período, comparativo do mês atual contra o mês anterior com variação em pontos percentuais e semáforo, e resumo mensal), por segmento (gráficos de OTIF/OTD contra a meta, tabela completa de KPIs dos 12 segmentos e comparativo por segmento mês contra mês e realizado contra a meta), simulador de operação com **cotação completa em um clique** (origem, destino, UFs, segmento, eixos e carga fecham distância, pedágio com modo declarado, piso mínimo oficial da ANTT vigente, vale-pedágio, frete, ICMS, total ao cliente e margem; folha da cotação exportável em CSV e imprimível em PDF pelo navegador), tabela ANTT (coeficientes vigentes, fonte, vigência e mapeamento de segmentos) e metodologia (fórmulas, regras do semáforo, premissas e limites).
   - Dados embutidos em JSON gerado das views (`scripts/exportar_kpis_json.py`, também em `docs/dados.json`); `docs/painel-kpis.svg` é o painel resumido acima.

```mermaid
erDiagram
    segmento ||--o{ viagem : "parametriza metas e tolerancias"
    segmento ||--o{ cliente : "segmento principal"
    tipo_veiculo_ref ||--o{ veiculo : "eixos e capacidades"
    tipo_operacao ||--o{ viagem : "lotacao, fracionado, ..."
    veiculo ||--o{ viagem : "executa"
    motorista ||--o{ viagem : "conduz"
    cliente ||--o{ viagem : "contrata"
    viagem ||--o| custo_frota : "custo consolidado"
    viagem ||--o{ vw_kpi_viagens : "alimenta"
    segmento ||--o{ vw_kpi_segmento : "meta vs realizado"
```

## Como configurar os parâmetros de um segmento

No SQL, ajuste a linha do segmento (vale para as views na hora):

```sql
UPDATE logistica.segmento
SET meta_otif_pct = 94,
    tolerancia_atraso_horas = 3,
    margem_minima_pct = 16,
    tarifa_minima_por_unidade_km = 0.14
WHERE codigo_segmento = 'carga_geral';

-- O tipo de carga oficial padrao do segmento fica em outra tabela:
UPDATE logistica.segmento_piso_antt
SET tipo_carga = 'carga_geral'
WHERE codigo_segmento = 'carga_geral';
```

No Python, passe o segmento e sobrescreva o que precisar por cotação:

```python
from precificacao_frete import PrecificacaoFreteRodoviario

motor = PrecificacaoFreteRodoviario(
    distancia_km=520, peso_real_kg=25200, cubagem_m3=30,
    quantidade=30000,                 # litros (unidade do segmento)
    valor_mercadoria=150000, custo_fixo_viagem=1600,
    custo_variavel_km="4.60",
    segmento="granel_liquido", eixos=6,
)
resultado = motor.calcular_preco_sugerido(
    tarifa_por_unidade_km="0.00042",  # R$/litro-km
    pedagio_por_eixo="25", pracas_pedagio=4,
    # Piso oficial: tabela A e tipo padrao do segmento
    # (perigosa_granel_liquido). Sobrescreva quando a operacao pedir:
    tabela_piso_antt="A",
    # tipo_carga_antt="granel_liquido",  # se nao for perigoso
)
print(resultado.status_comercial, resultado.status_piso,
      resultado.piso_minimo_antt, resultado.diferenca_para_piso,
      resultado.percentual_sobre_piso)
```

## Estrutura

```text
controle-logistico-kpi-portfolio/
├── README.md
├── LICENSE
├── requirements.txt              # sem dependencias externas
├── .github/workflows/ci.yml      # testes + PostgreSQL (sql 01-03 e views)
├── sql/
│   ├── 01_schema_ddl.sql         # dimensoes, tabelas, CHECKs, FKs, indices
│   ├── 02_seed_dados.sql         # GERADO: dimensoes + 90 dias simulados
│   └── 03_views_analiticas.sql   # KPIs por viagem, mes, segmento, veiculo, operacao
├── scripts/
│   ├── gerar_seed.py             # gera o seed (semente fixa, reprodutivel)
│   └── exportar_kpis_json.py     # views -> docs/dados.json + JSON no dashboard
├── docs/
│   ├── index.html                # dashboard + simulador (GitHub Pages)
│   ├── dados.json                # KPIs exportados das views
│   └── painel-kpis.svg           # painel resumido do README
├── apps_script/
│   └── torre_controle.gs         # onEdit + torre de controle preventiva
├── python/
│   ├── piso_antt.py              # coeficientes oficiais ANTT versionados
│   ├── precificacao_frete.py     # motor de precificacao (Decimal, segmentos)
│   ├── pedagio.py                # provedores: manual, proxy e Simples API
│   ├── operacao.py               # conta fechada: pedagio, piso, ICMS, total
│   └── comparativo.py            # periodo/meta: variacao em pp e semaforo
└── tests/
    ├── test_precificacao.py      # testes historicos do motor
    ├── test_segmentos.py         # segmento, unidades, pedagio/eixo, piso
    ├── test_piso_antt.py         # tabelas oficiais, retorno vazio, lacunas
    ├── test_pedagio_operacao.py  # pedagio, ICMS e operacao completa
    └── test_comparativo.py       # semaforo, pp e comparativo do seed
```

## Regras de negócio e fórmulas

### Piso mínimo oficial da ANTT

Os coeficientes vigentes neste projeto são os do **Anexo II da Resolução ANTT nº 5.867/2020**, com redação da **Resolução ANTT nº 6.097, de 30/12/2026** (DOU de 31/12/2026, edição 246, seção 1, página 437), adotada aqui em 31/12/2026 por decisão do mantenedor. A vigência legal é após 3 dias úteis da publicação (a ANTT anunciou 06/01/2027; confirme na calculadora oficial). Fonte oficial: [DOU - Resolução ANTT nº 6.097/2026](https://www.in.gov.br/web/dou/-/resolucao-antt-n-6.097-de-30-de-dezembro-de-2026-753676838). A versão anterior, **Portaria SUROC nº 22/2026** (vigência 30/09/2026 a 05/01/2027), fica preservada para cálculo histórico com `versao="SUROC-22-2026"` no Python e nas tabelas versionadas do SQL. A cobertura transcrita de cada versão é completa: **tabelas A, B, C e D x 12 tipos de carga x eixos 2, 3, 4, 5, 6, 7 e 9**, com **272 combinações com coeficiente** e 64 células em branco no ato. Célula em branco significa combinação não utilizada para aquele tipo de carga: o código e o SQL retornam explicitamente sem coeficiente, nunca um piso interpolado ou inventado.

Fórmula oficial: `piso = distância_km x CCD + CC`. Quando o retorno vazio é obrigatório, soma-se `0,92 x distância_retorno_km x CCD`. **Pedágio não integra o piso** e entra por fora, como repasse; lucro, tributos, taxas, administração e movimentações complementares também ficam fora. As tabelas são: **A** composição veicular ou caminhão simples; **B** apenas unidade de tração; **C** A em operação de alto desempenho; **D** B em alto desempenho. Eixos são os da composição, suspensos ou não; número de eixos sem coluna usa a coluna imediatamente inferior ou, se não houver, a superior.

Mapeamento padrão dos 12 segmentos do projeto para o tipo de carga oficial:

| Segmento do projeto | Tipo de carga oficial padrão | Observação |
| :--- | :--- | :--- |
| Carga geral | `carga_geral` | Correspondência direta, em carga lotação. |
| Carga fracionada | - | Sem piso automático: a PNPM-TRC vale para carga lotação. |
| Granel sólido | `granel_solido` | Se perigoso, usar `perigosa_granel_solido`. |
| Granel líquido / combustíveis | `perigosa_granel_liquido` | Padrão de combustíveis/perigoso; líquido não perigoso deve usar `granel_liquido`. |
| Carga refrigerada | `frigorificada_ou_aquecida` | Se perigosa, usar `perigosa_frigorificada_ou_aquecida`. |
| Contêiner | `conteinerizada` | Retorno vazio obrigatório no transporte de contêineres. |
| Carga perigosa | `perigosa_carga_geral` | Ajustar o subtipo conforme a apresentação da carga. |
| Veículos / cegonha | `neogranel` | Veículos em lote homogêneo, sem acondicionamento específico. |
| Mudanças | `carga_geral` | Bens acondicionados e contados em lotação exclusiva. |
| E-commerce / last mile | - | Sem piso automático: em regra fracionado/urbano, fora da carga lotação. |
| Frota própria | - | A PNPM-TRC não se aplica ao transporte de carga própria. |
| TAC / agregado | - | Contratos de TAC-agregado são excluídos; TAC independente em lotação deve informar o tipo de carga da operação. |

Nos segmentos sem piso automático, o cálculo só acontece se o usuário informar `tipo_carga_antt` explicitamente, assumindo que a operação concreta é lotação remunerada enquadrada na norma. Para atualizar na próxima portaria, substitua os coeficientes e metadados em `python/piso_antt.py`, rode `scripts/gerar_seed.py` para o SQL acompanhar e exporte o dashboard. **Confira a [calculadora oficial da ANTT](https://calculadorafrete.antt.gov.br/) antes de contratar: os coeficientes mudam por portaria.**

### KPIs de entrega (SQL)

| Indicador | Fórmula | Observação |
| :--- | :--- | :--- |
| **OTD** | entregas com `data_realizada <= data_prevista` / entregas realizadas | Viagem em trânsito tem flag `NULL` e sai do denominador: não é sucesso nem falha. |
| **OTIF** | entregas no prazo **e** sem avaria/falta **e** com `qtd_entregue = qtd_pedida` / entregas realizadas | O "in-full" é conferido por quantidade, não só pela flag. Sem quantidades lançadas (legado), vale a flag `avaria_ou_falta`. |
| **OTD/OTIF com tolerância** | idem, aceitando atraso até `tolerancia_atraso_horas` e falta até `tolerancia_falta_pct` do segmento | Ex.: granel sólido tolera 1% de quebra; carga perigosa, 0%. As flags estritas continuam existindo para auditoria. |
| **Load factor** | `GREATEST(peso/cap. peso, cubagem/cap. cubagem, quantidade/cap. da unidade) * 100` | Cada dimensão é comparada com a **sua** capacidade: tanque cheio em litros e cegonha cheia em veículos contam, mesmo com peso folgado. |
| **Custo/km** | `(combustível + pedágio + manutenção + custo fixo) / distância_km` | Sem lançamento de custo, o resultado é `NULL` (desconhecido), nunca zero. |
| **Margem realizada** | `(receita_frete - custo total) / receita_frete * 100` | `NULL` sem receita ou sem custo lançados. |
| **Piso mínimo ANTT** | `distância x CCD + CC` (+ `0,92 x distância de retorno x CCD` se o retorno vazio for obrigatório) | Coeficientes **oficiais** por tabela A/B/C/D, tipo de carga e eixos; pedágio fora do piso. Combinação sem coeficiente retorna `SEM_COEFICIENTE_OFICIAL`, sem valor inventado. |

O `status_entrega` é manual, mas um `CHECK` composto o amarra às datas: `Em Trânsito` exige `data_realizada` nula, `No Prazo` exige entrega até o prazo e `Atrasado` exige entrega depois do prazo. A view ainda expõe `status_conferido`, derivado das datas, para auditoria. Avaria/falta não é status: é a flag `avaria_ou_falta` mais as quantidades pedida/entregue (`qtd_entregue <= qtd_pedida`), na unidade predominante do segmento.

O seed tem duas partes declaradas: os **5 cenários de validação** históricos (nov/2026: no prazo completa, atrasada, VUC cheio em volume com load factor 100%, no prazo com avaria e entrega parcial, e uma em trânsito; resumo de nov/2026 com 4 entregues, **OTD 75%** e **OTIF 50%**) e **90 dias de operação simulada** (01/08 a 29/10/2026, 450 viagens em todos os segmentos), gerados por `scripts/gerar_seed.py` com semente fixa - rode o script e o `sql/02_seed_dados.sql` sai idêntico.

### Precificação (Python)

- **Quantidade taxável** na unidade do segmento: kg vira toneladas taxáveis (`max(peso real, cubagem x fator de cubagem do segmento) / 1000`); m³ usa a maior entre cubagem, peso convertido pelo fator e quantidade; litros usa a quantidade ou `cubagem x 1.000`; unidades usa a quantidade (contêineres, veículos, pacotes).
- **Receita líquida de repasses** = frete-peso + ad valorem + GRIS. O **pedágio é repasse**: entra na receita bruta e no custo total pelo mesmo valor e se cancela no lucro. Pode ser informado fechado ou por eixo (`pedagio_por_eixo x eixos x pracas_pedagio`).
- **Margem** = `lucro / receita líquida de repasses * 100`. Como o pedágio fica fora do denominador, pedágio maior não dilui a margem percentual.
- **Imposto** = `aliquota_imposto * receita líquida de repasses` (parâmetro, padrão 0; a alíquota efetiva varia por regime e UF).
- **Lucro bruto** = receita bruta - custo operacional total - imposto.
- **Status**: `APROVADO` se margem >= margem mínima do segmento (borda incluída), senão `BLOQUEADO`. A decisão usa a margem sem arredondamento. Sem `segmento=`, vale o comportamento histórico (carga geral, margem de 15%, sem tarifa mínima imposta).
- **Tarifa mínima**: a do segmento é aplicada automaticamente quando o segmento é informado (na unidade dele: R$/ton-km, R$/m³-km, R$/litro-km ou R$/unidade-km); `tarifa_minima_por_unidade_km` sobrescreve por cotação.
- **Piso mínimo oficial da ANTT**: `piso = distância x CCD + CC`, mais retorno vazio obrigatório quando aplicável, com coeficientes da Resolução ANTT nº 6.097/2026 por tabela A/B/C/D, tipo de carga e eixos. A comparação usa a receita líquida de repasses, sem pedágio. O resultado traz `piso_minimo_antt`, `diferenca_para_piso` em reais, `percentual_sobre_piso`, `status_piso` (`ACIMA_DO_PISO_ANTT`, `ABAIXO_DO_PISO_ANTT`, `SEM_PISO_ANTT_APLICAVEL`, `SEM_COEFICIENTE_OFICIAL` ou `SEM_EIXOS_PARA_PISO`), tabela, tipo de carga, eixos da tabela, CCD, CC, valor do retorno vazio e versão dos coeficientes.
- Dinheiro é sempre `Decimal`; entradas `float`/`str`/`int` são convertidas via `str` e validadas (distância e tarifa > 0, pesos/valores/custos/pedágio >= 0 com quantidade taxável > 0, eixos entre 1 e 12, alíquota de imposto entre 0 e < 1, segmento e unidade conhecidos).

## Como rodar

### SQL (PostgreSQL 13+)

Em um banco limpo, nesta ordem:

```bash
psql -v ON_ERROR_STOP=1 -d scl -f sql/01_schema_ddl.sql
psql -v ON_ERROR_STOP=1 -d scl -f sql/02_seed_dados.sql
psql -v ON_ERROR_STOP=1 -d scl -f sql/03_views_analiticas.sql

psql -d scl -c "SELECT codigo_segmento, viagens, otif_percentual,
                       meta_otif_pct, otd_percentual, margem_media_pct
                FROM logistica.vw_kpi_segmento ORDER BY viagens DESC;"
psql -d scl -c "SELECT * FROM logistica.vw_kpi_resumo_periodo ORDER BY mes;"
```

Para regenerar o seed simulado (determinístico) e atualizar o dashboard a partir das views:

```bash
python3 scripts/gerar_seed.py
DATABASE_URL=postgresql://usuario:senha@localhost:5432/scl \
  python3 scripts/exportar_kpis_json.py
```

### Python e testes

```bash
python3 python/precificacao_frete.py          # exemplo executavel (APROVADO)
python3 -m unittest discover -s tests -v      # 93 testes (motor, piso ANTT, pedagio/ICMS, comparativo)
```

### Dashboard

Abra `docs/index.html` no navegador ou acesse o dashboard publicado em https://railodsouza.github.io/controle-logistico-kpi-portfolio/. Cada aba tem link direto: [#visao-geral](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#visao-geral), [#segmentos](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#segmentos), [#simulador](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#simulador), [#tabela-antt](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#tabela-antt) e [#metodologia](https://railodsouza.github.io/controle-logistico-kpi-portfolio/#metodologia).

### Apps Script

1. Na planilha, crie a aba `Viagens` com os cabeçalhos na linha 1: `codigo_viagem`, `cliente`, `data_prevista`, `data_realizada`, `status_entrega`, `ultimo_alerta`. As colunas são localizadas pelo cabeçalho (aceita "Data Prevista" ou `data_prevista`), então a ordem pode mudar.
2. Cole `apps_script/torre_controle.gs` em Extensões > Apps Script e ajuste `CONFIG.emailTorre` e as janelas de alerta no topo do arquivo.
3. O `onEdit` funciona como gatilho simples, sem configuração. Para a torre preventiva, crie um acionador de tempo (ex.: diário) para `torreControlePreventiva`.

## CI

O CI está ativo no GitHub Actions: o workflow `.github/workflows/ci.yml` roda os testes Python, o exemplo executável e sobe um PostgreSQL de serviço para aplicar `sql/01` a `sql/03`, consultar as views e conferir as regras dos cenários de validação (em trânsito com flags `NULL`, VUC com load factor 100%, resumo de nov/2026 com OTD 75% e OTIF 50%) e a validação de CPF/CNPJ.

## Pedágio online por origem e destino, frete e ICMS

`python/pedagio.py` traz o adaptador de provedores com interface única
(origem, destino, eixos, data -> distância, praças/pórticos e total):
**Simples API** com chave em variável de ambiente `SIMPLES_API_KEY`
(pedágio por coordenadas, eixos 2 a 9, free flow, em torno de
R$ 0,10 por rota no avulso), **proxy corporativo configurável** para
contratos como o da TNS QualP (qualp.com.br, API paga para empresas,
sem preço público) via `PEDAGIO_PROXY_URL`, e **modo manual** por
praças como fallback sem chave. CalcularPedagio e Extratta seguem o
mesmo padrão de chave/plano e entram pelo proxy. Avaliação completa
e exemplo de proxy mínimo em [docs/proxy-pedagio.md](docs/proxy-pedagio.md).

O dashboard é estático e não guarda chave. Na aba Simulador, o botão
**Cotar agora** fecha a cotação completa em um clique a partir de
origem, destino, UFs, segmento, eixos e carga: com a URL do seu proxy
configurada, busca distância e praças nele (modo proxy); sem proxy,
usa o modo manual estruturado - praças detalhadas linha a linha
(`Nome; tarifa` ou `Nome; tarifa/eixo`) quando informadas, senão
pedágio por eixo x praças. O modo usado fica declarado na tela e na
folha da cotação; se o proxy falhar, a cotação fecha no manual e a
folha registra a falha. A folha fechada exporta em **CSV** (ponto e
vírgula, decimal com vírgula, abre no Excel em português) e imprime
em **PDF** pelo navegador com folha de impressão própria. Alterar um
campo depois de cotar invalida a exportação até cotar de novo.

## Comparativo de período e meta

A visão geral compara o **mês atual contra o mês anterior** (OTIF,
OTD, load factor, margem, custo/km, receita e entregues) e a aba por
segmento compara cada segmento mês contra mês e o **realizado contra
a meta**, tudo calculado dos dados existentes das views
(`vw_kpi_resumo_periodo`, `vw_kpi_segmento_mes` e `vw_kpi_segmento`)
sobre o seed fictício declarado, sem número inventado. Regras
(testadas em `python/comparativo.py` e refletidas no dashboard):

- **Mês comparável** tem pelo menos 30 viagens entregues. O mês
  atual é o último mês comparável e o anterior é o comparável
  imediatamente antes dele. No seed, nov/2026 tem só os 4 cenários de
  validação e fica fora: o comparativo é **out/2026 contra
  set/2026** (OTIF +2,82 pp, OTD -0,32 pp, margem -0,68 pp).
- **Variação em pontos percentuais (pp)** = atual - anterior, para
  indicador já em percentual. Receita varia em % e custo/km em
  R$/km, rotulados como tais.
- **Semáforo contra a meta** (realizado - meta, em pp): verde na
  meta ou acima, amarelo até 5 pp abaixo, vermelho mais de 5 pp
  abaixo.
- **Semáforo de variação**: verde se melhorou ou manteve, amarelo se
  a queda foi de até 2 pp, vermelho se caiu mais. Custo/km
  (menor-melhor), receita e entregues não têm faixa amarela.

`python/operacao.py` fecha a conta: distância, piso ANTT, pedágio
detalhado, vale-pedágio, frete, **ICMS parametrizável** (interna x
interestadual por UF, crédito presumido opcional, gross-up quando o
preço é líquido), total ao cliente e margem sobre a receita líquida
de repasses. As alíquotas são parâmetros com exemplos documentados,
não tabela oficial: regime do transportador e do tomador mudam a
conta e isto não é orientação fiscal.

## Limitações e LGPD

- **Dados pessoais**: `motorista.cpf` e `motorista.cnh` são dados pessoais e `cliente.cnpj` identifica a empresa. O acesso deve ser restrito a quem opera a frota; as views analíticas não expõem CPF/CNPJ/CNH. Em produção, avalie mascaramento, criptografia em repouso, row-level security, registro de acesso e prazo de retenção. O seed usa apenas documentos fictícios, com dígitos verificadores válidos para passar nos CHECKs.
- Os `CHECK`s de CPF/CNPJ validam formato **e dígitos verificadores** (funções `logistica.valida_cpf`/`valida_cnpj`, módulo 11, rejeitando dígitos repetidos). Isso não comprova existência nem situação cadastral. Placa valida formato.
- Quantidades pedida/entregue são opcionais para não travar legado; sem elas, o OTIF depende só da flag de avaria/falta. Se há `qtd_pedida` e falta `qtd_entregue`, o OTIF é 0 (in-full não confirmado).
- `custo_frota` guarda um lançamento consolidado por viagem (`UNIQUE(id_viagem)`); rateios por trecho ou por nota exigiriam outra tabela. Uma viagem tem um segmento e um tipo de operação: cargas mistas de segmentos diferentes pediriam itens de viagem.
- Parâmetros comerciais de segmento e tarifas mínimas do seed são **ilustrativos** e não substituem tabela comercial, apólice nem cálculo tributário do regime real. Já os coeficientes do piso são os oficiais da Resolução ANTT nº 6.097/2026, vigente neste projeto, com a SUROC nº 22/2026 preservada como versão anterior; como eles mudam por portaria, confira a calculadora oficial da ANTT antes de contratar e atualize a versão quando uma nova tabela entrar em vigor. O enquadramento concreto da operação (lotação, tipo de carga, tabela A/B/C/D e retorno vazio obrigatório) continua sendo responsabilidade de quem contrata.
- A operação simulada do seed é gerada por regras simples (probabilidades de atraso/avaria e margens por segmento): serve para demonstrar as views e o dashboard, não para inferir desempenho de mercado. Nos segmentos com piso aplicável, receita e custo simulados são ancorados no piso oficial vigente, com uma minoria de viagens abaixo de propósito para demonstrar o KPI de conformidade. Como parte do seed é anterior a 30/09/2026, a versão vigente funciona como régua de demonstração de todas as viagens simuladas, sem conclusão jurídica retroativa.
- No Apps Script, o timestamp de baixa é o momento da edição na planilha, não um comprovante de entrega assinado; para auditoria forte, combine com canhoto/CT-e.

## Estudo de caso

**Problema.** Torre de controle operada em planilhas descentralizadas gera
três cegueiras: ninguém sabe o OTIF real, o custo por km de cada viagem só
aparece no fechamento e a precificação do frete é feita sem margem mínima
explícita. Na minha experiência como supervisor de torre de controle
multirregional (cerca de 120 veículos, 14 bases, 35.000 m³/mês), com
auditoria de fretes e SLA de transportadoras, essas três perguntas eram
recorrentes e as respostas dependiam de quem montava a planilha. E cada
segmento mede diferente: combustível se mede em litros, cegonha em
veículos, mudança em m³, last mile em pacotes - uma planilha única com
uma regra única distorce todos.

**Decisão.** Substituir a planilha por regras explícitas e testadas:
modelo relacional auditável em PostgreSQL com OTIF/OTD, load factor e
custo/km em views, parametrizado por segmento (unidade, metas,
tolerâncias); baixa de entrega com timestamp na torre em Apps Script;
motor de precificação em Python orientado à margem, com margem calculada
sobre a receita líquida de repasses para o pedágio não diluir o
indicador, pedágio por eixo fora do piso e comparação com o piso
mínimo oficial da ANTT; e dashboard estático para enxergar o desvio
por segmento contra a meta.

**Resultado.** Um recorte executável e testado dessas regras: schema,
seed de 90 dias simulados em 12 segmentos e views rodam de ponta a
ponta no CI, com 93 testes do motor de precificação, do piso oficial da ANTT, do pedágio/ICMS e do comparativo de período e meta. Os dados do
repositório são fictícios e servem para demonstrar o cálculo, não são
resultados de uma operação real. O painel no topo e o dashboard mostram
a saída real das views sobre esse seed.

## Licença

MIT. Veja o arquivo [LICENSE](LICENSE).
