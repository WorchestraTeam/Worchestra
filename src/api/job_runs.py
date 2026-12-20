import json
import os
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from pydantic import MISSING, ValidationError

from src.common.generated.models import Job, JobRun, JobRunRequest, LogPage, ScriptRevision
from src.job.job_run_store import JobRunStore
from src.job.job_runner import JobRunner

from . import database
from .errors import ApiError, validation_details
from .schemas import ErrorResponse
from .scripts import store as scripts
from .workflow_execution import execute_workflow
from .workflows import controller as workflows


def configured_interpreters() -> dict[str, Path]:
    configuration_error = "WORCHESTRA_VIRTUALENVS: ожидается JSON-объект с именами окружений и абсолютными путями"
    try:
        environments = json.loads(os.environ.get("WORCHESTRA_VIRTUALENVS", "{}"))
    except json.JSONDecodeError as error:
        raise ValueError(configuration_error) from error
    if not isinstance(environments, dict) or any(
        not name or not isinstance(directory, str) or not Path(directory).is_absolute()
        for name, directory in environments.items()
    ):
        raise ValueError(configuration_error)
    interpreter = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return {name: Path(directory) / interpreter for name, directory in environments.items()}


@asynccontextmanager
async def lifespan(app: FastAPI):
    root = database.DATABASE_PATH.parent
    runner = JobRunner(
        JobRunStore(database.DATABASE_PATH), root / "runs", base_dir=root,
        python_environments=configured_interpreters(), resolve_script=resolve_script,
    )
    try:
        yield {
            "job_runner": runner,
            "workflow_executor": partial(execute_workflow, runner),
        }
    finally:
        runner.shutdown()


router = APIRouter(
    prefix="/job-runs",
    lifespan=lifespan,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


def get_runner(request: Request) -> JobRunner:
    return request.state.job_runner


Runner = Annotated[JobRunner, Depends(get_runner)]


def resolve_script(name: str) -> ScriptRevision:
    revisions = scripts.list_revisions(name)
    if len(revisions) != 1:
        raise ApiError(409, "SCRIPT_REVISION_AMBIGUOUS", "Не удалось однозначно определить ревизию скрипта")
    return ScriptRevision.model_validate(revisions[0].model_dump(exclude_none=True))


def get_job(job_id: str) -> Job:
    # Until standalone jobs are stored, only an unambiguous workflow job can be run.
    matches = [
        (job, workflow.revision)
        for workflow in workflows.list()
        if workflow.definition is not MISSING and workflow.definition.jobs is not MISSING
        for job in workflow.definition.jobs if job.id == job_id
    ]
    if not matches:
        raise ApiError(404, "JOB_NOT_FOUND", "Джоба не найдена")
    if len(matches) > 1:
        raise ApiError(409, "JOB_ID_AMBIGUOUS", "Найдено несколько джоб с таким ID")
    job, revision = matches[0]
    try:
        return Job.model_validate({**job.model_dump(exclude_unset=True), "revision": revision})
    except ValidationError as error:
        raise ApiError(422, "JOB_INVALID", "Некорректная джоба", validation_details(error.errors())) from error


@router.post("", operation_id="runJob", tags=["job-runs"], status_code=202, responses={409: {"model": ErrorResponse}})
def run_job(request: JobRunRequest, runner: Runner) -> JobRun:
    run_id = runner.start(get_job(request.job_id), request.context)
    return runner.get_result(run_id)


@router.get("/{runId}", operation_id="getJobRun", tags=["job-runs"])
def get_job_run(runId: UUID, runner: Runner) -> JobRun:
    try:
        return runner.get_result(runId)
    except KeyError as error:
        raise ApiError(404, "JOB_RUN_NOT_FOUND", "Запуск не найден") from error


@router.get("/{runId}/log", operation_id="getJobLog", tags=["logs"])
def get_job_log(
    runId: UUID, runner: Runner, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=1000),
) -> LogPage:
    try:
        return runner.get_logs(runId, offset, limit)
    except KeyError as error:
        raise ApiError(404, "JOB_RUN_NOT_FOUND", "Запуск не найден") from error
