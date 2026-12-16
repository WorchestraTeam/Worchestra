import json
from pathlib import Path
from tempfile import TemporaryDirectory


def write_json_atomic(path: Path, data: dict[str, object]) -> None:
    with TemporaryDirectory(dir=path.parent) as temporary_dir:
        temporary_path = Path(temporary_dir) / path.name
        temporary_path.write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(path)
