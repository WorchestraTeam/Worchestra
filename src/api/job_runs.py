from contextlib import asynccontextmanager
from functools import partial
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from pydantic import MISSING, ValidationError

from src.common.generated.models import ErrorResponse, Job, JobRun, JobRunRequest, LogPage, ScriptRevision
from src.job.job_run_store import JobRunStore
from src.job.job_runner import JobRunner

from . import database
from .environments import configured_interpreters, resolve_environment
from .errors import ApiError, validation_details
from .scripts import store as scripts
from .workflow_execution import execute_workflow
from .workflows import controller as workflows


@asynccontextmanager
async def lifespan(app: FastAPI):
    root = database.DATABASE_PATH.parent
    external = configured_interpreters()
    runner = JobRunner(
        JobRunStore(database.DATABASE_PATH), root / "runs", base_dir=root,
        resolve_environment=lambda ref: resolve_environment(ref) or external.get(ref),
        resolve_script=resolve_script,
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
    return revisions[0]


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
