import json
from typing import List, Dict

from pydantic import MISSING

from src.api.workflow_format import _normalize_ports as normalize_ports
from src.common.generated.models import InputParameter, InputParameterSourceKind, JobDefinition, OutputParameter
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


def job_repr(job: JobDefinition, indent=0) -> str:
    result = ""
    result += f"{' ' * indent}ID: {job.id}\n"
    indent += 2
    result += f"{' ' * indent}NAME: {job.id if job.name is MISSING else job.name}\n"
    result += f"{' ' * indent}TIMEOUT_S: {0 if job.timeout_seconds is MISSING else job.timeout_seconds}\n"

    result += f"{' ' * indent}ENV_VARS:\n"
    if job.env is not MISSING:
        for name, value in job.env.items():
            result += f"{' ' * indent}  {name}={value}\n"

    result += f"{' ' * indent}VENV: {'' if job.environment_ref is MISSING else job.environment_ref}\n"
    result += f"{' ' * indent}SRC: {job.script_name}\n"
    result += f"{' ' * indent}LOGS: {'' if job.log_file is MISSING else job.log_file}\n"

    result += f"{' ' * indent}INPUTS:\n"
    for inp in [] if job.inputs is MISSING else job.inputs:
        result += _parameter_repr(inp, indent + 2)

    result += f"{' ' * indent}OUTPUTS:\n"
    for out in [] if job.outputs is MISSING else job.outputs:
        result += _parameter_repr(out, indent + 2)

    return result


def from_spec(id: str, spec: Dict) -> JobDefinition:
    if not isinstance(spec, dict):
        raise ParseException(f"At: jobs.{id}")

    job = {**spec, "id": id}
    timeout = job.pop("timeout", 0)
    if timeout != 0:
        job.setdefault("timeoutSeconds", timeout)
    if "virtualenv" in job:
        job.setdefault("environmentRef", job.pop("virtualenv"))

    if "src" in job:
        job.setdefault("scriptName", job.pop("src"))
    if "scriptName" not in job:
        raise ParseException(f"At: jobs.{id}.src")

    try:
        if isinstance(job.get("inputs"), (dict, list)):
            job["inputs"] = _load_inputs(job["inputs"])
    except (ParseException, ValueError, TypeError, KeyError) as e:
        raise ParseException(f"At: jobs.{id}.inputs\n{e}")
    try:
        if isinstance(job.get("outputs"), (dict, list)):
            job["outputs"] = _load_outputs(job["outputs"])
    except (ParseException, ValueError, TypeError, KeyError) as e:
        raise ParseException(f"At: jobs.{id}.outputs\n{e}")

    try:
        return JobDefinition.model_validate(job)
    except ValueError as e:
        raise ParseException(f"At: jobs.{id}\n{e}")


def _load_inputs(spec: Dict | List[Dict]):
    inputs = []
    if isinstance(spec, dict):
        spec = normalize_ports(spec, "inputs", inputs=True)
    for data in spec:
        if "type" not in data:
            raise ParseException(f"Input {data['name']} must have a type")
        inp = InputParameter.model_validate(data)
        job_output_ref(inp)
        inputs.append(inp)

    return inputs


def _load_outputs(spec: Dict | List[Dict]):
    outputs = []
    if isinstance(spec, dict):
        spec = normalize_ports(spec, "outputs", inputs=False)
    for data in spec:
        if "type" not in data:
            raise ParseException(f"Output {data['name']} must have a type")
        outputs.append(OutputParameter.model_validate(data))

    return outputs
