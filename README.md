# Sistema de Controle Logístico & Precificação (SCL)

[![CI](https://github.com/railodsouza/controle-logistico-kpi-portfolio/actions/workflows/ci.yml/badge.svg)](https://github.com/railodsouza/controle-logistico-kpi-portfolio/actions/workflows/ci.yml)

![Painel de KPIs da torre de controle gerado das views sobre o seed de exemplo](docs/painel-kpis.svg)

Portfólio de **controladoria logística, governança de SLA e precificação de frete**: modelo relacional auditável em PostgreSQL, automação de torre de controle em Apps Script e motor de precificação em Python orientado à margem. Substitui planilhas operacionais descentralizadas por regras explícitas e testadas.

## Arquitetura

1. **Camada de dados (`sql/`)** - PostgreSQL
   - Tabelas `veiculo`, `motorista`, `cliente`, `viagem` e `custo_frota`, com FKs obrigatórias (`NOT NULL`, `ON DELETE RESTRICT`), `CHECK`s de domínio e índices nas FKs.
   - `vw_kpi_viagens`: uma linha por viagem com OTD, OTIF, load factor, custo total e custo/km.
   - `vw_kpi_resumo_periodo`: resumo mensal (mês da entrega) com OTIF%, OTD%, load factor médio e custo/km médio.
2. **Automação operacional (`apps_script/`)** - Google Sheets + Apps Script
   - `onEdit`: ao baixar uma entrega, grava o timestamp de `data_realizada` uma única vez (nunca sobrescreve), inclusive em colagem de várias linhas.
   - `torreControlePreventiva`: varre viagens em trânsito com SLA vencido ou vencendo e alerta por e-mail, sem realertar a mesma viagem em 24 h.
3. **Precificação (`python/`)** - Python 3, só biblioteca padrão
   - Peso taxável (real vs. cubado), frete-peso, ad valorem, GRIS, pedágio como repasse e imposto sobre a receita líquida.
   - Trava comercial por **margem mínima de contribuição** (padrão 15%): abaixo disso o status é `BLOQUEADO`. Não é break-even - break-even seria margem de 0%.

## Estrutura

```text
controle-logistico-kpi-portfolio/
├── README.md
├── LICENSE
├── requirements.txt              # sem dependencias externas
├── .github/workflows/ci.yml      # testes + PostgreSQL (sql 01-03 e views)
├── sql/
│   ├── 01_schema_ddl.sql         # tabelas, CHECKs, FKs, UNIQUE, indices
│   ├── 02_seed_dados.sql         # massa ficticia com cenarios de SLA
│   └── 03_views_analiticas.sql   # vw_kpi_viagens e vw_kpi_resumo_periodo
├── apps_script/
│   └── torre_controle.gs         # onEdit + torre de controle preventiva
├── python/
│   └── precificacao_frete.py     # motor de precificacao (Decimal)
└── tests/
    └── test_precificacao.py      # testes unitarios do motor
```

## Regras de negócio e fórmulas

### KPIs de entrega (SQL)

| Indicador | Fórmula | Observação |
| :--- | :--- | :--- |
| **OTD** | entregas com `data_realizada <= data_prevista` / entregas realizadas | Viagem em trânsito tem flag `NULL` e sai do denominador: não é sucesso nem falha. |
| **OTIF** | entregas no prazo **e** sem avaria/falta **e** com `qtd_entregue = qtd_pedida` / entregas realizadas | O "in-full" é conferido por quantidade, não só pela flag. Sem quantidades lançadas (legado), vale a flag `avaria_ou_falta`. |
| **Load factor** | `GREATEST(peso / capacidade_peso, cubagem / capacidade_cubagem) * 100` | Cada dimensão é comparada com a **sua** capacidade. Ex.: VUC com 18 m³ de 18 m³ = 100%, mesmo com peso folgado. |
| **Custo/km** | `(combustível + pedágio + manutenção + custo fixo) / distância_km` | Sem lançamento de custo, o resultado é `NULL` (desconhecido), nunca zero. |

O `status_entrega` é manual, mas um `CHECK` composto o amarra às datas: `Em Trânsito` exige `data_realizada` nula, `No Prazo` exige entrega até o prazo e `Atrasado` exige entrega depois do prazo. A view ainda expõe `status_conferido`, derivado das datas, para auditoria. Avaria/falta não é status: é a flag `avaria_ou_falta` mais as quantidades pedida/entregue (`qtd_entregue <= qtd_pedida`).

O seed traz 5 cenários: no prazo completa, atrasada, VUC cheio em volume (load factor 100%), no prazo com avaria e entrega parcial, e uma em trânsito. Resumo esperado: 4 entregues, **OTD 75%** e **OTIF 50%**.

### Precificação (Python)

- **Peso taxável** = `max(peso_real, cubagem * fator_cubagem)`, fator padrão 300 kg/m³.
- **Receita líquida de repasses** = frete-peso + ad valorem + GRIS. O **pedágio é repasse**: entra na receita bruta e no custo total pelo mesmo valor e se cancela no lucro.
- **Margem** = `lucro / receita líquida de repasses * 100`. Como o pedágio fica fora do denominador, pedágio maior não dilui a margem percentual.
- **Imposto** = `aliquota_imposto * receita líquida de repasses` (parâmetro, padrão 0; a alíquota efetiva varia por regime e UF).
- **Lucro bruto** = receita bruta - custo operacional total - imposto.
- **Status**: `APROVADO` se margem >= margem mínima (padrão 15%, borda incluída), senão `BLOQUEADO`. A decisão usa a margem sem arredondamento.
- **Tarifa mínima** opcional (`tarifa_minima_por_ton_km`) funciona como piso do frete-peso.
- Dinheiro é sempre `Decimal`; entradas `float`/`str`/`int` são convertidas via `str` e validadas (distância e tarifa > 0, pesos/valores/custos/pedágio >= 0 com peso taxável > 0, alíquota de imposto entre 0 e < 1).
- Fator de cubagem, alíquotas de ad valorem/GRIS e margem mínima são constantes de classe, sobrescrevíveis por instância no construtor.

## Como rodar

### SQL (PostgreSQL 13+)

Em um banco limpo, nesta ordem:

```bash
psql -v ON_ERROR_STOP=1 -d scl -f sql/01_schema_ddl.sql
psql -v ON_ERROR_STOP=1 -d scl -f sql/02_seed_dados.sql
psql -v ON_ERROR_STOP=1 -d scl -f sql/03_views_analiticas.sql

psql -d scl -c "SELECT codigo_viagem, status_conferido, flag_otd, flag_otif,
                       load_factor_percentual, custo_por_km
                FROM logistica.vw_kpi_viagens ORDER BY codigo_viagem;"
psql -d scl -c "SELECT * FROM logistica.vw_kpi_resumo_periodo ORDER BY mes;"
```

### Python e testes

```bash
python3 python/precificacao_frete.py          # exemplo executavel (APROVADO)
python3 -m unittest discover -s tests -v      # testes do motor
```

### Apps Script

1. Na planilha, crie a aba `Viagens` com os cabeçalhos na linha 1: `codigo_viagem`, `cliente`, `data_prevista`, `data_realizada`, `status_entrega`, `ultimo_alerta`. As colunas são localizadas pelo cabeçalho (aceita "Data Prevista" ou `data_prevista`), então a ordem pode mudar.
2. Cole `apps_script/torre_controle.gs` em Extensões > Apps Script e ajuste `CONFIG.emailTorre` e as janelas de alerta no topo do arquivo.
3. O `onEdit` funciona como gatilho simples, sem configuração. Para a torre preventiva, crie um acionador de tempo (ex.: diário) para `torreControlePreventiva`.

## CI

O CI está ativo no GitHub Actions: o workflow `.github/workflows/ci.yml` roda os testes Python, o exemplo executável e sobe um PostgreSQL de serviço para aplicar `sql/01` a `sql/03`, consultar as duas views e conferir as regras do seed (em trânsito com flags `NULL`, VUC com load factor 100%, resumo com OTD 75% e OTIF 50%).

## Limitações e LGPD

- **Dados pessoais**: `motorista.cpf` e `motorista.cnh` são dados pessoais e `cliente.cnpj` identifica a empresa. O acesso deve ser restrito a quem opera a frota; as views analíticas não expõem CPF/CNPJ/CNH. Em produção, avalie mascaramento, criptografia em repouso, row-level security, registro de acesso e prazo de retenção. O seed usa apenas documentos fictícios, com dígitos verificadores válidos para passar nos CHECKs.
- Os `CHECK`s de CPF/CNPJ validam formato **e dígitos verificadores** (funções `logistica.valida_cpf`/`valida_cnpj`, módulo 11, rejeitando dígitos repetidos). Isso não comprova existência nem situação cadastral. Placa valida formato.
- Quantidades pedida/entregue são opcionais para não travar legado; sem elas, o OTIF depende só da flag de avaria/falta. Se há `qtd_pedida` e falta `qtd_entregue`, o OTIF é 0 (in-full não confirmado).
- `custo_frota` guarda um lançamento consolidado por viagem (`UNIQUE(id_viagem)`); rateios por trecho ou por nota exigiriam outra tabela.
- Na precificação, ad valorem, GRIS e imposto são alíquotas parametrizadas e simplificadas: não substituem tabela comercial, apólice nem cálculo tributário do regime real.
- No Apps Script, o timestamp de baixa é o momento da edição na planilha, não um comprovante de entrega assinado; para auditoria forte, combine com canhoto/CT-e.

## Estudo de caso

**Problema.** Torre de controle operada em planilhas descentralizadas gera
três cegueiras: ninguém sabe o OTIF real, o custo por km de cada viagem só
aparece no fechamento e a precificação do frete é feita sem margem mínima
explícita. Na minha experiência como supervisor de torre de controle
multirregional (cerca de 120 veículos, 14 bases, 35.000 m³/mês), com
auditoria de fretes e SLA de transportadoras, essas três perguntas eram
recorrentes e as respostas dependiam de quem montava a planilha.

**Decisão.** Substituir a planilha por regras explícitas e testadas:
modelo relacional auditável em PostgreSQL com OTIF/OTD, load factor e
custo/km em views; baixa de entrega com timestamp na torre em Apps Script;
e motor de precificação em Python orientado à margem, com margem calculada
sobre a receita líquida de repasses para o pedágio não diluir o indicador.

**Resultado.** Um recorte executável e testado dessas regras: schema, seed
e views rodam de ponta a ponta no CI, com 30 testes do motor de
precificação. Os dados do repositório são fictícios e servem para
demonstrar o cálculo, não são resultados de uma operação real. O painel no
topo mostra a saída real das views sobre esse seed.

## Licença

MIT. Veja o arquivo [LICENSE](LICENSE).
