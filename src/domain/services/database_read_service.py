from abc import ABC, abstractmethod

class DataBaseReaderService(ABC):
    @abstractmethod
    def get_params(self, path: str) -> bytes:
        pass
    