import json
from datetime import datetime

import yaml
from pydantic import MISSING, ValidationError

from src.common.generated.models import (
    ErrorDetail,
    Workflow,
    WorkflowConfigurationRequest,
    WorkflowDefinition,
    WorkflowDetails,
)

from .environments import DEFAULT_ENVIRONMENT, configured_interpreters, lookup
from .errors import ApiError, validation_details
from .workflow_format import normalize_workflow_document
from .workflow_store import WorkflowDefinitionStore


def validate_environments(definition: WorkflowDefinition, original_jobs: dict | list) -> None:
    known = set(configured_interpreters())
    known.add(DEFAULT_ENVIRONMENT)
    for job in definition.jobs:
        ref = job.environment_ref
        if ref in known:
            continue
        # Older YAML uses virtualenv names checked when the job starts.
        if isinstance(original_jobs, dict) and "environmentRef" not in original_jobs[job.id]:
            continue
        if lookup(ref) is None:
            raise ApiError(422, "ENVIRONMENT_NOT_FOUND", f"Задача {job.id}: неизвестное окружение {ref}")
        known.add(ref)


class WorkflowDefinitionController:
    def __init__(self, store: WorkflowDefinitionStore):
        self.store = store

    def parse_definition(self, text: str, *, validate_refs: bool = False) -> WorkflowDefinition:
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
            jobs = normalized.get("jobs")
            if isinstance(jobs, list):
                for job in jobs:
                    timeout = job.get("timeoutSeconds") if isinstance(job, dict) else None
                    if isinstance(timeout, float) and timeout.is_integer():
                        job["timeoutSeconds"] = int(timeout)
            # Strict JSON validation accepts the string values of generated enums.
            definition = WorkflowDefinition.model_validate_json(json.dumps(normalized), strict=True)
            if definition.jobs is MISSING:
                return definition

            for job in definition.jobs:
                if job.environment_ref is MISSING:
                    job.environment_ref = DEFAULT_ENVIRONMENT

            if validate_refs:
                validate_environments(definition, configuration["jobs"])
            return definition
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
        definition = self.parse_definition(request.yaml, validate_refs=True)
        name = request.name if request.name is not MISSING else definition.name
        if name is MISSING:
            name = ""
        return self._to_workflow(self.store.create(name, request.yaml), definition)

    def update_definition(
        self, workflow_id: str, request: WorkflowConfigurationRequest
    ) -> Workflow:
        self.store.get(workflow_id)
        definition = self.parse_definition(request.yaml, validate_refs=True)
        name = request.name if request.name is not MISSING else definition.name
        if name is MISSING:
            name = ""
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
