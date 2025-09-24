import json
import os
import pandas as pd
import numpy as np
import logging
import re
import unicodedata
from io import BytesIO
from datetime import datetime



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
            df[["Grupo Quimico", "Ingrediente"]] = df[["Grupo Quimico", "Ingrediente"]].ffill()

            df_umbrales = self.process_sensitivity_thresholds(data)

            #Resuelve los umbrales para Inhibicion
            df_inhibicion = df[df["tipoDato"] == "% Inhibicion"]
            df_inhibicion = df_inhibicion.drop(columns="tipoDato")
            df_inhibicion = df_inhibicion.melt(id_vars=["Grupo Quimico", "Ingrediente"],var_name="Ano", value_name="porc_inhibicion")
            df_inhibicion = df_inhibicion.rename(columns={'Grupo Quimico': 'Grupo'})
            df_inhibicion['umbralInhibicion'] = df_inhibicion['porc_inhibicion'].apply(self.asignar_umbral)
            
            df_inhibicion = pd.merge(df_inhibicion, df_umbrales[['Grupo', 'colorInhibicion', 'umbralInhibicion']], on=['Grupo', 'umbralInhibicion'], how='left')

            #Resuelve los umbrales para Reduccion
            df_reduccion = df[df["tipoDato"] == "% Reduccion"]
            df_reduccion = df_reduccion.drop(columns="tipoDato")
            df_reduccion = df_reduccion.melt(id_vars=["Grupo Quimico", "Ingrediente"],var_name="Ano", value_name="porc_reduccion")
            df_reduccion = df_reduccion.rename(columns={'Grupo Quimico': 'Grupo'})
            df_reduccion['umbralReduccion'] = df_reduccion['porc_reduccion'].apply(self.asignar_umbral)

            df_reduccion = pd.merge(df_reduccion, df_umbrales[['Grupo', 'colorReduccion', 'umbralReduccion']], on=['Grupo', 'umbralReduccion'], how='left')


            df_consolidado = pd.merge(df_reduccion,df_inhibicion, on=["Grupo", "Ingrediente","Ano"], how='inner')

            columnas_finales = [
            'Grupo', 'Ingrediente', 'Ano',
            'porc_inhibicion', 'umbralInhibicion', 'colorInhibicion',
            'porc_reduccion', 'umbralReduccion', 'colorReduccion'
            ]
            
            df_consolidado = df_consolidado[columnas_finales]
            df_consolidado = df_consolidado[~(df_consolidado['porc_inhibicion'].isna() & df_consolidado['porc_reduccion'].isna())]
            df_consolidado = df_consolidado.drop_duplicates(subset=['Grupo', 'Ingrediente', 'Ano'])

            logging.warning(df_consolidado)
            logging.warning(df_consolidado.columns)
            count_rows = df_consolidado.shape[0]
            buffer = BytesIO()
            df_consolidado.to_parquet(buffer, index=False, engine='pyarrow')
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
            dfDatosUmbralesInhibicion = pd.read_excel(data, sheet_name="UmbralesInhibicion")
            dfDatosUmbralesReduccion = pd.read_excel(data, sheet_name="UmbralesReduccion")

            dfDatosUmbralesInhibicion = dfDatosUmbralesInhibicion.melt(id_vars="Grupo",var_name="colorInhibicion",value_name="umbralInhibicion")
            dfDatosUmbralesReduccion = dfDatosUmbralesReduccion.melt(id_vars="Grupo",var_name="colorReduccion",value_name="umbralReduccion")

            df = dfDatosUmbralesInhibicion.merge(dfDatosUmbralesReduccion, on =["Grupo"])

            return df
        except Exception as e:
            logging.error(e)
            return {'ok': False,
                    'message': str(e)}

    def asignar_umbral(self, porc):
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

    def process_analisissuelos(self, data: bytes, sheets: list):
        try:
            lista_df = []
            for anio in sheets:
                if anio == "2018":
                    # df = pd.read_excel("Análisis de suelos y foliares 2025 comparativo.xlsx", sheet_name=f"{anio}", header=[7, 8])
                    df = pd.read_excel(data, sheet_name=f"{anio}", header=[7, 8])
                    df = df.iloc[:, :55]
                    cols_a_mantener = df.columns[:2].tolist()  + df.columns[2:92].tolist()
                    cols_a_mantener = df.columns[0:92].tolist()
                    cols_a_mantener = [(col[0] + " &", col[1]) for col in cols_a_mantener]
                    new_columns = [(col[0] + " &", col[1]) for col in df.columns]
                    df.columns = pd.MultiIndex.from_tuples(new_columns)
                    cols_a_mantener = df.columns[0:92].tolist()
                    df = df[cols_a_mantener]
                    df = df[cols_a_mantener]
                    nuevas_columnas = [f'{col[0].strip()} {col[1].strip()}' if 'Un' not in col[0] else col[1].strip() for col in df.columns]
                    df.columns = nuevas_columnas
                    df = df.astype(str)
                    nuevas_columnas = []
                    for col in df.columns:
                        if 'Unnamed' in col and  'FINCA' not in col and 'Lotes & Unnamed: 2_level_1' not in col:
                            nuevo_nombre = df[col].iloc[0]
                        elif 'Unnamed' in col and  'FINCA' in col and 'Lotes & Unnamed: 2_level_1' not in col:
                            nuevo_nombre = 'FINCA'
                        elif 'Unnamed' in col and  'FINCA' not in col and 'Lotes & Unnamed: 2_level_1'  in col:
                            nuevo_nombre = 'Lotes'
                        else:
                            nuevo_nombre = col + ' & ' +  df[col].iloc[0]
                        nuevas_columnas.append(nuevo_nombre)

                    df.columns = nuevas_columnas
                    df = df.loc[:, ~df.columns.isin(['nan', np.nan])]
                    df = df.replace('nan', np.nan)
                    df = df.dropna(subset=['FINCA'])
                    df.columns = df.columns.str.strip()
                    valores_a_eliminar_finca = ['turbo', 'zona norte', 'zona sur', 'zona spring', 'rangos de nutriente','sur','norte','zona sur ','zona sur','Rangos de nutriente ']
                    df["FINCA"] = df["FINCA"].str.strip()
                    df = df[~df['FINCA'].str.lower().isin(valores_a_eliminar_finca)]
                    df = df.drop(["Año","Cod","Grupo","Lote","Finca","Laboratorio","Fecha Muestra"],axis=1)
                    df['Anio'] = anio
                else:
                    # df = pd.read_excel("Análisis de suelos y foliares 2025 comparativo.xlsx", sheet_name=f"{anio}", header=[7, 8])
                    df = pd.read_excel(data, sheet_name=f"{anio}", header=[7, 8])
                    df = df.iloc[:, :45]
                    new_columns = [(col[0] + " &", col[1]) for col in df.columns]
                    df.columns = pd.MultiIndex.from_tuples(new_columns)
                    cols_a_mantener = df.columns[0:92].tolist()
                    df = df[cols_a_mantener]
                    df = df[cols_a_mantener]
                    nuevas_columnas = [f'{col[0].strip()} {col[1].strip()}' if 'Un' not in col[0] else col[1].strip() for col in df.columns]
                    df.columns = nuevas_columnas
                    df = df.astype(str)
                    nuevas_columnas = []
                    for col in df.columns:
                        if 'Unnamed' in col:
                            nuevo_nombre = df[col].iloc[0]
                        else:
                            nuevo_nombre = col + ' & ' +  df[col].iloc[0]
                        nuevas_columnas.append(nuevo_nombre)
                    df.columns = nuevas_columnas
                    df = df.loc[:, ~df.columns.isin(['nan', np.nan])]
                    df = df.replace('nan', np.nan)
                    df = df.dropna(subset=['FINCA'])
                    df.columns = df.columns.str.strip()
                    valores_a_eliminar_finca = ['turbo', 'zona norte', 'zona sur', 'zona spring', 'rangos de nutriente','sur','norte','zona sur ','zona sur','Rangos de nutriente ']
                    df["FINCA"] = df["FINCA"].str.strip()
                    df = df[~df['FINCA'].str.lower().isin(valores_a_eliminar_finca)]
                    if anio == "2017" or anio  == "2016" or anio == "2015" or anio == "2014 ":
                        df = df.drop(["Año","Cod","Grupo","Lote","Finca","Laboratorio","Fecha Muestra"],axis=1)
                    else:
                        df = df.drop(["Observacion","Cod","Grupo","Lote","Finca","Laboratorio","Fecha Muestra"],axis=1)
                    if anio == "2018":
                        pass
                    else:
                        df = df.drop([0])
                        if anio == "2019":
                            pass
                        else:
                            df["Lotes"] = df["Lotes"].astype(float) 
                            df["Lotes"] = df["Lotes"].astype(int) 
                    df['Anio'] = anio
                df = df.sort_values(['FINCA', 'Lotes', 'Anio'])
                df['id'] = range(1, len(df) + 1)
                df = self.aplicar_reglas(df, anio)
                # SEGUNDA PARTE
                if anio in ["2022","2021","2020","2019","2017","2016"]:
                    print("entro a la segunda parte")
                    # df_S = pd.read_excel("Análisis de suelos y foliares 2025 comparativo.xlsx", sheet_name=f"{anio}", header=[8, 9])
                    df_S = pd.read_excel(data, sheet_name=f"{anio}", header=[8, 9])
                    if anio == "2019" or anio == "2017" or anio == "2016":
                        df_S = df_S.iloc[:, np.r_[1, 2, 46:52]]
                    else:
                        df_S = df_S.iloc[:, np.r_[1, 2, 52:62+1]]
                    df_S
                    new_columns = [(col[0] + " &", col[1]) for col in df_S.columns]
                    df_S.columns = pd.MultiIndex.from_tuples(new_columns)
                    cols_a_mantener = df_S.columns[0:92].tolist()
                    df_S = df_S[cols_a_mantener]
                    nuevas_columnas = [f'{col[0].strip()} {col[1].strip()}' if 'Un' not in col[0] else col[1].strip() for col in df_S.columns]
                    df_S.columns = nuevas_columnas
                    df_S
                    df_S = df_S.astype(str)
                    nuevas_columnas = []
                    for col in df_S.columns:
                        if 'Unnamed' in col:
                            nuevo_nombre = df_S[col].iloc[0]
                        else:
                            nuevo_nombre = col + ' & ' +  df_S[col].iloc[0]
                        nuevas_columnas.append(nuevo_nombre)

                    df_S.columns = nuevas_columnas
                    df_S.columns = [
                        str(col).replace(" & nan", "").strip()
                        for col in df_S.columns
                    ] 

                    df_S = df_S.loc[:, ~df_S.columns.isin(['nan', np.nan])]
                    df_S = df_S.replace('nan', np.nan)
                    df_S = df_S.dropna(subset=['FINCA'])
                    valores_a_eliminar_finca = ['turbo', 'zona norte', 'zona sur', 'zona spring', 'rangos de nutriente','sur','norte','zona sur ','zona sur','Rangos de nutriente ']
                    df_S["FINCA"] = df_S["FINCA"].str.strip()
                    df_S = df_S[~df_S['FINCA'].str.lower().isin(valores_a_eliminar_finca)]
                    df_S = df_S.dropna(axis=1, how="all")
                    df_S['Anio'] = anio
                    df_S = df_S.sort_values(['FINCA', 'Lotes', 'Anio'])
                    df_S['id'] = range(1, len(df_S) + 1)
                    df_S

                    def rename_col(col):
                        if col.startswith("% Saturacion de Bases"):
                            # separa la parte que viene después de "% Saturacion de Bases & "
                            resto = col.replace("% Saturacion de Bases & ", "")
                            return f"Saturacion de Bases & % & {resto}"
                        return col

                    # Aplicar al DataFrame
                    df_S.columns = [rename_col(c) for c in df_S.columns]
                    if anio == "2019":
                        pass
                    else:
                        df_S["Lotes"] = df_S["Lotes"].astype(float) 
                        df_S["Lotes"] = df_S["Lotes"].astype(int) 
                    df_S = self.aplicar_regla_segunda_parte(df_S, anio)
                    df = pd.merge(df, df_S, how='left', on=['FINCA', 'Lotes', 'Anio','id'])
                #eliminar los duplicados solo por finca y por lotes 
                df = df.drop_duplicates(subset=['FINCA', 'Lotes'], keep='last')
                df.drop(['id'],axis=1,inplace=True)
                df_melt = df.melt(
                    id_vars=["Anio", "FINCA", "Lotes","Has Corp 2014"],
                    var_name="variable",
                    value_name="Valor"
                )
                df_melt[["Analisis", "Tipo", "Elemento"]] = df_melt["variable"].str.split("&", expand=True)
                # Limpiar espacios
                df_melt["Analisis"] = df_melt["Analisis"].str.strip()
                df_melt["Tipo"] = df_melt["Tipo"].str.strip()
                df_melt["Elemento"] = df_melt["Elemento"].str.strip()

                # Reordenar columnas
                df_final = df_melt[["Anio", "FINCA", "Lotes","Has Corp 2014", "Analisis", "Tipo", "Elemento", "Valor"]]
                df_final['Tipo'] = df_final['Tipo'].str.replace(r'\.\d+', '', regex=True)
                df_final['Analisis'] = df_final['Analisis'].str.replace(r'\.\d+', '', regex=True)
                df_final
                lista_df.append(df_final)
                df_response = pd.concat(lista_df, ignore_index=True)
            
            count_rows = df_response.shape[0]
            buffer = BytesIO()
            df_response = df_response.astype(str)
            df_response.to_parquet(buffer, index=False, engine='pyarrow')
            buffer.seek(0)
            parquet_bytes = buffer.read()
            return {
                "ok": True,
                "message": parquet_bytes,
                "count_rows": count_rows
            }
            # return df_response
        except Exception as e:
            logging.error(anio)
            logging.error(e,exc_info=True)
            return None

    def aplicar_regla_segunda_parte(self,df: pd.DataFrame, sheet_name: str)-> pd.DataFrame:
        reglas = {
            "2019":{
                "delete":[],
                "rename":{
                    "Ppm & CIC":"Saturacion de Bases & CIC"
                }
            },
            "2017":{
                "delete":[],
                "rename":{
                    "Ppm & CIC":"Saturacion de Bases & CIC"
                }
            },
            "2016":{
                "delete":[],
                "rename":{
                    "Ppm & CIC":"Saturacion de Bases & CIC & CIC"
                }
            }
        }
        if sheet_name in reglas:
            r = reglas[sheet_name]
            cols_to_drop = [c for c in r.get("delete", []) if c in df.columns]
            if cols_to_drop:
                df = df.drop(columns=cols_to_drop)
            rename_map = {old: new for old, new in r.get("rename", {}).items() if old in df.columns}
            if rename_map:
                df = df.rename(columns=rename_map)
        return df
    
    def aplicar_reglas(self,df: pd.DataFrame, sheet_name: str) -> pd.DataFrame:
        reglas = {
            "2025": {
            "delete": [
                "Análisis Foliar & ppm.1 & nan",
                "Análisis de Suelos & dS/m.1 & nan",
                "Análisis de Suelos & Relaciones .4 & nan",
                "Análisis de Suelos solubles & mg/Kg de Suelo.22 & nan"
            ],
            "rename": {
                "pH": "Análisis de Suelos & pH",
                "CIC": "Análisis de Suelos & CIC"
            }
        },
        "2024": {
            "delete": [
                "Análisis Foliar & ppm.1 & nan",
                "Análisis de Suelos & dS/m.1 & nan",
                "Análisis de Suelos & Relaciones .4 & nan",
                "Análisis de Suelos solubles & mg/Kg de Suelo.22 & nan"
            ],
            "rename": {
                # la primer col de pH
                "pH": "Análisis de Suelos & pH",
                # la segunda col de pH (si está duplicada pandas la nombra pH.1 normalmente)
                "pH.1": "Análisis de Suelos solubles & pH",
                "CIC": "Análisis de Suelos & CIC"
            }
        },
        "2023":{
            "delete":['Análisis Foliar & ppm.1 & nan', 'Análisis de Suelos & dS/m.1 & nan', 'Análisis de Suelos & Relaciones .4 & nan', 'Análisis de Suelos solubles & mg/Kg de Suelo.22 & nan'],
            "rename":{
                "pH":"Análisis de Suelos & pH",
                "CIC":"Análisis de Suelos & CIC",
                "pH.1":"Análisis de Suelos solubles & pH"
            }
        },
            "2022": {
                "delete": ["Análisis Foliar & ppm.1 & nan"],
                "rename": {"pH": "Análisis de Suelos & pH"}
            },
            "2021": {
                "delete": [
                    "Análisis Foliar & %.8 & nan",
                    "Análisis de Suelos & dS/m.1 & nan",
                    "Análisis de Suelos & dS/m.2 & CIC E"
                ],
                "rename": {"pH": "Análisis de Suelos & pH"}
            },
            "2020": {
                "delete": [
                    "Análisis Foliar & Ppm.6 & nan",
                    "Análisis de Suelos & Ppm.8 & nan",
                    "Análisis de Suelos & Ppm.9 & CIC E",
                    "Análisis de Suelos & Ppm.10 & % SB AL",
                    "Análisis de Suelos & Ppm.11 & % SB K",
                    "Análisis de Suelos & Ppm.12 & % SB Ca",
                    "Análisis de Suelos & Ppm.13 & % SB Mg"
                ],
                "rename": {"pH": "Análisis de Suelos & pH"}
            },
            "2019": {
                "delete": [
                    "Análisis Foliar & Ppm.6 & nan",
                    "Análisis de Suelos & Ppm.8 & nan",
                    "Análisis de Suelos & Ppm.9 & CIC E",
                    "Análisis de Suelos & Ppm.10 & % SB AL",
                    "Análisis de Suelos & Ppm.11 & % SB K",
                    "Análisis de Suelos & Ppm.12 & % SB Ca",
                    "Análisis de Suelos & Ppm.13 & % SB Mg"
                ],
                "rename": {"pH": "Análisis de Suelos & pH"}
            },
            "2018":{
                "delete":["Análisis Foliar & Ppm.6 & nan","Análisis de Suelos & Ppm.8 & nan",'Análisis de Suelos & Relaciones cationicas.4 & nan'],
                "rename":{
                    "pH": "Análisis de Suelos & pH",
                    'Análisis de Suelos & Relaciones cationicas & Ca/Mg':"Relaciones cationicas & Ca/Mg",
                    'Análisis de Suelos & Relaciones cationicas.1 & Ca/K':"Relaciones cationicas.1 & Ca/K",
                    'Análisis de Suelos & Relaciones cationicas.2 & Mg/K':"Relaciones cationicas.2 & Mg/K",
                    'Análisis de Suelos & Relaciones cationicas.3 & (Ca+Mg)/K':"Relaciones cationicas.3 & (Ca+Mg)/K",
                    "Análisis de Suelos & Relaciones cationicas.5 & CIC":"Relaciones cationicas.5 & CIC",
                    'Análisis de Suelos & % Saturacion de Bases & % SB AL':"Saturacion de Bases & % SB AL",
                    'Análisis de Suelos & % Saturacion de Bases.1 & % SB K':"Saturacion de Bases.1 & % SB K",
                    'Análisis de Suelos & % Saturacion de Bases.2 & % SB Ca':"Saturacion de Bases.2 & % SB Ca",
                    'Análisis de Suelos & % Saturacion de Bases.3 & % SB Mg':"Saturacion de Bases.3 & % SB Mg",
                    'Análisis de Suelos & % Saturacion de Bases.4 & % SB Na':"Saturacion de Bases.4 & % SB Na",

                }
            },
            "2017": {
            "delete": ["Análisis Foliar & Ppm.6 & nan","Análisis de Suelos & Ppm.7 & MO","Análisis de Suelos & Ppm.8 & nan","Análisis de Suelos & Ppm.9 & CIC E","Análisis de Suelos & Ppm.10 & % SB AL","Análisis de Suelos & Ppm.11 & % SB K","Análisis de Suelos & Ppm.12 & % SB Ca","Análisis de Suelos & Ppm.13 & % SB Mg"],
            "rename": {
                "pH": "Análisis de Suelos & pH"
            }
        },
        "2016": {
            "delete": ["CIC E", "% SB AL", "% SB K", "% SB Ca", "% SB Mg"],
            "rename": {
                "pH": "Análisis de Suelos & pH",
                "Al": "Análisis de Suelos & Al",
                "K": "Análisis de Suelos & K",
                "Ca": "Análisis de Suelos & Ca",
                "Mg": "Análisis de Suelos & Mg",
                "Na": "Análisis de Suelos & Na",
                "P": "Análisis de Suelos & P",
                "S": "Análisis de Suelos & S",
                "Fe": "Análisis de Suelos & Fe",
                "Cu": "Análisis de Suelos & Cu",
                "Zn": "Análisis de Suelos & Zn",
                "Mn": "Análisis de Suelos & Mn",
                "B": "Análisis de Suelos & B",
                "MO": "Análisis de Suelos & MO"
            }
        },
        "2015": {
            "delete": ["Análisis Foliar & Ppm.6 & nan"],
            "rename": {
                "pH": "Análisis de Suelos & pH",
                "Al": "Análisis de Suelos & Al",
                "K": "Análisis de Suelos & K",
                "Ca": "Análisis de Suelos & Ca",
                "Mg": "Análisis de Suelos & Mg",
                "Na": "Análisis de Suelos & Na",
                "P": "Análisis de Suelos & P",
                "S": "Análisis de Suelos & S",
                "Fe": "Análisis de Suelos & Fe",
                "Cu": "Análisis de Suelos & Cu",
                "Zn": "Análisis de Suelos & Zn",
                "Mn": "Análisis de Suelos & Mn",
                "B": "Análisis de Suelos & B",
                "MO": "Análisis de Suelos & MO"
            }
        },
        "2014 ": {
            "delete": ["Análisis Foliar & Ppm.6 & nan"],
            "rename": {
                "pH": "Análisis de Suelos & pH",
                "Al": "Análisis de Suelos & Al",
                "K": "Análisis de Suelos & K",
                "Ca": "Análisis de Suelos & Ca",
                "Mg": "Análisis de Suelos & Mg",
                "Na": "Análisis de Suelos & Na",
                "P": "Análisis de Suelos & P",
                "S": "Análisis de Suelos & S",
                "Fe": "Análisis de Suelos & Fe",
                "Cu": "Análisis de Suelos & Cu",
                "Zn": "Análisis de Suelos & Zn",
                "Mn": "Análisis de Suelos & Mn",
                "B": "Análisis de Suelos & B",
                "MO": "Análisis de Suelos & MO"
            }
        }
        }
        if sheet_name in reglas:
            r = reglas[sheet_name]
            cols_to_drop = [c for c in r.get("delete", []) if c in df.columns]
            if cols_to_drop:
                df = df.drop(columns=cols_to_drop)
            rename_map = {old: new for old, new in r.get("rename", {}).items() if old in df.columns}
            if rename_map:
                df = df.rename(columns=rename_map)
        return df
    
    def process_capacitacioncontrolb(self, data: bytes):
        try:
                       
            excel_file = pd.ExcelFile(BytesIO(data))
            all_sheets = excel_file.sheet_names
            
            plan_sheets = []
            pattern = r'^Plan\s+(\d{4})$' # 'Plan XXXX'
            
            for sheet_name in all_sheets:
                match = re.match(pattern, sheet_name.strip())
                if match:
                    year = int(match.group(1))
                    plan_sheets.append({
                        'sheet': sheet_name,
                        'year': year
                    })
            
            plan_sheets.sort(key=lambda x: x['year'], reverse=True)
            
            if not plan_sheets:
                return {
                    'ok': False,
                    'message': 'No se encontraron hojas con formato "Plan XXXX"'
                }
            
            all_dataframes = []
            
            # Limpiar nombres de columnas
            def limpieza_nombre_columnas(col_name):
                column_mapping = {
                    'DURACIÓN  (HORAS)': 'DURACION_HORAS',
                    'DURACIÓN (HORAS)': 'DURACION_HORAS',
                    '% CUMPLIMIENTO': 'PORCENTAJE_CUMPLIMIENTO',
                    '# TRABAJADORES PROGRAMADOS': 'NUM_TRABAJADORES_PROGRAMADOS',
                    '# TRABAJADORES ASISTENTES': 'NUM_TRABAJADORES_ASISTENTES',
                    '% COBERTURA': 'PORCENTAJE_COBERTURA',
                    'TEMÝTICA': 'TEMATICA',
                    'ORIGEN':'FACILITADOR_ORIGEN',
                    'ENTIDAD':'FACILITADOR_ENTIDAD'
                }
                
                if col_name in column_mapping:
                    return column_mapping[col_name]
                
                clean_name = unicodedata.normalize('NFD', str(col_name))
                clean_name = ''.join(c for c in clean_name if unicodedata.category(c) != 'Mn')
                clean_name = re.sub(r'[%#\(\)\s,;{}\n\t=]', '_', clean_name)
                clean_name = re.sub(r'_+', '_', clean_name)
                clean_name = clean_name.strip('_')
                
                if not clean_name:
                    clean_name = 'COLUMN'
                
                return clean_name.upper()
            
            # Procesar cada hoja encontrada
            for sheet_info in plan_sheets:
                sheet_name = sheet_info['sheet']
                year = sheet_info['year']
                
                try:
                    df = pd.read_excel(BytesIO(data), sheet_name=sheet_name)
                    
                    # Buscar encabezados
                    header_row = None
                    for idx, row in df.iterrows():
                        if any('SOCIEDAD' in str(cell) for cell in row):
                            header_row = idx
                            break
                    
                    if header_row is None:
                        header_row = 0
                    
                    df.columns = df.iloc[header_row]
                    df = df.iloc[header_row + 1:].reset_index(drop=True)
                    
                    df.columns = [str(col).strip() if col is not None else f'Col_{i}' 
                                for i, col in enumerate(df.columns)]
                    
                    df = df.dropna(how='all')
                    df = df.dropna(axis=1, how='all')
                    
                    # Limpiar nombres de columnas
                    original_columns = df.columns.tolist()
                    clean_columns = [limpieza_nombre_columnas(col) for col in original_columns]
                    column_rename_dict = dict(zip(original_columns, clean_columns))
                    df = df.rename(columns=column_rename_dict)
                    
                    # Procesar porcentajes
                    percentage_columns = [limpieza_nombre_columnas(col) for col in original_columns if '%' in str(col)]
                    for col in percentage_columns:
                        if col in df.columns:
                            df[col] = pd.to_numeric(df[col].astype(str).str.replace('%', ''), errors='coerce')
                    
                    # Procesar columnas numéricas
                    numeric_columns_mapping = {
                        'DURACIÓN  (HORAS)': 'DURACION_HORAS',
                        'DURACIÓN (HORAS)': 'DURACION_HORAS',
                        '# TRABAJADORES PROGRAMADOS': 'NUM_TRABAJADORES_PROGRAMADOS',
                        '# TRABAJADORES ASISTENTES': 'NUM_TRABAJADORES_ASISTENTES'
                    }
        
                    for original_col, clean_col in numeric_columns_mapping.items():
                        if clean_col in df.columns:
                            df[clean_col] = pd.to_numeric(df[clean_col], errors='coerce')

                    df['ANO'] = year
                    df['HOJA_ORIGEN'] = sheet_name
                    
                    for col in df.columns:
                        if df[col].dtype == 'object':
                            df[col] = df[col].astype(str)                
                    
                    if len(df) > 0:
                        all_dataframes.append(df)
                    
                except Exception as e:
                    logging.warning(f"Error procesando {sheet_name}: {str(e)}")
                    continue
            
            # Consolidar datos
            if all_dataframes:
                df_final = pd.concat(all_dataframes, ignore_index=True)
            else:
                return {
                    'ok': False,
                    'message': 'No se pudieron procesar datos de ninguna hoja'
                }
            
            count_rows = df_final.shape[0]
            buffer = BytesIO()
            df_final.to_parquet(buffer, index=False, engine='pyarrow')
            buffer.seek(0)
            parquet_bytes = buffer.read()
            
            return {
                "ok": True,
                "message": parquet_bytes,
                "count_rows": count_rows
            }
            
        except Exception as e:
            logging.error(f"Error en process_capacitacioncontrolb: {str(e)}")
            return {
                'ok': False,
                'message': str(e)
            }
        
    def process_programadorppto(self, data: bytes):
        try:
            df = pd.read_excel(BytesIO(data), sheet_name='Base datos')
            logging.warning(f"Filas iniciales: {len(df)}")
            logging.warning(f"Columnas iniciales: {list(df.columns)}")
            
            df.columns = [str(col).strip() if col is not None else f'Col_{i}' 
                        for i, col in enumerate(df.columns)]
            
            # Columnas necesarias
            df = df[['CIA','Grupo','E3', 'FINCA','PROGRAMA','BLOQUE','FECHA','SEM.']].copy()

            df = df.rename(columns={'CIA': 'COMPANIA', 'SEM.': 'SEMANA','Grupo': 'GRUPO'})
            df = df.dropna(how='all')
            df = df.drop_duplicates()
            df = df.astype(str)

            logging.warning(f"Filas finales: {len(df)}")
            logging.warning(f"Columnas finales: {list(df.columns)}")
            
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
            return {
                'ok': False,
                'message': str(e)
            }

    def process_programasaspersion(self, data: bytes):
        """
        Procesa datos de programas de aspersión desde un archivo Excel.
        Detecta fechas en formato DD-MMM-YYYY seguidas de fincas y las normaliza.
        """
        try:
            df = pd.read_excel(BytesIO(data), sheet_name='CUMPLIMIENTO', header=None)
            
            logging.warning(f"Cantidad de columnas: {len(df.columns)}")
            
            datos_procesados = []
            fecha_actual = None
            patron_fecha = re.compile(r'\d{1,2}-[A-Za-z]{3}-\d{4}')
            meses = {
                'Jan': '01', 'Feb': '02', 'Mar': '03', 'Apr': '04', 'May': '05', 'Jun': '06',
                'Jul': '07', 'Aug': '08', 'Sep': '09', 'Oct': '10', 'Nov': '11', 'Dec': '12'
            }
            
            # Desde el índice 3
            for index in range(3, len(df)):
                row = df.iloc[index]
                
                # N=13, Q=16, R=17
                valor = str(row.iloc[13]).strip() if pd.notna(row.iloc[13]) else ""
                estado = str(row.iloc[16]).strip() if len(row) > 16 and pd.notna(row.iloc[16]) else ""
                porcentaje = str(row.iloc[17]).strip() if len(row) > 17 and pd.notna(row.iloc[17]) else ""
                
                # Detener procesamiento si encuentra "Total general"
                if "total general" in valor.lower():
                    logging.warning(f"Se encontró 'Total general' en fila {index}. Deteniendo procesamiento.")
                    break
                
                if valor in ['nan', '']:
                    continue
                    
                # Detectar fecha - puede venir como datetime string o como texto DD-MMM-YYYY
                if ('00:00:00' in valor and len(valor) > 10) or patron_fecha.match(valor):
                    if '00:00:00' in valor:
                        fecha_actual = valor.split(' ')[0]  # Tomar solo la parte de fecha
                        logging.warning(f"Fecha detectada en fila {index} (datetime string): {valor} -> {fecha_actual}")
                    else:
                        # Es una fecha en formato texto DD-MMM-YYYY
                        try:
                            dia, mes, año = valor.split('-')
                            mes_num = meses.get(mes, '01')
                            fecha_actual = f"{año}-{mes_num}-{dia.zfill(2)}"
                            logging.warning(f"Fecha detectada en fila {index} (texto): {valor} -> {fecha_actual}")
                        except:
                            continue
                else:
                    # No es una fecha, verificar si es una finca
                    if fecha_actual and valor.lower() not in ['producto', 'fecha', 'estado']:
                        datos_procesados.append({
                            'FECHA': fecha_actual,
                            'FINCA': valor.upper(),
                            'ESTADO': estado if estado != 'nan' else '',
                            'PORC_CUMPLIMIENTO': porcentaje if porcentaje != 'nan' else ''
                        })
            
            if not datos_procesados:
                return {'ok': False, 'message': 'No se encontraron datos válidos'}
            
            df_final = pd.DataFrame(datos_procesados)
            df_final = df_final.drop_duplicates()
            
            count_rows = df_final.shape[0]
            buffer = BytesIO()
            df_final.to_parquet(buffer, index=False, engine='pyarrow')
            buffer.seek(0)
            parquet_bytes = buffer.read()
            
            return {
                "ok": True,
                "message": parquet_bytes,
                "count_rows": count_rows
            }
            
        except Exception as e:
            logging.error(f"Error en process_programasaspersion: {str(e)}")
            return {'ok': False, 'message': str(e)}
        
    def process_gps(self, list_files:list, path: str):
        try:
            from src.infrastructure.storage.storage_blob import StorageBlob
            st = StorageBlob()
            dfConsolidado = pd.DataFrame()
            for rutaarchivo in list_files:    
                Piloto=""
                Aeronave =""
                Finca=""
                nombreArchivo = rutaarchivo.replace(f"{path}","")
                lineaRompimiento =[]
                lineaArchivo=0
                bloqueDatos=False
                try:    
                    import io
                    archivo_ini = st.download_file_as_bytes(path = rutaarchivo)
                    archivo = io.StringIO(archivo_ini.decode("utf-8")) 
                    bloqueDatos=False
                    for linea in archivo:            
                        lineaArchivo+=1            
                        if "Sw" in linea and "Start" in linea :
                            bloqueDatos =True
                            lineaRompimiento.append(lineaBloque)
                        if "----------------------" in linea:
                            if bloqueDatos:
                                lineaRompimiento.append(lineaArchivo)
                                bloqueDatos=False
                            else:
                                lineaBloque=lineaArchivo
                        if "Pilot:" in linea:                
                            Piloto,Aeronave,Finca = self.cargarVariables(linea)                
                        elif "Log Start Time" in linea:
                            fecha = linea.strip().split(":",maxsplit=1)[1].strip()
                except FileNotFoundError:
                    logging.error('El archivo no se encontró.')
                    return None
                except Exception as e:
                    logging.error(f'Ocurrió un error: {e}')
                    return None
                lineaInicio = lineaRompimiento[0]
                lineaFin= lineaRompimiento[1]
                totalLineas = lineaFin-lineaInicio
                anchoColumnas=[(0,4),(4,14),(14,23),(23,32),(32,39),(39,46),(46,53),(53,59),(59,66),(66,70),(70,79),(79,88),(88,93),(93,98),(98,103),(103,114),(114,126),(126,136)]
                columnas=['SW',
                'START_TIME',
                'END_TIME',
                'LINE_DIST_M',
                'SPRAY_HA',
                'AAVE_LTR_MIN',
                'LTR_SW',
                'LTR_HA',
                'AAVE_SPD_KPH',
                'AVE_HDG_DEG',
                'AVE_X_TRK_M',
                'AVE_AGL_M',
                'AVE_DIF_AGE',
                'SW_TM',
                'LP_TM',
                'STARTING_LATITUDE_DEG',
                'STARTING_LONGITUDE_DEG',
                'STARTING_ALTITUDE_METERS']
                archivo.seek(0)
                dfDatos =pd.read_fwf(archivo,skiprows=lineaInicio+2,nrows=totalLineas-4,colspecs=anchoColumnas)
                dfDatos.columns = columnas
                dfDatos["fecha"] = fecha
                dfDatos["fechaConv"]= pd.to_datetime(dfDatos["fecha"])
                dfDatos["Pilot"] = Piloto
                dfDatos["Aircraft"] = Aeronave
                dfDatos["Finca"] = Finca
                dfDatos["Archivo"]=nombreArchivo
                dfConsolidado = pd.concat([dfConsolidado,dfDatos])
            # logging.warning(dfConsolidado)
            dfConsolidado= dfConsolidado.astype(str)
            count_rows = dfConsolidado.shape[0]
            buffer = BytesIO()
            dfConsolidado.to_parquet(buffer, index=False, engine='pyarrow')
            buffer.seek(0)
            parquet_bytes = buffer.read()
            return {
                "ok": True,
                "message": parquet_bytes,
                "count_rows": count_rows
            }
        except Exception as e:
            logging.error(e,exc_info=True)
            return None

    def cargarVariables(self,linea):
        lineaArray = linea.strip().split(";")
        patron = r'"(.*?)"'
        Finca=""
        Piloto=""
        Aerobave=""
        for item in lineaArray:
            if "Pilot" in item:
                Piloto=re.findall(patron, item)[0].strip()
            elif "Aircraft" in item:
                Aeronave =re.findall(patron, item)[0]
            elif "Job" in item or "Label" in item:
                if Finca=="":
                    Finca=re.findall(patron, item)[0]
        return Piloto,Aeronave,Finca
    
    def process_vacaciones_control_b(self, data: bytes):
        try:
            df = pd.read_excel(BytesIO(data), header=[1, 2, 3])
            df.rename(columns={'Unnamed: 0_level_0': 'cedula', 'Unnamed: 0_level_1': 'cedula', 'Unnamed: 0_level_2': 'Piloto','Unnamed: 1_level_1':'PILOTOS'}, inplace=True)
            df.columns = df.columns.droplevel(2)
            nuevas_columnas = []
            for col in df.columns:
                if isinstance(col, tuple):
                    mes_anio = col[0]
                    dia = col[1]
                    if isinstance(mes_anio, datetime) :
                        mes_anio = pd.to_datetime(mes_anio, format='%b-%y')

                        fecha_completa = mes_anio.replace(day=dia)
                        fecha_completa = str(fecha_completa)
                        fecha_completa = fecha_completa.replace(' 00:00:00','')
                        nuevas_columnas.append(fecha_completa)
                    else:
                        try:
                            mes_anio = pd.to_datetime(mes_anio, format='%b-%y')
                            fecha_completa = mes_anio.replace(day=dia)
                            fecha_completa = str(fecha_completa)
                            fecha_completa = fecha_completa.replace(' 00:00:00','')
                            nuevas_columnas.append(fecha_completa)
                        except:
                            nuevas_columnas.append(dia)
                else:
                    nuevas_columnas.append('Piloto')

            df.columns = nuevas_columnas
            df = df.dropna(subset=['PILOTOS'])
            df.columns = df.columns.astype(str)
            df_long = df.melt(
                id_vars=["PILOTOS","cedula"],       
                var_name="Fecha",         
                value_name="Estado"       
            )
            df_long['Estado'] = df_long['Estado'].apply(self.convertir_estado)
            logging.warning(df_long.head())
            count_rows = df_long.shape[0]
            buffer = BytesIO()
            df_long.to_parquet(buffer, index=False, engine='pyarrow')
            buffer.seek(0)
            parquet_bytes = buffer.read()
            return {
                "ok": True,
                "message": parquet_bytes,
                "count_rows": count_rows
            }
        except Exception as e:
            logging.error(e,exc_info=True)
            return None
        
    def convertir_estado(self,valor):
        try:
            if valor == 'D':
                return 'DESCANSO'
            elif valor == 'V':
                return 'VACACIONES'
            elif valor == 'I':
                return 'INCAPACIDAD'
            elif valor == 'EV':
                return 'ENTRENAMIENTO DE VUELO'
            elif valor == 'HV':
                return 'HORAS VOLADAS'
            else:
                return 'ACTIVO'  
        except :
            return valor
        
    def process_altura(self,data: bytes, sheets: str):
        try:
            df = pd.read_excel(data, sheet_name=f"{sheets}")
            df.columns = df.columns.str.replace(r"[ \-/]", "_", regex=True)
            # df.columns = df.columns.str.replace(r".1", "", regex=True)
            df.columns = df.columns.str.replace(r"_#", "", regex=True)
            df.columns = df.columns.str.replace(r"__", "_", regex=True)
            df.columns = df.columns.str.replace(r"Ha_", "Ha", regex=True)
            count_rows = df.shape[0]
            buffer = BytesIO()
            df = df.astype(str)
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
            return None