import json
from pathlib import Path

from pydantic import MISSING

from src.common.artifact_spec import ArtifactValue
from src.common.generated.models import ArtifactKind, Job, JobRun
from src.run.artifact_store import ArtifactStore
from src.run.execution_plan import ExecutionPlan


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate key in output manifest")
    return result


def _output_file(work: Path, name: str) -> Path:
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError(f"Invalid output path: {name}")
    path = work
    for part in relative.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Output must be a regular file: {name}")
    if work.is_symlink() or not path.is_file():
        raise FileNotFoundError(f"Required output file not found: {name}")
    return path


def finalize_run(run: JobRun, job: Job, plan: ExecutionPlan, artifacts: ArtifactStore) -> None:
    # The script can edit the manifest. Use the original job for all declarations.
    with plan.output_manifest.open(encoding="utf-8") as file:
        entries = json.load(file, object_pairs_hook=_unique_keys)["outputs"]
    specs = [] if job.outputs is MISSING else job.outputs
    if not isinstance(entries, dict) or entries.keys() - {spec.name for spec in specs}:
        raise ValueError("Invalid or undeclared outputs")

    outputs: dict[str, ArtifactValue | Path] = {}
    for spec in specs:
        name = spec.name
        if name not in entries:
            if spec.required:
                raise ValueError(f"Missing required output: {name!r}")
            continue
        entry = entries[name]
        match entry:
            case {"kind": ArtifactKind.file, "path": str(path)} if len(entry) == 2:
                outputs[name] = _output_file(plan.working_directory, path)
            case {"kind": ArtifactKind.value, "value": value} if len(entry) == 2 and isinstance(value, ArtifactValue):
                outputs[name] = value
            case _:
                raise ValueError(f"Invalid output: {name!r}")

    artifacts.save_all(run, outputs)
