"""Diagnóstico de los datos.

Ejecuta el pipeline completo y guarda en diagnostico.txt los casos que
conviene revisar. No modifica ningún dato.

Uso:   python diagnostico.py
Luego adjunta diagnostico.txt para decidir los ajustes.
"""

from collections import Counter
from pathlib import Path

import pandas as pd

import main
from cleaner import Cleaner
from reader import clean_header, read_folder

OUTPUT = Path(__file__).parent / "diagnostico.txt"
KEYS = list(main.ESSENTIAL_KEYS)
PROGRAM_KEYS = list(main.PROGRAM_KEYS)
# Columnas que casi siempre difieren entre filas y no ayudan a distinguirlas.
IGNORED = {"no.", "file name", "source_folder"}


def run(data_dirs=None) -> Path:
    data_dirs = main.DATA_DIRS if data_dirs is None else data_dirs
    df = main.build_dataset(data_dirs)
    cleaner = Cleaner()
    lines: list[str] = []

    def section(title: str) -> None:
        lines.extend(["", "=" * 72, title, "=" * 72])

    def show(obj) -> None:
        lines.append(obj if isinstance(obj, str) else obj.to_string())

    def present(columns) -> list[str]:
        return [c for c in columns if c in df.columns]

    # 1. Archivos con columnas clave que no se reconocieron ------------------
    section("1. ARCHIVOS CON COLUMNAS CLAVE SIN MAPEAR (encabezados reales)")
    found = False
    for folder in data_dirs:
        for raw in read_folder(folder):
            missing = cleaner.missing_columns(raw)
            if missing:
                found = True
                show(f"* {raw['File Name'].iloc[0]}")
                show(f"  faltan: {missing}")
                headers = [clean_header(c) for c in raw.columns
                           if not str(c).startswith("Unnamed")]
                show(f"  encabezados: {headers}")
    if not found:
        show("(ninguno)")

    # 2. Filas sin universidad, campus o departamento -----------------------
    section("2. FILAS SIN UNIVERSIDAD, CAMPUS O DEPARTAMENTO")
    no_keys = df[df[present(KEYS)].isna().any(axis=1)]
    show(f"{len(no_keys)} filas")
    if len(no_keys):
        show(no_keys["file name"].value_counts())
        show("")
        show(no_keys[present(["file name", "no.", "university", "campus_location",
                              "department", "department_ko", "masters", "doctoral"])]
             .head(20))

    # 3. Filas repetidas: ¿qué columna las distingue? ------------------------
    section("3. FILAS DEL MISMO PROGRAMA (universidad, campus, departamento, "
            "especialidad, niveles e idioma)")
    with_keys = df.dropna(subset=present(KEYS))
    repeated = with_keys[with_keys.duplicated(subset=present(PROGRAM_KEYS), keep=False)]
    groups = list(repeated.groupby(present(PROGRAM_KEYS), dropna=False))
    show(f"{len(repeated)} filas en {len(groups)} grupos")
    differs: Counter = Counter()
    examples: dict[str, tuple] = {}
    for _, group in groups:
        columns = [c for c in group.columns
                   if c not in IGNORED and c not in PROGRAM_KEYS
                   and group[c].astype(str).nunique() > 1]
        differs.update(columns or ["(ninguna: filas idénticas)"])
        examples.setdefault(group["file name"].iloc[0], (group, columns))
    show("")
    show("Columnas que distinguen a las filas dentro de cada grupo (cuántos grupos):")
    for column, n in differs.most_common(15):
        show(f"  {n:5d}  {column}")
    show("")
    show("Un ejemplo por archivo:")
    for name, (group, columns) in list(examples.items())[:12]:
        show(f"* {name}")
        show(group[present(["department"] + columns[:4])].head(4))

    # 4. Columnas que no son estándar ---------------------------------------
    section("4. COLUMNAS NO ESTÁNDAR (filas con datos)")
    standard = set(Cleaner.COLUMN_MAPPING.values()) | IGNORED | {
        "university", "university_id", "region", "city", "fields"}
    for column in df.columns:
        if column not in standard:
            show(f"  {int(df[column].notna().sum()):5d}  {column}")

    # 5. Valores crudos que hay que normalizar al pasar a formato largo -----
    section("5. VALORES CRUDOS (repr, para ver saltos de línea y espacios)")
    for column in present(["masters", "doctoral", "program_starts", "language",
                           "language.1", "topik", "topik.1",
                           "language_test_at_application", "embassy track type"]):
        show(f"\n-- {column}: {df[column].nunique(dropna=False)} valores distintos")
        show(df[column].map(repr).value_counts(dropna=False).head(30))

    OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nDiagnóstico guardado en {OUTPUT}")
    return OUTPUT


if __name__ == "__main__":
    run()
