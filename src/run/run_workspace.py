from hashlib import file_digest
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from uuid import UUID


def create_workspace(runs_dir: Path, run_id: UUID) -> Path:
    workspace = runs_dir / str(run_id)
    workspace.mkdir(parents=True)

    for name in ("inputs", "meta", "work", "logs"):
        (workspace / name).mkdir()

    return workspace


def checksum(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def copy_input_file(input_path: Path, workspace: Path, *, slot: int) -> Path:
    directory = workspace / "inputs" / str(slot)
    directory.mkdir()
    return copyfile(input_path, directory / input_path.name)


def copy_script_to_workspace(script_path: Path, workspace: Path, expected: str | None = None) -> Path:
    if expected is None:
        expected = checksum(script_path)
    script_dir = workspace / "meta" / "script"
    with TemporaryDirectory(dir=script_dir.parent) as temporary_dir:
        staged = copyfile(script_path, Path(temporary_dir) / script_path.name)
        if checksum(staged) != expected:
            raise ValueError(f"Script checksum mismatch: {script_path}")
        Path(temporary_dir).rename(script_dir)
    return script_dir / script_path.name
