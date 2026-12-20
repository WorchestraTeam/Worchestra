from dataclasses import dataclass
from typing import Dict
from src.workflow.parse_exception import ParseException
from src.common.artifact import ArtifactType

@dataclass
class Output:
    id: str
    type_: ArtifactType
    required: bool

    def repr(self, indent=0) -> str:
        result = ""
        result += f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}TYPE: {self.type_}\n"
        result += f"{' ' * indent}REQUIRED: {self.required}\n"
        return result

    def __repr__(self):
        return self.repr()

    @staticmethod
    def from_spec(id: str, spec: Dict):
        if spec is None or "type" not in spec:
            raise ParseException("Output must have a type")

        type_ = ArtifactType.from_type(spec["type"])
        required = spec.get("required", False)

        return Output(id, type_, required)

