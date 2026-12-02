"""Data loading and indicator calculations for the Censo da Educação Superior dashboard."""

from pathlib import Path

import numpy as np
import pandas as pd

DATA_PATH = Path(__file__).parent / "data" / "cursos.parquet"

SAUDE = "Saúde"
ECON = "Economia e direito"
HUMANAS = "Ciências humanas"
EXATAS = "Ciências exatas"
ENGENHARIAS = "Engenharias"
AREAS = [SAUDE, ECON, HUMANAS, EXATAS, ENGENHARIAS]

# Grandes áreas do dashboard, montadas a partir da classificação CINE do INEP.
# Regra geral por área CINE geral; exceções por área CINE específica.
AREA_POR_GERAL = {
    "Saúde e bem-estar": SAUDE,
    "Negócios, administração e direito": ECON,
    "Serviços": ECON,
    "Educação": HUMANAS,
    "Artes e humanidades": HUMANAS,
    "Ciências sociais, comunicação e informação": HUMANAS,
    "Ciências naturais, matemática e estatística": EXATAS,
    "Computação e Tecnologias da Informação e Comunicação (TIC)": EXATAS,
    "Engenharia, produção e construção": ENGENHARIAS,
    "Agricultura, silvicultura, pesca e veterinária": ENGENHARIAS,
}
AREA_POR_ESPECIFICA = {
    "Veterinária": SAUDE,
    "Higiene e serviços de saúde ocupacional": SAUDE,
    "Bem-estar": HUMANAS,  # serviço social, cuidado de crianças e idosos
}

REGIOES = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul", "Não informada"]

CATEGORIAS = [
    "Pública",
    "Privada",
]

SUM_COLS = [
    "QT_VG_TOTAL",
    "QT_INSCRITO_TOTAL",
    "QT_ING",
    "QT_MAT",
    "QT_CONC",
    "QT_SIT_DESVINCULADO",
    "VINCULOS",
    "QT_MAT_PRETA",
    "QT_MAT_PARDA",
    "QT_MAT_INDIGENA",
    "QT_MAT_CORND",
    "QT_MAT_DEFICIENTE",
    "QT_MAT_APOIO_SOCIAL",
]

# Bands used to group individual courses.
CV_BINS = [0, 0.5, 1, 2, 5, 10, np.inf]
CV_LABELS = ["até 0,5", "0,5 a 1", "1 a 2", "2 a 5", "5 a 10", "mais de 10"]
APOIO_BINS = [-np.inf, 0, 0.10, 0.25, 0.50, np.inf]
APOIO_LABELS = ["Nenhum", "até 10%", "10% a 25%", "25% a 50%", "mais de 50%"]

# Courses with fewer student links than this are too noisy to rate individually.
MIN_VINCULOS_CURSO = 30


def load_data(path: Path = DATA_PATH) -> pd.DataFrame:
    df = pd.read_parquet(path)
    # "Programas básicos" has almost no students and no graduates.
    df = df[df["NO_CINE_AREA_GERAL"].isin(AREA_POR_GERAL.keys())].copy()
    area = df["NO_CINE_AREA_GERAL"].astype(str).map(AREA_POR_GERAL)
    excecao = df["NO_CINE_AREA_ESPECIFICA"].astype(str).map(AREA_POR_ESPECIFICA)
    df["AREA"] = pd.Categorical(excecao.fillna(area), categories=AREAS)
    # Public (federal/state/municipal) and private (for/non-profit) are each one group.
    df["CATEGORIA"] = (
        df["CATEGORIA"]
        .astype(str)
        .where(~df["CATEGORIA"].astype(str).str.startswith("Pública"), "Pública")
        .where(lambda c: ~c.str.startswith("Privada"), "Privada")
    )
    # Every student link registered in the year: enrolled (cursando or formado),
    # locked, dropped out, transferred, or deceased.
    df["VINCULOS"] = (
        df["QT_MAT"]
        + df["QT_SIT_TRANCADA"]
        + df["QT_SIT_DESVINCULADO"]
        + df["QT_SIT_TRANSFERIDO"]
        + df["QT_SIT_FALECIDO"]
    )
    return df


def _ratio(num: pd.Series, den: pd.Series) -> pd.Series:
    return (num / den.where(den > 0)).astype("float64")


def summarize(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Sum counts per group and derive the indicators (weighted, not averaged)."""
    if by:
        s = df.groupby(by, observed=True)[SUM_COLS].sum().reset_index()
    else:
        s = df[SUM_COLS].sum().to_frame().T
    s["candidatos_vaga"] = _ratio(s["QT_INSCRITO_TOTAL"], s["QT_VG_TOTAL"])
    s["evasao"] = _ratio(s["QT_SIT_DESVINCULADO"], s["VINCULOS"])
    # Proxy for completion: graduates of the year per new student of the year.
    s["conclusao"] = _ratio(s["QT_CONC"], s["QT_ING"])
    s["ppi"] = _ratio(
        s["QT_MAT_PRETA"] + s["QT_MAT_PARDA"] + s["QT_MAT_INDIGENA"],
        s["QT_MAT"] - s["QT_MAT_CORND"],
    )
    s["pcd"] = _ratio(s["QT_MAT_DEFICIENTE"], s["QT_MAT"])
    s["apoio"] = _ratio(s["QT_MAT_APOIO_SOCIAL"], s["QT_MAT"])
    return s


def course_bands(df: pd.DataFrame) -> pd.DataFrame:
    """Course-level rows with competition and social-support bands attached."""
    c = df[df["VINCULOS"] >= MIN_VINCULOS_CURSO].copy()
    cv = _ratio(c["QT_INSCRITO_TOTAL"], c["QT_VG_TOTAL"])
    c["faixa_cv"] = pd.cut(cv, CV_BINS, labels=CV_LABELS, right=False)
    apoio = _ratio(c["QT_MAT_APOIO_SOCIAL"], c["QT_MAT"]).fillna(0)
    c["faixa_apoio"] = pd.cut(apoio, APOIO_BINS, labels=APOIO_LABELS)
    return c
