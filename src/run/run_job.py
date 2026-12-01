import json
import os
import sys
from argparse import ArgumentParser
from hashlib import file_digest, sha256
from pathlib import Path
from uuid import uuid4

from src.run.artifacts import publish_output_file
from src.run.execution_plan import ExecutionPlan
from src.run.log_collector import read_available
from src.run.python_runtime import start_execution, wait_for_exit
from src.run.run_workspace import (
    copy_input_file,
    copy_script_to_workspace,
    create_log_file,
    create_workspace,
    write_run_metadata,
)


def main() -> int:
    parser = ArgumentParser(description="Run a Python script as a local Worchestra job.")
    parser.add_argument("script", type=Path, help="Path to the Python script")
    parser.add_argument(
        "--input", action="append", nargs=2, metavar=("NAME", "PATH"), default=[],
        help="Named file input (repeatable)",
    )
    parser.add_argument(
        "--value", action="append", nargs=2, metavar=("NAME", "JSON"), default=[],
        help="Named JSON value input (repeatable)",
    )
    parser.add_argument("--output", help="Required output filename to publish from work/")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    args = parser.parse_args()
    timeout_seconds = 30

    try:
        inputs = {}
        names = [name for name, _ in args.input + args.value]
        if "" in names or len(names) != len(set(names)):
            raise ValueError("Input names must be nonempty and unique")

        for name, raw_value in args.value:
            value = json.loads(raw_value)
            value_type = type(value)
            if value_type not in (bool, int, float, str, dict):
                raise ValueError(f"{name}: expected a boolean, number, string, or object")
            inputs[name] = {"type": value_type.__name__, "value": value}

        checksum = sha256(args.script.read_bytes()).hexdigest()
        workspace = create_workspace(args.runs_dir, uuid4().hex)
        log_path = create_log_file(workspace)
        script_path = copy_script_to_workspace(args.script, workspace, checksum)

        for slot, (name, path) in enumerate(args.input):
            input_path = copy_input_file(Path(path), workspace, slot=slot)
            with input_path.open("rb") as input_file:
                input_checksum = file_digest(input_file, "sha256").hexdigest()
            inputs[name] = {
                "type": "file",
                "path": input_path.relative_to(workspace).as_posix(),
                "sha256": input_checksum,
            }
            print(f"Input: {input_path}")

        manifest_path = (workspace / "meta" / "inputs.json").resolve()
        write_run_metadata(manifest_path, {"inputs": inputs})
        # The staged script runs from the workspace, outside the source tree.
        module_paths = [str(Path(__file__).resolve().parents[2])]
        if inherited_pythonpath := os.environ.get("PYTHONPATH"):
            module_paths.append(inherited_pythonpath)
        plan = ExecutionPlan(
            python_executable=Path(sys.executable).absolute(),
            script_path=script_path.absolute(),
            arguments=(),
            working_directory=(workspace / "work").absolute(),
            environment={
                "WORCHESTRA_INPUT_MANIFEST": str(manifest_path),
                "PYTHONPATH": os.pathsep.join(module_paths),
            },
            timeout_seconds=timeout_seconds,
            input_manifest=manifest_path,
        )
        write_run_metadata(workspace / "meta" / "execution_plan.json", plan.as_dict())

        print(f"Work: {workspace / 'work'}")
        print(f"Log:  {log_path}")

        process = start_execution(plan, log_path)
        result = wait_for_exit(process, plan.timeout_seconds)
        log_preview, _ = read_available(log_path)
        if log_preview:
            print(log_preview.decode("utf-8", errors="replace").rstrip("\n"))

        if result.timed_out:
            print(f"Process timed out after {timeout_seconds} seconds.")
            return 1

        print(f"Process exit code: {result.exit_code}")
        if result.exit_code != 0:
            return 1

        if args.output is not None:
            artifacts_dir = args.runs_dir.parent / "artifacts"
            artifact_path = publish_output_file(workspace, args.output, artifacts_dir)
            print(f"Artifact: {artifact_path}")
    except (OSError, ValueError) as error:
        print(f"Run failed: {error}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
