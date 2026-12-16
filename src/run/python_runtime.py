import os
import subprocess
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from pydantic import BaseModel

from src.run.execution_plan import ExecutionPlan
from src.run.log_collector import collect_logs


class ExecutionResult(BaseModel, frozen=True, extra="forbid"):
    exit_code: int
    timed_out: bool


class LogCollectionError(OSError):
    pass


@contextmanager
def start_execution(plan: ExecutionPlan) -> Generator[subprocess.Popen[bytes], None, None]:
    command = [str(plan.interpreter), "-u"]
    if plan.entry_point:
        command.extend([
            "-c",
            "import runpy, sys\n"
            "name = sys.argv[1]\n"
            "del sys.argv[:2]\n"
            "runpy.run_path(sys.argv[0])[name]()",
            plan.entry_point,
        ])
    command.extend([str(plan.script_path), *plan.arguments])
    env = {
        **os.environ,
        **plan.environment,
        "WORCHESTRA_INPUT_MANIFEST": str(plan.input_manifest),
        "WORCHESTRA_OUTPUT_MANIFEST": str(plan.output_manifest),
    }
    with subprocess.Popen(
        command, cwd=plan.working_directory, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as process:
        with ThreadPoolExecutor(max_workers=1) as pool:
            try:
                logs = pool.submit(collect_logs, process, plan.log_path)
                yield process
            finally:
                if process.poll() is None:
                    stop_execution(process)
        try:
            logs.result()
        except Exception as error:
            raise LogCollectionError(str(error)) from error
        if not plan.log_path.is_file():
            raise LogCollectionError("Log file not found")


def stop_execution(process: subprocess.Popen[bytes]) -> int:
    process.terminate()
    try:
        return process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        process.kill()
        return process.wait()


def wait_for_exit(
    process: subprocess.Popen[bytes], timeout_seconds: float
) -> ExecutionResult:
    try:
        return ExecutionResult(exit_code=process.wait(timeout=timeout_seconds), timed_out=False)
    except subprocess.TimeoutExpired:
        return ExecutionResult(exit_code=stop_execution(process), timed_out=True)
