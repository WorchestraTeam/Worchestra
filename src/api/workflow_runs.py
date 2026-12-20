import logging
from functools import partial
from typing import Annotated, Protocol

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import MISSING, BeforeValidator

from src.common.generated.models import ErrorResponse, WorkflowJobState, WorkflowRun, WorkflowRunRequest
from src.common.generated.models import WorkflowJobStateState as WorkflowJobStatus

from .errors import ApiError
from .workflow_run_store import (
    WorkflowExecution,
    create_run,
    finish_run,
    get_run,
    list_runs,
    mark_run_started,
    record_job_state,
)


logger = logging.getLogger(__name__)
router = APIRouter(tags=["workflow-runs"])
not_found = {404: {"model": ErrorResponse}}


class JobStatusReporter(Protocol):
    def __call__(
        self, job_id: str, state: WorkflowJobStatus, *,
        job_run_id: str | None = None, reason: str | None = None,
    ) -> None: ...


class WorkflowExecutor(Protocol):
    def __call__(self, execution: WorkflowExecution, report: JobStatusReporter) -> None:
        """Execute the snapshot and report job states before returning."""


def get_workflow_executor(request: Request) -> WorkflowExecutor | None:
    return getattr(request.state, "workflow_executor", None) or getattr(
        request.app.state, "workflow_executor", None,
    )


def execute_run(execution: WorkflowExecution, executor: WorkflowExecutor) -> None:
    if not mark_run_started(execution.run_id):
        return
    report = partial(record_job_state, execution.run_id)
    try:
        executor(execution, report)
    except Exception:
        logger.exception("Workflow execution failed for run %s", execution.run_id)
        finish_run(execution.run_id, executor_failed=True)
    else:
        finish_run(execution.run_id)


@router.post(
    "/workflows/{workflowId}/runs", operation_id="runWorkflow", status_code=202,
    response_model=WorkflowRun, response_model_exclude_none=True,
    responses={**not_found, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse},
               503: {"model": ErrorResponse}},
)
def start_workflow_run(
    workflowId: str,
    background_tasks: BackgroundTasks,
    executor: Annotated[WorkflowExecutor | None, Depends(get_workflow_executor)],
    options: Annotated[
        WorkflowRunRequest, BeforeValidator(partial(WorkflowRunRequest.model_validate, strict=True))
    ] | None = None,
) -> WorkflowRun:
    if executor is None:
        raise ApiError(503, "WORKFLOW_EXECUTOR_UNAVAILABLE", "Исполнитель workflow ещё не подключён")
    options = options or WorkflowRunRequest()
    if options.start_job is not MISSING or (options.finish_jobs is not MISSING and options.finish_jobs):
        raise ApiError(422, "WORKFLOW_PARTIAL_RUN_UNSUPPORTED", "Сейчас доступен запуск всего workflow")
    run, execution = create_run(workflowId, options)
    background_tasks.add_task(execute_run, execution, executor)
    return run


@router.get(
    "/workflows/{workflowId}/runs", operation_id="listWorkflowRuns", response_model=list[WorkflowRun],
    response_model_exclude_none=True, responses=not_found,
)
def list_workflow_runs(workflowId: str) -> list[WorkflowRun]:
    return list_runs(workflowId)


@router.get(
    "/workflow-runs/{runId}", operation_id="getWorkflowRun", response_model=WorkflowRun,
    response_model_exclude_none=True, responses=not_found,
)
def get_workflow_run(runId: str) -> WorkflowRun:
    return get_run(runId)


@router.get(
    "/workflow-runs/{runId}/jobs", operation_id="listWorkflowRunJobs", response_model=list[WorkflowJobState],
    response_model_exclude_none=True, responses=not_found,
)
def list_workflow_run_jobs(runId: str) -> list[WorkflowJobState]:
    job_states = get_run(runId).job_states
    return [] if job_states is MISSING else job_states
