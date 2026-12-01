import json
import subprocess
import sys
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src.run import run_job


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEMO_SCRIPT = PROJECT_ROOT / "examples" / "demo_job.py"
DEMO_INPUT = PROJECT_ROOT / "examples" / "sales.csv"


class RunJobTests(TestCase):
    def setUp(self):
        temporary_dir = TemporaryDirectory()
        self.addCleanup(temporary_dir.cleanup)
        self.root = Path(temporary_dir.name)
        self.runs = self.root / "runs"
        self.artifacts = self.root / "artifacts"

    def test_demo_runs_without_optional_flags(self):
        result = self.run_job(DEMO_SCRIPT)

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Process exit code: 0", result.stdout)
        report = self.read_report(self.only_workspace() / "work" / "report.json")
        self.assertEqual(report, {"order_count": 3, "total": 3000, "average_order": 1000})
        self.assertFalse(self.artifacts.exists())

    def test_demo_reads_csv_and_publishes_report(self):
        result = self.run_job(
            DEMO_SCRIPT, "--input", "sales", DEMO_INPUT,
            "--value", "limit", "100", "--output", "report.json",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        workspace = self.only_workspace()
        published = self.artifacts / workspace.name / "report.json"
        self.assertEqual(
            self.read_report(published),
            {"order_count": 4, "total": 4400, "average_order": 1100, "limit": 100},
        )
        self.assertEqual((workspace / "inputs" / "0" / "sales.csv").read_bytes(), DEMO_INPUT.read_bytes())
        log = (workspace / "logs" / "execution.log").read_text(encoding="utf-8")
        self.assertIn("Processed 4 orders. Total: 4400.", log)
        self.assertIn(f"Artifact: {published}", result.stdout)

    def test_demo_uses_provided_csv_with_custom_name(self):
        custom_input = self.root / "custom orders.csv"
        custom_input.write_text("amount\n8\n12\n", encoding="utf-8")

        result = self.run_job(
            DEMO_SCRIPT, "--input", "sales", custom_input, runs_dir=self.root / "custom runs",
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        workspace, = (self.root / "custom runs").iterdir()
        report = self.read_report(workspace / "work" / "report.json")
        self.assertEqual(report, {"order_count": 2, "total": 20, "average_order": 10})

    def test_missing_script_is_reported_before_workspace_creation(self):
        result = self.run_job("missing.py")

        self.assertEqual(result.returncode, 1)
        self.assertIn("missing.py", result.stderr)
        self.assertFalse(self.runs.exists())

    def test_missing_input_is_reported_before_script_execution(self):
        result = self.run_job(DEMO_SCRIPT, "--input", "sales", "missing.csv")

        self.assertEqual(result.returncode, 1)
        self.assertIn("missing.csv", result.stderr)
        self.assertEqual(list((self.only_workspace() / "work").iterdir()), [])

    def test_manifest_write_failure_prevents_script_start(self):
        argv = ["run_job", str(DEMO_SCRIPT), "--runs-dir", str(self.runs)]
        stderr = StringIO()
        with (
            patch.object(sys, "argv", argv),
            patch.object(sys, "stderr", stderr),
            patch.object(Path, "replace", side_effect=OSError("cannot write manifest")) as replace,
            patch.object(run_job, "start_execution") as start_execution,
        ):
            result = run_job.main()

        self.assertEqual(result, 1)
        self.assertIn("cannot write manifest", stderr.getvalue())
        replace.assert_called_once_with(self.only_workspace().resolve() / "meta" / "inputs.json")
        start_execution.assert_not_called()

    def test_nonzero_script_exit_keeps_log_and_skips_publication(self):
        script = self.root / "fail.py"
        script.write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "Path('report.json').write_text('{}')\n"
            "print('script failed', file=sys.stderr)\n"
            "raise SystemExit(7)\n",
            encoding="utf-8",
        )

        result = self.run_job(script, "--output", "report.json")

        self.assertEqual(result.returncode, 1)
        self.assertIn("Process exit code: 7", result.stdout)
        log = (self.only_workspace() / "logs" / "execution.log").read_text(encoding="utf-8")
        self.assertIn("script failed", log)
        self.assertFalse(self.artifacts.exists())

    def test_missing_required_output_fails_after_successful_script_exit(self):
        result = self.run_job(DEMO_SCRIPT, "--output", "missing.json")

        self.assertEqual(result.returncode, 1)
        self.assertIn("Process exit code: 0", result.stdout)
        self.assertIn("Required output file not found", result.stderr)
        self.assertIn("missing.json", result.stderr)
        self.assertFalse(self.artifacts.exists())

    def run_job(self, script, *args, runs_dir=None):
        return subprocess.run(
            [
                sys.executable, "-B", "-m", "src.run.run_job", str(script),
                "--runs-dir", str(self.runs if runs_dir is None else runs_dir),
                *map(str, args),
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def only_workspace(self):
        workspace, = self.runs.iterdir()
        return workspace

    def read_report(self, path):
        return json.loads(path.read_text(encoding="utf-8"))
