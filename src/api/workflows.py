import json

from fastapi import APIRouter, Depends, Request, Response
from pydantic import ValidationError

from src.common.generated.models import Workflow, WorkflowConfigurationRequest, WorkflowDetails

from .errors import ApiError, validation_details
from .schemas import DependencyGraph, ErrorResponse
from .workflow_dag import build_dependency_graph, get_dependency_graph, save_dependency_graph
from .workflow_service import WorkflowDefinitionController
from .workflow_store import WorkflowDefinitionStore


router = APIRouter(prefix="/workflows", tags=["workflows"])
controller = WorkflowDefinitionController(WorkflowDefinitionStore())
error_responses = {
    404: {"model": ErrorResponse},
    409: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
}


async def read_configuration(request: Request) -> WorkflowConfigurationRequest:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    try:
        if content_type == "application/yaml":
            payload = {"yaml": (await request.body()).decode("utf-8")}
        elif content_type == "application/json":
            payload = await request.json()
        else:
            raise ApiError(
                422, "CONTENT_TYPE_INVALID", "Ожидается application/json или application/yaml"
            )
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ApiError(422, "REQUEST_INVALID", "Некорректное тело запроса") from error
    try:
        return WorkflowConfigurationRequest.model_validate(payload)
    except ValidationError as error:
        raise ApiError(
            422, "REQUEST_VALIDATION_FAILED", "Некорректные данные запроса",
            validation_details(error.errors(), "body"),
        ) from error


@router.post(
    "",
    operation_id="saveConfiguration",
    status_code=201,
    response_model=Workflow,
    response_model_exclude_unset=True,
    responses={409: error_responses[409], 422: error_responses[422]},
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"schema": WorkflowConfigurationRequest.model_json_schema()},
                "application/yaml": {"schema": {"type": "string"}},
            },
        }
    },
)
def save_configuration(request: WorkflowConfigurationRequest = Depends(read_configuration)):
    return controller.save_configuration(request)


@router.get(
    "", operation_id="listWorkflows", response_model=list[Workflow],
    response_model_exclude_unset=True,
)
def list_workflows():
    return controller.list()


@router.get(
    "/{workflowId}", operation_id="getWorkflow", response_model=WorkflowDetails,
    response_model_exclude_unset=True,
    responses={404: error_responses[404], 422: error_responses[422]},
)
def get_workflow(workflowId: str):
    return controller.get(workflowId)


@router.put(
    "/{workflowId}", operation_id="updateWorkflowDefinition", response_model=Workflow,
    response_model_exclude_unset=True,
    responses={404: error_responses[404], 422: error_responses[422]},
)
def update_workflow(workflowId: str, request: WorkflowConfigurationRequest):
    return controller.update_definition(workflowId, request)


@router.post(
    "/{workflowId}/dag", operation_id="buildDAG", response_model=DependencyGraph,
    responses={404: error_responses[404], 409: error_responses[409], 422: {"model": DependencyGraph}},
)
def build_dag(workflowId: str, response: Response) -> DependencyGraph:
    row = controller.store.get(workflowId)
    definition = controller.parse_definition(row["yaml_text"])
    graph = build_dependency_graph(row, definition)
    save_dependency_graph(graph)
    if not graph.valid:
        response.status_code = 422
    return graph


@router.get(
    "/{workflowId}/dag", operation_id="getDAG", response_model=DependencyGraph,
    responses={404: error_responses[404]},
)
def get_dag(workflowId: str) -> DependencyGraph:
    return get_dependency_graph(workflowId)
