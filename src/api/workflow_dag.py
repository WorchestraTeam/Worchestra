import json
from datetime import datetime, timezone

from pydantic import MISSING

from src.common.generated.models import (
    DAGDependency, DAGError, DAGNode, DependencyGraph, InputParameterSourceKind, WorkflowDefinition,
)
from src.job.job import job_output_ref
from src.workflow.dag import DAGException
from src.workflow.dag_builder import DAGBuilder
from src.workflow.parse_exception import ParseException

from .database import database
from .errors import ApiError


def _validate_definition(definition: WorkflowDefinition) -> None:
    seen = set()
    for job in [] if definition.jobs is MISSING else definition.jobs:
        if job.id in seen:
            raise ValueError(f"Повторяющийся ID джобы: {job.id}")
        seen.add(job.id)
        inputs = [] if job.inputs is MISSING else job.inputs
        outputs = [] if job.outputs is MISSING else job.outputs
        if len({p.name for p in inputs}) != len(inputs) or len({p.name for p in outputs}) != len(outputs):
            raise ValueError(f"У джобы {job.id} есть повторяющиеся имена входов или выходов")
        for port in inputs:
            if port.source_kind == InputParameterSourceKind.literal and isinstance(port.source_value, str):
                json.loads(port.source_value)


def build_dependency_graph(row: dict, definition: WorkflowDefinition) -> DependencyGraph:
    graph = DependencyGraph(
        workflowId=row["id"], workflowRevision=row["revision"],
        builtAt=datetime.now(timezone.utc), valid=False,
        nodes=[], edges=[], errors=[],
    )
    try:
        _validate_definition(definition)
        builder = DAGBuilder(definition)
        builder.build()
    except DAGException as error:
        reason = str(error)
        if reason == "Resulting graph is not a DAG":
            kind = "cycle"
        elif reason.startswith("Could not find artifact:"):
            kind = "missingProducer"
        else:
            kind = "invalidReference"
        graph.errors.append(DAGError(kind=kind, reason=reason))
        return graph
    except (ParseException, ValueError, KeyError, TypeError) as error:
        graph.errors.append(DAGError(kind="invalidReference", reason=str(error)))
        return graph

    dag = builder.get()
    edges = {
        (ref[0], job.id, ref[1])
        for job in dag.jobs.values() if job.inputs is not MISSING
        for port in job.inputs
        if (ref := job_output_ref(port)) is not None and job.id in dag.links.get(ref[0], ())
        and any(output.name == ref[1] for output in dag.jobs[ref[0]].outputs)
    }
    graph.valid = True
    graph.nodes = [DAGNode(jobId=job_id) for job_id in dag.ordered]
    graph.edges = [
        DAGDependency(producerId=producer, consumerId=consumer, outputName=output)
        for producer, consumer, output in sorted(edges)
    ]
    return graph


def save_dependency_graph(graph: DependencyGraph) -> None:
    with database() as connection:
        updated = connection.execute(
            "UPDATE workflows SET dag_status = ? WHERE id = ? AND revision = ?",
            ("valid" if graph.valid else "invalid", graph.workflow_id, graph.workflow_revision),
        )
        if updated.rowcount == 0:
            raise ApiError(409, "WORKFLOW_REVISION_CHANGED", "Конфигурация изменилась во время построения DAG")
        connection.execute(
            """
            INSERT INTO workflow_dags (workflow_id, revision, graph) VALUES (?, ?, ?)
            ON CONFLICT(workflow_id) DO UPDATE SET revision = excluded.revision, graph = excluded.graph
            """,
            (graph.workflow_id, graph.workflow_revision, graph.model_dump_json(by_alias=True, exclude_none=True)),
        )


def get_dependency_graph(workflow_id: str) -> DependencyGraph:
    with database() as connection:
        row = connection.execute(
            """
            SELECT d.graph FROM workflows AS w
            JOIN workflow_dags AS d ON d.workflow_id = w.id AND d.revision = w.revision
            WHERE w.id = ?
            """,
            (workflow_id,),
        ).fetchone()
    if row is None:
        raise ApiError(404, "DAG_NOT_FOUND", "Граф для текущей ревизии workflow не построен")
    return decode_dependency_graph(row["graph"])


def decode_dependency_graph(payload: str) -> DependencyGraph:
    graph = {"nodes": [], "edges": [], "errors": [], **json.loads(payload)}
    return DependencyGraph.model_validate(graph)
