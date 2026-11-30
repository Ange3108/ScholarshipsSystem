"""Pruebas del normalizador. Se ejecutan con:  python -m pytest -q"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from normalizer import Normalizer, match_key
import university_analyzer as ua


@pytest.fixture
def norm():
    return Normalizer()


def make(**columns):
    return pd.DataFrame(columns)


def test_match_key_ignora_formato():
    assert match_key("Chung-Ang Univ.") == match_key("chung ang  UNIVERSITY")
    assert match_key("Seoul National University of \nScience and Technology") \
        == match_key("Seoul National University of Science and Technology")
    assert match_key("Café") == "cafe"
    assert match_key("인공지능(AI)") == "인공지능 ai"  # el coreano no se rompe


def test_ubicacion_separa_region_y_ciudad(norm):
    df = make(campus_location=["Seoul / Nowon ", "Gyeongnam/Changwon", "Seoul", "Anseong"])
    out = norm.normalize(df)
    assert out["campus_location"].tolist() == [
        "Seoul / Nowon", "Gyeongnam / Changwon", "Seoul", "Anseong"]
    assert out["region"].tolist() == ["Seoul", "Gyeongnam", "Seoul", "Gyeonggi"]
    assert out["city"].tolist()[:2] == ["Nowon", "Changwon"]
    assert pd.isna(out["city"][2]) and out["city"][3] == "Anseong"
    assert norm.report.empty


def test_ubicacion_desconocida_va_al_reporte(norm):
    out = norm.normalize(make(campus_location=["Chuncheo", "Ansung", "Narnia"]))
    assert out["region"].isna().all()
    r = norm.report.set_index("value")
    assert r.loc["Chuncheo", "suggestion"] == "Chuncheon"   # errata evidente
    # Parecido pero NO igual (77): una pista falsa confunde más de lo que ayuda
    assert pd.isna(r.loc["Ansung", "suggestion"])
    assert pd.isna(r.loc["Narnia", "suggestion"])


def test_field_multiple_y_alias(norm):
    df = make(field=["Artificial Intelligence(AI)", "Engineering,\nSocial Science",
                     "Entertainment", "Social Sciences"],
              field_ko=[None, None, None, None])
    out = norm.normalize(df)
    assert out["fields"].tolist() == [
        ["Artificial Intelligence (AI)"], ["Engineering", "Social Science"],
        ["Entertainment & Sports"], ["Social Science"]]
    assert out["field"][1] == "Engineering / Social Science"
    assert norm.report.empty


def test_field_usa_coreano_si_falta_ingles(norm):
    out = norm.normalize(make(field=[None], field_ko=["공학"]))
    assert out["fields"][0] == ["Engineering"]


def test_field_desconocido_se_conserva_y_se_reporta(norm):
    out = norm.normalize(make(field=["Underwater Basket Weaving"], field_ko=[None]))
    assert out["field"][0] == "Underwater Basket Weaving"   # no se pierde
    assert norm.report["kind"].tolist() == ["field"]


def test_universidad_alias_y_carpeta_separada(norm):
    df = make(university=["SeoulTech", "SeoulTech"],
              university_name=["Seoul National University of \nScience and Technology", None])
    out = norm.normalize(df)
    assert out["university"][0] == "Seoul National University of Science and Technology"
    assert out["source_folder"].tolist() == ["SeoulTech", "SeoulTech"]
    assert out["university_id"][0] == "seoul-national-university-of-science-and-technology"


def test_universidad_se_une_por_nombre_coreano(norm):
    df = make(university_name=["Foo University", "Foo University", "Foo Univ"],
              university_ko=["푸대학교", "푸대학교", "푸대학교"])
    out = norm.normalize(df)
    assert out["university"].nunique() == 1


def test_universidad_parecida_solo_se_sugiere(norm):
    df = make(university_name=["Chung-Ang University", "Chungang University"])
    out = norm.normalize(df)
    assert out["university"].nunique() == 2            # NO las une sola
    assert norm.report["reason"].tolist() == ["nombre muy parecido"]


def test_universidades_distintas_no_se_sugieren(norm):
    df = make(university_name=["Seoul National University",
                               "Seoul National University of Science and Technology"])
    norm.normalize(df)
    assert norm.report.empty


def test_accept_y_save(norm, tmp_path):
    norm.aliases_path = tmp_path / "aliases.json"
    norm.accept("university", "Chungang University", "Chung-Ang University")
    norm.save()
    again = Normalizer(norm.aliases_path)
    out = again.normalize(make(university_name=["Chungang University", "Chung-Ang University"]))
    assert out["university"].nunique() == 1 and again.report.empty


@pytest.mark.parametrize("value, expected", [
    ("O", True), (" o ", True), ("○", True),
    ("X", False), ("×", False), ("-", False), (None, False),
])
def test_is_offered(value, expected):
    assert ua._is_offered(value) is expected
