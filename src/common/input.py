from dataclasses import dataclass
from typing import Any, Dict, Self
from src.workflow.parse_exception import ParseException
from src.common.artifact import ArtifactType

class InputSrc:
    class JobOutput:
        job_id: str
        output: str

        def __init__(self, src: str) -> None:
            src_ = src.split('.')
            if len(src_) != 2:
                raise ParseException(f"Incorrect job.output specification: {src}")

            self.job_id, self.output = src_

        def __hash__(self) -> int:
            return hash((self.job_id, self.output))

        def __eq__(self, value: object, /) -> bool:
            if not isinstance(value, InputSrc.JobOutput):
                return False
            return self.job_id == value.job_id and self.output == value.output

        def __repr__(self) -> str:
            return f"{self.job_id}.{self.output}"

    @dataclass
    class Literal:
        src: Any

        def __repr__(self) -> str:
            return self.src.__repr__()

    @dataclass
    class File:
        src: str

        def __repr__(self) -> str:
            return self.src

    @dataclass
    class Variable:
        src: str

        def __repr__(self) -> str:
            return self.src

    Any_ = File | JobOutput | Literal | Variable

@dataclass
class Input:
    id: str
    type_: ArtifactType
    required: bool
    src: InputSrc.Any_

    def repr(self, indent=0) -> str:
        result = ""
        result += f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}TYPE: {self.type_}\n"
        result += f"{' ' * indent}REQUIRED: {self.required}\n"
        result += f"{' ' * indent}SRC: {self.src}\n"
        return result

    def __repr__(self):
        return self.repr()

    @staticmethod
    def from_spec(id: str, spec: Dict):
        if spec is None or "type" not in spec:
            raise ParseException("Output must have a type")

        type_ = ArtifactType.from_type(spec["type"])
        required = spec.get("required", True)
        
        if "job.output" in spec:
            src = InputSrc.JobOutput(spec["job.output"])
        elif "var_name" in spec:
            src = InputSrc.Variable(spec["var_name"])
        elif "const" in spec:
            src = InputSrc.Literal(spec["const"])
        elif "path" in spec:
            src = InputSrc.File(spec["path"])
        else:
            raise ParseException(f"No source found for {id}")

        return Input(id, type_, required, src)

