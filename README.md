# 🚛 Sistema de Controle Logístico & Precificação (SCL)

Arquitetura ponta a ponta de **Controladoria Logística, Governança de SLA e Engenharia Comercial de Fretes**. O projeto substitui planilhas operacionais descentralizadas por um modelo relacional auditável, automações preventivas em nuvem e um motor matemático de precificação orientado à margem.

---

### 🏗️ Arquitetura da Solução

1. **Camada de Dados (`sql/`):**
   * Modelagem relacional normalizada (`veiculo`, `motorista`, `cliente`, `viagem`, `custo_frota`).
   * *Views* analíticas prontas para consumo em **Power BI / Looker**, calculando automaticamente **OTIF**, **OTD**, **Lead Time**, **Load Factor Ponderado** e **Custo por KM Rodado**.
2. **Camada de Automação Operacional (`apps_script/`):**
   * **Blindagem de Auditoria (`onEdit`):** Gravação automática de *timestamp* automático no momento da baixa da entrega, registrando o momento da baixa para auditoria de prazos (OTD).
   * **Torre de Controle Preventiva:** Varredura diária de viagens em trânsito com disparo automático de alertas por e-mail para operações com SLA vencido ou em risco.
3. **Camada Comercial & Precificação (`python/`):**
   * Motor de formação de preço de frete rodoviário considerando **Peso Taxável** (peso real vs. cubagem padrão de 300 kg/m³), **Ad Valorem**, **GRIS** e **Pedágio**.
   * Validação automática de **Ponto de Equilíbrio (*Break-even*)** e bloqueio comercial de rotas abaixo da margem mínima de contribuição.

---

### 📂 Estrutura do Repositório

```text
controle-logistico-kpi-portfolio/
├── README.md
├── LICENSE
├── requirements.txt
├── sql/
│   ├── 01_schema_ddl.sql         # Estrutura relacional e chaves de integridade
│   ├── 02_seed_dados.sql         # Massa de dados operacionais para validação
│   └── 03_views_analiticas.sql   # Views de KPIs (OTIF, OTD, Load Factor, Custo/KM)
├── apps_script/
│   └── torre_controle.gs         # Automação de Torre de Controle e registro de timestamp
├── python/
│   └── precificacao_frete.py     # Motor comercial de precificação e Break-even
└── tests/
    └── test_precificacao.py      # Testes do motor de precificação
```

---

### 📊 Dicionário de Indicadores (KPIs)

| Indicador | Regra de Negócio & Fórmula | Objetivo Operacional |
| :--- | :--- | :--- |
| **OTIF** | `(Entregas no Prazo AND Sem Avaria/Falta) / Total de Entregas × 100` | Garantir qualidade perfeita na ponta (≥ 95%). |
| **OTD** | `(Entregas com Data Real ≤ Data Prevista) / Total de Entregas × 100` | Medir pontualidade estrita da malha (≥ 98%). |
| **Load Factor** | `Maior entre (Peso Real / Cap. Peso) ou (Cubagem × 300 / Cap. Peso)` | Eliminar ociosidade de frota e subdimensionamento. |
| **Custo / KM** | `(Combustível + Manutenção + Pedágio + Custo Fixo) / KM Total Rodado` | Controlar eficiência por placa e subsidiar precificação. |

---

## Testes

```bash
python3 -m unittest discover -s tests
```

## Licença

MIT. Veja o arquivo [LICENSE](LICENSE).
