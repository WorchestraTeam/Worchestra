import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from src.run.execution_plan import ExecutionPlan


@dataclass(frozen=True)
class ExecutionResult:
    exit_code: int
    timed_out: bool


def start_script(
    python_executable: Path,
    script_path: Path,
    workspace: Path,
    log_path: Path,
    *,
    input_manifest: Path | None = None,
) -> subprocess.Popen[bytes]:
    environment = {}
    if input_manifest is not None:
        environment["WORCHESTRA_INPUT_MANIFEST"] = str(input_manifest.resolve())

    return _start_process(
        [str(python_executable.absolute()), "-u", str(script_path.absolute())],
        workspace / "work",
        log_path,
        environment,
    )


def start_execution(plan: ExecutionPlan, log_path: Path) -> subprocess.Popen[bytes]:
    return _start_process(
        [str(plan.python_executable), "-u", str(plan.script_path), *plan.arguments],
        plan.working_directory,
        log_path,
        plan.environment,
    )


def _start_process(
    command: list[str], cwd: Path, log_path: Path, environment: dict[str, str]
) -> subprocess.Popen[bytes]:
    with log_path.open("ab") as log:
        return subprocess.Popen(
            command,
            cwd=cwd,
            stdout=log,
            stderr=subprocess.STDOUT,
            env={**os.environ, **environment} if environment else None,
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
