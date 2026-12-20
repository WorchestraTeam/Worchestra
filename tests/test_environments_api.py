import os
import platform
import tempfile
import unittest
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient

from src.api.main import app


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch("src.api.database.DATABASE_PATH", self.root / "test.db"))
        self.enterContext(patch.dict(os.environ, {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": str(self.root)}))
        self.client = self.enterContext(TestClient(app))

    def test_two_attempts_share_installed_package(self):
        # Build a small local wheel to exercise real pip installation without network access.
        with ZipFile(self.root / "samplepkg-1.0-py3-none-any.whl", "w") as wheel:
            info = "samplepkg-1.0.dist-info/"
            wheel.writestr("samplepkg.py", "value = 42")
            wheel.writestr(info + "METADATA", "Metadata-Version: 2.1\nName: samplepkg\nVersion: 1.0\n")
            wheel.writestr(info + "WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
            wheel.writestr(info + "RECORD", "")
        result = self.client.post("/v1/environments", json={
            "name": "analytics", "pythonVersion": platform.python_version(), "requirements": ["samplepkg==1.0"],
        })
        self.assertEqual(result.status_code, 201, result.text)
        ref = result.json()["id"]
        script = f"""
import os, sys, time, samplepkg
from pathlib import Path
from src.sdk import sdk
assert Path(sys.prefix) == Path(os.environ["VIRTUAL_ENV"]) == Path({str(self.root / 'environments' / ref)!r})
assert samplepkg.value == 42
work = Path.cwd()
(work / 'ready').touch()
while len(list(work.parents[1].glob('*/work/ready'))) < 2:
    time.sleep(.02)
"""
        self.assertEqual(self.client.post("/v1/scripts", files={"file": ("demo.py", script)}).status_code, 201)
        yaml = f"jobs: [{{id: demo, scriptName: demo.py, timeoutSeconds: 5, environmentRef: {ref}}}]"
        self.assertEqual(self.client.post("/v1/workflows", json={"yaml": yaml}).status_code, 201)
        ids = [self.client.post("/v1/job-runs", json={"jobId": "demo", "context": {"id": str(i)}}).json()["id"]
               for i in range(2)]
        for run_id in ids:
            deadline = monotonic() + 10
            while True:
                run = self.client.get("/v1/job-runs/" + run_id).json()
                if run["state"] not in ("pending", "running") or monotonic() > deadline:
                    break
                sleep(.04)
            self.assertEqual(run["state"], "success", run)
            self.assertEqual(run["environmentRef"], ref)
