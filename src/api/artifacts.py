from pathlib import Path
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse

from src.common.generated.models import Artifact

from .errors import ApiError
from .job_runs import Runner
from .schemas import ErrorResponse

router = APIRouter(
    tags=["artifacts"], responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)


@router.get("/job-runs/{runId}/artifacts", operation_id="listJobRunArtifacts")
def list_job_run_artifacts(runId: UUID, runner: Runner) -> list[Artifact]:
    try:
        return runner.artifact_store.list_for_run(runId)
    except KeyError as error:
        raise ApiError(404, "JOB_RUN_NOT_FOUND", "Запуск не найден") from error


@router.get("/artifacts/{artifactId}", operation_id="getArtifact")
def get_artifact(artifactId: UUID, runner: Runner) -> Artifact:
    artifact = runner.artifact_store.get(artifactId)
    if artifact is None:
        raise ApiError(404, "ARTIFACT_NOT_FOUND", "Артефакт не найден")
    return artifact


@router.get(
    "/artifacts/{artifactId}/content", operation_id="downloadArtifact",
    responses={
        200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}},
        409: {"model": ErrorResponse},
    },
)
def download_artifact(artifactId: UUID, runner: Runner):
    try:
        content = runner.artifact_store.get_content(artifactId)
    except KeyError as error:
        raise ApiError(404, "ARTIFACT_NOT_FOUND", "Артефакт не найден") from error
    except (OSError, ValueError) as error:
        raise ApiError(409, "ARTIFACT_UNAVAILABLE", "Содержимое артефакта недоступно") from error
    if isinstance(content, Path):
        return FileResponse(content, media_type="application/octet-stream", filename=content.name)
    return JSONResponse(content)
