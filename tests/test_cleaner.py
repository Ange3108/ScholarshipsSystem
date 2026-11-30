"""Pruebas del Cleaner con los casos que mostró diagnostico.txt."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))

from cleaner import Cleaner

NAN = np.nan


def raw(rows):
    """DataFrame con los encabezados tal como vienen en los Excel."""
    columns = ["No.", "대학명", "University\n(대학알리미 공시 명칭)", "Campus Location",
               "Department\n(대학알리미 공시 명칭)", "Masters'", "Doctoral", "Remarks",
               "University", "File Name"]
    return pd.DataFrame([list(r) + ["carpeta", "archivo.xlsx"] for r in rows], columns=columns)


def row(no=1, ko="건국대학교", uni="Konkuk University", campus="Seoul",
        dept="Physics", masters="O", doctoral="O", remarks=NAN):
    return [no, ko, uni, campus, dept, masters, doctoral, remarks]


def test_filas_vacias_numeradas_y_notas_al_pie_se_eliminan():
    # KDI School: filas con solo el numero. Hankuk: nota al pie en la columna "No."
    df = raw([row(),
              [4] + [NAN] * 7, [5] + [NAN] * 7,
              ["*La oferta de cursos puede cambiar (note)"] + [NAN] * 7])
    out = Cleaner().clean_dataframe(df)
    assert len(out) == 1


def test_celdas_combinadas_se_rellenan_y_filas_vacias_no():
    # Konkuk: la universidad solo esta en la primera fila de su celda combinada.
    df = raw([row(no=1, dept="Physics"),
              row(no=NAN, ko=NAN, uni=NAN, dept="IT Convergence"),
              [9] + [NAN] * 7])
    out = Cleaner().clean_dataframe(df)
    assert len(out) == 2
    assert out["university_name"].tolist() == ["Konkuk University"] * 2
    assert out["university_ko"].tolist() == ["건국대학교"] * 2


def test_duplicados_exactos_ignoran_el_numero_de_fila():
    df = raw([row(no=7, dept="Chemical Engineering"),
              row(no=23, dept="Chemical Engineering")])
    assert len(Cleaner().clean_dataframe(df)) == 1


def test_filas_que_solo_difieren_en_una_columna_descartada_se_conservan():
    # Dos programas distintos que solo se distinguen por "Remarks": el borrado
    # de duplicados debe ocurrir ANTES de descartar Remarks.
    df = raw([row(no=1, remarks="Portfolio required"),
              row(no=2, remarks="Interview required")])
    out = Cleaner(columns_to_drop=["Remarks"]).clean_dataframe(df)
    assert len(out) == 2
    assert "remarks" not in out.columns


def test_por_defecto_no_se_descarta_nada_y_se_renombran_url_y_facultad():
    df = raw([row(remarks="Portfolio required")])
    df["Website URL for detailed information"] = "https://example.edu"
    df["단과대학"] = "공과대학"
    out = Cleaner().clean_dataframe(df)
    assert {"remarks", "website_url", "college_ko"} <= set(out.columns)


def test_seleccion_de_columnas_por_nombre_original_o_interno():
    df = raw([row()])
    original = Cleaner(columns_to_drop=["MASTERS'"]).clean_dataframe(df)
    interno = Cleaner(columns_to_drop=["masters"]).clean_dataframe(df)
    assert "masters" not in original.columns
    assert "masters" not in interno.columns
    assert "doctoral" in original.columns
