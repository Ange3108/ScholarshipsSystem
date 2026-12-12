"""Este archivo se encarga de limpiar los datos de los archivos de entrada y devolver un DataFrame limpio.
"""

import pandas as pd

from reader import clean_header


def normalize_name(name) -> str:
    """Forma canónica de un nombre de columna: sin saltos de línea ni espacios
    dobles y en minúsculas.

    Se usa en ambos lados de cada comparación (las columnas del archivo y las
    que el usuario eligió descartar), así 'Remarks', 'REMARKS ' y 'remarks'
    significan lo mismo.
    """
    return clean_header(name).lower()


class Cleaner:

    # Columnas que se descartan si no se indica otra lista. La GUI le pasa
    # a Cleaner la selección del usuario en su lugar.
    # 대학명, 학과명 y 학과계열 (nombre coreano de universidad, departamento y
    # field) ya no se descartan: el normalizador las usa para unir nombres
    # distintos de una misma universidad y para buscar en coreano.
    # Por defecto no se descarta nada: Major y 단과대학 distinguen programas que
    # de otro modo se ven iguales, y Remarks y la URL sirven para el detalle de
    # cada universidad. El usuario elige qué descartar desde la GUI.
    DEFAULT_COLUMNS_TO_DROP: list[str] = []

    # Las llaves ya están en forma normalizada (ver normalize_name).
    COLUMN_MAPPING = {
        "대학명": "university_ko",
        "학과명": "department_ko",
        "학과계열": "field_ko",
        "university (대학알리미 공시 명칭)": "university_name",
        "campus location": "campus_location",
        "department (대학알리미 공시 명칭)": "department",
        # Variantes de encabezado que usan algunas universidades
        "department (major)": "department",
        "학과명(major)": "department_ko",
        # 전공명 = "nombre de la especialidad": aparece junto a 학과명 en archivos
        # donde un departamento tiene varias especialidades (major).
        "전공명": "major_ko",
        "major": "major",
        "단과대학": "college_ko",   # facultad (p. ej. Jeonbuk)
        "remarks": "remarks",
        "website url for detailed information": "website_url",
        "field of study (division)": "field",
        "masters'": "masters",
        "master's": "masters",
        # Sogang llama distinto a la misma columna de requisito de idioma (sus
        # valores son del tipo "TOPIK 4 or above"), así que se une con topik.
        "required official language test report at the time of application":
            "topik",
        "required official language test report at the time of application.1":
            "topik.1",
        "medium of instruction": "language",
        "required topik for admission after language program": "topik",
        "program starts": "program_starts",
        "doctoral": "doctoral",
        "medium of instruction.1": "language.1",
        "required topik for admission after language program.1": "topik.1",
        "program starts.1": "program_starts.1",
    }

    # Columnas que todo archivo debería traer (con sus nombres internos).
    REQUIRED_COLUMNS = (
        "university_name", "campus_location", "department", "field",
        "masters", "doctoral", "language", "topik",
    )

    # Columnas de trazabilidad (no son datos de la universidad). Una fila que
    # solo tiene esto es una fila vacía numerada o una nota al pie. Ojo: aquí
    # "university" es la carpeta que agrega el reader, no el nombre del Excel.
    TRACE_COLUMNS = ("no.", "file name", "university")

    # Columnas que en el Excel suelen ser celdas combinadas: solo la primera
    # fila trae el valor y pandas deja el resto vacío.
    FILL_DOWN_COLUMNS = ("university_name", "university_ko")

    def __init__(self, columns_to_drop: list[str] | None = None):
        """
        Args:
            columns_to_drop: Nombres de las columnas a descartar. Si es None se
                usa DEFAULT_COLUMNS_TO_DROP. Una lista vacía significa
                "no descartar ninguna".
        """
        if columns_to_drop is None:
            columns_to_drop = self.DEFAULT_COLUMNS_TO_DROP
        self.columns_to_drop = {normalize_name(c) for c in columns_to_drop}

    def merge_dataframes(self, dataframes: list[pd.DataFrame]) -> pd.DataFrame:
        """Funcion para concatenar una lista de DataFrames en uno solo.
        Args:
            dataframes (list[pd.DataFrame]): Lista de DataFrames a concatenar.
        Returns:
            pd.DataFrame: DataFrame concatenado.
        """
        return pd.concat(dataframes, ignore_index=True)

    def remove_nulls(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para limpiar un DataFrame.
        Args:
            df (pd.DataFrame): DataFrame a limpiar.
        Returns:
            pd.DataFrame: DataFrame limpio.
        """
        # Eliminar columnas con todos los valores nulos
        df = df.dropna(axis=1, how="all")
        # Eliminar filas con todos los valores nulos
        df = df.dropna(axis=0, how="all")
        return df

    def remove_empty_rows(self, df: pd.DataFrame) -> pd.DataFrame:
        """Elimina filas sin contenido real.

        Son las filas vacías que solo traen el número de fila ("No." = 4, 5, 6...)
        o una nota al pie escrita en esa primera columna. Una fila cuenta como
        vacía si todas sus columnas de datos están vacías.
        """
        content = [c for c in df.columns
                   if c not in self.TRACE_COLUMNS and not c.startswith("unnamed")]
        if not content:
            return df
        return df.dropna(subset=content, how="all")

    def fill_merged_cells(self, df: pd.DataFrame) -> pd.DataFrame:
        """Rellena las celdas combinadas de Excel en las columnas de universidad.

        Si una universidad se escribe una vez y su celda abarca varias filas,
        pandas lee solo la primera. Aquí se copia hacia abajo (y hacia arriba
        para las filas iniciales). Se hace después de quitar las filas vacías
        para no darle universidad a una fila que no tiene nada más.
        """
        df = df.copy()
        for column in self.FILL_DOWN_COLUMNS:
            if column in df.columns:
                df[column] = df[column].ffill().bfill()
        return df

    def remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Elimina filas idénticas en TODAS sus columnas salvo "No.".

        "No." es solo el número de fila del Excel: dos filas iguales en todo lo
        demás son el mismo dato escrito dos veces. Debe ejecutarse ANTES de
        descartar columnas; si no, dos programas que solo se distinguen por una
        columna descartada (p. ej. Major) se tomarían por duplicados.
        """
        subset = [c for c in df.columns if c != "no."]
        return df.drop_duplicates(subset=subset)

    def normalize_column_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para normalizar los nombres de las columnas de un DataFrame.
        Args:
            df (pd.DataFrame): DataFrame del cual normalizar los nombres de las columnas.
        Returns:
            pd.DataFrame: Copia del DataFrame con los nombres normalizados.
        """
        return df.rename(columns=normalize_name)

    def change_column_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para cambiar los nombres de las columnas de un DataFrame según un mapeo.
        Args:
            df (pd.DataFrame): DataFrame del cual cambiar los nombres de las columnas.
        Returns:
            pd.DataFrame: DataFrame con los nombres de las columnas cambiados.
        """
        # Si un archivo trae dos encabezados que apuntan al mismo nombre
        # (p. ej. "학과명(major)" y "전공명" -> department_ko), solo se renombra
        # el primero: dos columnas con el mismo nombre rompen pandas.
        rename = {}
        taken = set(df.columns)
        for column in df.columns:
            target = self.COLUMN_MAPPING.get(column)
            if target and target not in taken:
                rename[column] = target
                taken.add(target)
        return df.rename(columns=rename)

    def missing_columns(self, df: pd.DataFrame) -> list[str]:
        """Columnas clave que un archivo (sin limpiar) no trae tras el renombrado.

        Sirve para detectar encabezados nuevos que faltan en COLUMN_MAPPING:
        si un archivo usa 'Department (Major)', su 'department' queda vacío
        y todo lo que depende de él sale mal sin ningún error.
        """
        renamed = self.change_column_names(self.normalize_column_names(df))
        return [c for c in self.REQUIRED_COLUMNS if c not in renamed.columns]

    def remove_unnecessary_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para eliminar columnas innecesarias de un DataFrame.

        Espera nombres ya normalizados (llamar después de normalize_column_names).
        La lista puede traer el nombre original del archivo ("Medium of
        Instruction") o el interno ("language"): se descarta igual.

        Args:
            df (pd.DataFrame): DataFrame del cual eliminar columnas.
        Returns:
            pd.DataFrame: DataFrame sin las columnas especificadas.
        """
        names = self.columns_to_drop | {
            self.COLUMN_MAPPING[c] for c in self.columns_to_drop if c in self.COLUMN_MAPPING
        }
        # También se eliminan las columnas fantasma que pandas nombra
        # "Unnamed: X" cuando el Excel tiene columnas vacías o mal alineadas.
        to_drop = [c for c in df.columns if c in names or c.startswith("unnamed")]
        return df.drop(columns=to_drop)

    def clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para limpiar un DataFrame.

        El orden importa:
          1. Normalizar nombres, para comparar sin depender de mayúsculas ni saltos de línea.
          2. Renombrar a los nombres internos (university_name, field, ...).
          3. Quitar filas vacías y rellenar celdas combinadas.
          4. Quitar duplicados exactos, con TODAS las columnas todavía a la vista.
          5. Descartar las columnas elegidas (por su nombre original o el interno).
          6. Quitar las columnas que quedaron completamente vacías.

        Args:
            df (pd.DataFrame): DataFrame a limpiar.
        Returns:
            pd.DataFrame: DataFrame limpio.
        """
        df = self.normalize_column_names(df)
        df = self.change_column_names(df)
        df = self.remove_empty_rows(df)
        df = self.fill_merged_cells(df)
        df = self.remove_duplicates(df)
        df = self.remove_unnecessary_columns(df)
        df = self.remove_nulls(df)

        return df
