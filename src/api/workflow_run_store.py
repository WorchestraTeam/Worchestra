import json
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlite3 import Connection, Row
from uuid import uuid4

from pydantic import MISSING

from src.common.generated.models import (
    DependencyGraph, RunContext, RunFailure, WorkflowJobState, WorkflowRun, WorkflowRunRequest,
)
from src.common.generated.models import WorkflowJobStateState as WorkflowJobStatus

from .database import database
from .errors import ApiError
from .workflow_dag import decode_dependency_graph


@dataclass(frozen=True)
class WorkflowExecution:
    run_id: str
    workflow_id: str
    workflow_revision: int
    yaml_text: str
    graph: DependencyGraph
    options: WorkflowRunRequest


TRANSITIONS = {
    "pending": {"running", "success", "failed", "skipped"},
    "running": {"success", "failed"},
}
TERMINAL_STATES = {"success", "failed", "skipped"}


def create_run(workflow_id: str, options: WorkflowRunRequest) -> tuple[WorkflowRun, WorkflowExecution]:
    run_id = str(uuid4())
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT w.revision, w.yaml_text, w.dag_status, d.graph
            FROM workflows AS w
            LEFT JOIN workflow_dags AS d ON d.workflow_id = w.id AND d.revision = w.revision
            WHERE w.id = ?
            """,
            (workflow_id,),
        ).fetchone()
        if row is None:
            raise ApiError(404, "WORKFLOW_NOT_FOUND", "Workflow не найден")
        if row["graph"] is None or row["dag_status"] != "valid":
            raise ApiError(409, "WORKFLOW_DAG_REQUIRED", "Постройте корректный DAG текущей ревизии")
        graph = decode_dependency_graph(row["graph"])
        if not graph.nodes:
            raise ApiError(422, "WORKFLOW_EMPTY", "В workflow нет джоб для запуска")

        connection.execute(
            """
            INSERT INTO workflow_runs (id, workflow_id, workflow_revision, graph, options, state)
            VALUES (?, ?, ?, ?, ?, 'pending')
            """,
            (run_id, workflow_id, row["revision"], row["graph"], options.model_dump_json(by_alias=True, exclude_unset=True)),
        )
        connection.executemany(
            "INSERT INTO workflow_run_jobs (workflow_run_id, job_id, state) VALUES (?, ?, 'pending')",
            [(run_id, node.job_id) for node in graph.nodes],
        )
        run = _to_run(connection, _get_row(connection, run_id))
    return run, WorkflowExecution(run_id, workflow_id, row["revision"], row["yaml_text"], graph, options)


def _get_row(connection: Connection, run_id: str) -> Row:
    row = connection.execute("SELECT * FROM workflow_runs WHERE id = ?", (run_id,)).fetchone()
    if row is None:
        raise ApiError(404, "WORKFLOW_RUN_NOT_FOUND", "Запуск workflow не найден")
    return row


def _to_run(connection: Connection, row: Row) -> WorkflowRun:
    jobs = connection.execute(
        "SELECT * FROM workflow_run_jobs WHERE workflow_run_id = ? ORDER BY rowid", (row["id"],),
    )
    job_states = [
        WorkflowJobState(
            jobId=job["job_id"], runId=job["job_run_id"], state=job["state"], reason=job["reason"],
            startedAt=_datetime(job["started_at"]), finishedAt=_datetime(job["finished_at"]),
        )
        for job in jobs
    ]
    failure = None
    if row["failure"]:
        failure = RunFailure(runId=row["id"], step="execution", **json.loads(row["failure"]))
    options = WorkflowRunRequest.model_validate_json(row["options"])
    return WorkflowRun(
        id=row["id"], workflowId=row["workflow_id"], workflowRevision=row["workflow_revision"],
        state=row["state"], dag=decode_dependency_graph(row["graph"]), jobStates=job_states,
        context=RunContext(
            id=row["id"], workflowRunId=row["id"],
            variables={} if options.variables is MISSING else options.variables,
            upstreamArtifacts=[] if options.artifact_bindings is MISSING else options.artifact_bindings,
        ),
        startedAt=_datetime(row["started_at"]), finishedAt=_datetime(row["finished_at"]),
        **({"failure": failure} if failure is not None else {}),
    )


def _datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value is not None else None


def get_run(run_id: str) -> WorkflowRun:
    with database() as connection:
        connection.execute("BEGIN")
        return _to_run(connection, _get_row(connection, run_id))


def list_runs(workflow_id: str) -> list[WorkflowRun]:
    with database() as connection:
        connection.execute("BEGIN")
        if connection.execute("SELECT 1 FROM workflows WHERE id = ?", (workflow_id,)).fetchone() is None:
            raise ApiError(404, "WORKFLOW_NOT_FOUND", "Workflow не найден")
        rows = connection.execute(
            "SELECT * FROM workflow_runs WHERE workflow_id = ? ORDER BY rowid DESC", (workflow_id,),
        )
        return [_to_run(connection, row) for row in rows]


def mark_run_started(run_id: str) -> bool:
    with database() as connection:
        return connection.execute(
            "UPDATE workflow_runs SET state = 'running', started_at = ? WHERE id = ? AND state = 'pending'",
            (datetime.now(timezone.utc).isoformat(), run_id),
        ).rowcount == 1


def record_job_state(
    workflow_run_id: str, job_id: str, state: WorkflowJobStatus, *,
    job_run_id: str | None = None, reason: str | None = None,
) -> None:
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        current = connection.execute(
            "SELECT * FROM workflow_run_jobs WHERE workflow_run_id = ? AND job_id = ?",
            (workflow_run_id, job_id),
        ).fetchone()
        if current is None:
            raise ValueError(f"Неизвестная джоба запуска: {job_id}")
        state_before = current["state"]
        existing_id = current["job_run_id"]
        if job_run_id is not None and (state in {"pending", "skipped"} or existing_id not in (None, job_run_id)):
            raise ValueError(f"Несогласованный ID запуска джобы {job_id}")
        if state_before == state:
            if job_run_id is not None and existing_id is None:
                connection.execute(
                    "UPDATE workflow_run_jobs SET job_run_id = ? WHERE workflow_run_id = ? AND job_id = ?",
                    (job_run_id, workflow_run_id, job_id),
                )
            return
        if state not in TRANSITIONS.get(state_before, ()):
            raise ValueError(f"Некорректный переход {job_id}: {state_before} → {state}")

        now = datetime.now(timezone.utc).isoformat()
        started = current["started_at"] or (now if state in {"running", "success"} else None)
        finished = now if state in TERMINAL_STATES else None
        connection.execute(
            """
            UPDATE workflow_run_jobs SET state = ?, job_run_id = ?, reason = ?, started_at = ?, finished_at = ?
            WHERE workflow_run_id = ? AND job_id = ?
            """,
            (state, job_run_id or existing_id, reason, started, finished, workflow_run_id, job_id),
        )


def finish_run(run_id: str, *, executor_failed: bool = False) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        jobs = connection.execute(
            "SELECT job_id, state, reason FROM workflow_run_jobs WHERE workflow_run_id = ? ORDER BY rowid",
            (run_id,),
        ).fetchall()
        failed = next((job for job in jobs if job["state"] == "failed"), None)
        unfinished = any(job["state"] not in TERMINAL_STATES for job in jobs)
        failure = None
        if failed is not None:
            failure = {"code": "JOB_FAILED", "message": failed["reason"] or f"Ошибка джобы {failed['job_id']}"}
        elif executor_failed:
            failure = {"code": "WORKFLOW_EXECUTOR_FAILED", "message": "Исполнитель завершился с ошибкой"}
        elif unfinished or any(job["state"] == "skipped" for job in jobs):
            failure = {"code": "WORKFLOW_INCOMPLETE", "message": "Не все джобы выполнились"}

        if failure is not None:
            connection.execute(
                """
                UPDATE workflow_run_jobs SET state = CASE state WHEN 'running' THEN 'failed' ELSE 'skipped' END,
                    reason = ?, finished_at = ? WHERE workflow_run_id = ? AND state IN ('pending', 'running')
                """,
                (failure["message"], now, run_id),
            )
        connection.execute(
            "UPDATE workflow_runs SET state = ?, failure = ?, finished_at = ? WHERE id = ? AND state = 'running'",
            ("failed" if failure else "success", json.dumps(failure, ensure_ascii=False) if failure else None, now, run_id),
        )
