import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ExecutionResult:
    exit_code: int
    timed_out: bool


def start_script(
    python_executable: Path, script_path: Path, workspace: Path, log_path: Path
) -> subprocess.Popen[bytes]:
    with log_path.open("ab") as log:
        return subprocess.Popen(
            [python_executable.absolute(), "-u", script_path.absolute()],
            cwd=workspace / "work",
            stdout=log,
            stderr=subprocess.STDOUT,
        )


def wait_for_exit(
    process: subprocess.Popen[bytes], timeout_seconds: float
) -> ExecutionResult:
    try:
        return ExecutionResult(process.wait(timeout=timeout_seconds), timed_out=False)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            exit_code = process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            process.kill()
            exit_code = process.wait()

        return ExecutionResult(exit_code, timed_out=True)
