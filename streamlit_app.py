from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import metrics
from metrics import (
    DATA_PATH,
    APOIO_LABELS,
    CATEGORIAS,
    CV_LABELS,
    MIN_VINCULOS_CURSO,
    REGIOES,
    course_bands,
    load_data,
    summarize,
)

st.set_page_config(
    page_title="Censo da Educação Superior",
    page_icon=":material/school:",
    layout="wide",
)

REDE_SCALE = alt.Scale(domain=["Pública", "Privada"], range=["#1f77b4", "#ff7f0e"])
PT_BR_LOCALE = {
    "decimal": ",",
    "thousands": ".",
    "grouping": [3],
    "currency": ["R$ ", ""],
}
INDICADORES = {
    "evasao": "Taxa de evasão",
    "conclusao": "Concluintes por ingressante",
    "candidatos_vaga": "Candidatos por vaga",
    "ppi": "% PPI",
    "pcd": "% PcD",
    "apoio": "% com apoio social",
}


def ptbr[C: (alt.Chart, alt.LayerChart)](chart: C) -> C:
    """Format numbers in charts with Brazilian separators."""
    return chart.properties(usermeta={"embedOptions": {"formatLocale": PT_BR_LOCALE}})


def fmt_pct(x: float) -> str:
    return "–" if pd.isna(x) else f"{x:.1%}".replace(".", ",")


def fmt_num(x: float) -> str:
    return "–" if pd.isna(x) else f"{x:,.0f}".replace(",", ".")


def fmt_dec(x: float) -> str:
    return "–" if pd.isna(x) else f"{x:.2f}".replace(".", ",")


@st.cache_data(show_spinner="Carregando microdados...")
def get_data(version: tuple[float, float]) -> pd.DataFrame:
    # `version` only exists to invalidate the cache when the data or the
    # grouping rules in metrics.py change.
    return load_data()


df_all = get_data((DATA_PATH.stat().st_mtime, Path(metrics.__file__).stat().st_mtime))
anos = sorted(df_all["NU_ANO_CENSO"].unique().tolist())

# ---------------------------------------------------------------- filters
with st.sidebar:
    st.header(":material/filter_alt: Filtros")
    ano_ini, ano_fim = st.select_slider(
        "Ano do censo", options=anos, value=(anos[0], anos[-1]), key="anos"
    )
    regioes = st.pills(
        "Região",
        REGIOES,
        selection_mode="multi",
        default=REGIOES[:5],
        key="regioes",
        help="'Não informada' reúne poucos cursos EAD sem polo identificado.",
    )
    modalidade = st.segmented_control(
        "Modalidade",
        ["Presencial", "EAD", "Todas"],
        default="Presencial",
        required=True,
        key="modalidade",
        help=(
            "Cursos EAD costumam ofertar muito mais vagas do que candidatos, o que "
            "distorce a relação candidato/vaga. Por isso o padrão é Presencial."
        ),
    )
    st.caption(
        "Fonte: INEP, microdados do Censo da Educação Superior 2020–2024 "
        "(cursos de graduação)."
    )

if not regioes:
    st.warning("Selecione pelo menos uma região.", icon=":material/warning:")
    st.stop()

mask = (
    df_all["NU_ANO_CENSO"].between(ano_ini, ano_fim)
    & df_all["NO_REGIAO"].isin(regioes)
)
if modalidade != "Todas":
    mask &= df_all["MODALIDADE"] == modalidade
df = df_all[mask]

if df.empty:
    st.warning("Nenhum curso para os filtros selecionados.", icon=":material/warning:")
    st.stop()

periodo = str(ano_ini) if ano_ini == ano_fim else f"{ano_ini}–{ano_fim}"

# ---------------------------------------------------------------- header + KPIs
st.title("Censo da Educação Superior")
st.caption(
    f"{modalidade if modalidade != 'Todas' else 'Presencial e EAD'} · "
    f"{', '.join(regioes)} · {periodo}. "
    "Valores de vários anos são somados antes de calcular as taxas."
)

total = summarize(df, []).iloc[0]
por_ano = summarize(df, ["NU_ANO_CENSO"]).sort_values("NU_ANO_CENSO")

with st.container(horizontal=True):
    kpis = [
        ("Concluintes", fmt_num(total["QT_CONC"]), "QT_CONC"),
        ("Candidatos por vaga", fmt_dec(total["candidatos_vaga"]), "candidatos_vaga"),
        ("Taxa de evasão", fmt_pct(total["evasao"]), "evasao"),
        ("Concluintes por ingressante", fmt_pct(total["conclusao"]), "conclusao"),
        ("Alunos PPI", fmt_pct(total["ppi"]), "ppi"),
        ("Alunos PcD", fmt_pct(total["pcd"]), "pcd"),
        ("Com apoio social", fmt_pct(total["apoio"]), "apoio"),
    ]
    for label, value, col in kpis:
        st.metric(
            label,
            value,
            border=True,
            chart_data=por_ano[col].round(4).tolist(),
            chart_type="line",
        )

with st.expander("Como os indicadores são calculados", icon=":material/info:"):
    st.markdown(
        f"""
- **Alunos**: todos os alunos ligados ao curso no ano. É um pouco mais do que as
  matrículas do censo: soma os matriculados (cursando e formados) com os
  trancados, desvinculados, transferidos e falecidos.
- **Taxa de evasão** = desvinculados ÷ alunos (taxa anual, um retrato do ano).
- **Concluintes por ingressante** = concluintes do ano ÷ ingressantes do mesmo
  ano. É uma aproximação da taxa de conclusão: o censo agregado por curso não
  acompanha a mesma turma, então não dá para calcular a taxa de coorte do INEP.
  Funciona bem quando o número de ingressantes é estável, e subestima a
  conclusão em cursos que cresceram (como o EAD).
- **Candidatos por vaga** = inscritos ÷ vagas oferecidas.
- **% PPI** = alunos pretos, pardos e indígenas ÷ matriculados com cor/raça
  declarada. **% PcD** = matriculados com deficiência ÷ matriculados.
- **% com apoio social** = matriculados que recebem algum apoio social
  (moradia, transporte, alimentação, bolsa permanência etc.) ÷ matriculados.
- As taxas são sempre **ponderadas**: os números são somados antes de dividir,
  então cursos grandes pesam mais.
- Nas análises por faixa (concorrência e apoio social), cada curso é classificado
  individualmente. Cursos com menos de {MIN_VINCULOS_CURSO} alunos ficam de fora.
"""
    )

# ================================================================ Q1
st.header(
    "1. Quais áreas do conhecimento têm menor taxa de evasão e como a concorrência "
    "no vestibular (candidato/vaga) influencia a permanência no curso?",
    divider="gray",
)

por_area = summarize(df, ["AREA"])
por_area_rede = summarize(df, ["AREA", "REDE"])
cursos = course_bands(df)

por_area = por_area.sort_values("evasao", ascending=False)

with st.container(border=True):
    st.subheader("Taxa de evasão por área: pública x privada")
    st.caption(
        "Cada linha liga a evasão da rede pública à da rede privada na mesma área."
    )
    wide = por_area_rede.pivot(index="AREA", columns="REDE", values="evasao")
    wide = wide.reset_index()
    order = por_area["AREA"].tolist()
    base_y = alt.Y("AREA:N", sort=order, title=None, axis=alt.Axis(labelLimit=300))
    rule = (
        alt.Chart(wide)
        .mark_rule(color="gray", strokeWidth=2)
        .encode(y=base_y, x="Pública:Q", x2="Privada:Q")
    )
    dots = (
        alt.Chart(por_area_rede)
        .mark_circle(size=120, opacity=1)
        .encode(
            y=base_y,
            x=alt.X("evasao:Q", title="Taxa de evasão", axis=alt.Axis(format="%")),
            color=alt.Color("REDE:N", scale=REDE_SCALE, title="Rede"),
            tooltip=[
                alt.Tooltip("AREA:N", title="Área"),
                alt.Tooltip("REDE:N", title="Rede"),
                alt.Tooltip("evasao:Q", title="Evasão", format=".1%"),
                alt.Tooltip("VINCULOS:Q", title="Alunos", format=",.0f"),
            ],
        )
    )
    st.altair_chart(
        ptbr((rule + dots).properties(height=360)),
        alt=f"Evasão por área e rede; maior evasão em {order[0]}",
    )

col3, col4 = st.columns(2)

with col3, st.container(border=True):
    st.subheader("Concorrência x evasão por área específica")
    st.caption(
        "Cada bolha é uma área específica (CINE); o tamanho indica matrículas. "
        "Eixo x em escala logarítmica. A linha é a tendência (regressão logarítmica)."
    )
    esp = summarize(df, ["NO_CINE_AREA_ESPECIFICA", "AREA"])
    esp = esp[(esp["VINCULOS"] >= 500) & (esp["candidatos_vaga"] > 0)]
    points = (
        alt.Chart(esp)
        .mark_circle(opacity=0.7, stroke="white", strokeWidth=0.5)
        .encode(
            x=alt.X(
                "candidatos_vaga:Q",
                title="Candidatos por vaga",
                scale=alt.Scale(type="log"),
            ),
            y=alt.Y("evasao:Q", title="Taxa de evasão", axis=alt.Axis(format="%")),
            size=alt.Size(
                "QT_MAT:Q", title="Matrículas", legend=None, scale=alt.Scale(range=[20, 900])
            ),
            color=alt.Color("AREA:N", title="Área geral"),
            tooltip=[
                alt.Tooltip("NO_CINE_AREA_ESPECIFICA:N", title="Área específica"),
                alt.Tooltip("AREA:N", title="Área geral"),
                alt.Tooltip("candidatos_vaga:Q", title="Candidatos/vaga", format=".2f"),
                alt.Tooltip("evasao:Q", title="Evasão", format=".1%"),
                alt.Tooltip("QT_MAT:Q", title="Matrículas", format=",.0f"),
            ],
        )
    )
    trend = (
        alt.Chart(esp)
        .transform_regression("candidatos_vaga", "evasao", method="log")
        .mark_line(color="gray", strokeDash=[6, 4])
        .encode(x="candidatos_vaga:Q", y="evasao:Q")
    )
    r = np.log(esp["candidatos_vaga"]).corr(esp["evasao"])
    st.altair_chart(
        ptbr((points + trend).properties(height=380)),
        alt="Áreas mais concorridas tendem a ter menor evasão",
    )
    st.caption(f"Correlação entre log(candidatos/vaga) e evasão: r = {fmt_dec(r)}.")

with col4, st.container(border=True):
    st.subheader("Evasão por faixa de concorrência do curso")
    st.caption(
        "Cursos agrupados pela sua relação candidato/vaga. A rede pública e a "
        "privada aparecem separadas porque têm perfis muito diferentes."
    )
    faixa_cv = summarize(cursos.dropna(subset=["faixa_cv"]), ["faixa_cv", "REDE"])
    n_cursos = (
        cursos.dropna(subset=["faixa_cv"])
        .groupby(["faixa_cv", "REDE"], observed=True)
        .size()
        .reset_index(name="n_cursos")
    )
    faixa_cv = faixa_cv.merge(n_cursos, on=["faixa_cv", "REDE"])
    grouped = alt.Chart(faixa_cv).encode(
        x=alt.X("faixa_cv:N", sort=CV_LABELS, title="Candidatos por vaga", axis=alt.Axis(labelAngle=0)),
        xOffset=alt.XOffset("REDE:N", sort=["Pública", "Privada"]),
        y=alt.Y("evasao:Q", title="Taxa de evasão", axis=alt.Axis(format="%")),
        color=alt.Color("REDE:N", scale=REDE_SCALE, title="Rede"),
        tooltip=[
            alt.Tooltip("faixa_cv:N", title="Candidatos/vaga"),
            alt.Tooltip("REDE:N", title="Rede"),
            alt.Tooltip("evasao:Q", title="Evasão", format=".1%"),
            alt.Tooltip("n_cursos:Q", title="Cursos", format=",.0f"),
        ],
    )
    chart = grouped.mark_bar() + grouped.mark_text(dy=-6, fontSize=10).encode(
        text=alt.Text("evasao:Q", format=".0%"), color=alt.value("gray")
    )
    st.altair_chart(
        ptbr(chart.properties(height=380)),
        alt="Evasão por faixa de concorrência e rede",
    )

# ================================================================ Q2
st.header(
    "2. Como a proporção de estudantes pretos, pardos e indígenas (PPI) e de pessoas "
    "com deficiência (PcD) varia entre instituições públicas e privadas e entre "
    "cursos/áreas?",
    divider="gray",
)

indicador_div = st.segmented_control(
    "Indicador",
    ["ppi", "pcd"],
    format_func=lambda v: {"ppi": "% PPI (pretos, pardos e indígenas)", "pcd": "% PcD (pessoas com deficiência)"}[v],
    default="ppi",
    required=True,
    key="indicador_div",
)
nome_div = "% PPI" if indicador_div == "ppi" else "% PcD"
fmt_div = ".0%" if indicador_div == "ppi" else ".1%"

col5, col6 = st.columns([3, 2])

with col5, st.container(border=True):
    st.subheader(f"{nome_div} por área e categoria administrativa")
    st.caption("Cores mais escuras indicam maior proporção. Os valores aparecem em cada célula.")
    heat = summarize(df, ["AREA", "CATEGORIA"])
    heat = heat[heat["CATEGORIA"].isin(CATEGORIAS) & (heat["QT_MAT"] >= 200)]
    vmax = heat[indicador_div].max()
    base = alt.Chart(heat).encode(
        x=alt.X(
            "CATEGORIA:N",
            sort=CATEGORIAS,
            title=None,
            axis=alt.Axis(labelAngle=-20, labelLimit=160, labelOverlap=False),
        ),
        y=alt.Y("AREA:N", title=None, sort=order),
    )
    rects = base.mark_rect(stroke="white").encode(
        color=alt.Color(
            f"{indicador_div}:Q",
            title=nome_div,
            scale=alt.Scale(scheme="blues", domainMin=0),
            legend=alt.Legend(format=fmt_div),
        ),
        tooltip=[
            alt.Tooltip("AREA:N", title="Área"),
            alt.Tooltip("CATEGORIA:N", title="Categoria"),
            alt.Tooltip(f"{indicador_div}:Q", title=nome_div, format=".1%"),
            alt.Tooltip("QT_MAT:Q", title="Matrículas", format=",.0f"),
        ],
    )
    labels = base.mark_text(fontSize=11).encode(
        text=alt.Text(f"{indicador_div}:Q", format=fmt_div),
        color=alt.condition(
            alt.datum[indicador_div] > vmax * 0.6, alt.value("white"), alt.value("black")
        ),
    )
    st.altair_chart(
        ptbr((rects + labels).properties(height=420)),
        alt=f"{nome_div} por área e categoria administrativa",
    )

with col6, st.container(border=True):
    st.subheader(f"{nome_div}: pública x privada")
    st.caption("Diferença entre redes em cada área.")
    div = por_area_rede.copy()
    div_wide = div.pivot(index="AREA", columns="REDE", values=indicador_div).reset_index()
    div_order = (
        div_wide.assign(diff=div_wide["Pública"] - div_wide["Privada"])
        .sort_values("diff", ascending=False)["AREA"]
        .tolist()
    )
    y_div = alt.Y("AREA:N", sort=div_order, title=None)
    rule = (
        alt.Chart(div_wide)
        .mark_rule(color="gray", strokeWidth=2)
        .encode(y=y_div, x="Pública:Q", x2="Privada:Q")
    )
    dots = (
        alt.Chart(div)
        .mark_circle(size=120, opacity=1)
        .encode(
            y=y_div,
            x=alt.X(f"{indicador_div}:Q", title=nome_div, axis=alt.Axis(format=fmt_div)),
            color=alt.Color("REDE:N", scale=REDE_SCALE, title="Rede"),
            tooltip=[
                alt.Tooltip("AREA:N", title="Área"),
                alt.Tooltip("REDE:N", title="Rede"),
                alt.Tooltip(f"{indicador_div}:Q", title=nome_div, format=".1%"),
            ],
        )
    )
    st.altair_chart(
        ptbr((rule + dots).properties(height=420)),
        alt=f"{nome_div} na rede pública e privada por área",
    )

# ================================================================ Q3
st.header(
    "3. Cursos com maior cobertura de programas de apoio social (como "
    "auxílio-permanência) apresentam taxas mais altas de conclusão e menor evasão?",
    divider="gray",
)
st.caption(
    "Cursos agrupados pela proporção de matriculados que recebem apoio social. "
    "Como o apoio é muito mais comum na rede pública, as redes aparecem separadas "
    "para não confundir o efeito do apoio com o da rede."
)

faixa_ap = summarize(cursos, ["faixa_apoio", "REDE"])
n_ap = (
    cursos.groupby(["faixa_apoio", "REDE"], observed=True)
    .size()
    .reset_index(name="n_cursos")
)
faixa_ap = faixa_ap.merge(n_ap, on=["faixa_apoio", "REDE"])


def apoio_chart(col: str, title: str) -> alt.LayerChart:
    base = alt.Chart(faixa_ap).encode(
        x=alt.X("faixa_apoio:N", sort=APOIO_LABELS, title="Matriculados com apoio social", axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{col}:Q", title=title, axis=alt.Axis(format="%"), scale=alt.Scale(zero=False)),
        color=alt.Color("REDE:N", scale=REDE_SCALE, title="Rede"),
        tooltip=[
            alt.Tooltip("faixa_apoio:N", title="Cobertura de apoio"),
            alt.Tooltip("REDE:N", title="Rede"),
            alt.Tooltip(f"{col}:Q", title=title, format=".1%"),
            alt.Tooltip("n_cursos:Q", title="Cursos", format=",.0f"),
            alt.Tooltip("VINCULOS:Q", title="Alunos", format=",.0f"),
        ],
    )
    return base.mark_line(point=alt.OverlayMarkDef(size=70)) + base.mark_text(
        dy=-10, fontSize=10
    ).encode(text=alt.Text(f"{col}:Q", format=".1%"))


col7, col8 = st.columns(2)
with col7, st.container(border=True):
    st.subheader("Taxa de evasão por cobertura de apoio social")
    st.altair_chart(
        ptbr(apoio_chart("evasao", "Taxa de evasão").properties(height=340)),
        alt="Evasão por faixa de cobertura de apoio social e rede",
    )
with col8, st.container(border=True):
    st.subheader("Concluintes por ingressante, por cobertura de apoio social")
    st.altair_chart(
        ptbr(apoio_chart("conclusao", "Concluintes por ingressante").properties(height=340)),
        alt="Conclusão por faixa de cobertura de apoio social e rede",
    )

with st.container(border=True):
    st.markdown("**Cursos por faixa de apoio social**")
    tabela = faixa_ap[["faixa_apoio", "REDE", "n_cursos", "VINCULOS", "evasao", "conclusao"]].copy()
    tabela["faixa_apoio"] = pd.Categorical(tabela["faixa_apoio"], APOIO_LABELS, ordered=True)
    tabela = tabela.sort_values(["REDE", "faixa_apoio"])
    st.dataframe(
        tabela,
        hide_index=True,
        column_config={
            "faixa_apoio": "Cobertura de apoio",
            "REDE": "Rede",
            "n_cursos": st.column_config.NumberColumn("Cursos", format="localized"),
            "VINCULOS": st.column_config.NumberColumn("Alunos", format="localized"),
            "evasao": st.column_config.NumberColumn("Evasão", format="percent"),
            "conclusao": st.column_config.NumberColumn("Concluintes/ingressantes", format="percent"),
        },
        alt="Número de cursos, alunos, evasão e concluintes por ingressante por faixa de apoio social",
    )

# ================================================================ trend
st.header("Evolução no período por região", divider="gray")
indicador_t = st.segmented_control(
    "Indicador da série",
    list(INDICADORES),
    format_func=lambda v: INDICADORES[v],
    default="evasao",
    required=True,
    key="indicador_serie",
)
serie = summarize(df, ["NU_ANO_CENSO", "NO_REGIAO"])
serie["ano"] = serie["NU_ANO_CENSO"].astype(str)
fmt_t = ".2f" if indicador_t == "candidatos_vaga" else ".1%"
with st.container(border=True):
    lines = (
        alt.Chart(serie)
        .mark_line(point=True)
        .encode(
            x=alt.X("ano:O", title="Ano"),
            y=alt.Y(
                f"{indicador_t}:Q",
                title=INDICADORES[indicador_t],
                axis=alt.Axis(format=".2f" if indicador_t == "candidatos_vaga" else "%"),
                scale=alt.Scale(zero=False),
            ),
            color=alt.Color("NO_REGIAO:N", title="Região", sort=REGIOES),
            tooltip=[
                alt.Tooltip("ano:O", title="Ano"),
                alt.Tooltip("NO_REGIAO:N", title="Região"),
                alt.Tooltip(f"{indicador_t}:Q", title=INDICADORES[indicador_t], format=fmt_t),
            ],
        )
    )
    st.altair_chart(
        ptbr(lines.properties(height=320)),
        alt=f"{INDICADORES[indicador_t]} por ano e região",
    )
