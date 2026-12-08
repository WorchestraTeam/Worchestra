import json
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfile, rmtree
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from pydantic import MISSING

from src.common.artifact_spec import ArtifactValue
from src.common.generated.models import Artifact, ArtifactBinding, ArtifactKind, JobRun, JobRunState
from src.job.job_run_store import JobRunStore
from src.run.run_workspace import checksum


@contextmanager
def _publish_files(destination: Path, files: list[tuple[Artifact, Path]]):
    """Roll back the whole directory if the database transaction fails."""
    if not files:
        yield
        return

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        for artifact, source in files:
            target = Path(tmp) / str(artifact.id) / source.name
            target.parent.mkdir()
            copyfile(source, target)
            artifact.checksum = checksum(target)
        Path(tmp).rename(destination)

    try:
        yield
    except Exception:
        rmtree(destination, ignore_errors=True)
        raise


class ArtifactStore:
    def __init__(self, store: JobRunStore, artifacts_dir: Path):
        self.store = store
        self.root = artifacts_dir.resolve()

    def save_all(self, run: JobRun, outputs: dict[str, ArtifactValue | Path]) -> None:
        """Publish the complete output set together with the successful run."""
        artifacts: list[Artifact] = []
        files = []
        contents = {}
        for name, value in outputs.items():
            artifact = Artifact(
                id=uuid4(), producer_run_id=run.id, output_name=name,
                kind=ArtifactKind.file if isinstance(value, Path) else ArtifactKind.value,
                created_at=datetime.now(UTC),
            )
            if isinstance(value, Path):
                files.append((artifact, value))
                contents[artifact.id] = value.name
            else:
                contents[artifact.id] = json.dumps(value, allow_nan=False)
            artifacts.append(artifact)

        with _publish_files(self.root / str(run.id), files):
            finished = run.model_copy(update={
                "state": JobRunState.success, "finished_at": datetime.now(UTC), "artifacts": artifacts,
            })
            self.store.update(finished, contents)

    def list_for_run(self, run_id: UUID) -> list[Artifact]:
        run = self.store.get(run_id)
        if run is None:
            raise KeyError(run_id)
        return run.artifacts if run.artifacts is not MISSING else []

    def get(self, artifact_id: UUID) -> Artifact | None:
        record = self.store.get_artifact(artifact_id)
        return record[0] if record else None

    def get_content(self, artifact_id: UUID | ArtifactBinding) -> ArtifactValue | Path:
        binding = None
        if isinstance(artifact_id, ArtifactBinding):
            binding = artifact_id
            artifact_id = UUID(binding.artifact_id)
        record = self.store.get_artifact(artifact_id)
        if record is None:
            raise KeyError(artifact_id)
        artifact, job_id, content = record
        if binding and (
            binding.job_id != job_id or binding.output_name != artifact.output_name
            or binding.run_id not in (MISSING, None, str(artifact.producer_run_id))
        ):
            raise ValueError(f"Artifact {artifact_id} does not match {binding.job_id}/{binding.output_name}")
        if artifact.kind == ArtifactKind.value:
            return json.loads(content)
        path = self.root / str(artifact.producer_run_id) / str(artifact.id) / content
        if checksum(path) != artifact.checksum:
            raise ValueError(f"Artifact checksum mismatch: {artifact_id}")
        return path
