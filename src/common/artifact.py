from dataclasses import dataclass

from src.common.artifact_spec import ArtifactType, ArtifactValue

@dataclass
class FilePayload:
    file_ref: str

    def repr(self, indent=0) -> str:
        return f"{' ' * indent}FILE_REF: {self.file_ref}\n"


@dataclass
class ValuePayload:
    value: ArtifactValue

    def repr(self, indent=0) -> str:
        return f"{' ' * indent}VALUE: {self.value!r}\n"


@dataclass
class Artifact:
    id: str
    name: str
    producer_run_id: str
    type: ArtifactType
    payload: (FilePayload | ValuePayload)

    def repr(self, indent=0) -> str:
        result = ""
        result += f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}NAME: {self.name}\n"
        result += f"{' ' * indent}PRODUCER RUN ID: {self.producer_run_id}\n"
        result += f"{' ' * indent}TYPE: {self.type.value}\n"
        result += f"{' ' * indent}PAYLOAD:\n"
        result += self.payload.repr(indent=indent + 2)
        return result

    def __repr__(self) -> str:
        return self.repr()
