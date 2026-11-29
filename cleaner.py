"""Este archivo se encarga de limpiar los datos de los archivos de entrada y devolver un DataFrame limpio.
"""

import pandas as pd

class Cleaner:

    

    COLUMNS_TO_DROP = [
        "대학명",
        "학과명",
        "학과계열",
        "Remarks",
        "Website URL for detailed information",
        "단과대학",   # Facultad, solo aparece en Jeonbuk National University
        "Major",     # Solo aparece en Hankuk Univ. (Graduate School)
    ]

    COLUMN_MAPPING = {
        "university_(대학알리미 공시 명칭)": "university_name",
        "campus location": "campus_location",
        "department_(대학알리미 공시 명칭)": "department",
        "field of study_(division)": "field",
        "masters'": "masters",
        "medium of instruction": "language",
        "required topik for admission after language program": "topik",
        "program starts": "program_starts",
        "doctoral": "doctoral",
        "medium of instruction.1": "language.1",
        "required topik for admission after language program.1": "topik.1",
        "program starts.1": "program_starts.1",
    }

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
    
    def remove_duplicates(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para eliminar filas duplicadas de un DataFrame.
        Args:
            df (pd.DataFrame): DataFrame del cual eliminar duplicados.
        Returns:
            pd.DataFrame: DataFrame sin duplicados.
        """
        return df.drop_duplicates()
    
    def normalize_column_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para normalizar los nombres de las columnas de un DataFrame.
        Args:
            df (pd.DataFrame): DataFrame del cual normalizar los nombres de las columnas.
        Returns:
            pd.DataFrame: DataFrame con los nombres de las columnas normalizados.
        """
        df.columns = df.columns.str.strip().str.lower().str.replace("\n", "_")
        return df
    
    def change_column_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para cambiar los nombres de las columnas de un DataFrame según un mapeo.
        Args:
            df (pd.DataFrame): DataFrame del cual cambiar los nombres de las columnas.
        Returns:
            pd.DataFrame: DataFrame con los nombres de las columnas cambiados.
        """
        return df.rename(columns=self.COLUMN_MAPPING)

    def remove_unnecessary_columns(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para eliminar columnas innecesarias de un DataFrame.
        Args:
            df (pd.DataFrame): DataFrame del cual eliminar columnas.
        Returns:
            pd.DataFrame: DataFrame sin las columnas especificadas.
        """
        
        df = df.drop(columns=self.COLUMNS_TO_DROP, errors="ignore")
        # Eliminar columnas fantasma que pandas nombra "Unnamed: X" cuando
        # el Excel tiene columnas vacías o mal alineadas
        unnamed_cols = [c for c in df.columns if str(c).startswith("Unnamed")]
        df = df.drop(columns=unnamed_cols, errors="ignore")
        return df
    
    def clean_dataframe(self, df: pd.DataFrame) -> pd.DataFrame:
        """Funcion para limpiar un DataFrame.
        Args:
            df (pd.DataFrame): DataFrame a limpiar.
        Returns:
            pd.DataFrame: DataFrame limpio.
        """
        df = self.merge_dataframes([df])
        
        df = self.remove_nulls(df)
        df = self.remove_duplicates(df)
        df = self.remove_unnecessary_columns(df)
        df = self.normalize_column_names(df)  
        df = self.change_column_names(df)     

        return df