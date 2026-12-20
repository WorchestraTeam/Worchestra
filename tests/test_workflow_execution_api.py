import json
import os
import platform
import tempfile
import unittest
import venv
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.main import app


WORKFLOW = """\
name: real-run
jobs:
  prepare:
    src: prepare.py
    outputs:
      dataset:
        type: file
        required: true
  report:
    src: report.py
    inputs:
      source:
        type: file
        job.output: prepare.dataset
    outputs:
      result:
        type: int
        required: true
  independent:
    src: independent.py
"""

PREPARE = """\
from pathlib import Path
from src.sdk import sdk

def main():
    path = Path('dataset.txt')
    path.write_text('21', encoding='utf-8')
    sdk.set('dataset', path)
    print('prepared dataset')
"""

REPORT = """\
from src.sdk import sdk

def main():
    source = sdk.get('source')
    sdk.set('result', int(source.read_text(encoding='utf-8')) * 2)
"""


class WorkflowExecutionApiTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("src.api.database.DATABASE_PATH", self.root / "test.db"))
        self.environment = self.root / "demo-venv"
        self.enterContext(patch.dict(os.environ, {
            "WORCHESTRA_VIRTUALENVS": json.dumps({"demo": str(self.environment)}),
        }))
        self.client = self.enterContext(TestClient(app))

    def _execute(self, prepare_script=PREPARE, *, workflow=WORKFLOW):
        for name, script in (
            ("prepare.py", prepare_script),
            ("report.py", REPORT),
            ("independent.py", "def main():\n    print('independent done')\n"),
        ):
            registration = self.client.post(
                "/v1/scripts", files={"file": (name, script)}, data={"entryPoint": "main"},
            )
            self.assertEqual(registration.status_code, 201, registration.text)
        saved = self.client.post("/v1/workflows", json={"yaml": workflow})
        self.assertEqual(saved.status_code, 201, saved.text)
        path = f"/v1/workflows/{saved.json()['id']}"
        dag = self.client.post(path + "/dag")
        self.assertEqual(dag.status_code, 200, dag.text)
        started = self.client.post(path + "/runs")
        self.assertEqual(started.status_code, 202, started.text)
        finished = self.client.get(f"/v1/workflow-runs/{started.json()['id']}")
        self.assertEqual(finished.status_code, 200, finished.text)
        return finished.json()

    def test_runs_registered_scripts_and_passes_a_file_to_the_next_job(self):
        run = self._execute()
        self.assertEqual(run["state"], "success", run)
        jobs = {job["jobId"]: job for job in run["jobStates"]}
        for job in jobs.values():
            self.assertEqual(job["state"], "success")
            self.assertIn("runId", job)

        prepare_path = f"/v1/job-runs/{jobs['prepare']['runId']}"
        log = self.client.get(prepare_path + "/log").json()
        self.assertIn("prepared dataset", [row["message"] for row in log["entries"]])
        report_path = f"/v1/job-runs/{jobs['report']['runId']}"
        artifact, = self.client.get(report_path + "/artifacts").json()
        result = self.client.get(f"/v1/artifacts/{artifact['id']}/content")
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json(), 42)

    def test_workflow_uses_managed_and_default_environments(self):
        created = self.client.post(
            "/v1/environments", headers={"Content-Type": "application/yaml"},
            content=f'name: analytics\npythonVersion: "{platform.python_version()}"\nrequirements: []',
        )
        self.assertEqual(created.status_code, 201, created.text)
        ref = created.json()["id"]
        self.assertEqual(self.client.get(f"/v1/environments/{ref}").json(), created.json())
        workflow = WORKFLOW.replace("src: prepare.py", f"src: prepare.py\n    environmentRef: {ref}")
        result = self._execute(workflow=workflow)
        self.assertEqual(result["state"], "success", result)
        for job in result["jobStates"]:
            run = self.client.get(f"/v1/job-runs/{job['runId']}").json()
            self.assertEqual(run["environmentRef"], ref if job["jobId"] == "prepare" else "default")

    def test_runs_job_in_the_environment_named_in_yaml(self):
        venv.EnvBuilder().create(self.environment)
        workflow = WORKFLOW.replace("src: prepare.py", "src: prepare.py\n    virtualenv: demo")
        script = "import sys\n" + PREPARE.replace("print('prepared dataset')", "print(sys.prefix)")
        run = self._execute(script, workflow=workflow)
        self.assertEqual(run["state"], "success", run)
        prepare = next(job for job in run["jobStates"] if job["jobId"] == "prepare")
        entries = self.client.get(f"/v1/job-runs/{prepare['runId']}/log").json()["entries"]
        self.assertIn(self.environment.resolve(), [Path(entry["message"]).resolve() for entry in entries])

    def test_unknown_environment_fails_only_the_job_and_its_dependents(self):
        workflow = WORKFLOW.replace("src: prepare.py", "src: prepare.py\n    virtualenv: missing")
        run = self._execute(workflow=workflow)
        self.assertEqual(run["state"], "failed", run)
        jobs = {job["jobId"]: job for job in run["jobStates"]}
        self.assertEqual(jobs["prepare"]["state"], "failed")
        self.assertIn("Неизвестное Python-окружение: 'missing'", jobs["prepare"]["reason"])
        self.assertEqual(jobs["report"]["state"], "skipped")
        self.assertEqual(jobs["independent"]["state"], "success")

    def test_failed_job_skips_its_dependent_and_runs_the_independent_job(self):
        run = self._execute("def main():\n    raise RuntimeError('intentional test failure')\n")
        self.assertEqual(run["state"], "failed", run)
        jobs = {job["jobId"]: job for job in run["jobStates"]}
        self.assertEqual(jobs["prepare"]["state"], "failed")
        self.assertEqual(jobs["report"]["state"], "skipped")
        self.assertNotIn("runId", jobs["report"])
        self.assertEqual(jobs["independent"]["state"], "success")
