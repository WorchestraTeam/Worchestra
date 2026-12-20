import json
from dataclasses import dataclass
from typing import List, Dict

from src.api.workflow_format import _normalize_ports as normalize_ports
from src.common.generated.models import InputParameter, InputParameterSourceKind, OutputParameter
from src.workflow.parse_exception import ParseException


def job_output_ref(port: InputParameter) -> tuple[str, str] | None:
    if port.source_kind != InputParameterSourceKind.job_output:
        return None
    ref = port.source_ref
    parts = ref.replace(".", "/").split("/") if isinstance(ref, str) else []
    if len(parts) != 2 or not all(parts):
        raise ParseException(f"Некорректная ссылка на выход для входа {port.name}")
    return parts[0], parts[1]


def _parameter_repr(port: InputParameter | OutputParameter, indent: int) -> str:
    result = f"{' ' * indent}ID: {port.name}\n"
    indent += 2
    result += f"{' ' * indent}TYPE: {port.type}\n"
    result += f"{' ' * indent}REQUIRED: {port.required}\n"
    if isinstance(port, InputParameter):
        source = port.source_ref
        if port.source_kind == InputParameterSourceKind.literal:
            value = port.source_value
            source = repr(json.loads(value) if isinstance(value, str) else value)
        elif ref := job_output_ref(port):
            source = ".".join(ref)
        result += f"{' ' * indent}SRC: {source}\n"
    return result


@dataclass
class Job:
    id: str
    name: str
    timeout_s: float
    env: List[str]
    virtualenv: str
    src: str
    log_file: str
    inputs: List[InputParameter]
    outputs: List[OutputParameter]

    def repr(self, indent=0) -> str:
        result = ""
        result += f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}NAME: {self.name}\n"
        result += f"{' ' * indent}TIMEOUT_S: {self.timeout_s}\n"

        result += f"{' ' * indent}ENV_VARS:\n"
        for var in self.env:
            result += f"{' ' * indent}  {var}\n"

        result += f"{' ' * indent}VENV: {self.virtualenv}\n"
        result += f"{' ' * indent}SRC: {self.src}\n"
        result += f"{' ' * indent}LOGS: {self.log_file}\n"

        result += f"{' ' * indent}INPUTS:\n"
        for inp in self.inputs:
            result += _parameter_repr(inp, indent + 2)

        result += f"{' ' * indent}OUTPUTS:\n"
        for out in self.outputs:
            result += _parameter_repr(out, indent + 2)

        return result

    def __repr__(self):
        return self.repr()

    @staticmethod
    def from_spec(id: str, spec: Dict):
        name = spec.get("name", id)
        timeout = spec.get("timeout", 0)
        env = Job._load_env(spec.get("env", {}))
        virtualenv = spec.get("virtualenv", "")

        try:
            src = spec["src"]
        except KeyError:
            raise ParseException(f"At: jobs.{id}.src")

        log_file = spec.get("log_file", "")
        try:
            inputs = Job._load_inputs(spec.get("inputs", {}))
        except (ParseException, ValueError, TypeError) as e:
            raise ParseException(f"At: jobs.{id}.inputs\n{e}")
        try:
            outputs = Job._load_outputs(spec.get("outputs", {}))
        except (ParseException, ValueError, TypeError) as e:
            raise ParseException(f"At: jobs.{id}.outputs\n{e}")

        return Job(id, name, timeout, env, virtualenv, src, log_file, inputs, outputs)

    @staticmethod
    def _load_env(spec: Dict):
        env = []
        
        for name, value in spec.items():
            env.append(f"{name}={value}")

        return env

    @staticmethod
    def _load_inputs(spec: Dict):
        inputs = []
        for data in normalize_ports(spec, "inputs", inputs=True):
            if "type" not in data:
                raise ParseException(f"Input {data['name']} must have a type")
            inp = InputParameter.model_validate(data)
            job_output_ref(inp)
            inputs.append(inp)

        return inputs

    @staticmethod
    def _load_outputs(spec: Dict):
        outputs = []
        for data in normalize_ports(spec, "outputs", inputs=False):
            if "type" not in data:
                raise ParseException(f"Output {data['name']} must have a type")
            outputs.append(OutputParameter.model_validate(data))

        return outputs
