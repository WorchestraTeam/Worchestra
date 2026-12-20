from collections import defaultdict
from math import ceil
from time import monotonic, sleep
from typing import TYPE_CHECKING

from pydantic import MISSING, ValidationError

from src.common.generated.models import ArtifactBinding, Job, JobDefinition, JobRun, JobRunState, RunContext
from src.common.generated.models import WorkflowJobStateState as WorkflowJobStatus
from src.job.job_runner import JobRunner
from src.run.run_preparation import DEFAULT_JOB_TIMEOUT_SECONDS

from .errors import ApiError
from .workflows import controller

if TYPE_CHECKING:
    from .workflow_run_store import WorkflowExecution
    from .workflow_runs import JobStatusReporter


def execute_workflow(runner: JobRunner, execution: "WorkflowExecution", report: "JobStatusReporter") -> None:
    definition = controller.parse_definition(execution.yaml_text)
    jobs = {} if definition.jobs is MISSING else {job.id: job for job in definition.jobs}
    predecessors = defaultdict(list)
    for edge in execution.graph.edges:
        predecessors[edge.consumer_id].append(edge.producer_id)

    options = execution.options
    deadline = monotonic() + options.timeout_seconds if options.timeout_seconds is not MISSING else None
    bindings = {} if options.artifact_bindings is MISSING else {
        (binding.job_id, binding.output_name): binding
        for binding in options.artifact_bindings
    }
    blocked = set()

    for node in execution.graph.nodes:
        job_id = node.job_id
        blocked_by = next((parent for parent in predecessors[job_id] if parent in blocked), None)
        if blocked_by is not None:
            report(job_id, WorkflowJobStatus.skipped, reason=f"Джоба {blocked_by} не завершилась успешно")
            blocked.add(job_id)
            continue

        remaining = ceil(deadline - monotonic()) if deadline is not None else None
        if remaining is not None and remaining <= 0:
            report(job_id, WorkflowJobStatus.failed, reason="Истекло время выполнения workflow")
            return

        context = RunContext(
            id=execution.run_id, workflow_run_id=execution.run_id,
            variables={} if options.variables is MISSING else options.variables,
            upstream_artifacts=list(bindings.values()),
        )
        try:
            job = _runner_job(jobs[job_id], execution.workflow_revision, remaining)
            result = _wait_for_job(runner, job, context, report)
        except (ApiError, ValidationError) as error:
            reason = error.response.message if isinstance(error, ApiError) else str(error)
            report(job_id, WorkflowJobStatus.failed, reason=reason)
            blocked.add(job_id)
            continue

        run_id = str(result.id)
        if result.state == JobRunState.failed:
            reason = getattr(result.failure, "message", "Ошибка выполнения джобы")
            report(job_id, WorkflowJobStatus.failed, job_run_id=run_id, reason=reason)
            blocked.add(job_id)
            continue

        report(job_id, WorkflowJobStatus.success, job_run_id=run_id)
        for artifact in result.artifacts:
            bindings[job_id, artifact.output_name] = ArtifactBinding(
                job_id=job_id, output_name=artifact.output_name, artifact_id=str(artifact.id), run_id=run_id,
            )


def _runner_job(definition: JobDefinition, revision: int, remaining: int | None) -> Job:
    data = definition.model_dump(by_alias=True, exclude_unset=True)
    for port in data.get("inputs", []):
        reference = port.get("sourceRef")
        if port["sourceKind"] == "jobOutput" and isinstance(reference, str) and "/" not in reference:
            port["sourceRef"] = reference.replace(".", "/", 1)
    if remaining is not None:
        data["timeoutSeconds"] = min(data.get("timeoutSeconds", DEFAULT_JOB_TIMEOUT_SECONDS), remaining)
    return Job.model_validate({**data, "revision": revision})


def _wait_for_job(runner: JobRunner, job: Job, context: RunContext, report: "JobStatusReporter") -> JobRun:
    run_id = runner.start(job, context)
    reported_running = False
    while True:
        result = runner.get_result(run_id)
        if result.state in (JobRunState.success, JobRunState.failed):
            return result
        if result.state == JobRunState.running and not reported_running:
            report(job.id, WorkflowJobStatus.running, job_run_id=str(run_id))
            reported_running = True
        sleep(0.05)
