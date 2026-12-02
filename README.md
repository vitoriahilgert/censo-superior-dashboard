# Dashboard do Censo da Educação Superior (INEP, 2020–2024)

Dashboard em Streamlit sobre evasão, diversidade (PPI e PcD) e apoio social nos
cursos de graduação, com filtros de ano, região e modalidade.

## Como rodar

Precisa de Python 3.12 ou mais novo.

```
python3 -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

O app abre em http://localhost:8501.

## Arquivos

- `streamlit_app.py`: o dashboard.
- `metrics.py`: agrupamento das áreas e cálculo dos indicadores.
- `data/cursos.parquet`: dados já preparados (graduação, 2020–2024, um registro por curso, instituição e região).
- `prep_data.py`: gera o parquet a partir dos zips do INEP (opcional, só para refazer os dados):
  `python prep_data.py data/cursos.parquet zip2020 zip2021 ...`

## Fonte

Microdados do Censo da Educação Superior, INEP:
https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-da-educacao-superior
# censo-superior-dashboard
