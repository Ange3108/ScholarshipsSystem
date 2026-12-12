"""Lectura de archivos (Excel / CSV) hacia DataFrames.

Las funciones aceptan tanto rutas (Path) como archivos en memoria, por ejemplo
los que entrega un uploader de una GUI. Esos objetos tienen `.name` y se leen
como un archivo normal, pero no son rutas del disco.
"""

import logging
import re
from pathlib import Path
from typing import BinaryIO, Union

import pandas as pd

logger = logging.getLogger(__name__)

VALID_EXTENSIONS = {".csv", ".xlsx", ".xls"}

# Los archivos GKS-G traen filas de título antes del encabezado real y la
# cantidad varía entre archivos. El encabezado real es la fila que contiene
# la celda "No." (la columna de numeración siempre se llama así).
HEADER_MARKER = "no."
HEADER_SEARCH_ROWS = 10

Source = Union[Path, BinaryIO]


# --------------------------------------------------------------------------
# Utilidades pequeñas
# --------------------------------------------------------------------------

def _label(source: Source) -> str:
    """Nombre legible del archivo, sea una ruta o un archivo en memoria."""
    return Path(getattr(source, "name", str(source))).name


def _suffix(source: Source) -> str:
    return Path(getattr(source, "name", str(source))).suffix.lower()


def _rewind(source: Source) -> None:
    """Vuelve al inicio de un archivo en memoria (las rutas no lo necesitan).

    Un archivo en memoria se 'consume' al leerlo; si lo leemos dos veces
    (primero para buscar el encabezado, luego para los datos) hay que
    rebobinarlo en medio.
    """
    if hasattr(source, "seek"):
        source.seek(0)


def clean_header(name) -> str:
    """Deja un nombre de columna legible: sin saltos de línea ni espacios dobles.

    'University\\n(대학알리미 공시 명칭)' -> 'University (대학알리미 공시 명칭)'
    """
    return re.sub(r"\s+", " ", str(name)).strip()


# --------------------------------------------------------------------------
# Rutas y archivos
# --------------------------------------------------------------------------

def validate_path(path: Path) -> None:
    """Valida que una ruta de archivo exista y tenga una extensión soportada.

    Args:
        path (Path): Ruta del archivo.
    """
    if not path.exists():
        raise FileNotFoundError(f"El archivo {path} no existe.")
    if path.suffix.lower() not in VALID_EXTENSIONS:
        raise ValueError(
            f"Extensión de archivo inválida {path.suffix}. "
            f"Las extensiones válidas son: {sorted(VALID_EXTENSIONS)}"
        )


def get_files(path: Path) -> list[Path]:
    """Obtiene los archivos de un directorio (recursivo) o un archivo individual.

    Args:
        path (Path): Ruta del archivo o directorio.
    Returns:
        list[Path]: Lista de rutas de archivos, ordenada para que el
        resultado sea siempre el mismo.
    """
    if path.is_file():
        validate_path(path)
        return [path]
    if path.is_dir():
        return sorted(
            file
            for file in path.rglob("*")
            if file.is_file()
            and file.suffix.lower() in VALID_EXTENSIONS
            # Excel crea archivos temporales "~$nombre.xlsx" mientras el
            # archivo está abierto; no son datos y fallan al leerlos.
            and not file.name.startswith("~$")
        )
    raise ValueError(f"La ruta {path} no es un archivo ni un directorio.")


# --------------------------------------------------------------------------
# Lectura
# --------------------------------------------------------------------------

def _find_header_row(source: Source) -> int:
    """Devuelve el índice de la fila de encabezado de un Excel.

    Busca la celda 'No.' en cualquier columna de las primeras filas.
    """
    _rewind(source)
    preview = pd.read_excel(source, header=None, nrows=HEADER_SEARCH_ROWS)
    for i, row in preview.iterrows():
        if any(str(value).strip().lower() == HEADER_MARKER for value in row):
            return int(i)
    logger.warning(
        "No se encontró la fila de encabezado ('No.') en %s; se usa la fila 0.",
        _label(source),
    )
    return 0


def read_file(source: Source, nrows: int | None = None) -> pd.DataFrame:
    """Lee un archivo y devuelve un DataFrame.

    Args:
        source: Ruta del archivo o archivo en memoria.
        nrows: Cantidad máxima de filas de datos a leer. Con 0 solo se
            leen los encabezados (lo usa `peek_columns`).

    Returns:
        pd.DataFrame: DataFrame con los datos del archivo.
    """
    suffix = _suffix(source)
    if suffix == ".csv":
        _rewind(source)
        return pd.read_csv(source, nrows=nrows)
    if suffix in {".xlsx", ".xls"}:
        header_row = _find_header_row(source)
        _rewind(source)
        return pd.read_excel(source, header=header_row, nrows=nrows)
    raise ValueError(
        f"Extensión de archivo inválida {suffix}. "
        f"Las extensiones válidas son: {sorted(VALID_EXTENSIONS)}"
    )


def read_files(sources: list[Source]) -> list[pd.DataFrame]:
    """Lee varios archivos; los que fallan se registran y se omiten.

    Agrega dos columnas de trazabilidad:
      - "File Name": de qué archivo viene cada fila.
      - "University": nombre de la carpeta contenedora (None si el archivo
        viene de memoria y no tiene carpeta). Es temporal: en la fase de
        normalización se reemplaza por el nombre de universidad del Excel.
    """
    dataframes = []
    for source in sources:
        try:
            df = read_file(source)
            df["University"] = source.parent.name if isinstance(source, Path) else None
            df["File Name"] = _label(source)
            dataframes.append(df)
        except ImportError as error:
            # Falta una librería (p. ej. xlrd para .xls). Un mensaje corto y
            # accionable es más útil que el traceback completo.
            logger.error(
                "No se pudo leer %s: falta una librería (%s). "
                "Instálala con: python -m pip install -r requirements.txt",
                _label(source), error.name or error)
        except Exception:
            logger.exception("Error al leer el archivo %s", _label(source))
    return dataframes


def read_folder(path: Path) -> list[pd.DataFrame]:
    """Lee todos los archivos de un directorio (o un archivo individual).

    Args:
        path (Path): Ruta del directorio o archivo.
    Returns:
        list[pd.DataFrame]: Un DataFrame por archivo leído.
    """
    return read_files(get_files(path))


def peek_columns(sources: list[Source]) -> pd.DataFrame:
    """Lista todas las columnas que existen en un conjunto de archivos.

    Lee solo los encabezados (no los datos), así que es rápido incluso con
    muchos archivos. Sirve para mostrarle al usuario qué columnas hay y en
    cuántos archivos aparece cada una, antes de decidir cuáles descartar.

    Returns:
        pd.DataFrame con las columnas:
          - column: nombre de la columna, con espacios y saltos normalizados
          - n_files: en cuántos archivos aparece
          - files: nombres de esos archivos
    """
    found: dict[str, list[str]] = {}
    for source in sources:
        try:
            header = read_file(source, nrows=0)
        except Exception:
            logger.exception("No se pudieron leer los encabezados de %s", _label(source))
            continue
        for column in header.columns:
            # "Unnamed: 20" es una columna vacía que pandas inventa; no es
            # información y no tiene sentido ofrecérsela al usuario.
            if str(column).startswith("Unnamed"):
                continue
            found.setdefault(clean_header(column), []).append(_label(source))

    return pd.DataFrame(
        {
            "column": list(found),
            "n_files": [len(files) for files in found.values()],
            "files": list(found.values()),
        }
    )
