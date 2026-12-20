import json
import os
import platform
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import yaml
from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError

from src.common.generated.models import EnvironmentCreateRequest, ExecutionEnvironment
from src.run.environment_manager import build_environment, interpreter

from . import database
from .errors import ApiError, validation_details

router = APIRouter(prefix="/environments", tags=["environments"])
DEFAULT_ENVIRONMENT = "default"


def configured_interpreters() -> dict[str, Path]:
    configuration_error = "WORCHESTRA_VIRTUALENVS: ожидается JSON-объект с именами окружений и абсолютными путями"
    try:
        environments = json.loads(os.environ.get("WORCHESTRA_VIRTUALENVS", "{}"))
    except json.JSONDecodeError as error:
        raise ValueError(configuration_error) from error
    if not isinstance(environments, dict):
        raise ValueError(configuration_error)

    paths = {}
    for name, path in environments.items():
        if not name or not isinstance(path, str) or not Path(path).is_absolute():
            raise ValueError(configuration_error)
        paths[name] = interpreter(Path(path))
    return paths


def directory(environment_id: str) -> Path:
    return database.DATABASE_PATH.parent / "environments" / environment_id


def lookup(environment_id: str) -> ExecutionEnvironment | None:
    with database.database() as db:
        row = db.execute("SELECT data FROM environments WHERE id = ?", (environment_id,)).fetchone()
    return ExecutionEnvironment.model_validate_json(row["data"]) if row else None


def resolve_environment(environment_id: str) -> Path | None:
    saved = lookup(environment_id)
    return interpreter(directory(saved.id)) if saved else None


def create(environment_id: str, request: EnvironmentCreateRequest) -> ExecutionEnvironment:
    path = directory(environment_id)
    path.mkdir(parents=True)
    try:
        version = build_environment(path, request)
        result = ExecutionEnvironment(
            id=environment_id, name=request.name, python_version=version,
            requirements=request.requirements, created_at=datetime.now(UTC),
        )
        with database.database() as db:
            db.execute("INSERT INTO environments (id, data) VALUES (?, ?)",
                       (result.id, result.model_dump_json(by_alias=True)))
        return result
    except Exception:
        shutil.rmtree(path, ignore_errors=True)
        raise


def ensure_default() -> None:
    if lookup(DEFAULT_ENVIRONMENT):
        return
    request = EnvironmentCreateRequest(
        name="Default",
        python_version=platform.python_version(),
        requirements=[],
    )
    create(DEFAULT_ENVIRONMENT, request)


async def read_environment(request: Request) -> EnvironmentCreateRequest:
    media = request.headers.get("content-type", "").split(";")[0].strip()
    try:
        if media == "application/yaml":
            data = yaml.safe_load(await request.body())
        elif media == "application/json":
            data = await request.json()
        else:
            raise ApiError(422, "CONTENT_TYPE_INVALID", "Ожидается application/json или application/yaml")
        return EnvironmentCreateRequest.model_validate(data, strict=True, by_name=False, by_alias=True)
    except ValidationError as error:
        raise ApiError(422, "ENVIRONMENT_INVALID", "Некорректное окружение",
                       validation_details(error.errors())) from error
    except (UnicodeError, yaml.YAMLError, json.JSONDecodeError) as error:
        raise ApiError(422, "ENVIRONMENT_INVALID", "Некорректный JSON или YAML") from error


request_schema = {"schema": EnvironmentCreateRequest.model_json_schema()}


@router.post(
    "",
    operation_id="createEnvironment",
    status_code=201,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": request_schema, "application/yaml": request_schema},
        },
    },
)
def create_environment(request: EnvironmentCreateRequest = Depends(read_environment)) -> ExecutionEnvironment:
    try:
        return create(str(uuid4()), request)
    except ValueError as error:
        raise ApiError(422, "ENVIRONMENT_INVALID", str(error)) from error
    except (OSError, subprocess.SubprocessError) as error:
        raise ApiError(500, "ENVIRONMENT_BUILD_FAILED", "Не удалось создать окружение Python") from error


@router.get("", operation_id="listEnvironments")
def list_environments() -> list[ExecutionEnvironment]:
    with database.database() as db:
        rows = db.execute("SELECT data FROM environments ORDER BY rowid").fetchall()
    return [ExecutionEnvironment.model_validate_json(row["data"]) for row in rows]


@router.get("/{environmentId}", operation_id="getEnvironment")
def get_environment(environmentId: str) -> ExecutionEnvironment:
    result = lookup(environmentId)
    if result is None:
        raise ApiError(404, "ENVIRONMENT_NOT_FOUND", "Окружение не найдено")
    return result
