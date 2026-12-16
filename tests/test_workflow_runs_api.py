import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.main import app
from src.api.workflow_runs import get_workflow_executor


WORKFLOW = """\
name: runs-test
jobs:
  prepare:
    src: prepare.py
    outputs:
      dataset:
        type: file
  report:
    src: report.py
    inputs:
      dataset:
        type: file
        job.output: prepare.dataset
  independent:
    src: test.py
"""


class WorkflowRunsApiTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("src.api.database.DATABASE_PATH", directory / "runs.db"))
        self.client = self.enterContext(TestClient(app))

    def _workflow(self, *, build=True):
        response = self.client.post("/v1/workflows", json={"yaml": WORKFLOW})
        self.assertEqual(response.status_code, 201, response.text)
        path = f"/v1/workflows/{response.json()['id']}"
        if build:
            dag = self.client.post(path + "/dag")
            self.assertEqual(dag.status_code, 200, dag.text)
        return path

    def _executor(self, execute):
        return patch.dict(app.dependency_overrides, {get_workflow_executor: lambda: execute})

    def test_submit_and_read_persisted_statuses_and_snapshot(self):
        path = self._workflow()
        observed = {}

        def execute(execution, report):
            observed["execution"] = execution
            report("prepare", "running", job_run_id="executor-prepare")
            observed["running"] = self.client.get(f"/v1/workflow-runs/{execution.run_id}").json()
            observed["edit"] = self.client.put(path, json={"yaml": WORKFLOW + "# new revision\n"}).status_code
            report("prepare", "success")
            report("report", "success", job_run_id="executor-report")
            report("independent", "success", job_run_id="executor-independent")

        with self._executor(execute):
            accepted = self.client.post(path + "/runs", json={"variables": {"demo": True}})
        self.assertEqual(accepted.status_code, 202, accepted.text)
        run = accepted.json()
        self.assertEqual(run["state"], "pending")
        self.assertTrue(all(job["state"] == "pending" for job in run["jobStates"]))
        self.assertEqual(observed["execution"].yaml_text, WORKFLOW)
        self.assertEqual(observed["execution"].workflow_revision, 1)
        self.assertEqual(observed["execution"].options.variables, {"demo": True})
        self.assertEqual(observed["running"]["state"], "running")
        self.assertEqual(observed["edit"], 200)
        self.assertEqual(self.client.get(path).json()["revision"], 2)

        run_path = f"/v1/workflow-runs/{run['id']}"
        finished = self.client.get(run_path).json()
        self.assertEqual(finished["state"], "success")
        self.assertEqual(finished["workflowRevision"], 1)
        self.assertEqual(finished["dag"]["workflowRevision"], 1)
        jobs = {job["jobId"]: job for job in finished["jobStates"]}
        self.assertEqual(jobs["prepare"]["runId"], "executor-prepare")
        self.assertTrue(all(job["state"] == "success" for job in jobs.values()))
        self.assertEqual(self.client.get(run_path + "/jobs").json(), finished["jobStates"])
        self.assertEqual(self.client.get(path + "/runs").json(), [finished])

    def test_failed_skipped_and_independent_success_are_visible(self):
        path = self._workflow()

        def execute(execution, report):
            report("prepare", "failed", job_run_id="failed-attempt", reason="exit code 1")
            report("report", "skipped", reason="prepare failed")
            report("independent", "success", job_run_id="successful-attempt")

        with self._executor(execute):
            response = self.client.post(path + "/runs")
        self.assertEqual(response.status_code, 202, response.text)
        finished = self.client.get(f"/v1/workflow-runs/{response.json()['id']}").json()
        self.assertEqual(finished["state"], "failed")
        self.assertEqual(finished["failure"]["message"], "exit code 1")
        jobs = {job["jobId"]: job for job in finished["jobStates"]}
        self.assertEqual(jobs["report"]["state"], "skipped")
        self.assertNotIn("runId", jobs["report"])
        self.assertEqual(jobs["independent"]["state"], "success")

    def test_executor_error_finishes_run(self):
        path = self._workflow()

        def execute(execution, report):
            report("prepare", "running", job_run_id="executor-prepare")
            raise RuntimeError("executor stopped")

        with self._executor(execute), self.assertLogs("src.api.workflow_runs", level="ERROR"):
            response = self.client.post(path + "/runs")
        self.assertEqual(response.status_code, 202, response.text)
        finished = self.client.get(f"/v1/workflow-runs/{response.json()['id']}").json()
        self.assertEqual(finished["failure"]["code"], "WORKFLOW_EXECUTOR_FAILED")
        jobs = {job["jobId"]: job["state"] for job in finished["jobStates"]}
        self.assertEqual(jobs, {"prepare": "failed", "report": "skipped", "independent": "skipped"})

    def test_rejected_requests_do_not_create_runs(self):
        path = self._workflow(build=False)
        with self._executor(None):
            response = self.client.post(path + "/runs")
        self.assertEqual(response.status_code, 503, response.text)
        self.assertEqual(response.json()["code"], "WORKFLOW_EXECUTOR_UNAVAILABLE")
        with self._executor(lambda *_: self.fail("Executor should not be called")):
            response = self.client.post(path + "/runs")
            self.assertEqual(response.status_code, 409, response.text)
            self.assertEqual(self.client.post("/v1/workflows/unknown/runs").status_code, 404)
            self.assertEqual(self.client.post(path + "/runs", json={"startJob": "report"}).status_code, 422)
        self.assertEqual(self.client.get(path + "/runs").json(), [])
        self.assertEqual(self.client.get("/v1/workflow-runs/unknown").status_code, 404)
