# SaaS de Controle de Custos (Estudo) — FCT, Requisições, Provisão e Estorno

Projeto de estudo para controle de **Budget**, **Forecast**, **Real**, **Requisições (CONTRATO vs. DESPESA)** e **Provisão / NF / Estorno (com variações)** utilizando **planilha Excel (`data/base_saas_fct.xlsx`)** como armazenamento tabular sem banco SQL.

## Estrutura de pastas e arquivos

```text
saas_fct_estudo/
├── app/
│   ├── __init__.py
│   ├── storage.py          # Leitura/escrita da base em Excel (.xlsx) e validações
│   └── business_logic.py   # Regras de CONTRATO/DESPESA, Forecast, Provisão, NF e Estorno
├── data/
│   ├── base_saas_fct.xlsx  # Base unificada com 5 abas (carga inicial da FCT + base_req)
│   ├── linhas_custo.csv
│   ├── planejamento_mensal.csv
│   ├── base_requisicoes.csv
│   ├── movimentacoes_real.csv
│   └── fechamentos.csv
├── main.py                 # Aplicação web interativa em Streamlit
├── requirements.txt
└── README.md
```

## Como executar

1. Instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```
2. Rode a aplicação:
   ```bash
   streamlit run main.py
   ```
