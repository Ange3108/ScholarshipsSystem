"""Script principal: lee todos los Excel de las universidades,
los limpia y devuelve un único DataFrame consolidado."""

import logging
from pathlib import Path

from reader import read_folder
from cleaner import Cleaner
from normalizer import Normalizer
import university_analyzer as ua

# Carpeta con los archivos de entrada. Relativa a este script, no al
# directorio desde el que se ejecuta el programa.
path = Path(__file__).parent / "University Information(General)_2"

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def main():
    # 1. Leer todos los archivos de la carpeta
    dataframes = read_folder(path)
    print(f"Archivos leídos correctamente: {len(dataframes)}")

    # 2. Limpiar cada DataFrame individualmente y luego unirlos
    cleaner = Cleaner()
    dataframes_limpios = [cleaner.clean_dataframe(df) for df in dataframes]
    df_final = cleaner.merge_dataframes(dataframes_limpios)

    # 3. Normalizar nombres de universidades, ubicaciones y fields
    normalizer = Normalizer()
    df_final = normalizer.normalize(df_final)
    if not normalizer.report.empty:
        print("\nNombres para revisar (decide y guárdalos en aliases.json):")
        print(normalizer.report.to_string(index=False))

    print("Columnas del DataFrame:")
    for column in df_final.columns:
        print(column)

    print(f"\nDataFrame final: {df_final.shape[0]} filas, {df_final.shape[1]} columnas")
    return df_final


if __name__ == "__main__":
    df = main()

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

    print("\n" + "=" * 60)
    print("BUSQUEDA POR PALABRA CLAVE: 'Artificial Intelligence'")
    print("=" * 60)

    resultados = ua.search_by_keyword(df, "Artificial Intelligence")
    print(resultados[["university", "field"]].head(10))
    print(f"Total de coincidencias: {len(resultados)}")