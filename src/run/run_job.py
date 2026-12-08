import json
import sys
from argparse import ArgumentParser
from pathlib import Path

from src.run.artifacts import publish_output_file
from src.run.log_collector import read_available
from src.run.python_runtime import start_execution, wait_for_exit
from src.run.run_preparation import InputValue, stage_run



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
        inputs: dict[str, InputValue] = {}
        names = [name for name, _ in args.input + args.value]
        if "" in names or len(names) != len(set(names)):
            raise ValueError("Input names must be nonempty and unique")

        for name, raw_value in args.value:
            value = json.loads(raw_value)
            value_type = type(value)
            if value_type not in (bool, int, float, str, dict):
                raise ValueError(f"{name}: expected a boolean, number, string, or object")
            inputs[name] = value
        inputs.update((name, Path(path)) for name, path in args.input)

        prepared = stage_run(
            script=args.script,
            inputs=inputs,
            runs_dir=args.runs_dir,
            python_executable=Path(sys.executable),
            environment={},
            timeout_seconds=timeout_seconds,
        )
        workspace, log_path, plan = prepared.workspace, prepared.log_path, prepared.plan
        with plan.input_manifest.open(encoding="utf-8") as manifest:
            entries = json.load(manifest)["inputs"]
        for name, _ in args.input:
            print(f"Input: {workspace / entries[name]['path']}")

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
