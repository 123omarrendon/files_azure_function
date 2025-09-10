import os
from azure.storage.blob import BlobServiceClient
from src.domain.services.blob_reader_service import BlobReaderService
import logging

class StorageBlob(BlobReaderService):
    """
        Gestiona la interacción con Azure Blob Storage para operaciones de lectura y escritura.

        Hereda de `BlobReaderService`, lo que implica una capacidad para leer blobs.
        Esta clase se encarga de establecer la conexión a un contenedor de Azure Blob Storage
        utilizando credenciales configuradas en variables de entorno. Proporciona métodos
        para descargar archivos como bytes y para subir archivos, sobrescribiendo si ya existen.
    """
    def __init__(self):
        """
            Inicializa una nueva instancia de la clase StorageBlob.

            Carga las credenciales de la cuenta de Azure Storage (nombre de cuenta,
            clave de cuenta y nombre del contenedor/ID) desde las variables de entorno.
            Luego, inicializa un cliente de servicio `BlobServiceClient` para
            la interacción con Blob Storage.
        """
        self.__account_name = os.environ.get("ACCOUNT_NAME")
        self.__account_key = os.environ.get("ACCOUNT_KEY")
        self.__container_name = os.environ.get("CONTAINER_ID")
        self.__storage_account_id = os.environ.get("CONTAINER_ID")
        self.__endpoint = f"https://{self.__account_name}.blob.core.windows.net"
        self.__service_client = BlobServiceClient(
            account_url=self.__endpoint,
            credential={
                "account_name": self.__account_name,
                "account_key": self.__account_key
            }
        )

    def download_file_as_bytes(self, path: str) -> bytes:
        """
            Descarga un archivo específico de Azure Blob Storage como una secuencia de bytes.

            Args:
                path (str): La ruta completa del blob dentro del contenedor
                            (ej. 'carpeta/subcarpeta/mi_archivo.csv').

            Returns:
                bytes: El contenido del archivo descargado en formato de bytes.

            Raises:
                ResourceNotFoundError: Si el blob especificado no se encuentra en el contenedor.
                AzureError: Para otros errores relacionados con Azure Storage durante la descarga.
        """
        blob_client = self.__service_client.get_blob_client(
            container=self.__container_name, blob=path
        )
        return blob_client.download_blob().readall()
    
    def upload_file_to_volume(self,path: str,data : bytes):
        """
            Sube un archivo (generalmente un archivo procesado como Parquet) a un "volumen"
            en Azure Blob Storage.

            Este método sobrescribe el blob si ya existe en la ruta especificada.
            El término "volume" aquí se refiere al contenedor de almacenamiento de blobs
            configurado en la instancia.

            Args:
                path (str): La ruta completa deseada para el blob dentro del contenedor
                            (ej. 'ruta/destino/archivo_procesado.parquet').
                data (bytes): Los datos del archivo a subir en formato de bytes.

            Returns:
                dict: Un diccionario con la clave 'ok': `True` y un mensaje de éxito
                    si la subida fue exitosa. Si ocurre un error, 'ok' será `False`
                    y 'message' contendrá una descripción del error.
        """
        try:
            blob_client = self.__service_client.get_blob_client(container=self.__storage_account_id, blob=path)
            blob_client.upload_blob(data, overwrite=True, blob_type="BlockBlob")
            return {
                'ok':True,
                'message': 'Archivo parquet procesado e ingestado al volume con exito'
            }
        except Exception as e:
            logging.error(e)
            return {
                'ok':False,
                'message': str(e)
            }


    def get_file_name_gps(self,path: str):
        """
            Lista todos los archivos con extensión .txt en una carpeta específica de Azure Blob Storage.

            Args:
                folder_path (str): La ruta de la carpeta dentro del contenedor
                                (ej. 'carpeta/subcarpeta/').

            Returns:
                list: Una lista con los nombres completos de todos los archivos .txt encontrados.

            Raises:
                AzureError: Para errores relacionados con Azure Storage durante la operación.
        """
        try:
            if not path.endswith('/'):
                path += '/'
            blob_list = self.__service_client.get_container_client(self.__container_name).list_blobs(
                name_starts_with=path
            )
            txt_files = []
            for blob in blob_list:
                if blob.name.endswith('.txt') and not blob.name.endswith('/'):
                    # txt_files.append(blob.name.replace(f"{path}",""))
                    txt_files.append(blob.name)
            return txt_files
        except Exception as e:
            logging.error(e)