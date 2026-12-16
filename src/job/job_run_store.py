import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from pydantic import MISSING

from src.common.generated.models import Artifact, JobRun, JobRunState, RunFailure


class JobRunStore:
    def __init__(self, database_path: Path):
        self.database_path = database_path.resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS job_runs (
                    run_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, state TEXT NOT NULL,
                    created_at TEXT NOT NULL, data TEXT
                )
            """)
            if "data" not in {row["name"] for row in db.execute("PRAGMA table_info(job_runs)")}:
                db.execute("ALTER TABLE job_runs ADD COLUMN data TEXT")
            db.execute("""
                CREATE TABLE IF NOT EXISTS job_artifacts (
                    artifact_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES job_runs(run_id),
                    content TEXT NOT NULL
                )
            """)

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.database_path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def create(self, run: JobRun) -> None:
        if run.created_at is MISSING:
            run.created_at = datetime.now(UTC)
        with self.connection() as db:
            db.execute(
                "INSERT INTO job_runs (run_id, job_id, state, created_at, data) VALUES (?, ?, ?, ?, ?)",
                (str(run.id), run.job_id, run.state, run.created_at.isoformat(), run.model_dump_json()),
            )

    def update(self, run: JobRun, contents: dict[UUID, str] | None = None) -> None:
        with self.connection() as db:
            updated = db.execute(
                """UPDATE job_runs SET state = ?, data = ?
                   WHERE run_id = ? AND state NOT IN ('success', 'failed')""",
                (run.state, run.model_dump_json(), str(run.id)),
            )
            if not updated.rowcount:
                if db.execute("SELECT 1 FROM job_runs WHERE run_id = ?", (str(run.id),)).fetchone():
                    raise ValueError(f"Run {run.id} already finished")
                raise KeyError(run.id)
            if contents:
                db.executemany(
                    "INSERT INTO job_artifacts (artifact_id, run_id, content) VALUES (?, ?, ?)",
                    [(str(key), str(run.id), value) for key, value in contents.items()],
                )

    def get(self, run_id: UUID) -> JobRun | None:
        with self.connection() as db:
            row = db.execute("SELECT * FROM job_runs WHERE run_id = ?", (str(run_id),)).fetchone()
        if row is None:
            return None
        if row["data"]:
            return JobRun.model_validate_json(row["data"])

        # Runs saved before the switch to generated models.
        data = dict(row)
        if data["state"] == "preparing":
            data["state"] = JobRunState.pending
        if data["failure_reason"]:
            data["failure"] = RunFailure(
                run_id=row["run_id"], step="execution", code="failed", message=row["failure_reason"],
            )
        return JobRun(id=row["run_id"], artifacts=[], **data)

    def get_artifact(self, artifact_id: UUID) -> tuple[Artifact, str, str] | None:
        with self.connection() as db:
            row = db.execute(
                """SELECT data, content FROM job_artifacts JOIN job_runs USING (run_id)
                   WHERE artifact_id = ? AND state = ?""",
                (str(artifact_id), JobRunState.success),
            ).fetchone()
        if row is None:
            return None
        run = JobRun.model_validate_json(row["data"])
        for artifact in run.artifacts:
            if artifact.id == artifact_id:
                return artifact, run.job_id, row["content"]
        return None
