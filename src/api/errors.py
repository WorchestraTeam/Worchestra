from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from src.common.generated.models import ErrorDetail, ErrorResponse


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[ErrorDetail] | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.response = ErrorResponse(code=code, message=message, details=details or [])


def validation_details(errors: list[dict], prefix: str = "") -> list[ErrorDetail]:
    return [
        ErrorDetail(
            field=".".join(filter(None, [prefix, *map(str, error["loc"])])),
            reason=error["msg"],
        )
        for error in errors
    ]


async def handle_api_error(request: Request, error: ApiError):
    return JSONResponse(
        status_code=error.status_code,
        content=error.response.model_dump(by_alias=True, exclude_none=True),
    )


async def handle_request_error(request: Request, error: RequestValidationError):
    response = ErrorResponse(
        code="REQUEST_VALIDATION_FAILED",
        message="Некорректные параметры запроса",
        details=validation_details(error.errors()),
    )
    return JSONResponse(status_code=422, content=response.model_dump(by_alias=True, exclude_none=True))


async def handle_http_error(request: Request, error: HTTPException):
    response = ErrorResponse(code="HTTP_ERROR", message=str(error.detail), details=[])
    return JSONResponse(
        status_code=error.status_code,
        content=response.model_dump(by_alias=True, exclude_none=True),
        headers=error.headers,
    )
