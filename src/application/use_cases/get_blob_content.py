def get_blob_content(blob_reader, path: str) -> bytes:
    """
    blob_reader: implementación del dominio (StorageBlob u otro)
    path: ruta del blob
    """
    return blob_reader.download_file_as_bytes(path)