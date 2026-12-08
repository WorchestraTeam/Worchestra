import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import file_digest, sha256
from itertools import count
from pathlib import Path
from uuid import uuid4

from src.common.artifact import Artifact, FilePayload, ValuePayload
from src.common.artifact_spec import (
    ArtifactType,
    ArtifactValue,
    ContextVariableSource,
    ExternalFileSource,
    JobOutputSource,
    LiteralSource,
)
from src.job.job import Job
from src.job.run_context import RunContext
from src.run.execution_plan import ExecutionPlan
from src.run.run_workspace import (
    copy_input_file,
    copy_script_to_workspace,
    create_log_file,
    create_workspace,
    write_run_metadata,
)

InputValue = ArtifactValue | Path | None


@dataclass(frozen=True)
class PreparedRun:
    workspace: Path
    log_path: Path
    plan: ExecutionPlan


def prepare_run(
    job: Job,
    context: RunContext,
    *,
    runs_dir: Path = Path("runs"),
    base_dir: Path = Path("."),
    python_executable: Path | None = None,
    load_artifact: Callable[[str], Artifact | None] | None = None,
) -> PreparedRun:
    """Resolve inputs against an existing run context and prepare the Python launch."""
    if job.virtualenv and python_executable is None:
        raise ValueError(f"Job {job.id!r} requires an interpreter for {job.virtualenv!r}")

    inputs: dict[str, InputValue] = {}
    seen_names: set[str] = set()
    for spec in job.inputs:
        if not spec.id or spec.id in seen_names:
            raise ValueError(f"Input names must be nonempty and unique: {spec.id!r}")
        seen_names.add(spec.id)

        source = spec.source
        match source:
            case LiteralSource(value=value):
                pass
            case ContextVariableSource(variable_name=name) if name in context.variables:
                value = context.variables[name]
            case ExternalFileSource(file_ref=file_ref):
                value = base_dir / file_ref
            case JobOutputSource(job_id=job_id, output_name=name) if (
                job_id, name
            ) in context.upstream_artifacts:
                artifact_id = context.upstream_artifacts[job_id, name]
                artifact = load_artifact(artifact_id) if load_artifact else None
                if artifact is None or artifact.id != artifact_id or artifact.name != name:
                    raise ValueError(f"Input {spec.id!r}: cannot resolve artifact {artifact_id!r}")
                if artifact.type != spec.type:
                    raise ValueError(f"Input {spec.id!r}: artifact has an unexpected type")
                if isinstance(artifact.payload, FilePayload):
                    value = base_dir / artifact.payload.file_ref
                elif isinstance(artifact.payload, ValuePayload):
                    value = artifact.payload.value
                else:
                    raise ValueError(f"Input {spec.id!r}: invalid artifact payload")
            case ContextVariableSource() | JobOutputSource():
                if spec.required:
                    raise ValueError(f"Missing required input: {spec.id!r}")
                continue
            case _:
                raise ValueError(f"Input {spec.id!r}: unsupported source")

        if value is None:
            if spec.type == ArtifactType.FILE:
                raise ValueError(f"Input {spec.id!r}: expected a file, got null")
        elif spec.type == ArtifactType.FILE:
            if not isinstance(value, Path):
                raise ValueError(f"Input {spec.id!r}: expected a file")
        elif type(value).__name__ != spec.type.value:
            raise ValueError(f"Input {spec.id!r}: expected {spec.type.value}")
        inputs[spec.id] = value

    return stage_run(
        script=base_dir / job.src,
        inputs=inputs,
        runs_dir=runs_dir,
        python_executable=python_executable or Path(sys.executable),
        environment=dict(entry.split("=", 1) for entry in job.env),
        timeout_seconds=job.timeout_s or 30,
    )


def stage_run(
    *,
    script: Path,
    inputs: dict[str, InputValue],
    runs_dir: Path,
    python_executable: Path,
    environment: dict[str, str],
    timeout_seconds: float,
) -> PreparedRun:
    checksum = sha256(script.read_bytes()).hexdigest()
    workspace = create_workspace(runs_dir, uuid4().hex)
    log_path = create_log_file(workspace)
    script_path = copy_script_to_workspace(script, workspace, checksum)

    entries: dict[str, dict[str, object]] = {}
    file_slots = count()
    for name, value in inputs.items():
        if isinstance(value, Path):
            try:
                input_path = copy_input_file(value, workspace, slot=next(file_slots))
                with input_path.open("rb") as input_file:
                    input_checksum = file_digest(input_file, "sha256").hexdigest()
            except OSError as error:
                raise ValueError(f"Input {name!r}: {error}") from error
            entries[name] = {
                "type": "file",
                "path": input_path.relative_to(workspace).as_posix(),
                "sha256": input_checksum,
            }
        else:
            entries[name] = {
                "type": "null" if value is None else type(value).__name__,
                "value": value,
            }

    manifest_path = (workspace / "meta" / "inputs.json").resolve()
    write_run_metadata(manifest_path, {"inputs": entries})

    # The staged script runs from the workspace, outside the source tree.
    module_paths = [str(Path(__file__).resolve().parents[2])]
    if pythonpath := environment.get("PYTHONPATH", os.environ.get("PYTHONPATH")):
        module_paths.append(pythonpath)
    plan = ExecutionPlan(
        python_executable=python_executable.absolute(),
        script_path=script_path.absolute(),
        arguments=(),
        working_directory=(workspace / "work").absolute(),
        environment={
            **environment,
            "WORCHESTRA_INPUT_MANIFEST": str(manifest_path),
            "PYTHONPATH": os.pathsep.join(module_paths),
        },
        timeout_seconds=timeout_seconds,
        input_manifest=manifest_path,
    )
    write_run_metadata(workspace / "meta" / "execution_plan.json", plan.as_dict())
    return PreparedRun(workspace=workspace, log_path=log_path, plan=plan)
