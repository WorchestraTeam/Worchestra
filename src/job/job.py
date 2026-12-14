from dataclasses import dataclass
from typing import List, Dict
from src.common.input import Input
from src.common.output import Output
from src.workflow.parse_exception import ParseException

@dataclass
class Job:
    id: str
    name: str
    timeout_s: float
    env: List[str]
    virtualenv: str
    src: str
    log_file: str
    inputs: List[Input]
    outputs: List[Output]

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
            result += inp.repr(indent=indent+2)

        result += f"{' ' * indent}OUTPUTS:\n"
        for out in self.outputs:
            result += out.repr(indent=indent+2)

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
        except ParseException as e:
            raise ParseException(f"At: jobs.{id}.inputs\n{e}")
        try:
            outputs = Job._load_outputs(spec.get("outputs", {}))
        except ParseException as e:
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
        
        for id, input_spec in spec.items():
            inputs.append(Input.from_spec(id, input_spec))

        return inputs

    @staticmethod
    def _load_outputs(spec: Dict):
        outputs = []
        
        for id, output_spec in spec.items():
            outputs.append(Output.from_spec(id, output_spec))

        return outputs
