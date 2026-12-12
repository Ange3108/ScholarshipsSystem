"""Script principal: lee todos los Excel de las universidades,
los limpia y devuelve un único DataFrame consolidado."""

import logging
from pathlib import Path

import pandas as pd

from reader import read_folder
from cleaner import Cleaner
from normalizer import Normalizer
from programs import build_programs
import university_analyzer as ua

# Carpetas con los archivos de entrada: todas las que se llamen
# "University Information(General)_1", "_2", "_3"... junto a este script
# (relativas al script, no al directorio desde el que se ejecuta).
DATA_DIRS = sorted(
    p for p in Path(__file__).parent.glob("University Information(General)_*")
    if p.is_dir()
)

# Sin estos tres datos una fila no se puede identificar.
ESSENTIAL_KEYS = ("university_id", "campus_location", "department")
# Un programa se identifica además por su nombre coreano, su especialidad, los
# niveles que ofrece y el idioma: filas que difieren en eso no son repetidas.
PROGRAM_KEYS = ESSENTIAL_KEYS + (
    "department_ko", "major_ko", "masters", "doctoral", "language", "language.1")

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def build_dataset(data_dirs=None) -> pd.DataFrame:
    """Lee, limpia y normaliza todos los archivos y devuelve un único DataFrame.

    Es el pipeline completo en una sola función para poder usarlo desde
    main(), desde diagnostico.py y, más adelante, desde la GUI.
    """
    if data_dirs is None:
        data_dirs = DATA_DIRS

    # 1. Leer todos los archivos de las carpetas
    dataframes = []
    for folder in data_dirs:
        dataframes += read_folder(folder)
    print(f"Carpetas: {len(data_dirs)} | Archivos leídos correctamente: {len(dataframes)}")

    # Un mismo archivo copiado en dos carpetas duplicaría sus filas.
    names = pd.Series([df["File Name"].iloc[0] for df in dataframes if len(df)])
    repeated = sorted(names[names.duplicated()].unique())
    if repeated:
        logging.warning("Archivos con el mismo nombre en más de una carpeta: %s", repeated)

    # 2. Limpiar cada DataFrame individualmente y luego unirlos
    cleaner = Cleaner()

    # Antes de limpiar: ¿algún archivo usa encabezados que no conocemos?
    for df in dataframes:
        missing = cleaner.missing_columns(df)
        if missing:
            logging.warning("%s: no se encontraron las columnas %s (revisa sus "
                            "encabezados con peek_columns y agrégalos a COLUMN_MAPPING)",
                            df["File Name"].iloc[0], missing)

    dataframes_limpios = [cleaner.clean_dataframe(df) for df in dataframes]
    df_final = cleaner.merge_dataframes(dataframes_limpios)

    # 3. Normalizar nombres de universidades, ubicaciones y fields
    normalizer = Normalizer()
    df_final = normalizer.normalize(df_final)
    if not normalizer.report.empty:
        print("\nNombres para revisar (decide y guárdalos en aliases.json):")
        print(normalizer.report.to_string(index=False))

    # Filas sin universidad, campus o departamento: no se pueden identificar.
    essential = [c for c in ESSENTIAL_KEYS if c in df_final.columns]
    with_keys = df_final.dropna(subset=essential)
    if len(with_keys) < len(df_final):
        logging.warning("%d filas sin universidad, campus o departamento.",
                        len(df_final) - len(with_keys))

    # Mismo programa más de una vez: puede ser un archivo repetido en otra
    # carpeta. Solo se avisa; no se borra nada.
    program = [c for c in PROGRAM_KEYS if c in df_final.columns]
    repeated_rows = with_keys[with_keys.duplicated(subset=program, keep=False)]
    if not repeated_rows.empty:
        logging.warning(
            "%d filas repetidas (mismo programa: universidad, campus, departamento, "
            "especialidad, niveles e idioma). Archivos: %s",
            len(repeated_rows), sorted(repeated_rows["file name"].unique()))

    return df_final


def main():
    df_final = build_dataset()

    print("Columnas del DataFrame:")
    for column in df_final.columns:
        print(column)

    print(f"\nDataFrame final: {df_final.shape[0]} filas, {df_final.shape[1]} columnas")
    return df_final


if __name__ == "__main__":
    df = main()

    programs, review = build_programs(df)
    print("\n" + "=" * 60)
    print("FORMATO LARGO: UNA FILA POR PROGRAMA Y NIVEL")
    print("=" * 60)
    print(f"{len(programs)} programas ({programs['level'].value_counts().to_dict()})")
    print(f"{len(review)} valores de requisito para revisar")
    if len(review):
        print(review[['university', 'department', 'level', 'note', 'value']].to_string(index=False))

    print("\n" + "=" * 60)
    print("TOTAL DE UNIVERSIDADES")
    print("=" * 60)
    print(ua.count_total_universities(df))

    print("\n" + "=" * 60)
    print("MASTERS POR UNIVERSIDAD")
    print("=" * 60)
    print(ua.count_masters_per_university(df))

    print("\n" + "=" * 60)
    print("DOCTORADOS (PhD) POR UNIVERSIDAD")
    print("=" * 60)
    print(ua.count_phd_per_university(df))

    print("\n" + "=" * 60)
    print("DEPARTAMENTOS POR UNIVERSIDAD")
    print("=" * 60)
    print(ua.count_departments_per_university(df))

    print("\n" + "=" * 60)
    print("DISTRIBUCION DE TOPIK (primeros 10)")
    print("=" * 60)
    print(ua.topik_distribution(df).head(10))

    print("\n" + "=" * 60)
    print("DISTRIBUCION DE IDIOMA (primeros 10)")
    print("=" * 60)
    print(ua.language_distribution(df).head(10))

    print("\n" + "=" * 60)
    print("DISTRIBUCION DE FIELD OF STUDY (primeros 10)")
    print("=" * 60)
    print(ua.field_distribution(df))
    print("\n" + "=" * 60)
    print("DISTRIBUCION DE DEPARTAMENTOS POR FIELD OF STUDY")
    print("=" * 100)
    print(ua.count_departments_per_field_and_university(df))

    print("\n" + "=" * 60)
    print("DISTRIBUCION DE UBICACION DE LAS UNIVERSIDADES")
    print("=" * 60)
    print(ua.location_distribution(df))

    print("\n" + "=" * 60)
    print("DISTRIBUCION DE IDIOMA POR DEPARTAMENTO ")
    print("=" * 60)
    print(ua.language_distribution_by_department(df))