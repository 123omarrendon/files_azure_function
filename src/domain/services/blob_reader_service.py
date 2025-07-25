from abc import ABC, abstractmethod

class BlobReaderService(ABC):
    @abstractmethod
    def download_file_as_bytes(self, proces: str, sistema :str) -> dict:
        pass