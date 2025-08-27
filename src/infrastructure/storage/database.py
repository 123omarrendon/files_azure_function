import json
import os
import pyodbc
import platform
import logging
from src.domain.services.database_read_service import DataBaseReaderService

class Database(DataBaseReaderService):
    """
        Clase base abstracta o interfaz para servicios de lectura de base de datos.
        Define la estructura esperada para las clases que leerán datos de una base de datos.
    """
    def __init__(self):
        """
            Inicializa una nueva instancia de la clase Database.

            Carga las credenciales de la base de datos (nombre de usuario, contraseña,
            servidor y nombre de la base de datos) desde las variables de entorno.
            Selecciona automáticamente el controlador ODBC adecuado basado en el sistema
            operativo ('Windows' usa '{SQL Server}', otros sistemas usan
            '{ODBC Driver 18 for SQL Server}' si `LOCAL_ENV` es 'true', de lo contrario
            '{ODBC Driver 17 for SQL Server}').
        """
        self.__user_name = os.environ.get("USER_NAME")
        self.__pass = os.environ.get("PASSWORD")
        self.__server = os.environ.get("SERVER")
        self.__database = os.environ.get("DATABASE_NAME")

        if platform.system()=='Windows':
            self.__driver = '{SQL Server}'
        else:
            local_env = os.getenv('LOCAL_ENV', '').lower()
            self.__driver = '{ODBC Driver 18 for SQL Server}' if local_env == 'true'  else '{ODBC Driver 17 for SQL Server}'


    def get_params(self,proceso : str, sistema : str, archivo : str):
        """
            Obtiene parámetros de configuración específicos de la base de datos.

            Realiza una consulta a la tabla `conf.ControlParametros` filtrando por
            `Proceso`, `Sistema` y `NombreArchivo`, y luego pivota los resultados
            para obtener los valores de 'SourcePath', 'SourceFileName', 'TargetFileName'
            y 'TargetPath' como claves del diccionario de respuesta.

            Args:
                proceso (str): El nombre del proceso al que pertenecen los parámetros.
                sistema (str): El nombre del sistema al que pertenecen los parámetros.
                archivo (str): El nombre del archivo asociado a los parámetros.

            Returns:
                dict: Un diccionario con 'ok': True y 'message' conteniendo un diccionario
                    con los parámetros ('SourcePath', 'SourceFileName', 'TargetFileName', 'TargetPath').
                    Retorna `{'ok': False, 'message': str(e)}` si ocurre un error o si no se
                    encuentran datos para los criterios especificados.
        """
        try:
            conexion = pyodbc.connect(f'DRIVER={self.__driver};SERVER={self.__server};DATABASE={self.__database};UID={self.__user_name};PWD={self.__pass}')
            cursor = conexion.cursor()
            cursor.execute(f"""
                    SELECT *
                    FROM (
                        SELECT NombreParam, Valor
                        FROM conf.ControlParametros
                        WHERE Proceso = '{proceso}' AND Sistema = '{sistema}' AND NombreArchivo = '{archivo}'
                    ) AS SourceTable
                    PIVOT (
                        MAX(Valor)
                        FOR NombreParam IN (
                            [SourcePath],
                            [SourceFileName],
                            [TargetFileName],
                            [TargetPath]
                        )
                    ) AS PivotTable;
            """)
            data = cursor.fetchall()
            cursor.close()
            conexion.close()
            for i in data:
                response = {
                    'SourcePath':i.SourcePath,
                    'SourceFileName':i.SourceFileName,
                    'TargetFileName':i.TargetFileName,
                    'TargetPath':i.TargetPath

                }
            return {'ok':True,'message':response}
        except Exception as e:
            return {
                'ok':False,
                'message':str(e)
            }
    
    def get_sheets_by_file(self,proceso : str, sistema : str, archivo : str):
        try:
            conexion = pyodbc.connect(f'DRIVER={self.__driver};SERVER={self.__server};DATABASE={self.__database};UID={self.__user_name};PWD={self.__pass}')
            cursor = conexion.cursor()
            cursor.execute(f""" SELECT Valor FROM [conf].[ControlParametros] WHERE Proceso = '{proceso}' AND Sistema = '{sistema}' AND NombreArchivo = '{archivo}' AND  NombreParam = 'sheets'""") 
            data = cursor.fetchone()
            cursor.close()
            conexion.close()
            data = data[0]
            return json.loads(data)
        except Exception as e:
            logging.error(e)
            return None
