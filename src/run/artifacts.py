from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory


def publish_output_file(workspace: Path, output_name: str, artifacts_dir: Path) -> Path:
    if not output_name or Path(output_name).name != output_name or output_name == "..":
        raise ValueError(f"Expected an output filename in work/: {output_name}")

    work_dir = workspace / "work"
    source = work_dir / output_name
    if work_dir.is_symlink() or source.is_symlink():
        raise ValueError(f"Output must be a regular file in work/: {output_name}")
    if not source.is_file():
        raise FileNotFoundError(f"Required output file not found: {source}")

    artifacts_dir.mkdir(parents=True, exist_ok=True)
    destination = artifacts_dir / workspace.name
    with TemporaryDirectory(dir=artifacts_dir) as temporary_dir:
        staged_dir = Path(temporary_dir) / workspace.name
        staged_dir.mkdir()
        copyfile(source, staged_dir / output_name)
        staged_dir.rename(destination)

    return destination / output_name
