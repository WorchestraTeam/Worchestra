from datetime import datetime, timezone
from uuid import uuid4

from .database import database
from .errors import ApiError


class WorkflowDefinitionStore:
    def get(self, workflow_id: str) -> dict:
        with database() as connection:
            row = connection.execute(
                "SELECT * FROM workflows WHERE id = ?", (workflow_id,)
            ).fetchone()
        if row is None:
            raise ApiError(404, "WORKFLOW_NOT_FOUND", "Workflow не найден")
        return dict(row)

    def list(self) -> list[dict]:
        with database() as connection:
            rows = connection.execute("SELECT * FROM workflows ORDER BY rowid DESC").fetchall()
        return [dict(row) for row in rows]

    def create(self, name: str, yaml_text: str) -> dict:
        workflow_id = str(uuid4())
        timestamp = datetime.now(timezone.utc).isoformat()
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            if name and connection.execute(
                "SELECT 1 FROM workflows WHERE name = ?", (name,)
            ).fetchone():
                raise ApiError(409, "WORKFLOW_NAME_CONFLICT", "Имя workflow уже используется")
            connection.execute(
                """
                INSERT INTO workflows
                    (id, name, yaml_text, revision, dag_status, created_at, updated_at)
                VALUES (?, ?, ?, 1, 'notBuilt', ?, ?)
                """,
                (workflow_id, name, yaml_text, timestamp, timestamp),
            )
            connection.execute(
                """
                INSERT INTO workflow_revisions
                    (workflow_id, revision, name, yaml_text, created_at)
                VALUES (?, 1, ?, ?, ?)
                """,
                (workflow_id, name, yaml_text, timestamp),
            )
            row = connection.execute(
                "SELECT * FROM workflows WHERE id = ?", (workflow_id,)
            ).fetchone()
        return dict(row)

    def replace(self, workflow_id: str, name: str, yaml_text: str) -> dict:
        timestamp = datetime.now(timezone.utc).isoformat()
        with database() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT revision FROM workflows WHERE id = ?", (workflow_id,)
            ).fetchone()
            if current is None:
                raise ApiError(404, "WORKFLOW_NOT_FOUND", "Workflow не найден")
            if name and connection.execute(
                "SELECT 1 FROM workflows WHERE name = ? AND id <> ?", (name, workflow_id)
            ).fetchone():
                raise ApiError(422, "WORKFLOW_NAME_CONFLICT", "Имя workflow уже используется")
            revision = current["revision"] + 1
            connection.execute(
                """
                UPDATE workflows
                SET name = ?, yaml_text = ?, revision = ?, dag_status = 'notBuilt', updated_at = ?
                WHERE id = ?
                """,
                (name, yaml_text, revision, timestamp, workflow_id),
            )
            connection.execute(
                """
                INSERT INTO workflow_revisions
                    (workflow_id, revision, name, yaml_text, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (workflow_id, revision, name, yaml_text, timestamp),
            )
            row = connection.execute(
                "SELECT * FROM workflows WHERE id = ?", (workflow_id,)
            ).fetchone()
        return dict(row)
