from pathlib import Path
import pandas as pd

VALID_EXTENSIONS = [".csv", ".xlsx", ".xls"]
path = Path("University Information(General)_2")

def validate_path(path: Path) -> None:

    """Función para validar la ruta del archivo o directorio.
    Args:
        path (Path): Ruta del archivo o directorio.
    """
    if not path.exists():
        raise FileNotFoundError(f"El archivo {path} no existe.")
    if path.suffix not in VALID_EXTENSIONS:
        raise ValueError(f"Extensión de archivo invalida {path.suffix}. Las extensiones válidas son: {VALID_EXTENSIONS}")

def get_files(path: Path) -> list[Path]:
    """Funcion para obtener todos los archivos de un directorio o un archivo individual.
    Args:
        path (Path): Ruta del archivo o directorio.
    Returns:
        list[Path]: Lista de rutas de archivos."""
    if path.is_file():
        validate_path(path)
        return [path]
    elif path.is_dir():
        return [
            file
            for file in path.rglob("*")
            if file.suffix.lower() in VALID_EXTENSIONS
                ]
    else:
        raise ValueError(f"La ruta {path} no es un archivo ni un directorio.")

def read_file(file: Path) -> pd.DataFrame:
    """Funcion para leer un archivo y devolver un DataFrame.

    Args:
        file (Path): Ruta del archivo.

    Returns:
        pd.DataFrame: DataFrame con los datos del archivo.
    """

    if file.suffix.lower() == ".csv":
        return pd.read_csv(file)
    elif file.suffix.lower() in [".xlsx", ".xls"]:
        # Los archivos GKS-G traen filas de título antes del encabezado real,
        # pero la cantidad de filas varía según el archivo (algunos tienen
        # fila en blanco extra, otros no). Detectamos dinámicamente en qué
        # fila está el encabezado real buscando la fila cuya primera celda
        # sea "No." (la columna de numeración siempre se llama así).
        preview = pd.read_excel(file, header=None, nrows=6)
        header_row = 0
        for i, value in enumerate(preview[0].tolist()):
            if str(value).strip().lower() == "no.":
                header_row = i
                break
        return pd.read_excel(file, header=header_row)
    else:
        raise ValueError(f"Extensión de archivo invalida {file.suffix}. Las extensiones válidas son: {VALID_EXTENSIONS}")

def read_folder(path: Path) -> list[pd.DataFrame]: 
    """Funcion para leer todos los archivos de un directorio y devolver un DataFrame concatenado.
    Args:
        path (Path): Ruta del directorio.
        Returns:
        list[pd.DataFrame]: Lista de DataFrames con los datos de todos los archivos.
    """
    files = get_files(path)
    dataframes = []
    for file in files:
        try:
            df = read_file(file)
            df["University"] = file.parent.name
            df["File Name"] = file.name
            dataframes.append(df)
        except Exception as e:
            print(f"Error al leer el archivo {file.name}: {e}")
    return dataframes