"""Extract the course-level file from INEP's Censo da Educação Superior zips.

Usage:
    python -I prep_data.py OUT.parquet ZIP [ZIP ...]

Reads MICRODADOS_CADASTRO_CURSOS_<ano>.CSV straight from each zip (no extraction),
keeps only the columns the dashboard needs, and writes one compact parquet file.
"""

import sys
import zipfile

import pandas as pd

ID_COLS = [
    "NU_ANO_CENSO",
    "NO_REGIAO",
    "SG_UF",
    "TP_REDE",
    "TP_CATEGORIA_ADMINISTRATIVA",
    "CO_IES",
    "CO_CURSO",
    "NO_CURSO",
    "NO_CINE_AREA_GERAL",
    "NO_CINE_AREA_ESPECIFICA",
    "NO_CINE_ROTULO",
    "TP_MODALIDADE_ENSINO",
    "TP_NIVEL_ACADEMICO",
]
QT_COLS = [
    "QT_VG_TOTAL",
    "QT_INSCRITO_TOTAL",
    "QT_ING",
    "QT_MAT",
    "QT_CONC",
    "QT_SIT_TRANCADA",
    "QT_SIT_DESVINCULADO",
    "QT_SIT_TRANSFERIDO",
    "QT_SIT_FALECIDO",
    "QT_MAT_PRETA",
    "QT_MAT_PARDA",
    "QT_MAT_INDIGENA",
    "QT_MAT_CORND",
    "QT_MAT_DEFICIENTE",
    "QT_APOIO_SOCIAL",
    "QT_MAT_APOIO_SOCIAL",
]

REDE = {1: "Pública", 2: "Privada"}
CATEGORIA = {
    1: "Pública federal",
    2: "Pública estadual",
    3: "Pública municipal",
    4: "Privada com fins lucrativos",
    5: "Privada sem fins lucrativos",
    6: "Privada (outra)",
    7: "Especial",
    8: "Privada (outra)",
    9: "Privada (outra)",
}
MODALIDADE = {1: "Presencial", 2: "EAD"}


def read_cursos(zip_path: str) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path) as zf:
        names = [
            n
            for n in zf.namelist()
            if "MICRODADOS_CADASTRO_CURSOS" in n.upper() and n.upper().endswith(".CSV")
        ]
        if len(names) != 1:
            raise SystemExit(f"{zip_path}: expected one course CSV, found {names}")
        with zf.open(names[0]) as fh:
            df = pd.read_csv(
                fh,
                sep=";",
                encoding="latin1",
                usecols=lambda c: c in ID_COLS + QT_COLS,
                low_memory=False,
            )
    missing = set(ID_COLS + QT_COLS) - set(df.columns)
    if missing:
        raise SystemExit(f"{zip_path}: missing columns {sorted(missing)}")
    print(f"{names[0]}: {len(df):,} rows", file=sys.stderr)
    return df


def main() -> None:
    out, *zips = sys.argv[1:]
    df = pd.concat([read_cursos(z) for z in zips], ignore_index=True)

    # Graduação only (nível acadêmico 1); drop rows without a CINE area.
    df = df[(df["TP_NIVEL_ACADEMICO"] == 1) & df["NO_CINE_AREA_GERAL"].notna()]
    df = df.drop(columns="TP_NIVEL_ACADEMICO")

    df[QT_COLS] = df[QT_COLS].fillna(0).astype("int64")
    df["NO_REGIAO"] = df["NO_REGIAO"].fillna("Não informada")
    df["REDE"] = df["TP_REDE"].map(REDE)
    df["CATEGORIA"] = df["TP_CATEGORIA_ADMINISTRATIVA"].map(CATEGORIA).fillna("Outra")
    df["MODALIDADE"] = df["TP_MODALIDADE_ENSINO"].map(MODALIDADE)

    # EAD courses appear once per polo/município: collapse to course x região.
    keys = [
        "NU_ANO_CENSO",
        "NO_REGIAO",
        "REDE",
        "CATEGORIA",
        "MODALIDADE",
        "CO_IES",
        "CO_CURSO",
        "NO_CURSO",
        "NO_CINE_AREA_GERAL",
        "NO_CINE_AREA_ESPECIFICA",
        "NO_CINE_ROTULO",
    ]
    df = df.groupby(keys, observed=True, dropna=False)[QT_COLS].sum().reset_index()
    df[QT_COLS] = df[QT_COLS].astype("int32")
    df["NU_ANO_CENSO"] = df["NU_ANO_CENSO"].astype("int16")
    for col in [
        "NO_REGIAO",
        "NO_CINE_AREA_GERAL",
        "NO_CINE_AREA_ESPECIFICA",
        "NO_CINE_ROTULO",
        "REDE",
        "CATEGORIA",
        "MODALIDADE",
    ]:
        df[col] = df[col].astype("category")

    df.to_parquet(out, index=False)
    print(f"wrote {out}: {len(df):,} rows", file=sys.stderr)


if __name__ == "__main__":
    main()
