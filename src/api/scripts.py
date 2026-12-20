from pathlib import PurePosixPath
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile

from src.common.generated.models import ErrorDetail, ErrorResponse, Script, ScriptRevision

from .errors import ApiError
from .script_store import ScriptStore


router = APIRouter(prefix="/scripts", tags=["scripts"])
store = ScriptStore()


def _invalid(field: str, reason: str) -> ApiError:
    return ApiError(422, "SCRIPT_INVALID", reason, [ErrorDetail(field=field, reason=reason)])


@router.post(
    "", operation_id="uploadScript", status_code=201, response_model=Script,
    response_model_exclude_none=True,
    responses={409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def upload_script(
    file: Annotated[UploadFile, File()],
    name: Annotated[str | None, Form()] = None,
    entryPoint: Annotated[str | None, Form()] = None,
) -> Script:
    filename = PurePosixPath((file.filename or "").replace("\\", "/")).name
    if PurePosixPath(filename).suffix.lower() != ".py":
        raise _invalid("file", "Ожидается Python-файл с расширением .py")

    script_name = (filename if name is None else name).strip()
    if not script_name or script_name in {".", ".."} or not script_name.isprintable():
        raise _invalid("name", "Некорректное имя скрипта")
    if "/" in script_name or "\\" in script_name:
        raise _invalid("name", "Имя скрипта должно состоять из одного сегмента пути")

    content = file.file.read()
    try:
        compile(content, filename, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as error:
        raise _invalid("file", "Файл содержит некорректный Python-код") from error

    return store.register(script_name, content, entryPoint)


@router.get(
    "", operation_id="listScripts", response_model=list[Script], response_model_exclude_none=True,
)
def list_scripts() -> list[Script]:
    return store.list_scripts()


@router.get(
    "/{scriptName}", operation_id="getScript", response_model=Script,
    response_model_exclude_none=True, responses={404: {"model": ErrorResponse}},
)
def get_script(scriptName: str) -> Script:
    return store.get(scriptName)


@router.get(
    "/{scriptName}/revisions", operation_id="listScriptRevisions", response_model=list[ScriptRevision],
    response_model_exclude_none=True, responses={404: {"model": ErrorResponse}},
)
def list_script_revisions(scriptName: str) -> list[ScriptRevision]:
    return store.list_revisions(scriptName)
