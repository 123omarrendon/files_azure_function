import json
import os
import pandas as pd
import logging
import re
from io import BytesIO


class Util(object):
    """
        Clase de util para el procesamiento y transformación de datos.

        Contiene métodos para:
        - Procesar datos iniciales de un archivo Excel, consolidarlos y convertirlos a formato Parquet.
        - Extraer el año de una cadena de texto (generalmente un nombre de archivo).
        - Procesar datos de sensibilidad desde un archivo Excel, aplicar lógica de umbrales
        y convertirlos a formato Parquet.
        - Procesar umbrales de sensibilidad desde un archivo Excel.
    """
    def __init__(self):
        pass

    def process_init_data(self, data: bytes, year: int):
        """
            Procesa datos iniciales de un archivo Excel en bytes, consolida hojas seleccionadas,
            realiza transformaciones y retorna el resultado en formato Parquet.

            Ignora las hojas cuyos nombres contengan "hoja" o "sheet" (insensible a mayúsculas/minúsculas).
            Extrae columnas específicas, rellena valores de "SEMANA", renombra columnas,
            filtra filas con valores nulos en "PLANTAS", y agrega una columna "ANO".

            Args:
                data (bytes): El contenido del archivo Excel en formato de bytes.
                year (int): El año que se asignará a los datos procesados.

            Returns:
                dict: Un diccionario con:
                    - "ok" (bool): True si el procesamiento fue exitoso, False en caso contrario.
                    - "message" (bytes): Los datos procesados en formato Parquet si "ok" es True.
                                        Un mensaje de error (str) si "ok" es False.
                    - "count_rows" (int): El número de filas en el DataFrame resultante
                                            si "ok" es True.
        """
        try:
            df = pd.ExcelFile(data)
            sheets = [x for x in df.sheet_names if "hoja" not in x.lower()
                      and "sheet" not in x.lower()]
            dfTotal = pd.DataFrame()
            for hoja in sheets:
                dfDatosHoja = pd.read_excel(
                    data, sheet_name=hoja, header=None, usecols=[0, 1, 2, 3])
                dfDatosHoja[4] = dfDatosHoja[0].apply(
                    lambda x: x if "SEM" in str(x) else None)
                dfDatosHoja[4] = dfDatosHoja[4].ffill()
                dfDatosHoja.columns = ["PLANTAS",
                                       "EFA", "EFP", "DIF", "SEMANA"]
                dfDatosHoja["PLANTAS"] = dfDatosHoja["PLANTAS"].apply(
                    pd.to_numeric, errors='coerce')
                if hoja == "VIRGINIA":
                    dfDatosHoja["EFA"] = dfDatosHoja["EFA"].apply(
                        pd.to_numeric, errors='coerce')
                    dfDatosHoja["EFP"] = dfDatosHoja["EFP"].apply(
                        pd.to_numeric, errors='coerce')
                dfDatosHoja = dfDatosHoja[~dfDatosHoja["PLANTAS"].isna()]
                dfDatosHoja["FINCA"] = hoja
                dfTotal = pd.concat([dfTotal, dfDatosHoja])
            dfTotal = dfTotal[~(dfTotal["EFA"].isna() | dfTotal["EFP"].isna())]
            dfTotal[~(dfTotal["EFA"].isna() | dfTotal["EFP"].isna())]
            dfTotal["ANO"] = year
            dfTotal["SEMANA"] = dfTotal["SEMANA"].str.replace(
                "SEM ", "").astype(int)
            count_rows = dfTotal.shape[0]
            buffer = BytesIO()
            dfTotal.to_parquet(buffer, index=False, engine='pyarrow')
            buffer.seek(0)
            parquet_bytes = buffer.read()
            return {
                "ok": True,
                "message": parquet_bytes,
                "count_rows": count_rows
            }
        except Exception as e:
            logging.error(e)
            return {'ok': False,
                    'message': str(e)}

    def extrac_year_in_file(self, text: str):
        """
            Extrae un año de cuatro dígitos (que comience con "20") de una cadena de texto.

            Si no se encuentra un año en el formato esperado, retorna el año actual.

            Args:
                text (str): La cadena de texto de la cual intentar extraer el año.

            Returns:
                dict: Un diccionario con:
                    - "ok" (bool): True si la operación fue exitosa (siempre True si no hay error interno).
                    - "message" (int): El año extraído o el año actual.
        """
        try:
            match = re.search(r'\b(20\d{2})\b', text)
            if match:
                year = int(match.group(1))
                return {'ok': True, 'message': year}
            else:
                from datetime import datetime
                current_year = datetime.now().year
                return {'ok': True, 'message': current_year}
        except Exception as e:
            return {
                'ok': False,
                'message': e
            }

    def process_sensitivity(self, data: bytes):
        """
            Procesa datos de sensibilidad desde una hoja específica de un archivo Excel,
            aplica transformaciones, cálculos de umbrales y retorna el resultado en formato Parquet.

            La hoja de Excel esperada se llama "Control B Sensibilidad".
            Realiza limpieza de columnas, pivota los datos, renombra columnas y
            fusiona con umbrales de sensibilidad procesados por `process_sensitivity_thresholds`.

            Args:
                data (bytes): El contenido del archivo Excel en formato de bytes.

            Returns:
                dict: Un diccionario con:
                    - "ok" (bool): True si el procesamiento fue exitoso, False en caso contrario.
                    - "message" (bytes): Los datos procesados en formato Parquet si "ok" es True.
                                        Un mensaje de error (str) si "ok" es False.
                    - "count_rows" (int): El número de filas en el DataFrame resultante
                                            si "ok" es True.
        """
        try:
            df = pd.read_excel(data, sheet_name="Control B  Sensibilidad")
            df = df.drop(
                columns=["Unnamed: 1", "Unnamed: 3", "Dosis Descriminatoria (ppm)"])
            df = df.rename(columns={"Unnamed: 5": "tipoDato"})
            df[["Grupo Quimico", "Ingrediente"]] = df[[
                "Grupo Quimico", "Ingrediente"]].ffill()
            df = df[df["tipoDato"] == "% Inhibicion"]
            df = df.drop(columns="tipoDato")
            df = df.melt(id_vars=["Grupo Quimico", "Ingrediente"],
                         var_name="Ano", value_name="porc_inhibicion")
            df = df.rename(columns = {'Grupo Quimico': 'Grupo'})
            df['umbral'] = df['porc_inhibicion'].apply(self.asignar_umbral)
            df_umbrales = self.process_sensitivity_thresholds(data)

            df = pd.merge(df, df_umbrales, on=['Grupo', 'umbral'], how='left')

            logging.warning(df)
            logging.warning(df.columns)
            count_rows = df.shape[0]
            buffer = BytesIO()
            df.to_parquet(buffer, index=False, engine='pyarrow')
            buffer.seek(0)
            parquet_bytes = buffer.read()
            return {
                "ok": True,
                "message": parquet_bytes,
                "count_rows": count_rows
            }
        except Exception as e:
            logging.error(e)
            return {'ok': False,
                    'message': str(e)}

    def process_sensitivity_thresholds(self, data: bytes):
        """
            Procesa la hoja de "Umbrales" de un archivo Excel, transformándola
            para su posterior uso en la lógica de sensibilidad.

            La hoja de Excel esperada se llama "Umbrales".
            Realiza una operación de "melt" para transformar las columnas de color
            en filas, asociando cada color con un umbral para cada grupo.

            Args:
                data (bytes): El contenido del archivo Excel en formato de bytes.

            Returns:
                pd.DataFrame or dict: Un DataFrame de Pandas con las columnas 'Grupo',
                                    'color' y 'umbral' si el procesamiento fue exitoso.
                                    Retorna un diccionario `{'ok': False, 'message': str(e)}`
                                    si ocurre un error.
        """
        try:
            df = pd.read_excel(data, sheet_name="Umbrales")
            df = df.melt(id_vars="Grupo", var_name="color",
                         value_name="umbral")
            return df
        except Exception as e:
            logging.error(e)
            return {'ok': False,
                    'message': str(e)}
        
    def asignar_umbral(self,porc):
        """
            Asigna un valor de umbral (0, 50 o 75) basado en un porcentaje de inhibición.

            Los umbrales se definen de la siguiente manera:
            - Si el porcentaje es nulo o menor a 50, el umbral es 0.
            - Si el porcentaje está entre 50 (inclusive) y 75 (exclusivo), el umbral es 50.
            - Si el porcentaje es 75 o mayor, el umbral es 75.

            Args:
                porc (float or int): El porcentaje de inhibición.

            Returns:
                int or bool: El valor del umbral (0, 50, o 75). Retorna `False`
                            si ocurre una excepción inesperada (aunque la lógica actual
                            debería manejar la mayoría de los casos).
        """
        try:
            if porc is None or pd.isna(porc) or porc < 50:
                return 0
            elif 50 <= porc < 75:
                return 50
            else:
                return 75

        except Exception as e:
            logging.error(e)
            return False
