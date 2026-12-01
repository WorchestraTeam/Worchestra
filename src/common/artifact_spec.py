from dataclasses import dataclass
from enum import Enum
from typing import Dict

ArtifactValue = bool | int | float | str | dict

class ArtifactType(str, Enum):
    FILE = "file"
    BOOL = "bool"
    INT = "int"
    FLOAT = "float"
    STR = "str"
    DICT = "dict"


@dataclass
class Source:
    @staticmethod
    def from_spec(spec: dict[str, object]) -> "Source":
        match spec["kind"]:
            case "literal":
                return LiteralSource(value=spec["value"])
            case "context_variable":
                return ContextVariableSource(variable_name=spec["variable_name"])
            case "external_file":
                return ExternalFileSource(file_ref=spec["file_ref"])
            case "job_output":
                return JobOutputSource(
                    job_id=spec["job_id"],
                    output_name=spec["output_name"],
                )
            case kind:
                raise ValueError(f"Unknown input source kind: {kind}")
@dataclass
class LiteralSource(Source):
    value: ArtifactValue

    def repr(self, indent=0) -> str:
        result = f"{' ' * indent}KIND: literal\n"
        result += f"{' ' * indent}VALUE: {self.value!r}\n"
        return result


@dataclass
class ContextVariableSource(Source):
    variable_name: str

    def repr(self, indent=0) -> str:
        result = f"{' ' * indent}KIND: context_variable\n"
        result += f"{' ' * indent}VARIABLE_NAME: {self.variable_name}\n"
        return result

@dataclass
class ExternalFileSource(Source):
    file_ref: str

    def repr(self, indent=0) -> str:
        result = f"{' ' * indent}KIND: external_file\n"
        result += f"{' ' * indent}FILE_REF: {self.file_ref}\n"
        return result

@dataclass
class JobOutputSource(Source):
    job_id: str
    output_name: str

    def repr(self, indent=0) -> str:
        result = f"{' ' * indent}KIND: job_output\n"
        result += f"{' ' * indent}JOB_ID: {self.job_id}\n"
        result += f"{' ' * indent}OUTPUT_NAME: {self.output_name}\n"
        return result

@dataclass
class InputSpec:
    id: str # name for SDK
    type: ArtifactType
    required: bool
    source: Source

    @classmethod
    def from_spec(cls, id:str, spec: Dict):
        
        required = spec["required"]
        if not isinstance(required, bool):
            raise ValueError(f"{id}: required must be boolean")
        return cls(
            id = id,
            type = ArtifactType(spec["type"]),
            required = required,
            source = Source.from_spec(spec["source"])
        )

    def repr(self, indent=0) -> str:
        result = f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}TYPE: {self.type.value}\n"
        result += f"{' ' * indent}REQUIRED: {self.required}\n"
        result += f"{' ' * indent}SOURCE:\n"
        result += self.source.repr(indent=indent + 2)
        return result

    def __repr__(self) -> str:
        return self.repr()


@dataclass
class OutputSpec:
    """Output declares in Job configuration. 
    sdk.set() register value of declared output.
    Unknown output name will cause an error."""

    id: str # name for SDK
    type: ArtifactType
    required: bool

    @classmethod
    def from_spec(cls, id, spec):
        required = spec["required"]
        if not isinstance(required, bool):
            raise ValueError(f"{id} required must be a boolean")
        return cls(
            id = id,
            type = ArtifactType(spec["type"]),
            required = required
        )

    def repr(self, indent=0) -> str:
        result = f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}TYPE: {self.type.value}\n"
        result += f"{' ' * indent}REQUIRED: {self.required}\n"
        return result

    def __repr__(self) -> str:
        return self.repr()
