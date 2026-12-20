from datetime import datetime
from typing import ClassVar, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    GetJsonSchemaHandler,
    JsonValue,
    field_validator,
    model_validator,
)
from pydantic_core import CoreSchema

from src.common.generated.models import ArtifactType


class ApiModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="allow")
    nullable_fields: ClassVar[frozenset[str]] = frozenset()

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler):
        schema = handler(core_schema)
        for name, description in schema.get("properties", {}).items():
            if name in cls.nullable_fields:
                continue
            alternatives = description.get("anyOf", [])
            non_null = [item for item in alternatives if item.get("type") != "null"]
            if len(non_null) == 1 and len(non_null) != len(alternatives):
                description.pop("anyOf")
                description.update(non_null[0])
            if description.get("default") is None:
                description.pop("default", None)
        return schema

    @model_validator(mode="before")
    @classmethod
    def check_explicit_nulls(cls, value):
        if isinstance(value, dict):
            for name, content in value.items():
                if name in cls.model_fields and content is None and name not in cls.nullable_fields:
                    raise ValueError(f"Поле {name} не допускает null")
        return value


class ErrorDetail(ApiModel):
    nullable_fields = frozenset({"jobId"})

    field: str | None = None
    jobId: str | None = None
    reason: str | None = None
    expected: str | None = None


class ErrorResponse(ApiModel):
    code: str
    message: str
    step: str | None = None
    details: list[ErrorDetail] = Field(default_factory=list)
    traceId: str | None = None


class ScriptRevision(ApiModel):
    id: str
    scriptId: str
    revision: int
    storageRef: str
    checksum: str
    entryPoint: str | None = None


class Script(ApiModel):
    scriptId: str
    name: str
    latestRevision: int | None = None
    entryPoint: str | None = None
    storageRef: str | None = None
    revisions: list[ScriptRevision] | None = None


class InputParameter(ApiModel):
    nullable_fields = frozenset({"sourceRef", "sourceValue", "schemaRef"})

    name: str
    type: ArtifactType | None = Field(default=None, strict=False)
    sourceKind: Literal["literal", "variable", "externalFile", "jobOutput"]
    sourceRef: str | None = None
    sourceValue: str | None = None
    required: bool = True
    schemaRef: str | None = None


class OutputParameter(ApiModel):
    nullable_fields = frozenset({"schemaRef"})

    name: str
    type: ArtifactType | None = Field(default=None, strict=False)
    required: bool = False
    schemaRef: str | None = None


class WorkflowJobDefinition(ApiModel):
    id: str
    scriptName: str
    environmentRef: str | None = None
    timeoutSeconds: int | None = Field(default=None, ge=1)
    parameters: dict[str, JsonValue] | None = None
    inputs: list[InputParameter] | None = None
    outputs: list[OutputParameter] | None = None

    @field_validator("timeoutSeconds", mode="before")
    @classmethod
    def accept_integral_timeout(cls, value):
        if isinstance(value, float) and value.is_integer():
            return int(value)
        return value


class WorkflowDefinition(ApiModel):
    apiVersion: str | None = None
    name: str | None = None
    externalDependencies: list[str] | None = None
    jobs: list[WorkflowJobDefinition] | None = None
    start: str | None = None
    finish: list[str] | None = None


class WorkflowConfigurationRequest(ApiModel):
    name: str | None = None
    yaml: str


class Workflow(ApiModel):
    id: str
    revision: int
    name: str | None = None
    definition: WorkflowDefinition | None = None
    dagStatus: Literal["notBuilt", "valid", "invalid"] | None = None
    createdAt: datetime | None = None
    updatedAt: datetime | None = None


class WorkflowDetails(Workflow):
    yaml: str = Field(description="Original YAML text of the current workflow revision.")


class DAGNode(ApiModel):
    jobId: str


class DAGDependency(ApiModel):
    producerId: str
    consumerId: str
    outputName: str


class DAGError(ApiModel):
    kind: Literal["missingProducer", "ambiguousProducer", "invalidReference", "cycle"]
    reason: str


class DependencyGraph(ApiModel):
    workflowId: str
    workflowRevision: int
    builtAt: datetime
    valid: bool
    nodes: list[DAGNode] = Field(default_factory=list)
    edges: list[DAGDependency] = Field(default_factory=list)
    errors: list[DAGError] = Field(default_factory=list)


WorkflowJobStatus = Literal["pending", "running", "success", "failed", "skipped"]


class ArtifactBinding(ApiModel):
    nullable_fields = frozenset({"runId"})

    jobId: str
    outputName: str
    artifactId: str
    runId: str | None = None


class WorkflowRunRequest(ApiModel):
    startJob: str | None = None
    finishJobs: list[str] | None = None
    variables: dict[str, JsonValue] | None = None
    artifactBindings: list[ArtifactBinding] | None = None
    timeoutSeconds: int | None = Field(default=None, ge=1)


class RunContext(ApiModel):
    nullable_fields = frozenset({"workflowRunId"})

    id: str
    workflowRunId: str | None = None
    variables: dict[str, JsonValue] = Field(default_factory=dict)
    upstreamArtifacts: list[ArtifactBinding] = Field(default_factory=list)


class RunFailure(ApiModel):
    runId: str
    step: str
    code: str
    message: str


class WorkflowJobState(ApiModel):
    nullable_fields = frozenset({"runId", "reason", "startedAt", "finishedAt"})

    jobId: str
    runId: str | None = None
    state: WorkflowJobStatus
    reason: str | None = None
    startedAt: datetime | None = None
    finishedAt: datetime | None = None


class WorkflowRun(ApiModel):
    nullable_fields = frozenset({"startedAt", "finishedAt"})

    id: str
    workflowId: str
    workflowRevision: int
    state: Literal["pending", "running", "success", "failed"]
    dag: DependencyGraph
    context: RunContext
    jobStates: list[WorkflowJobState]
    failure: RunFailure | None = None
    startedAt: datetime | None = None
    finishedAt: datetime | None = None
