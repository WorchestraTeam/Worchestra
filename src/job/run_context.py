from dataclasses import dataclass, field

from src.common.artifact_spec import ArtifactValue


@dataclass(frozen=True)
class RunContext:
    variables: dict[str, ArtifactValue | None] = field(default_factory=dict)
    upstream_artifacts: dict[tuple[str, str], str] = field(default_factory=dict)
