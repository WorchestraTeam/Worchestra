from pathlib import Path

from pydantic import BaseModel, Field

from src.run.log_collector import LOG_PATH


class ExecutionPlan(BaseModel, frozen=True, extra="forbid"):
    workspace: Path
    script_path: Path
    entry_point: str | None = None
    interpreter: Path
    environment: dict[str, str]
    timeout_seconds: int = Field(gt=0)
    arguments: tuple[str, ...] = ()

    @property
    def working_directory(self) -> Path:
        return self.workspace / "work"

    @property
    def log_path(self) -> Path:
        return self.workspace / LOG_PATH

    @property
    def input_manifest(self) -> Path:
        return self.workspace / "meta" / "inputs.json"

    @property
    def output_manifest(self) -> Path:
        return self.workspace / "meta" / "outputs.json"
