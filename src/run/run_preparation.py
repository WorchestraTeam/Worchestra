import json
import os
import sys
from collections.abc import Callable
from itertools import count
from pathlib import Path

from pydantic import MISSING

from src.common.artifact_spec import ArtifactValue
from src.common.generated.artifact_kind import ArtifactKind
from src.common.generated.models import InputParameterSourceKind as Source
from src.common.generated.models import ArtifactBinding, Job, RunContext, ScriptRevision
from src.common.json_io import write_json_atomic
from src.run.execution_plan import ExecutionPlan
from src.run.run_workspace import checksum, copy_input_file, copy_script_to_workspace

DEFAULT_JOB_TIMEOUT_SECONDS = 30


InputValue = ArtifactValue | Path | None
LoadArtifact = Callable[[ArtifactBinding], InputValue]


def _resolve_inputs(
    job: Job,
    context: RunContext,
    base_dir: Path,
    load_artifact: LoadArtifact | None,
) -> dict[str, InputValue]:
    variables = {} if context.variables is MISSING else context.variables
    bindings = [] if context.upstream_artifacts is MISSING else context.upstream_artifacts
    artifacts = {f"{b.job_id}/{b.output_name}": b for b in bindings}
    if len(artifacts) != len(bindings):
        raise ValueError("Ambiguous upstream artifact bindings")
    specs = [] if job.inputs is MISSING else job.inputs
    names = {spec.name for spec in specs}
    if "" in names or len(names) != len(specs):
        raise ValueError("Input names must be nonempty and unique")

    inputs: dict[str, InputValue] = {}
    for spec in specs:
        ref = spec.source_ref
        if spec.source_kind == Source.literal:
            value = spec.source_value
            if isinstance(value, str):
                value = json.loads(value)
        elif not isinstance(ref, str) or not ref:
            raise ValueError(f"Input {spec.name!r} requires sourceRef")
        elif spec.source_kind == Source.variable:
            value = variables.get(ref, MISSING)
        elif spec.source_kind == Source.external_file:
            value = (base_dir / ref).resolve()
            if not value.is_relative_to(base_dir.resolve()):
                raise ValueError(f"External file outside input directory: {ref!r}")
        elif spec.source_kind == Source.job_output and ref in artifacts:
            value = load_artifact(artifacts[ref]) if load_artifact is not None else None
            if value is None:
                raise ValueError(f"Cannot load artifact {ref!r} for input {spec.name!r}")
        else:
            value = MISSING

        if value is MISSING:
            if spec.required:
                raise ValueError(f"Missing required input: {spec.name!r}")
            continue
        if not isinstance(value, InputValue):
            raise ValueError(f"Unsupported value for input {spec.name!r}")
        inputs[spec.name] = value

    return inputs


def prepare_run(
    job: Job,
    context: RunContext,
    workspace: Path,
    *,
    base_dir: Path = Path("."),
    script: ScriptRevision | None = None,
    python_executable: Path | None = None,
    load_artifact: LoadArtifact | None = None,
    environment: dict[str, str] | None = None,
) -> ExecutionPlan:
    if job.environment_ref not in (MISSING, None, "") and python_executable is None:
        raise ValueError(f"Job {job.id!r} requires an interpreter for {job.environment_ref!r}")

    files_dir = base_dir / "files" if script else base_dir
    inputs = _resolve_inputs(job, context, files_dir, load_artifact)
    declared = [] if job.outputs is MISSING else [output.name for output in job.outputs]
    if "" in declared or len(set(declared)) != len(declared):
        raise ValueError("Output names must be nonempty and unique")

    script_path = copy_script_to_workspace(
        base_dir / (script.storage_ref if script else job.script_name),
        workspace, script.checksum if script else None,
    )

    entries: dict[str, dict[str, object]] = {}
    file_slots = count()
    for name, value in inputs.items():
        if isinstance(value, Path):
            try:
                input_path = copy_input_file(value, workspace, slot=next(file_slots))
                input_checksum = checksum(input_path)
            except OSError as error:
                raise ValueError(f"Input {name!r}: {error}") from error
            entries[name] = {
                "kind": ArtifactKind.file,
                "path": input_path.relative_to(workspace).as_posix(),
                "sha256": input_checksum,
            }
        else:
            entries[name] = {"kind": ArtifactKind.value, "value": value}

    # The staged script runs from the workspace, outside the source tree.
    env = dict(environment or {})
    root = str(Path(__file__).resolve().parents[2])
    if python_executable and (python_executable.parent.parent / "pyvenv.cfg").is_file():
        env["VIRTUAL_ENV"] = str(python_executable.parent.parent)
        path = env.get("PATH", os.environ.get("PATH", os.defpath))
        env["PATH"] = str(python_executable.parent) + os.pathsep + path
    pythonpath = env.get("PYTHONPATH")
    env["PYTHONPATH"] = root + os.pathsep + pythonpath if pythonpath else root
    plan = ExecutionPlan(
        workspace=workspace,
        interpreter=(python_executable or Path(sys.executable)).absolute(),
        script_path=script_path,
        entry_point=script.entry_point if script and script.entry_point is not MISSING else None,
        environment=env,
        timeout_seconds=(DEFAULT_JOB_TIMEOUT_SECONDS
                         if job.timeout_seconds is MISSING else job.timeout_seconds),
    )
    write_json_atomic(plan.input_manifest, {"inputs": entries})
    write_json_atomic(plan.output_manifest, {"declared": declared, "outputs": {}})
    write_json_atomic(workspace / "meta" / "execution_plan.json", plan.model_dump(mode="json"))
    return plan
