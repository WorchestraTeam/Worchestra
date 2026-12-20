import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATABASE_PATH = PROJECT_ROOT / "data" / "worchestra.db"


@contextmanager
def database():
    with closing(sqlite3.connect(DATABASE_PATH)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection


def initialize_database():
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("CREATE TABLE IF NOT EXISTS environments (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                yaml_text TEXT NOT NULL,
                revision INTEGER NOT NULL DEFAULT 1,
                dag_status TEXT NOT NULL DEFAULT 'notBuilt',
                created_at TEXT,
                updated_at TEXT
            )
            """
        )

        columns = {row["name"] for row in connection.execute("PRAGMA table_info(workflows)")}
        additions = {
            "revision": "INTEGER NOT NULL DEFAULT 1",
            "dag_status": "TEXT NOT NULL DEFAULT 'notBuilt'",
            "created_at": "TEXT",
            "updated_at": "TEXT",
        }
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE workflows ADD COLUMN {name} {definition}")

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_revisions (
                workflow_id TEXT NOT NULL REFERENCES workflows(id),
                revision INTEGER NOT NULL,
                name TEXT NOT NULL,
                yaml_text TEXT NOT NULL,
                created_at TEXT,
                PRIMARY KEY (workflow_id, revision)
            )
            """
        )
        connection.execute(
            """
            INSERT OR IGNORE INTO workflow_revisions
                (workflow_id, revision, name, yaml_text, created_at)
            SELECT id, revision, name, yaml_text, updated_at FROM workflows
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS scripts (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS script_revisions (
                id TEXT PRIMARY KEY,
                script_id TEXT NOT NULL REFERENCES scripts(id),
                revision INTEGER NOT NULL,
                storage_ref TEXT NOT NULL UNIQUE,
                checksum TEXT NOT NULL,
                entry_point TEXT,
                UNIQUE (script_id, revision)
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_dags (
                workflow_id TEXT PRIMARY KEY,
                revision INTEGER NOT NULL,
                graph TEXT NOT NULL,
                FOREIGN KEY (workflow_id, revision) REFERENCES workflow_revisions(workflow_id, revision)
            )
            """
        )

        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_runs (
                id TEXT PRIMARY KEY,
                workflow_id TEXT NOT NULL,
                workflow_revision INTEGER NOT NULL,
                graph TEXT NOT NULL,
                options TEXT NOT NULL,
                state TEXT NOT NULL CHECK (state IN ('pending', 'running', 'success', 'failed')),
                started_at TEXT,
                finished_at TEXT,
                failure TEXT,
                FOREIGN KEY (workflow_id, workflow_revision) REFERENCES workflow_revisions(workflow_id, revision)
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS workflow_runs_by_workflow ON workflow_runs(workflow_id)"
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_run_jobs (
                workflow_run_id TEXT NOT NULL REFERENCES workflow_runs(id),
                job_id TEXT NOT NULL,
                job_run_id TEXT UNIQUE,
                state TEXT NOT NULL CHECK (state IN ('pending', 'running', 'success', 'failed', 'skipped')),
                reason TEXT,
                started_at TEXT,
                finished_at TEXT,
                PRIMARY KEY (workflow_run_id, job_id)
            )
            """
        )
