"""Normalización de nombres de universidades, ubicaciones y fields of study.

Idea general: el mismo dato llega escrito de varias formas ("Seoul / Nowon ",
"Seoul/Nowon") y queremos una sola forma canónica para poder agrupar y buscar.

Cada nombre pasa por tres niveles, del más seguro al menos seguro:

  1. Limpieza de texto: espacios, mayúsculas, acentos, "Univ." -> "University".
  2. Alias: equivalencias que TÚ declaras en aliases.json.
  3. Coincidencia aproximada: si un nombre se parece a otro, NO se une solo;
     se agrega al reporte como sugerencia para que decidas.

Lo que decides se guarda con `accept()` + `save()` y no se vuelve a preguntar.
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
# Fields y lugares: listas cortas y cerradas, y son solo pistas; con nombres
# tan cortos un par de letras ya baja mucho el puntaje (Ansung/Anseong = 77).
SHORT_CUTOFF = 75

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


class Normalizer:

    def __init__(self, aliases_path: Path | str = ALIASES_PATH):
        self.aliases_path = Path(aliases_path)
        with open(self.aliases_path, encoding="utf-8") as f:
            self.aliases: dict[str, dict[str, str]] = json.load(f)
        self._rows: list[dict] = []
        self.report = self._build_report()

    # ------------------------------------------------------------------
    # Alias y decisiones del usuario
    # ------------------------------------------------------------------

    def _index(self, kind: str) -> dict[str, str]:
        """Alias de un tipo con las llaves ya pasadas por match_key.

        En el JSON se escriben con su ortografía natural ("Social Sciences");
        aquí se indexan por llave para que no importen mayúsculas ni signos.
        """
        return {match_key(k): v for k, v in self.aliases.get(kind, {}).items()}

    def accept(self, kind: str, value: str, canonical: str) -> None:
        """Registra una decisión: `value` significa `canonical`.

        kind: "university", "field", "region" o "place_region".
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
    def _suggest(value: str, choices: dict[str, str], cutoff: int):
        """Busca el nombre conocido más parecido. choices: llave -> nombre."""
        hit = process.extractOne(match_key(value), list(choices),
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
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                score = fuzz.ratio(match_key(a), match_key(b))
                if score >= UNIVERSITY_CUTOFF:
                    self._note("university", a, b, round(score),
                               "nombre muy parecido", counts[a])
        return df

    def _locations(self, df: pd.DataFrame) -> pd.DataFrame:
        if "campus_location" not in df.columns:
            return df
        regions = self._index("region")
        places = self._index("place_region")
        known_places = {**{match_key(k): k for k in self.aliases.get("place_region", {})},
                        **{match_key(k): k for k in self.aliases.get("region", {})}}

        cache: dict[str, tuple] = {}
        for raw, n in df["campus_location"].dropna().value_counts().items():
            parts = [p for p in (clean_text(x) for x in re.split(r"[/,;\n]", raw))
                     if match_key(p)]
            region = next((regions[match_key(p)] for p in parts
                           if match_key(p) in regions), None)
            if region is None:
                region = next((places[match_key(p)] for p in parts
                               if match_key(p) in places), None)
            # La ciudad/distrito es la primera parte que no es una región.
            city = next((p for p in parts if match_key(p) not in regions), None)
            if region is None:
                hint, score = self._suggest(parts[-1] if parts else raw,
                                            known_places, SHORT_CUTOFF)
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

        raw = df["field"]
        if "field_ko" in df.columns:
            raw = raw.fillna(df["field_ko"])  # sin inglés, se usa el coreano

        cache: dict[str, list[str]] = {}
        unknown: dict[str, int] = {}
        for value, n in raw.dropna().value_counts().items():
            # Una celda puede traer varios fields: "Engineering,\nSocial Science".
            # No se separa por "&" ni "and" porque "Entertainment & Sports" es uno solo.
            parts = [p for p in (clean_text(x) for x in re.split(r"[,;/\n]", value)) if p]
            names: list[str] = []
            for part in parts:
                name = index.get(match_key(part))
                if name is None:
                    name = part
                    unknown[part] = unknown.get(part, 0) + n
                if name not in names:
                    names.append(name)
            cache[value] = names

        for value, n in unknown.items():
            hint, score = self._suggest(value, index, SHORT_CUTOFF)
            self._note("field", value, hint, score, "field sin alias", n)

        lists = raw.map(lambda v: cache.get(v, []))
        df["fields"] = lists
        df["field"] = lists.map(lambda names: " / ".join(names) if names else pd.NA)
        return df

    def _departments(self, df: pd.DataFrame) -> pd.DataFrame:
        # Los departamentos no llevan alias: solo se limpian espacios y saltos.
        for column in ("department", "department_ko"):
            if column in df.columns:
                df[column] = df[column].map(
                    lambda v: v if pd.isna(v) else clean_text(v))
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
