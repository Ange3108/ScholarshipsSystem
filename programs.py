"""Formato largo: una fila por programa y nivel (maestría o doctorado).

El Excel trae cada departamento en UNA fila con dos bloques de columnas:

    maestría : masters  | language   | topik   | program_starts
    doctorado: doctoral | language.1 | topik.1 | program_starts.1

Aquí cada bloque pasa a ser una fila propia (columna `level`), y los textos
libres se convierten en datos que se pueden filtrar:

    "Korean\\n(with English support/ instruction available)"
        -> languages = ["ko"], english_support = True
    "TOPIK 4 or above or TOPIK3+English Language Profiency"
        -> topik_min = 3, english_test = True
    "Spring,Fall"
        -> starts = ["March", "September"]

Siempre se conserva el texto original (language_raw, requirement_raw,
starts_raw) para el detalle de cada programa.
"""

import hashlib
import logging
import re

import pandas as pd

from normalizer import compact_key
from university_analyzer import _is_offered as is_offered

logger = logging.getLogger(__name__)

# Columnas del DataFrame ancho que corresponden a cada nivel.
LEVEL_COLUMNS = {
    "master": {"offered": "masters", "language": "language",
               "requirement": "topik", "starts": "program_starts"},
    "doctoral": {"offered": "doctoral", "language": "language.1",
                 "requirement": "topik.1", "starts": "program_starts.1"},
}

# Columnas que describen al programa: nombre en el DataFrame ancho -> nombre aquí.
IDENTITY_COLUMNS = {
    "university_id": "university_id",
    "university": "university",
    "university_ko": "university_ko",
    "campus_location": "campus_location",
    "region": "region",
    "city": "city",
    "department": "department",
    "department_ko": "department_ko",
    "major": "major",
    "major_ko": "major_ko",
    "college_ko": "college_ko",
    "field": "field",
    "fields": "fields",
    "embassy track type": "embassy_track",
    "univ. track applicable programs": "univ_track",
    "remarks": "remarks",
    "website_url": "website_url",
    "file name": "source_file",
}

LANGUAGE_PATTERNS = [
    ("ko", r"korean"),
    ("en", r"english"),
    ("zh", r"chin(?:ese|ess)"),     # en los datos hay "Chiness"
    ("ja", r"japanese"),
    ("de", r"german"),
    ("fr", r"french"),
    ("es", r"spanish"),
    ("other", r"other language"),
]
ENGLISH_TEST = re.compile(r"ielts|toefl|teps|toeic|english language profi", re.I)
TOPIK_LEVEL = re.compile(r"topik\s*(?:level\s*)?(\d)", re.I)
MAX_TOPIK = 6   # el TOPIK II llega hasta el nivel 6
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
NOT_APPLICABLE = {"-", "x", "×"}   # "-", "X" y "×" significan "no aplica"


# --------------------------------------------------------------------------
# Convertir texto libre en datos
# --------------------------------------------------------------------------

def _text(value) -> str | None:
    """Texto sin saltos ni espacios sobrantes; None si está vacío o es 'no aplica'."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    text = re.sub(r"\s+", " ", str(value)).strip()
    if not text or text.lower() in NOT_APPLICABLE:
        return None
    return text


def parse_languages(value) -> tuple[list[str], bool]:
    """Idiomas de enseñanza y si hay apoyo en inglés.

    El paréntesis "(with English support/instruction available)" NO significa
    que se enseñe en inglés, solo que hay apoyo; por eso se separa.
    """
    text = _text(value)
    if text is None:
        return [], False
    low = text.lower()
    support = bool(re.search(r"english support|instruction available", low))
    main = re.sub(r"\(.*?\)", " ", low)
    return [code for code, pattern in LANGUAGE_PATTERNS if re.search(pattern, main)], support


def parse_requirement(value) -> dict:
    """Requisito de idioma de ingreso.

    topik_min: el nivel TOPIK más bajo que aparece en cualquiera de las
        opciones aceptadas ("TOPIK 4 or above or TOPIK3+English" -> 3).
    english_test: el texto menciona IELTS, TOEFL, TEPS, TOEIC o un examen de
        inglés. No dice si es alternativa u obligatorio: para eso está el texto.
    review: nota cuando el valor es sospechoso y conviene revisarlo.
    """
    text = _text(value)
    result = {"original": text, "requirement_raw": text, "topik_min": None,
              "english_test": False, "review": None}
    if text is None:
        return result

    levels = [int(n) for n in TOPIK_LEVEL.findall(text)]
    result["english_test"] = bool(ENGLISH_TEST.search(text))

    if not levels and not result["english_test"] and parse_languages(text)[0]:
        # Ej.: "Korean / English" en la columna de TOPIK (fila desplazada).
        result["requirement_raw"] = None
        result["review"] = "idioma de enseñanza en la columna de requisito"
        return result

    valid = [n for n in levels if 1 <= n <= MAX_TOPIK]
    invalid = [n for n in levels if n > MAX_TOPIK]
    if valid:
        result["topik_min"] = min(valid)
    if invalid:
        result["review"] = f"TOPIK {invalid[0]} no existe (el máximo es {MAX_TOPIK})"
    return result


def parse_starts(value) -> list[str]:
    """Meses de inicio. 'Spring' es marzo y 'Fall' septiembre (calendario coreano)."""
    text = _text(value)
    if text is None:
        return []
    low = re.sub(r"spring", "march", text.lower())
    low = re.sub(r"fall|autumn", "september", low)
    return [m for m in MONTHS if re.search(rf"\b{m.lower()}", low)]


# --------------------------------------------------------------------------
# De ancho a largo
# --------------------------------------------------------------------------

def _series(df: pd.DataFrame, name: str) -> pd.Series:
    """La columna si existe; si no, una serie vacía (otras becas pueden no traerla)."""
    if name in df.columns:
        return df[name]
    return pd.Series([None] * len(df), index=df.index, dtype=object)


def _identity(df: pd.DataFrame) -> pd.DataFrame:
    ident = pd.DataFrame({new: _series(df, old) for old, new in IDENTITY_COLUMNS.items()})
    ident["embassy_track"] = ident["embassy_track"].map(_text)
    return ident


def _level_rows(df: pd.DataFrame, level: str, cols: dict, ident: pd.DataFrame):
    """Filas de un nivel: solo los programas donde ese nivel se ofrece."""
    offered = _series(df, cols["offered"]).map(is_offered).astype(bool)
    part = df[offered]
    language = _series(part, cols["language"])
    parsed_languages = language.map(parse_languages)
    parsed_requirement = _series(part, cols["requirement"]).map(parse_requirement)
    starts = _series(part, cols["starts"])

    out = pd.DataFrame({
        "level": level,
        "languages": parsed_languages.map(lambda t: t[0]),
        "english_support": parsed_languages.map(lambda t: t[1]),
        "language_raw": language.map(_text),
        "topik_min": parsed_requirement.map(lambda r: r["topik_min"]).astype("Int64"),
        "english_test": parsed_requirement.map(lambda r: r["english_test"]),
        "requirement_raw": parsed_requirement.map(lambda r: r["requirement_raw"]),
        "starts": starts.map(parse_starts),
        "starts_raw": starts.map(_text),
    }, index=part.index)

    review = []
    for idx, result in parsed_requirement.items():
        if result["review"]:
            review.append({
                "source_file": ident.at[idx, "source_file"],
                "university": ident.at[idx, "university"],
                "department": ident.at[idx, "department"],
                "level": level,
                "note": result["review"],
                "value": result["original"],
            })
    return ident.loc[part.index].join(out), review


def _union(lists) -> list:
    """Une listas sin repetir, conservando el orden."""
    merged: list = []
    for items in lists:
        for item in (items if isinstance(items, list) else []):
            if item not in merged:
                merged.append(item)
    return merged


def _key(df: pd.DataFrame, column: str) -> pd.Series:
    """Llave comparable de una columna de texto (ignora espacios y signos)."""
    return _series(df, column).map(lambda v: "" if v is None or pd.isna(v) else compact_key(v))


def merge_same_program(programs: pd.DataFrame) -> pd.DataFrame:
    """Une las filas que son el mismo programa y solo difieren en el field.

    Ej.: Computer Engineering aparece bajo "Engineering" y bajo "Artificial
    Intelligence (AI)"; queda una fila con los dos fields. Si difieren en el
    idioma, el requisito, los inicios o la pista (A/B), NO se unen: son
    modalidades distintas del mismo departamento y se conservan por separado.
    """
    parts = [programs["university_id"].astype(str), programs["level"]]
    for column in ("campus_location", "department", "department_ko",
                   "major", "major_ko", "college_ko"):
        parts.append(_key(programs, column))
    same_program = parts[0]
    for part in parts[1:]:
        same_program = same_program + "|" + part

    def as_text(column: str) -> pd.Series:
        return programs[column].map(lambda v: "" if v is None or v is pd.NA or
                                    (not isinstance(v, (list, str)) and pd.isna(v)) else str(v))

    same_track = (
        programs["languages"].map("+".join) + "#"
        + as_text("topik_min") + "#"
        + as_text("english_test") + "#"
        + programs["starts"].map("+".join) + "#"
        + as_text("embassy_track") + "#"
        + as_text("univ_track")
    )

    work = programs.assign(_program=same_program, _track=same_track)
    grouped = work.groupby(["_program", "_track"], sort=False)

    columns = [c for c in programs.columns if c != "fields"]
    merged = grouped[columns].first()          # el primer valor no vacío de cada columna
    fields = {name: _union(group["fields"]) for name, group in grouped}
    merged["fields"] = [fields[name] for name in merged.index]
    merged["field"] = [
        " / ".join(f) if f else original
        for f, original in zip(merged["fields"], merged["field"])
    ]
    merged.insert(0, "program_id", [
        f"{uid}-{hashlib.md5(f'{program}#{track}'.encode()).hexdigest()[:8]}"
        for (program, track), uid in zip(merged.index, merged["university_id"])
    ])
    return merged.reset_index(drop=True)


def build_programs(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Convierte el DataFrame ancho (ya limpio y normalizado) a formato largo.

    Returns:
        programs: una fila por programa y nivel.
        review: valores de requisito sospechosos que conviene revisar.
    """
    ident = _identity(df)
    frames, review_rows = [], []
    for level, cols in LEVEL_COLUMNS.items():
        rows, review = _level_rows(df, level, cols, ident)
        frames.append(rows)
        review_rows += review

    none_offered = ~(
        _series(df, "masters").map(is_offered) | _series(df, "doctoral").map(is_offered))
    if none_offered.any():
        logger.info("%d filas no ofrecen maestría ni doctorado y se omiten.",
                    int(none_offered.sum()))

    programs = pd.concat(frames)
    before = len(programs)
    programs = merge_same_program(programs)
    logger.info("%d filas de nivel -> %d programas (se unieron %d por tener solo "
                "field distinto).", before, len(programs), before - len(programs))
    programs = programs.sort_values(["university", "department", "level"],
                                    kind="stable", ignore_index=True)

    review = pd.DataFrame(review_rows, columns=[
        "source_file", "university", "department", "level", "note", "value"])
    return programs, review
