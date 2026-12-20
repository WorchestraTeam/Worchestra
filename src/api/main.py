from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from .artifacts import router as artifacts_router
from .database import initialize_database
from .environments import ensure_default, router as environments_router
from .errors import ApiError, handle_api_error, handle_http_error, handle_request_error
from .job_runs import router as job_runs_router
from .scripts import router as scripts_router
from .workflow_runs import router as workflow_runs_router
from .workflows import router as workflows_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    ensure_default()
    yield


app = FastAPI(title="Worchestra API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)
app.add_exception_handler(ApiError, handle_api_error)
app.add_exception_handler(RequestValidationError, handle_request_error)
app.add_exception_handler(HTTPException, handle_http_error)
app.include_router(environments_router, prefix="/v1")
app.include_router(workflows_router, prefix="/v1")
app.include_router(workflow_runs_router, prefix="/v1")
app.include_router(scripts_router, prefix="/v1")
app.include_router(job_runs_router, prefix="/v1")
app.include_router(artifacts_router, prefix="/v1")


@app.get("/health")
def health():
    return {"status": "ok"}
