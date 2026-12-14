from enum import Enum

class ArtifactType(Enum):
    FILE = 0
    INT = 1
    STR = 2
    FLOAT = 3
    BOOL = 4
    DICT = 5

    @staticmethod
    def from_type(type_: str):
        return {
            "file": ArtifactType.FILE,
            "int": ArtifactType.INT,
            "str": ArtifactType.STR,
            "float": ArtifactType.FLOAT,
            "bool": ArtifactType.BOOL,
            "dict": ArtifactType.DICT,
        }[type_]

