import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

from src.common.generated.models import Job, JobRun, JobRunState, LogPage, RunContext, RunFailure, ScriptRevision
from src.job.job_run_store import JobRunStore
from src.run.artifact_store import ArtifactStore
from src.run.log_collector import LOG_PATH, create_log_file, log_orchestrator_error, read_log_page
from src.run.python_runtime import LogCollectionError, start_execution, wait_for_exit
from src.run.run_finalizer import finalize_run
from src.run.run_preparation import prepare_run
from src.run.run_workspace import create_workspace

logger = logging.getLogger(__name__)


class JobRunner:
    def __init__(
        self,
        store: JobRunStore,
        runs_dir: Path = Path("runs"),
        *,
        base_dir: Path = Path("."),
        artifacts_dir: Path | None = None,
        python_executable: Path | None = None,
        resolve_environment: Callable[[str], Path | None] | None = None,
        environment: dict[str, str] | None = None,
        resolve_script: Callable[[str], ScriptRevision] | None = None,
    ):
        self.store = store
        self.runs_dir = runs_dir.resolve()
        self.base_dir = base_dir.resolve()
        self.artifact_store = ArtifactStore(store, artifacts_dir or self.runs_dir.parent / "artifacts")
        self.python_executable = python_executable
        self.resolve_environment = resolve_environment
        self.environment = dict(environment or {})
        self.resolve_script = resolve_script
        self.executor = ThreadPoolExecutor(thread_name_prefix="job")

    def start(self, job: Job, context: RunContext) -> UUID:
        job = job.model_copy(deep=True)
        context = context.model_copy(deep=True)
        script = self.resolve_script(job.script_name) if self.resolve_script else None
        run = JobRun(
            environment_ref=job.environment_ref,
            id=uuid4(), job_id=job.id, job_revision=job.revision,
            workflow_run_id=context.workflow_run_id, state=JobRunState.pending,
            started_at=None, finished_at=None, exit_code=None, artifacts=[],
        )
        if script is not None:
            run.script_revision_id = script.id
        self.store.create(run)
        try:
            future = self.executor.submit(self._execute, run, job, context, script)
        except RuntimeError as error:
            self._fail(run, "start", error)
            raise
        future.add_done_callback(self._report_worker_error)
        return run.id

    def get_result(self, run_id: UUID) -> JobRun:
        run = self.store.get(run_id)
        if run is None:
            raise KeyError(run_id)
        return run

    def get_logs(self, run_id: UUID, offset: int = 0, limit: int = 200) -> LogPage:
        path = self.runs_dir / str(run_id) / LOG_PATH
        return read_log_page(path, self.get_result(run_id), offset, limit)

    def shutdown(self) -> None:
        self.executor.shutdown()

    def _execute(self, run: JobRun, job: Job, context: RunContext, script: ScriptRevision | None) -> None:
        step = "preparation"
        log_path = None
        try:
            workspace = create_workspace(self.runs_dir, run.id)
            log_path = create_log_file(workspace)
            python = self.python_executable
            reference = job.environment_ref
            if isinstance(reference, str) and reference and self.resolve_environment is not None:
                python = self.resolve_environment(reference)
                if python is None:
                    raise ValueError(f"Неизвестное Python-окружение: {reference!r}")
                if not python.is_file():
                    raise ValueError(f"Интерпретатор Python недоступен для окружения {reference!r}")
            plan = prepare_run(
                job, context, workspace, base_dir=self.base_dir, script=script,
                python_executable=python, environment=self.environment,
                load_artifact=self.artifact_store.get_content,
            )
            step = "execution"
            with start_execution(plan) as process:
                run.state = JobRunState.running
                run.started_at = datetime.now(UTC)
                self.store.update(run)
                result = wait_for_exit(process, plan.timeout_seconds)
                run.exit_code = result.exit_code
                run.timed_out = result.timed_out
            if run.timed_out:
                raise TimeoutError(f"Process timed out after {plan.timeout_seconds} seconds")
            if run.exit_code != 0:
                raise RuntimeError(f"Process exited with code {run.exit_code}")

            step = "finalization"
            finalize_run(run, job, plan, self.artifact_store)
        except Exception as error:
            if isinstance(error, LogCollectionError):
                step = "logs"
            if log_path is not None:
                log_orchestrator_error(log_path, error)
            self._fail(run, step, error)

    def _fail(self, run: JobRun, step: str, error: Exception) -> None:
        run.state = JobRunState.failed
        run.finished_at = datetime.now(UTC)
        run.failure = RunFailure(
            run_id=str(run.id), step=step, code=type(error).__name__,
            message=str(error) or type(error).__name__, occurred_at=run.finished_at,
        )
        self.store.update(run)

    @staticmethod
    def _report_worker_error(future: Future[None]) -> None:
        if error := future.exception():
            logger.error("Could not persist job failure", exc_info=error)
