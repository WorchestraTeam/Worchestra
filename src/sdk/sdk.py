import json
import os
from pathlib import Path

SDKValue = bool | int | float | str | dict | Path


def get(input_name: str) -> SDKValue:
    manifest_path = Path(os.environ["WORCHESTRA_INPUT_MANIFEST"])
    with manifest_path.open(encoding="utf-8") as file:
        manifest = json.load(file)

    entry = manifest["inputs"][input_name]
    if entry["type"] == "file":
        workspace = manifest_path.parent.parent
        return (workspace / entry["path"]).resolve()

    return entry["value"]

def set(ouput_name: str, value: SDKValue) -> None:
    pass