import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from src.common.generated.models import JobRun, JobRunState
from src.job.job_run_store import JobRunStore
from src.run.artifact_store import ArtifactStore


class JobRunStoreTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.database = self.root / "jobs.db"

    def test_metadata_failure_rolls_back_status_content_and_files(self):
        store = JobRunStore(self.database)
        artifacts = ArtifactStore(store, self.root / "artifacts")
        run = JobRun(id=uuid4(), job_id="producer", state=JobRunState.running, artifacts=[])
        store.create(run)
        source = self.root / "report.csv"
        source.write_text("data")
        with store.connection() as db:
            db.execute("""
                CREATE TRIGGER reject_second BEFORE INSERT ON job_artifacts
                WHEN (SELECT count(*) FROM job_artifacts) = 1
                BEGIN SELECT RAISE(ABORT, 'metadata failure'); END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "metadata failure"):
            artifacts.save_all(run, {"first": 0, "report": source})
        self.assertEqual(store.get(run.id), run)
        self.assertEqual(list(artifacts.root.iterdir()), [])
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM job_artifacts").fetchone()[0], 0)

    def test_two_files_with_the_same_name_and_checksum_verification(self):
        store = JobRunStore(self.database)
        artifacts = ArtifactStore(store, self.root / "artifacts")
        run = JobRun(id=uuid4(), job_id="producer", state=JobRunState.running)
        store.create(run)
        files = {}
        for name in ("left", "right"):
            source = self.root / name / "report.txt"
            source.parent.mkdir()
            source.write_text(name)
            files[name] = source
        artifacts.save_all(run, files)
        left, right = artifacts.list_for_run(run.id)
        self.assertEqual(artifacts.get(left.id), left)
        self.assertEqual(artifacts.get_content(left.id).read_text(), "left")
        self.assertEqual(artifacts.get_content(right.id).read_text(), "right")
        artifacts.get_content(left.id).write_text("changed")
        with self.assertRaisesRegex(ValueError, "checksum"):
            artifacts.get_content(left.id)
        with self.assertRaisesRegex(ValueError, "already finished"):
            artifacts.save_all(run, {"replacement": 1})
        self.assertEqual(artifacts.list_for_run(run.id), [left, right])
