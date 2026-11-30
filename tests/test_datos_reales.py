"""Casos tomados de los 76 archivos reales (salida de main.py)."""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from cleaner import Cleaner
from normalizer import Normalizer


@pytest.fixture
def norm():
    return Normalizer()


# ----------------------------------------------------------------- fields

def test_salto_de_linea_dentro_de_un_nombre_no_lo_parte(norm):
    # Antes "Natural\nSciences" salia como dos fields: "Natural" y "Sciences".
    df = pd.DataFrame({"field": ["Natural\nSciences", "Humanities\n& Social Science"]})
    out = norm.normalize(df)
    assert out["fields"].tolist() == [["Natural Science"], ["Humanities", "Social Science"]]
    assert norm.report.empty


def test_alias_que_apunta_a_varios_fields(norm):
    df = pd.DataFrame({"field": ["Natural Science & Medicine", "Liberal Arts & Social Sciences",
                                 "Arts & Physical Education", "Engneering", "Korean Medicine"]})
    out = norm.normalize(df)
    assert out["fields"].tolist() == [
        ["Natural Science", "Medicine"], ["Humanities", "Social Science"],
        ["Entertainment & Sports"], ["Engineering"], ["Medicine"]]
    assert norm.report.empty


# ---------------------------------------------------------------- lugares

@pytest.mark.parametrize("raw, region, city", [
    ("Gyeongsangbuk-do/Andong", "Gyeongbuk", "Andong"),
    ("Chungcheong/ Jecheon", "Chungbuk", "Jecheon"),   # "Chungcheong" no es ciudad
    ("Mirae / Wonju", "Gangwon", "Wonju"),             # Mirae es el campus
    ("Shinchon / Seoul", "Seoul", "Shinchon"),         # orden invertido
    ("Gyeongsan / Gyeongbuk", "Gyeongbuk", "Gyeongsan"),
    ("Ssangmun Campus/Dobong gu", "Seoul", "Dobong gu"),
    ("Jurye/ Centum", "Busan", "Jurye"),
    ("Yong-in", "Gyeonggi", "Yong-in"),                # guion: igual que Yongin
    ("Ansan", "Gyeonggi", "Ansan"),                    # no es Asan (Chungnam)
    ("Sangju", "Gyeongbuk", "Sangju"),                 # no es Gwangju
    ("Ara", "Jeju", "Ara"),
])
def test_lugares_reales(norm, raw, region, city):
    out = norm.normalize(pd.DataFrame({"campus_location": [raw]}))
    assert out["region"][0] == region
    assert out["city"][0] == city
    assert norm.report.empty


# ----------------------------------------------------------- departamentos

def test_marcas_de_nota_en_departamento(norm):
    df = pd.DataFrame({"department": ["*Dept. of Arts", "#Dept. of Food & Drug",
                                      "* Dept. of Art Therapy", "Dept. of Law"]})
    out = norm.normalize(df)
    assert out["department"].tolist() == [
        "Dept. of Arts", "Dept. of Food & Drug", "Dept. of Art Therapy", "Dept. of Law"]


# ----------------------------------------------------------- universidades

def test_distinto_nombre_coreano_no_se_sugiere(norm):
    # Con 76 archivos, 17 de 18 sugerencias eran falsas ("Hanyang" vs "Konyang").
    df = pd.DataFrame({
        "university_name": ["Hanyang University", "Konyang University"],
        "university_ko": ["한양대학교", "건양대학교"],
    })
    norm.normalize(df)
    assert norm.report.empty


def test_sin_nombre_coreano_si_se_sugiere(norm):
    df = pd.DataFrame({"university_name": ["Hanyang University", "Konyang University"]})
    norm.normalize(df)
    assert len(norm.report) == 1


def test_kyunghee_se_une_por_nombre_coreano(norm):
    df = pd.DataFrame({
        "university_name": ["Kyung Hee University"] * 3 + ["KyungHee University"],
        "university_ko": ["경희대학교"] * 4,
    })
    out = norm.normalize(df)
    assert out["university"].nunique() == 1
    assert out["university"][0] == "Kyung Hee University"


# ----------------------------------------------------------------- cleaner

def test_encabezados_variantes_se_mapean():
    cleaner = Cleaner()
    df = pd.DataFrame(columns=[
        "No.", "Department (Major)", "학과명(major)", "Master's", "Doctoral",
        "Required official language test report at the time of application"])
    out = cleaner.change_column_names(cleaner.normalize_column_names(df))
    # El encabezado de Sogang es la misma columna que "topik" en los demás.
    assert {"department", "department_ko", "masters", "doctoral", "topik"} <= set(out.columns)


def test_dos_encabezados_al_mismo_destino_no_duplican_columnas():
    cleaner = Cleaner()
    df = pd.DataFrame(columns=["학과명(major)", "학과명"])
    out = cleaner.change_column_names(cleaner.normalize_column_names(df))
    assert out.columns.is_unique
    assert list(out.columns) == ["department_ko", "학과명"]


def test_especialidad_no_se_confunde_con_departamento():
    cleaner = Cleaner()
    df = pd.DataFrame(columns=["학과명", "전공명"])
    out = cleaner.change_column_names(cleaner.normalize_column_names(df))
    assert list(out.columns) == ["department_ko", "major_ko"]


def test_campus_con_dos_ortografias_se_unifica(norm):
    df = pd.DataFrame({"campus_location": ["Shinchon / Seoul", "Sinchon / Seoul"]})
    out = norm.normalize(df)
    assert out["campus_location"].nunique() == 1
    assert out["campus_location"][0] == "Shinchon / Seoul"


def test_libreria_faltante_da_mensaje_corto(monkeypatch, caplog):
    import reader
    def sin_xlrd(source, nrows=None):
        raise ImportError("Install xlrd", name="xlrd")
    monkeypatch.setattr(reader, "read_file", sin_xlrd)
    assert reader.read_files([Path("archivo.xls")]) == []
    record = caplog.records[-1]
    assert "xlrd" in record.getMessage()
    assert "pip install" in record.getMessage()
    assert record.exc_info is None          # sin traceback gigante


def test_topik_distribution_agrupa_por_universidad():
    import university_analyzer as ua
    df = pd.DataFrame({"university": ["A", "A", "B"],
                       "department": ["x", "y", "z"],
                       "topik": ["TOPIK 3", "TOPIK 3", "TOPIK 4"]})
    out = ua.topik_distribution(df)
    assert out[("A", "TOPIK 3")] == 2


def test_missing_columns_detecta_encabezado_desconocido():
    cleaner = Cleaner()
    ok = pd.DataFrame(columns=[
        "University\n(대학알리미 공시 명칭)", "Campus Location", "Department (Major)",
        "Field of Study\n(Division)", "Masters'", "Doctoral",
        "Medium of Instruction", "Required TOPIK for Admission after Language Program"])
    assert cleaner.missing_columns(ok) == []
    raro = ok.rename(columns={"Doctoral": "PhD course"})
    assert cleaner.missing_columns(raro) == ["doctoral"]
