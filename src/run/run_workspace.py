import json
from hashlib import sha256
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory


def write_run_metadata(path: Path, data: dict[str, object]) -> None:
    with TemporaryDirectory(dir=path.parent) as temporary_dir:
        temporary_path = Path(temporary_dir) / path.name
        temporary_path.write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(path)


def create_workspace(runs_dir: Path, run_id: str) -> Path:
    workspace = runs_dir / run_id
    workspace.mkdir(parents=True)

    for name in ("inputs", "meta", "work", "logs"):
        (workspace / name).mkdir()

    return workspace


def create_log_file(workspace: Path) -> Path:
    log_path = workspace / "logs" / "execution.log"
    log_path.touch(exist_ok=False)
    return log_path


def copy_input_file(
    input_path: Path, workspace: Path, *, slot: int | None = None
) -> Path:
    directory = workspace / "inputs"
    if slot is not None:
        directory = directory / str(slot)
        directory.mkdir()
    destination = directory / input_path.name
    copyfile(input_path, destination)
    return destination


def copy_script_to_workspace(
    script_path: Path, workspace: Path, expected_checksum: str
) -> Path:
    script_dir = workspace / "meta" / "script"

    with TemporaryDirectory(dir=script_dir.parent) as temporary_dir:
        staged_dir = Path(temporary_dir) / "script"
        staged_dir.mkdir()
        staged_script = staged_dir / script_path.name
        copyfile(script_path, staged_script)

        if sha256(staged_script.read_bytes()).hexdigest() != expected_checksum:
            raise ValueError(f"Script checksum mismatch: {script_path}")

        staged_dir.rename(script_dir)

    return script_dir / script_path.name
