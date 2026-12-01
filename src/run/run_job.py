import sys
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from run.artifacts import publish_output_file
from run.log_collector import read_available
from run.python_runtime import start_script, wait_for_exit
from run.run_workspace import (
    copy_input_file,
    copy_script_to_workspace,
    create_log_file,
    create_workspace,
)


def main() -> int:
    parser = ArgumentParser(description="Run a Python script as a local Worchestra job.")
    parser.add_argument("script", type=Path, help="Path to the Python script")
    parser.add_argument("--input", type=Path, help="File to copy into the run's inputs directory")
    parser.add_argument("--output", help="Required output filename to publish from work/")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    args = parser.parse_args()
    timeout_seconds = 30

    try:
        checksum = sha256(args.script.read_bytes()).hexdigest()
        workspace = create_workspace(args.runs_dir, uuid4().hex)
        log_path = create_log_file(workspace)
        script_path = copy_script_to_workspace(args.script, workspace, checksum)

        if args.input is not None:
            input_path = copy_input_file(args.input, workspace)
            print(f"Input: {input_path}")

        print(f"Work: {workspace / 'work'}")
        print(f"Log:  {log_path}")

        process = start_script(Path(sys.executable), script_path, workspace, log_path)
        result = wait_for_exit(process, timeout_seconds)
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
