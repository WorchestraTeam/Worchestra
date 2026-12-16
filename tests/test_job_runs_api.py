from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from src.api.database import database
from src.api.main import app


class JobRunsApiTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("src.api.database.DATABASE_PATH", self.root / "test.db"))
        self.client = self.enterContext(TestClient(app))
        self.request = {"jobId": "demo", "context": {"id": "ctx", "variables": {"x": 21}}}

    def save_workflow(self, name):
        response = self.client.post("/v1/workflows", json={"name": name, "yaml": """
jobs:
  - id: demo
    scriptName: demo.py
    inputs: [{name: x, sourceKind: variable, sourceRef: x}]
    outputs: [{name: result, required: true}, {name: report}]
"""})
        self.assertEqual(response.status_code, 201, response.text)

    def test_run_registered_script_and_read_logs_and_artifacts(self):
        source = """
from pathlib import Path
from src.sdk import sdk

def main():
    print("ready")
    sdk.set("result", sdk.get("x") * 2)
    Path("report.txt").write_text("ok")
    sdk.set("report", Path("report.txt"))
"""
        script = self.client.post("/v1/scripts", files={"file": ("demo.py", source)}, data={"entryPoint": "main"})
        self.assertEqual(script.status_code, 201, script.text)
        self.save_workflow("first")
        response = self.client.post("/v1/job-runs", json=self.request)
        self.assertEqual(response.status_code, 202, response.text)
        run = response.json()
        self.assertEqual(run["scriptRevisionId"], script.json()["revisions"][0]["id"])
        url = f"/v1/job-runs/{run['id']}"
        deadline = monotonic() + 5
        while run["state"] in ("pending", "running") and monotonic() < deadline:
            sleep(0.01)
            run = self.client.get(url).json()
        self.assertEqual(run["state"], "success", run)
        log = self.client.get(f"{url}/log?limit=1").json()
        self.assertEqual(log["entries"][0]["message"], "ready")
        self.assertEqual(self.client.get(f"{url}/log?offset={log['nextOffset']}").json()["entries"], [])
        self.assertEqual(self.client.get(f"{url}/artifacts").json(), run["artifacts"])
        result, report = run["artifacts"]
        path = f"/v1/artifacts/{result['id']}"
        self.assertEqual(self.client.get(path).json(), result)
        self.assertEqual(self.client.get(f"{path}/content").json(), 42)
        download = self.client.get(f"/v1/artifacts/{report['id']}/content")
        self.assertEqual(download.headers["content-type"], "application/octet-stream")
        self.assertEqual(download.content, b"ok")
        (self.root / "artifacts" / run["id"] / report["id"] / "report.txt").write_text("changed")
        self.assertEqual(self.client.get(f"/v1/artifacts/{report['id']}/content").status_code, 409)

    def test_rejected_requests_do_not_create_runs(self):
        def reject(status, code):
            response = self.client.post("/v1/job-runs", json=self.request)
            self.assertEqual(response.status_code, status, response.text)
            self.assertEqual(response.json()["code"], code)

        reject(404, "JOB_NOT_FOUND")
        self.save_workflow("first")
        reject(404, "SCRIPT_NOT_FOUND")
        self.save_workflow("second")
        reject(409, "JOB_ID_AMBIGUOUS")
        with database() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM job_runs").fetchone()[0], 0)
        self.assertEqual(self.client.get(f"/v1/job-runs/{uuid4()}").status_code, 404)
        self.assertEqual(self.client.get(f"/v1/job-runs/{uuid4()}/log?limit=0").status_code, 422)
