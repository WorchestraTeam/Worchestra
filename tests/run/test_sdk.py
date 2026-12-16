import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4
from venv import create as create_venv

from src.common.generated.models import Job, RunContext
from src.run.log_collector import create_log_file
from src.run.python_runtime import start_execution, wait_for_exit
from src.run.run_preparation import prepare_run
from src.run.run_workspace import create_workspace
from src.sdk import sdk


class SDKTests(TestCase):
    def test_script_reads_inputs_and_registers_value_and_file(self):
        examples = Path(__file__).resolve().parents[2] / "examples"
        job = Job(
            id="demo", revision=1, script_name="demo_job.py",
            inputs=[
                {"name": "sales", "sourceKind": "externalFile", "sourceRef": "sales.csv"},
                {"name": "limit", "sourceKind": "literal", "sourceValue": "100"},
            ],
            outputs=[{"name": "total"}, {"name": "report"}],
        )
        with TemporaryDirectory() as root:
            workspace = create_workspace(Path(root), uuid4())
            log_path = create_log_file(workspace)
            env = Path(root) / "job-env"
            create_venv(env, with_pip=False, symlinks=os.name != "nt")
            python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            plan = prepare_run(
                job, RunContext(id="ctx"), workspace, base_dir=examples, python_executable=python,
            )
            with start_execution(plan) as process:
                result = wait_for_exit(process, plan.timeout_seconds)

            self.assertEqual(result.exit_code, 0, log_path.read_text(encoding="utf-8"))
            manifest = json.loads(plan.output_manifest.read_text(encoding="utf-8"))
            self.assertEqual(manifest["declared"], ["total", "report"])
            outputs = manifest["outputs"]
            self.assertEqual(outputs["total"], {"kind": "value", "value": 4400})
            self.assertEqual(outputs["report"], {"kind": "file", "path": "report.json"})
            report_path = plan.working_directory / outputs["report"]["path"]
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(
                report, {"order_count": 4, "total": 4400, "average_order": 1100, "limit": 100},
            )

    def test_get_distinguishes_null_from_missing(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "inputs.json"
            path.write_text('{"inputs":{"empty":{"kind":"value","value":null}}}', encoding="utf-8")
            with patch.dict(os.environ, WORCHESTRA_INPUT_MANIFEST=str(path)):
                self.assertIsNone(sdk.get("empty"))
                with self.assertRaises(KeyError):
                    sdk.get("missing")

    def test_failed_registration_preserves_previous_outputs(self):
        with TemporaryDirectory() as root:
            workspace = create_workspace(Path(root), uuid4())
            path = workspace / "meta" / "outputs.json"
            path.write_text('{"declared":["data","other"],"outputs":{}}', encoding="utf-8")
            with patch.dict(os.environ, WORCHESTRA_OUTPUT_MANIFEST=str(path)):
                sdk.set("data", {"count": 0, "active": False})
                previous = path.read_bytes()
                with self.assertRaises(KeyError):
                    sdk.set("unknown", 1)
                with self.assertRaises(ValueError):
                    sdk.set("data", 2)
                with self.assertRaises(ValueError):
                    sdk.set("other", Path("../outside"))
                self.assertEqual(path.read_bytes(), previous)
