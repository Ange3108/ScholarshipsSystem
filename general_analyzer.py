"""Requerimientos del analisis: 
detección de tipos de variables
análisis de datos
visualización de resultados

Analisis: 
-Estadisticas descriptivas básicas
Analisis de correlación
detección de valores atípicos
clustering automático
relaciones relevante entre variables

"""

import pandas as pd


def detect_variable_types(df: pd.DataFrame) ->dict:
    """Detecta los tipos de variables en un DataFrame.
    Args:
        df (pd.DataFrame): DataFrame a analizar.
    Returns:
        dict: Diccionario con los tipos de variables.
    """
    variable_types = {}
    for column in df.columns:
        if pd.api.types.is_numeric_dtype(df[column]):
            variable_types[column] = 'numeric'
        elif pd.api.types.is_string_dtype(df[column]):
            variable_types[column] = 'categorical'
        else:
            variable_types[column] = 'other'
    return variable_types

def descriptive_statistics(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula estadísticas descriptivas básicas para un DataFrame.
    Args:
        df (pd.DataFrame): DataFrame a analizar.
    Returns:
        pd.DataFrame: DataFrame con estadísticas descriptivas.
    """
    return df.describe(include='all')

def relevant_relationships(df):
    """Detecta relaciones relevantes entre variables utilizando la correlación de Pearson.
    Args:
        df (pd.DataFrame): DataFrame a analizar.
    Returns:
        pd.DataFrame: DataFrame con las relaciones relevantes.
    """
    correlation_matrix = df.corr()
    relevant_relationships = correlation_matrix[(correlation_matrix > 0.5) | (correlation_matrix < -0.5)]
    
    return relevant_relationships