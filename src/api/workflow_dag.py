import json
from datetime import datetime, timezone

from src.common.generated.models import InputParameter, InputParameterSourceKind, OutputParameter
from src.job.job import Job, job_output_ref
from src.workflow.dag import DAGException
from src.workflow.dag_builder import DAGBuilder
from src.workflow.parse_exception import ParseException
from src.workflow.workflow import Workflow as EngineWorkflow

from .database import database
from .errors import ApiError
from .schemas import DAGDependency, DAGError, DAGNode, DependencyGraph, WorkflowDefinition


def _engine_workflow(definition: WorkflowDefinition) -> EngineWorkflow:
    jobs = []
    seen = set()
    for job in definition.jobs or []:
        if job.id in seen:
            raise ValueError(f"Повторяющийся ID джобы: {job.id}")
        seen.add(job.id)
        inputs = [InputParameter.model_validate(port.model_dump(exclude_unset=True)) for port in job.inputs or []]
        outputs = [OutputParameter.model_validate(port.model_dump(exclude_unset=True)) for port in job.outputs or []]
        if len({p.name for p in inputs}) != len(inputs) or len({p.name for p in outputs}) != len(outputs):
            raise ValueError(f"У джобы {job.id} есть повторяющиеся имена входов или выходов")
        for port in inputs:
            if port.source_kind == InputParameterSourceKind.literal and isinstance(port.source_value, str):
                json.loads(port.source_value)
        engine_job = Job.from_spec(job.id, {"src": job.scriptName})
        engine_job.inputs = inputs
        engine_job.outputs = outputs
        jobs.append(engine_job)
    return EngineWorkflow(definition.name or "", "", [], [], jobs)


def build_dependency_graph(row: dict, definition: WorkflowDefinition) -> DependencyGraph:
    graph = DependencyGraph(
        workflowId=row["id"], workflowRevision=row["revision"],
        builtAt=datetime.now(timezone.utc), valid=False,
    )
    try:
        workflow = _engine_workflow(definition)
        builder = DAGBuilder(workflow)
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
        for job in dag.jobs.values()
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
            ("valid" if graph.valid else "invalid", graph.workflowId, graph.workflowRevision),
        )
        if updated.rowcount == 0:
            raise ApiError(409, "WORKFLOW_REVISION_CHANGED", "Конфигурация изменилась во время построения DAG")
        connection.execute(
            """
            INSERT INTO workflow_dags (workflow_id, revision, graph) VALUES (?, ?, ?)
            ON CONFLICT(workflow_id) DO UPDATE SET revision = excluded.revision, graph = excluded.graph
            """,
            (graph.workflowId, graph.workflowRevision, graph.model_dump_json(exclude_none=True)),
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
    graph = json.loads(payload)
    graph["builtAt"] = datetime.fromisoformat(graph["builtAt"])
    return DependencyGraph.model_validate(graph)
