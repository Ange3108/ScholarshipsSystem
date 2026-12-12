import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from programs import (build_programs, parse_languages, parse_requirement,  # noqa: E402
                      parse_starts)


@pytest.mark.parametrize("raw, langs, support", [
    ("Korean 100%", ["ko"], False),
    ("Korean/English", ["ko", "en"], False),
    ("English100%", ["en"], False),
    ("Korean\n(with English support/\ninstruction available)", ["ko"], True),
    ("a mix of Korean/English", ["ko", "en"], False),
    ("Korean 50%+Chiness 50%", ["ko", "zh"], False),
    ("Other Language", ["other"], False),
    ("X", [], False),
    ("-", [], False),
    (" ", [], False),
    (None, [], False),
    (float("nan"), [], False),
])
def test_parse_languages(raw, langs, support):
    assert parse_languages(raw) == (langs, support)


def test_requirement_topik_min():
    assert parse_requirement("TOPIK 3 or above")["topik_min"] == 3
    r = parse_requirement("TOPIK 4 or above or TOPIK3+English Language Profiency")
    assert r["topik_min"] == 3 and r["english_test"]


def test_requirement_english_only():
    r = parse_requirement("IELTS 5.5, TOEFL iBT 72 or above")
    assert r["topik_min"] is None and r["english_test"] and r["review"] is None


def test_requirement_invalid_topik_flagged():
    r = parse_requirement("TOPIK 7/8/9 or above")
    assert r["topik_min"] is None
    assert "7" in r["review"]


def test_requirement_misplaced_language_flagged():
    r = parse_requirement("Korean / English")
    assert r["review"] and r["requirement_raw"] is None


@pytest.mark.parametrize("raw", ["-", "X", None, ""])
def test_requirement_not_applicable(raw):
    r = parse_requirement(raw)
    assert r["requirement_raw"] is None and r["topik_min"] is None and not r["review"]


@pytest.mark.parametrize("raw, months", [
    ("March or September", ["March", "September"]),
    ("September", ["September"]),
    ("Spring,Fall", ["March", "September"]),
    ("March, September  2026", ["March", "September"]),
    ("August only", ["August"]),
    ("-", []),
    ("X", []),
    (None, []),
])
def test_parse_starts(raw, months):
    assert parse_starts(raw) == months


def _wide(**overrides):
    base = {
        "university_id": "u1", "university": "Alpha University",
        "university_ko": "알파", "campus_location": "Seoul",
        "department": "Computer Engineering", "department_ko": "컴공",
        "major": None, "major_ko": None, "college_ko": None,
        "field": "Engineering", "fields": ["Engineering"],
        "masters": "O", "language": "Korean", "topik": "TOPIK 3 or above",
        "program_starts": "March",
        "doctoral": "X", "language.1": None, "topik.1": None,
        "program_starts.1": None, "file name": "a.xlsx",
    }
    base.update(overrides)
    return base


def test_wide_to_long_one_row_per_level():
    wide = pd.DataFrame([_wide(doctoral="○", **{"language.1": "English",
                                                    "topik.1": "-",
                                                    "program_starts.1": "September"})])
    programs, _ = build_programs(wide)
    assert sorted(programs["level"]) == ["doctoral", "master"]
    doc = programs[programs["level"] == "doctoral"].iloc[0]
    assert doc["languages"] == ["en"] and doc["starts"] == ["September"]
    assert pd.isna(doc["topik_min"])


def test_rows_without_any_level_are_dropped():
    wide = pd.DataFrame([_wide(masters="X", doctoral="-")])
    programs, _ = build_programs(wide)
    assert programs.empty


def test_same_program_two_fields_merged():
    wide = pd.DataFrame([
        _wide(),
        _wide(field="Artificial Intelligence", fields=["Artificial Intelligence"]),
    ])
    programs, _ = build_programs(wide)
    assert len(programs) == 1
    assert programs.iloc[0]["fields"] == ["Engineering", "Artificial Intelligence"]


def test_different_tracks_not_merged():
    wide = pd.DataFrame([_wide(), _wide(language="English", topik="-")])
    programs, _ = build_programs(wide)
    assert len(programs) == 2
    assert programs["program_id"].nunique() == 2


def test_review_report():
    wide = pd.DataFrame([_wide(topik="TOPIK 7/8/9 or above")])
    _, review = build_programs(wide)
    assert len(review) == 1 and review.iloc[0]["level"] == "master"
