import json
import os
from pathlib import Path

from src.common.artifact_spec import ArtifactValue
from src.common.generated.artifact_kind import ArtifactKind
from src.common.json_io import write_json_atomic

SDKValue = ArtifactValue | Path


def get(name: str) -> SDKValue | None:
    path = Path(os.environ["WORCHESTRA_INPUT_MANIFEST"])
    entry = json.loads(path.read_bytes())["inputs"][name]
    if ArtifactKind(entry["kind"]) == ArtifactKind.file:
        return (path.parent.parent / entry["path"]).resolve()
    return entry["value"]


def set(name: str, value: SDKValue) -> None:
    path = Path(os.environ["WORCHESTRA_OUTPUT_MANIFEST"])
    manifest = json.loads(path.read_bytes())

    if name not in manifest["declared"]:
        raise KeyError(name)
    outputs = manifest["outputs"]
    if name in outputs:
        raise ValueError(f"Output {name!r} already registered")

    if isinstance(value, Path):
        work = path.parent.parent / "work"
        relative = value.relative_to(work) if value.is_absolute() else value
        if not relative.parts or ".." in relative.parts:
            raise ValueError(f"Expected a file path inside work/ for output {name!r}")
        entry = {"kind": ArtifactKind.file, "path": relative.as_posix()}
    elif isinstance(value, ArtifactValue):
        entry = {"kind": ArtifactKind.value, "value": value}
    else:
        raise TypeError(f"Unsupported value for output {name!r}")

    outputs[name] = entry
    write_json_atomic(path, manifest)
