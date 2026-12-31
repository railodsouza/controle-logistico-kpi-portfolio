# Sistema de Controle Logístico & Precificação (SCL)

[![CI](https://github.com/railodsouza/controle-logistico-kpi-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/railodsouza/controle-logistico-kpi-portfolio/actions/workflows/ci.yml)

![Painel de KPIs por segmento gerado das views sobre o seed fictício de 90 dias](docs/painel-kpis.svg)

Portfólio de **controladoria logística, governança de SLA e precificação de frete** para **todos os tipos e segmentos do transporte rodoviário**: modelo relacional auditável em PostgreSQL com dimensão de segmento parametrizável, automação de torre de controle em Apps Script, motor de precificação em Python orientado à margem e dashboard estático com simulador. Substitui planilhas operacionais descentralizadas por regras explícitas e testadas.

**Demonstração (dashboard + simulador):** https://railodsouza.github.io/controle-logistico-kpi-portfolio/
(Página estática em `docs/index.html`, pronta para GitHub Pages; se o link ainda não responder, ative em Settings > Pages > Deploy from a branch > `main` / `/docs`. Também funciona aberta como arquivo local.)

## Segmentos cobertos

Cada segmento é uma linha da tabela `logistica.segmento` (e de `SEGMENTOS` no Python) com unidade predominante, fator de cubagem, margem mínima, metas OTIF/OTD, tolerâncias de atraso e falta, alíquotas, tarifa mínima e coeficientes de referência do piso mínimo. Mudar o comportamento de um segmento é um `UPDATE`, não uma mudança de código.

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

No geral do seed: **OTIF 84,9%**, **OTD 88,0%**, load factor médio **73,7%**, margem média **14,4%** e receita de frete simulada de **R$ 1.487.852,33**. São dados fictícios gerados para demonstrar o cálculo, não resultados de uma operação real - inclusive os segmentos abaixo da meta, que é exatamente o tipo de desvio que a torre precisa enxergar.

Tipos de veículo parametrizáveis (`logistica.tipo_veiculo_ref`, com eixos e capacidades de peso, cubagem, litros e unidades): utilitário, van, VUC, truck, carreta, bitrem e rodotrem. Tipos de operação (`logistica.tipo_operacao`): lotação, fracionado, transferência, distribuição e coleta. O vínculo do veículo (frota própria, TAC/agregado, terceiro) é coluna própria, além dos segmentos de contratação.

## Arquitetura

1. **Camada de dados (`sql/`)** - PostgreSQL
   - Dimensões configuráveis `segmento`, `tipo_veiculo_ref` e `tipo_operacao`; tabelas `veiculo`, `motorista`, `cliente`, `viagem` e `custo_frota`, com FKs obrigatórias (`NOT NULL`, `ON DELETE RESTRICT`), `CHECK`s de domínio e índices nas FKs. A viagem carrega segmento, tipo de operação, quantidade na unidade predominante, valor da mercadoria e receita do frete.
   - `vw_kpi_viagens`: uma linha por viagem com OTD, OTIF (estritos e com a tolerância do segmento), load factor, custo total, custo/km, peso taxável pelo fator do segmento, margem realizada e posição contra o piso de referência.
   - `vw_kpi_resumo_periodo`: resumo mensal (mês da entrega) com OTIF%, OTD%, load factor médio, custo/km médio, receita, custo e margem.
   - `vw_kpi_segmento`, `vw_kpi_segmento_mes`, `vw_kpi_tipo_veiculo` e `vw_kpi_operacao`: KPIs agregados por segmento (contra as metas configuradas), por segmento e mês, por tipo de veículo e por tipo de operação.
2. **Automação operacional (`apps_script/`)** - Google Sheets + Apps Script
   - `onEdit`: ao baixar uma entrega, grava o timestamp de `data_realizada` uma única vez (nunca sobrescreve), inclusive em colagem de várias linhas.
   - `torreControlePreventiva`: varre viagens em trânsito com SLA vencido ou vencendo e alerta por e-mail, sem realertar a mesma viagem em 24 h.
3. **Precificação (`python/`)** - Python 3, só biblioteca padrão
   - Parâmetros por segmento (`segmento="granel_liquido"` etc.), quantidade taxável na unidade do segmento (toneladas, m³, litros ou unidades), frete-peso, ad valorem, GRIS, pedágio fechado ou **por eixo x praças** como repasse e imposto sobre a receita líquida.
   - Tarifa mínima do segmento e comparação com o **piso mínimo de referência configurável** (coeficientes documentados, ver abaixo).
   - Trava comercial por **margem mínima de contribuição do segmento** (ex.: 15% carga geral, 20% carga perigosa): abaixo disso o status é `BLOQUEADO`. Não é break-even - break-even seria margem de 0%.
4. **Dashboard (`docs/`)** - HTML/CSS/JS puro, sem dependência paga
   - `docs/index.html`: gráficos de OTIF/OTD por segmento contra a meta, resumo mensal, tabela completa de KPIs e simulador interativo de precificação com comparação ao piso configurável.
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
    tarifa_minima_por_unidade_km = 0.14,
    piso_coef_deslocamento_km_eixo = 0.92,  -- coeficiente de referencia
    piso_custo_carga_descarga = 340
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
    # coeficientes do piso podem ser atualizados por cotacao:
    piso_coef_deslocamento_km_eixo="0.98",
    piso_custo_carga_descarga=380,
)
print(resultado.status_comercial, resultado.status_piso,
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
│   └── precificacao_frete.py     # motor de precificacao (Decimal, segmentos)
└── tests/
    ├── test_precificacao.py      # testes historicos do motor
    └── test_segmentos.py         # segmento, unidades, pedagio/eixo, piso
```

## Regras de negócio e fórmulas

### KPIs de entrega (SQL)

| Indicador | Fórmula | Observação |
| :--- | :--- | :--- |
| **OTD** | entregas com `data_realizada <= data_prevista` / entregas realizadas | Viagem em trânsito tem flag `NULL` e sai do denominador: não é sucesso nem falha. |
| **OTIF** | entregas no prazo **e** sem avaria/falta **e** com `qtd_entregue = qtd_pedida` / entregas realizadas | O "in-full" é conferido por quantidade, não só pela flag. Sem quantidades lançadas (legado), vale a flag `avaria_ou_falta`. |
| **OTD/OTIF com tolerância** | idem, aceitando atraso até `tolerancia_atraso_horas` e falta até `tolerancia_falta_pct` do segmento | Ex.: granel sólido tolera 1% de quebra; carga perigosa, 0%. As flags estritas continuam existindo para auditoria. |
| **Load factor** | `GREATEST(peso/cap. peso, cubagem/cap. cubagem, quantidade/cap. da unidade) * 100` | Cada dimensão é comparada com a **sua** capacidade: tanque cheio em litros e cegonha cheia em veículos contam, mesmo com peso folgado. |
| **Custo/km** | `(combustível + pedágio + manutenção + custo fixo) / distância_km` | Sem lançamento de custo, o resultado é `NULL` (desconhecido), nunca zero. |
| **Margem realizada** | `(receita_frete - custo total) / receita_frete * 100` | `NULL` sem receita ou sem custo lançados. |
| **Piso de referência** | `distância x piso_coef_deslocamento_km_eixo x eixos + piso_custo_carga_descarga` | Coeficientes **configuráveis por segmento**; ver o aviso abaixo. |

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
- **Piso mínimo de referência**: `piso = distância x coeficiente por eixo-km x eixos + carga/descarga`, com coeficientes do segmento sobrescrevíveis por cotação. O resultado traz `piso_minimo_referencia`, `diferenca_para_piso`, `percentual_sobre_piso` e `status_piso` (`ACIMA_DO_PISO_REFERENCIA`, `ABAIXO_DO_PISO_REFERENCIA` ou `SEM_REFERENCIA` sem eixos). A estrutura é inspirada na fórmula do piso mínimo de frete, mas os coeficientes do repositório são **ilustrativos e configuráveis: não são a tabela oficial vigente da ANTT** e precisam ser atualizados pelo usuário conforme a resolução e a tabela do tipo de carga/eixos aplicáveis.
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
python3 -m unittest discover -s tests -v      # 53 testes do motor
```

### Dashboard

Abra `docs/index.html` no navegador ou ative o GitHub Pages (Settings > Pages > Deploy from a branch > `main` / `/docs`) para publicar em https://railodsouza.github.io/controle-logistico-kpi-portfolio/.

### Apps Script

1. Na planilha, crie a aba `Viagens` com os cabeçalhos na linha 1: `codigo_viagem`, `cliente`, `data_prevista`, `data_realizada`, `status_entrega`, `ultimo_alerta`. As colunas são localizadas pelo cabeçalho (aceita "Data Prevista" ou `data_prevista`), então a ordem pode mudar.
2. Cole `apps_script/torre_controle.gs` em Extensões > Apps Script e ajuste `CONFIG.emailTorre` e as janelas de alerta no topo do arquivo.
3. O `onEdit` funciona como gatilho simples, sem configuração. Para a torre preventiva, crie um acionador de tempo (ex.: diário) para `torreControlePreventiva`.

## CI

O CI está ativo no GitHub Actions: o workflow `.github/workflows/ci.yml` roda os testes Python, o exemplo executável e sobe um PostgreSQL de serviço para aplicar `sql/01` a `sql/03`, consultar as views e conferir as regras dos cenários de validação (em trânsito com flags `NULL`, VUC com load factor 100%, resumo de nov/2026 com OTD 75% e OTIF 50%) e a validação de CPF/CNPJ.

## Limitações e LGPD

- **Dados pessoais**: `motorista.cpf` e `motorista.cnh` são dados pessoais e `cliente.cnpj` identifica a empresa. O acesso deve ser restrito a quem opera a frota; as views analíticas não expõem CPF/CNPJ/CNH. Em produção, avalie mascaramento, criptografia em repouso, row-level security, registro de acesso e prazo de retenção. O seed usa apenas documentos fictícios, com dígitos verificadores válidos para passar nos CHECKs.
- Os `CHECK`s de CPF/CNPJ validam formato **e dígitos verificadores** (funções `logistica.valida_cpf`/`valida_cnpj`, módulo 11, rejeitando dígitos repetidos). Isso não comprova existência nem situação cadastral. Placa valida formato.
- Quantidades pedida/entregue são opcionais para não travar legado; sem elas, o OTIF depende só da flag de avaria/falta. Se há `qtd_pedida` e falta `qtd_entregue`, o OTIF é 0 (in-full não confirmado).
- `custo_frota` guarda um lançamento consolidado por viagem (`UNIQUE(id_viagem)`); rateios por trecho ou por nota exigiriam outra tabela. Uma viagem tem um segmento e um tipo de operação: cargas mistas de segmentos diferentes pediriam itens de viagem.
- Parâmetros de segmento, tarifas mínimas e coeficientes de piso do seed são **ilustrativos**: não substituem tabela comercial, apólice, cálculo tributário do regime real nem a tabela oficial vigente do piso mínimo de frete da ANTT. Atualize os coeficientes antes de usar para decidir preço.
- A operação simulada do seed é gerada por regras simples (probabilidades de atraso/avaria e margens por segmento): serve para demonstrar as views e o dashboard, não para inferir desempenho de mercado.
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
indicador, pedágio por eixo e comparação com um piso mínimo de
referência configurável; e dashboard estático para enxergar o desvio
por segmento contra a meta.

**Resultado.** Um recorte executável e testado dessas regras: schema,
seed de 90 dias simulados em 12 segmentos e views rodam de ponta a
ponta no CI, com 53 testes do motor de precificação. Os dados do
repositório são fictícios e servem para demonstrar o cálculo, não são
resultados de uma operação real. O painel no topo e o dashboard mostram
a saída real das views sobre esse seed.

## Licença

MIT. Veja o arquivo [LICENSE](LICENSE).
