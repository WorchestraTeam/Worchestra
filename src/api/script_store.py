from hashlib import sha256
from pathlib import Path
from sqlite3 import Connection
from uuid import uuid4

from src.common.generated.models import Script, ScriptRevision

from . import database
from .errors import ApiError


class ScriptStore:
    def register(self, name: str, content: bytes, entry_point: str | None) -> Script:
        script_id = str(uuid4())
        storage_ref = Path("scripts") / script_id / "1.py"
        path = database.DATABASE_PATH.parent / storage_ref
        revision = ScriptRevision(
            id=str(uuid4()), scriptId=script_id, revision=1,
            storageRef=storage_ref.as_posix(), checksum=sha256(content).hexdigest(),
            **({"entryPoint": entry_point} if entry_point is not None else {}),
        )

        created_directory = False
        try:
            with database.database() as connection:
                inserted = connection.execute(
                    "INSERT INTO scripts (id, name) VALUES (?, ?) ON CONFLICT(name) DO NOTHING",
                    (script_id, name),
                )
                if inserted.rowcount == 0:
                    raise ApiError(
                        409, "SCRIPT_NAME_CONFLICT", "Скрипт с таким именем уже зарегистрирован",
                    )

                connection.execute(
                    """
                    INSERT INTO script_revisions (id, script_id, revision, storage_ref, checksum, entry_point)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (revision.id, script_id, revision.revision, revision.storage_ref,
                     revision.checksum, entry_point),
                )
                path.parent.mkdir(parents=True, exist_ok=False)
                created_directory = True
                path.write_bytes(content)
        except Exception:
            if created_directory:
                path.unlink(missing_ok=True)
                path.parent.rmdir()
            raise

        return self._registration(name, [revision])

    def list_scripts(self) -> list[Script]:
        with database.database() as connection:
            rows = connection.execute(
                """
                SELECT s.id AS scriptId, s.name, r.revision AS latestRevision,
                       r.storage_ref AS storageRef, r.entry_point AS entryPoint
                FROM scripts AS s
                JOIN script_revisions AS r ON r.id = (
                    SELECT id FROM script_revisions WHERE script_id = s.id
                    ORDER BY revision DESC LIMIT 1
                )
                ORDER BY s.name
                """
            )
            return [
                Script.model_validate({key: row[key] for key in row.keys() if row[key] is not None})
                for row in rows
            ]

    def get(self, name: str) -> Script:
        return self._registration(name, self.list_revisions(name))

    def list_revisions(self, name: str) -> list[ScriptRevision]:
        with database.database() as connection:
            script_id = self._find_id(connection, name)
            rows = connection.execute(
                """
                SELECT id, script_id AS scriptId, revision, storage_ref AS storageRef,
                       checksum, entry_point AS entryPoint
                FROM script_revisions WHERE script_id = ? ORDER BY revision DESC
                """,
                (script_id,),
            )
            return [
                ScriptRevision.model_validate({
                    key: row[key] for key in row.keys() if row[key] is not None
                })
                for row in rows
            ]

    @staticmethod
    def _registration(name: str, revisions: list[ScriptRevision]) -> Script:
        latest = revisions[0]
        return Script(
            name=name, latestRevision=latest.revision, revisions=revisions,
            **latest.model_dump(include={"script_id", "storage_ref", "entry_point"}, exclude_none=True),
        )

    @staticmethod
    def _find_id(connection: Connection, name: str) -> str:
        row = connection.execute("SELECT id FROM scripts WHERE name = ?", (name,)).fetchone()
        if row is None:
            raise ApiError(404, "SCRIPT_NOT_FOUND", "Скрипт не найден")
        return row["id"]
