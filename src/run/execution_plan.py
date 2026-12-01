from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ExecutionPlan:
    python_executable: Path
    script_path: Path
    arguments: tuple[str, ...]
    working_directory: Path
    environment: dict[str, str]
    timeout_seconds: float
    input_manifest: Path

    def as_dict(self) -> dict[str, object]:
        return {
            "python_executable": str(self.python_executable),
            "script_path": str(self.script_path),
            "arguments": self.arguments,
            "working_directory": str(self.working_directory),
            "environment": self.environment,
            "timeout_seconds": self.timeout_seconds,
            "input_manifest": str(self.input_manifest),
        }
