from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from src.common.generated.models import ArtifactBinding, Job, JobRunState, RunContext
from src.job.job_run_store import JobRunStore
from src.job.job_runner import JobRunner
from src.run.artifact_store import ArtifactStore


class JobRunnerTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.database = self.root / "jobs.db"
        self.runner = JobRunner(JobRunStore(self.database), self.root / "runs", base_dir=self.root)
        self.addCleanup(self.runner.shutdown)
        self.context = RunContext(id="ctx", workflow_run_id="workflow")

    def job(self, source, name="job", **kwargs):
        script = self.root / f"{name}.py"
        script.write_text(dedent(source), encoding="utf-8")
        return Job(id=name, script_name=script.name, revision=1, **kwargs)

    def wait(self, run_id):
        deadline = monotonic() + 6
        while monotonic() < deadline:
            run = self.runner.get_result(run_id)
            if run.state in (JobRunState.success, JobRunState.failed):
                return run
            sleep(0.01)
        self.fail(f"Run {run_id} did not finish")

    def test_live_logs_and_result_from_another_connection(self):
        gate = self.root / "continue"
        job = self.job(f"""
            import sys
            from pathlib import Path
            from time import sleep
            print("первая строка")
            while not Path({str(gate)!r}).exists():
                sleep(0.01)
            print("second", file=sys.stderr)
            print("last", file=sys.stderr, end="")
        """, timeout_seconds=5)
        self.addCleanup(gate.touch)
        run_id = self.runner.start(job, self.context)
        reader = JobRunStore(self.database)
        deadline = monotonic() + 4
        while monotonic() < deadline:
            page = self.runner.get_logs(run_id)
            if page.entries and reader.get(run_id).state == JobRunState.running:
                break
            sleep(0.01)
        self.assertFalse(page.complete)
        self.assertEqual(page.entries[0].stream, "stdout")
        self.assertEqual(page.entries[0].message, "первая строка")
        self.assertEqual(reader.get(run_id).state, JobRunState.running)
        gate.touch()
        run = self.wait(run_id)
        self.assertEqual(run.state, JobRunState.success)
        self.assertEqual(run, reader.get(run_id))
        second = self.runner.get_logs(run_id, page.next_offset, limit=1)
        self.assertTrue(second.complete)
        self.assertEqual(len(second.entries), 1)
        self.assertEqual(second.entries[0].offset, page.next_offset)
        self.assertEqual(second.entries[0].stream, "stderr")
        self.assertEqual(second.entries[0].message, "second")
        self.assertEqual(self.runner.get_logs(run_id, second.next_offset).entries[0].message, "last")

    def test_file_and_value_pass_between_jobs_after_reopening_store(self):
        producer = self.job("""
            from pathlib import Path
            from src.sdk import sdk
            Path("dir").mkdir()
            Path("dir/data.txt").write_text("40")
            sdk.set("data", Path("dir/data.txt"))
            sdk.set("extra", 2)
        """, name="producer", outputs=[{"name": "data"}, {"name": "extra"}])
        run = self.wait(self.runner.start(producer, self.context))
        self.assertEqual(run.state, JobRunState.success, run)
        store = ArtifactStore(JobRunStore(self.database), self.root / "artifacts")
        self.assertEqual(store.list_for_run(run.id), run.artifacts)
        (self.root / "runs" / str(run.id) / "work" / "dir" / "data.txt").unlink()
        bindings = [
            ArtifactBinding(job_id=producer.id, run_id=str(run.id),
                            output_name=a.output_name, artifact_id=str(a.id))
            for a in run.artifacts
        ]
        consumer = self.job("""
            from src.sdk import sdk
            sdk.set("answer", int(sdk.get("file").read_text()) + sdk.get("n"))
        """, name="consumer", inputs=[
            {"name": "file", "sourceKind": "jobOutput", "sourceRef": "producer/data"},
            {"name": "n", "sourceKind": "jobOutput", "sourceRef": "producer/extra"},
        ], outputs=[{"name": "answer", "required": True}])
        context = RunContext(id="ctx", upstream_artifacts=bindings)
        result = self.wait(self.runner.start(consumer, context))
        self.assertEqual(result.state, JobRunState.success, result)
        self.assertEqual(store.get_content(result.artifacts[0].id), 42)
        context.upstream_artifacts[0].run_id = str(uuid4())
        failed = self.wait(self.runner.start(consumer, context))
        self.assertEqual(failed.state, JobRunState.failed)
        self.assertIsNone(failed.started_at)

    def test_concurrent_runs_keep_inputs_and_files_separate(self):
        job = self.job("""
            from pathlib import Path
            from src.sdk import sdk
            Path("out").write_text(sdk.get("v"))
            sdk.set("file", Path("out"))
        """, inputs=[{"name": "v", "sourceKind": "variable", "sourceRef": "v"}],
            outputs=[{"name": "file"}])
        ids = []
        self.context.variables = {}
        for value in ("one", "two"):
            self.context.variables["v"] = value
            ids.append(self.runner.start(job, self.context))
        self.context.variables.clear()
        job.outputs.clear()
        for run_id, value in zip(ids, ("one", "two")):
            run = self.wait(run_id)
            self.assertEqual(run.state, JobRunState.success, run)
            path = self.runner.artifact_store.get_content(run.artifacts[0].id)
            self.assertEqual(path.read_text(), value)

    def test_timeout_keeps_logs_and_skips_publication(self):
        job = self.job("import time\nprint('started')\ntime.sleep(30)", timeout_seconds=1)
        run = self.wait(self.runner.start(job, self.context))
        self.assertTrue(run.timed_out)
        self.assertEqual(run.state, JobRunState.failed)
        self.assertEqual(run.failure.code, "TimeoutError")
        self.assertEqual(self.runner.get_logs(run.id).entries[0].message, "started")
        self.assertEqual(run.artifacts, [])

    def test_nonzero_exit_or_missing_required_output_never_publishes(self):
        source = "from src.sdk import sdk\nsdk.set('first', 1)\n"
        for code in (0, 7):
            with self.subTest(code=code):
                job = self.job(source + f"raise SystemExit({code})", outputs=[
                    {"name": "first"}, {"name": "second", "required": True},
                ])
                run = self.wait(self.runner.start(job, self.context))
                self.assertEqual(run.state, JobRunState.failed)
                self.assertEqual(run.exit_code, code)
                self.assertIn("7" if code else "second", run.failure.message)
                self.assertEqual(self.runner.artifact_store.list_for_run(run.id), [])

    def test_log_error_prevents_success(self):
        with patch("src.run.log_collector._write_entry", side_effect=OSError("disk full")):
            with self.assertLogs("src.run.log_collector", level="ERROR"):
                run = self.wait(self.runner.start(self.job("print('hello')"), self.context))
        self.assertEqual(run.state, JobRunState.failed)
        page = self.runner.get_logs(run.id)
        self.assertFalse(page.complete)
        self.assertIn("disk full", page.collection_error)

    def test_rejects_tampered_output_manifest(self):
        for entries in (
            '{"other":{"kind":"value","value":2}}',
            '{"file":{"kind":"value","value":1},"file":{"kind":"value","value":2}}',
            '{"file":{"kind":"file","path":"../meta/inputs.json"}}',
        ):
            with self.subTest(entries=entries):
                manifest = '{"declared":["file","other"],"outputs":' + entries + '}'
                job = self.job(f"""
                    import os
                    from pathlib import Path
                    Path(os.environ["WORCHESTRA_OUTPUT_MANIFEST"]).write_text({manifest!r})
                """, outputs=[{"name": "file"}])
                run = self.wait(self.runner.start(job, self.context))
                self.assertEqual(run.state, JobRunState.failed)
                self.assertEqual(run.failure.step, "finalization")
                self.assertEqual(run.artifacts, [])

    def test_missing_required_input_never_starts_the_process(self):
        job = self.job("pass", inputs=[
            {"name": "required", "sourceKind": "variable", "sourceRef": "value"},
        ])
        run = self.wait(self.runner.start(job, self.context))
        self.assertIsNone(run.started_at)
        self.assertEqual(run.state, JobRunState.failed)
        self.assertIn("required", run.failure.message)
        self.assertEqual(self.runner.get_logs(run.id).entries[0].stream, "orchestrator")

    def test_output_cannot_escape_work_through_a_symlink(self):
        job = self.job("""
            from pathlib import Path
            from src.sdk import sdk
            Path("link").symlink_to("../meta/inputs.json")
            sdk.set("report", Path("link"))
        """, outputs=[{"name": "report"}])
        run = self.wait(self.runner.start(job, self.context))
        self.assertEqual(run.state, JobRunState.failed)
        self.assertEqual(run.failure.step, "finalization")
        self.assertEqual(run.artifacts, [])
