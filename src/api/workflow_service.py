from datetime import datetime

import yaml
from pydantic import ValidationError

from .errors import ApiError, validation_details
from .schemas import (
    ErrorDetail,
    Workflow,
    WorkflowConfigurationRequest,
    WorkflowDefinition,
    WorkflowDetails,
)
from .workflow_format import normalize_workflow_document
from .workflow_store import WorkflowDefinitionStore


class WorkflowDefinitionController:
    def __init__(self, store: WorkflowDefinitionStore):
        self.store = store

    def parse_definition(self, text: str) -> WorkflowDefinition:
        try:
            configuration = yaml.safe_load(text)
        except yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            reason = "Ошибка синтаксиса YAML"
            if mark is not None:
                reason += f", строка {mark.line + 1}, столбец {mark.column + 1}"
            raise ApiError(
                422, "YAML_INVALID", reason, [ErrorDetail(field="yaml", reason=reason)]
            ) from error
        if not isinstance(configuration, dict):
            raise ApiError(422, "WORKFLOW_INVALID", "Верхний уровень YAML должен быть словарём")
        try:
            normalized = normalize_workflow_document(configuration)
            return WorkflowDefinition.model_validate(normalized)
        except ValidationError as error:
            raise ApiError(
                422,
                "WORKFLOW_INVALID",
                "Некорректная структура workflow",
                validation_details(error.errors(), "definition"),
            ) from error
        except (ValueError, TypeError) as error:
            raise ApiError(
                422, "WORKFLOW_INVALID", "Некорректная структура workflow",
                [ErrorDetail(field="definition", reason=str(error))],
            ) from error

    def save_configuration(self, request: WorkflowConfigurationRequest) -> Workflow:
        definition = self.parse_definition(request.yaml)
        name = request.name if request.name is not None else definition.name or ""
        return self._to_workflow(self.store.create(name, request.yaml), definition)

    def update_definition(
        self, workflow_id: str, request: WorkflowConfigurationRequest
    ) -> Workflow:
        self.store.get(workflow_id)
        definition = self.parse_definition(request.yaml)
        name = request.name if request.name is not None else definition.name or ""
        return self._to_workflow(self.store.replace(workflow_id, name, request.yaml), definition)

    def get(self, workflow_id: str) -> WorkflowDetails:
        row = self.store.get(workflow_id)
        workflow = self._to_workflow(row)
        return WorkflowDetails(**workflow.model_dump(exclude_unset=True), yaml=row["yaml_text"])

    def list(self) -> list[Workflow]:
        return [self._to_workflow(row) for row in self.store.list()]

    def _to_workflow(
        self, row: dict, definition: WorkflowDefinition | None = None
    ) -> Workflow:
        fields = {
            "id": row["id"],
            "name": row["name"],
            "revision": row["revision"],
            "dagStatus": row["dag_status"],
            "definition": (
                definition
                if definition is not None
                else self.parse_definition(row["yaml_text"])
            ),
        }
        for source, target in (("created_at", "createdAt"), ("updated_at", "updatedAt")):
            if row[source] is not None:
                fields[target] = datetime.fromisoformat(row[source])
        return Workflow(**fields)
