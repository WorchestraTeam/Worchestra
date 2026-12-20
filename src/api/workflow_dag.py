import json
from datetime import datetime, timezone

from src.common.generated.models import ArtifactType
from src.common.input import InputSrc
from src.job.job import Job
from src.workflow.dag import DAGException
from src.workflow.dag_builder import DAGBuilder
from src.workflow.parse_exception import ParseException
from src.workflow.workflow import Workflow as EngineWorkflow

from .database import database
from .errors import ApiError
from .schemas import DAGDependency, DAGError, DAGNode, DependencyGraph, InputParameter, WorkflowDefinition


def _engine_input(port: InputParameter) -> dict:
    spec = {"type": port.type or ArtifactType.file, "required": port.required}
    if port.sourceKind == "jobOutput":
        reference = (port.sourceRef or "").replace("/", ".", 1)
        if len(reference.split(".")) != 2 or not all(reference.split(".")):
            raise ValueError(f"Некорректная ссылка на выход для входа {port.name}")
        spec["job.output"] = reference
    elif port.sourceKind == "variable":
        spec["var_name"] = port.sourceRef or ""
    elif port.sourceKind == "externalFile":
        spec["path"] = port.sourceRef or ""
    else:
        spec["const"] = json.loads(port.sourceValue) if port.sourceValue is not None else None
    return spec


def _engine_workflow(definition: WorkflowDefinition) -> EngineWorkflow:
    jobs = []
    seen = set()
    for job in definition.jobs or []:
        if job.id in seen:
            raise ValueError(f"Повторяющийся ID джобы: {job.id}")
        seen.add(job.id)
        inputs = {port.name: _engine_input(port) for port in job.inputs or []}
        outputs = {
            port.name: {"type": port.type or ArtifactType.file, "required": port.required}
            for port in job.outputs or []
        }
        if len(inputs) != len(job.inputs or []) or len(outputs) != len(job.outputs or []):
            raise ValueError(f"У джобы {job.id} есть повторяющиеся имена входов или выходов")
        jobs.append(Job.from_spec(job.id, {"src": job.scriptName, "inputs": inputs, "outputs": outputs}))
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
        (port.src.job_id, job.id, port.src.output)
        for job in dag.jobs.values()
        for port in job.inputs
        if isinstance(port.src, InputSrc.JobOutput) and job.id in dag.links.get(port.src.job_id, ())
        and any(output.id == port.src.output for output in dag.jobs[port.src.job_id].outputs)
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
