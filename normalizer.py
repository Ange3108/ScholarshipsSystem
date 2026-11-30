"""Normalización de nombres de universidades, ubicaciones y fields of study.

Idea general: el mismo dato llega escrito de varias formas ("Seoul / Nowon ",
"Seoul/Nowon") y queremos una sola forma canónica para poder agrupar y buscar.

Cada nombre pasa por tres niveles, del más seguro al menos seguro:

  1. Limpieza de texto: espacios, mayúsculas, acentos, "Univ." -> "University".
  2. Alias: equivalencias que TÚ declaras en aliases.json.
  3. Coincidencia aproximada: si un nombre se parece a otro, NO se une solo;
     se agrega al reporte como sugerencia para que decidas.

Lo que decides se guarda con `accept()` + `save()` y no se vuelve a preguntar.

En aliases.json un alias de field puede apuntar a VARIOS fields con una lista:
    "Humanities & Social Science": ["Humanities", "Social Science"]
"""

import json
import re
import unicodedata
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process

from reader import clean_header as clean_text

ALIASES_PATH = Path(__file__).parent / "aliases.json"

# Qué tan parecidos (0-100) deben ser dos nombres para sugerirlos.
# Universidades: más estricto, porque "Korea University" y "Korean University"
# podrían ser instituciones distintas y unirlas por error es difícil de notar.
UNIVERSITY_CUTOFF = 88
# Fields y lugares: son solo pistas, pero una pista equivocada confunde. Con
# 75 los datos reales dieron sugerencias falsas: Ansan -> Asan (89),
# Sangju -> Gwangju (77), Yangsan -> Gyeongsan (75). Con 90 solo quedan las
# erratas evidentes (Cheoan -> Cheonan = 92, Engneering -> Engineering = 95).
SHORT_CUTOFF = 90

WORD_ALIASES = {"univ": "university", "intl": "international"}


def match_key(text) -> str:
    """Llave para COMPARAR nombres (no para mostrarlos).

    'Chung-Ang Univ.' y 'chung ang university' dan la misma llave.
    """
    # Quita acentos (é -> e) sin romper el coreano: se descompone, se quitan
    # las marcas combinantes y se vuelve a componer.
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = unicodedata.normalize("NFC", text)

    text = text.casefold().replace("&", " and ")
    text = re.sub(r"[^\w\s]|_", " ", text)  # puntuación -> espacio
    return " ".join(WORD_ALIASES.get(w, w) for w in text.split())


def compact_key(text) -> str:
    """match_key sin espacios: 'Yong-in' y 'Yongin', o 'Chung Ang' y 'Chungang',
    dan la misma llave. Se usa para lugares y para comparar universidades."""
    return match_key(text).replace(" ", "")


class Normalizer:

    def __init__(self, aliases_path: Path | str = ALIASES_PATH):
        self.aliases_path = Path(aliases_path)
        with open(self.aliases_path, encoding="utf-8") as f:
            self.aliases: dict[str, dict] = json.load(f)
        self._rows: list[dict] = []
        self.report = self._build_report()

    # ------------------------------------------------------------------
    # Alias y decisiones del usuario
    # ------------------------------------------------------------------

    def _index(self, kind: str, key=match_key) -> dict:
        """Alias de un tipo con las llaves ya pasadas por `key`.

        En el JSON se escriben con su ortografía natural ("Social Sciences");
        aquí se indexan por llave para que no importen mayúsculas ni signos.
        """
        return {key(k): v for k, v in self.aliases.get(kind, {}).items()}

    def accept(self, kind: str, value: str, canonical) -> None:
        """Registra una decisión: `value` significa `canonical`.

        kind: "university", "field", "region", "place_region" o "campus".
        canonical: un nombre, o una lista de nombres (solo para "field").
        """
        self.aliases.setdefault(kind, {})[value] = canonical

    def save(self) -> None:
        """Guarda las decisiones en aliases.json."""
        with open(self.aliases_path, "w", encoding="utf-8") as f:
            json.dump(self.aliases, f, ensure_ascii=False, indent=2)
            f.write("\n")

    # ------------------------------------------------------------------
    # Reporte de nombres dudosos
    # ------------------------------------------------------------------

    def _note(self, kind, value, suggestion, score, reason, n_rows) -> None:
        self._rows.append({
            "kind": kind, "value": value, "suggestion": suggestion,
            "score": score, "reason": reason, "n_rows": int(n_rows),
        })

    def _build_report(self) -> pd.DataFrame:
        columns = ["kind", "value", "suggestion", "score", "reason", "n_rows"]
        report = pd.DataFrame(self._rows, columns=columns)
        return report.sort_values(["kind", "n_rows"], ascending=[True, False],
                                  ignore_index=True)

    @staticmethod
    def _suggest(value: str, choices: dict[str, str], cutoff: int, key=match_key):
        """Busca el nombre conocido más parecido.

        choices: llave -> nombre a mostrar (las llaves deben estar hechas con
        la misma función `key` que se usa para `value`).
        """
        hit = process.extractOne(key(value), list(choices),
                                 scorer=fuzz.ratio, score_cutoff=cutoff)
        return (choices[hit[0]], round(hit[1])) if hit else (None, None)

    # ------------------------------------------------------------------
    # Normalización por campo
    # ------------------------------------------------------------------

    def _universities(self, df: pd.DataFrame) -> pd.DataFrame:
        source = "university_name" if "university_name" in df.columns else "university"
        if source not in df.columns:
            return df
        if source == "university_name" and "university" in df.columns:
            # La columna 'university' que trae el reader es el nombre de la
            # carpeta; se conserva aparte porque el nombre bueno viene del Excel.
            df = df.rename(columns={"university": "source_folder"})

        index = self._index("university")
        seen: dict[str, str] = {}  # llave -> primera forma limpia vista

        def resolve(name):
            if pd.isna(name):
                return name
            key = match_key(name)
            return index.get(key) or seen.setdefault(key, clean_text(name))

        df["university"] = df[source].map(resolve)

        # Regla más fuerte: si dos nombres comparten el mismo nombre coreano,
        # SON la misma universidad. Se unen sin preguntar (y se informa).
        if "university_ko" in df.columns:
            for _, group in df.groupby("university_ko"):
                names = group["university"].value_counts()
                if len(names) > 1:
                    best = names.index[0]
                    for other, n in names.iloc[1:].items():
                        self._note("university", other, best, 100,
                                   "unido por nombre coreano", n)
                    df.loc[group.index, "university"] = best

        # Regla débil: nombres parecidos. Solo se sugiere.
        counts = df["university"].value_counts()
        names = sorted(counts.index)

        # Nombres coreanos de cada universidad. Si dos universidades tienen
        # nombres coreanos DISTINTOS, son distintas con certeza y no tiene
        # sentido sugerirlas (casi todas se llaman "X National University").
        korean: dict[str, set] = {}
        if "university_ko" in df.columns:
            korean = (df.dropna(subset=["university", "university_ko"])
                        .groupby("university")["university_ko"].agg(set).to_dict())

        for i, a in enumerate(names):
            for b in names[i + 1:]:
                ka, kb = korean.get(a), korean.get(b)
                if ka and kb and ka.isdisjoint(kb):
                    continue
                score = fuzz.ratio(compact_key(a), compact_key(b))
                if score >= UNIVERSITY_CUTOFF:
                    self._note("university", a, b, round(score),
                               "nombre muy parecido", counts[a])
        return df

    def _locations(self, df: pd.DataFrame) -> pd.DataFrame:
        if "campus_location" not in df.columns:
            return df
        # Para lugares se compara sin espacios: "Yong-in" == "Yongin".
        regions = self._index("region", compact_key)
        places = self._index("place_region", compact_key)
        known = {**{compact_key(k): k for k in self.aliases.get("place_region", {})},
                 **{compact_key(k): k for k in self.aliases.get("region", {})}}

        # Variantes de escritura de un mismo campus ("Sinchon" -> "Shinchon").
        campus = self._index("campus", compact_key)

        cache: dict[str, tuple] = {}
        for raw, n in df["campus_location"].dropna().value_counts().items():
            parts = [p for p in (clean_text(x) for x in re.split(r"[/,;\n]", raw))
                     if compact_key(p)]
            parts = [campus.get(compact_key(p), p) for p in parts]
            keys = [compact_key(p) for p in parts]

            region = next((regions[k] for k in keys if k in regions), None)
            # Ciudad: la primera parte que sea un lugar conocido ("Mirae / Wonju"
            # -> Wonju); si ninguna lo es, la primera que no sea una región.
            place = next((p for p, k in zip(parts, keys) if k in places), None)
            if region is None and place is not None:
                region = places[compact_key(place)]
            city = place or next((p for p, k in zip(parts, keys) if k not in regions), None)

            if region is None:
                hint, score = self._suggest(parts[-1] if parts else raw, known,
                                            SHORT_CUTOFF, compact_key)
                self._note("location", clean_text(raw), hint, score,
                           "lugar sin región conocida", n)
            cache[raw] = (" / ".join(parts), region, city)

        mapped = df["campus_location"].map(cache)
        df["campus_location"] = mapped.map(lambda t: t[0] if isinstance(t, tuple) else pd.NA)
        df["region"] = mapped.map(lambda t: t[1] if isinstance(t, tuple) else pd.NA)
        df["city"] = mapped.map(lambda t: t[2] if isinstance(t, tuple) else pd.NA)
        return df

    def _fields(self, df: pd.DataFrame) -> pd.DataFrame:
        if "field" not in df.columns:
            return df
        index = self._index("field")
        # Para sugerir, cada alias se muestra como texto ("A / B" si son varios).
        choices = {k: " / ".join(v) if isinstance(v, list) else v
                   for k, v in index.items()}

        raw = df["field"]
        if "field_ko" in df.columns:
            raw = raw.fillna(df["field_ko"])  # sin inglés, se usa el coreano

        cache: dict[str, list[str]] = {}
        unknown: dict[str, int] = {}
        for value, n in raw.dropna().value_counts().items():
            # Una celda puede traer varios fields: "Engineering,\nSocial Science".
            # Solo se separa por coma, punto y coma o "/". NO por salto de línea
            # (a veces parte un nombre: "Natural\nSciences") ni por "&" o "and"
            # ("Entertainment & Sports" es un solo field).
            parts = [p for p in (clean_text(x) for x in re.split(r"[,;/]", value)) if p]
            names: list[str] = []
            for part in parts:
                found = index.get(match_key(part))
                if found is None:
                    found = part
                    unknown[part] = unknown.get(part, 0) + n
                for name in (found if isinstance(found, list) else [found]):
                    if name not in names:
                        names.append(name)
            cache[value] = names

        for value, n in unknown.items():
            hint, score = self._suggest(value, choices, SHORT_CUTOFF)
            self._note("field", value, hint, score, "field sin alias", n)

        lists = raw.map(lambda v: cache.get(v, []))
        df["fields"] = lists
        df["field"] = lists.map(lambda names: " / ".join(names) if names else pd.NA)
        return df

    def _departments(self, df: pd.DataFrame) -> pd.DataFrame:
        # Los departamentos no llevan alias: solo se limpian espacios, saltos
        # y las marcas de nota al inicio ("*Dept. of Arts", "#Dept. of ...").
        def clean(value):
            if pd.isna(value):
                return value
            return re.sub(r"^[\s*#]+", "", clean_text(value))

        for column in ("department", "department_ko"):
            if column in df.columns:
                df[column] = df[column].map(clean)
        return df

    # ------------------------------------------------------------------

    def normalize(self, df: pd.DataFrame) -> pd.DataFrame:
        """Devuelve una copia del DataFrame con los nombres normalizados.

        Columnas que crea o reemplaza:
          university, university_id, campus_location, region, city,
          field (texto), fields (lista), department.
        Los casos dudosos quedan en `self.report`.
        """
        self._rows = []
        df = df.copy()
        df = self._universities(df)
        df = self._locations(df)
        df = self._fields(df)
        df = self._departments(df)
        if "university" in df.columns:
            df["university_id"] = df["university"].map(
                lambda n: n if pd.isna(n) else match_key(n).replace(" ", "-"))
        self.report = self._build_report()
        return df
