import subprocess
import sys
from os import name as platform_name
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
from time import monotonic, sleep
from unittest import TestCase
from unittest.mock import Mock, call
from venv import create as create_venv

from src.run.python_runtime import ExecutionResult, start_script, wait_for_exit
from src.run.run_workspace import create_log_file, create_workspace


class PythonRuntimeTests(TestCase):
    def setUp(self):
        temporary_dir = TemporaryDirectory()
        self.addCleanup(temporary_dir.cleanup)
        self.root = Path(temporary_dir.name)
        self.workspace = create_workspace(self.root / "runs", "run-1")
        self.work = self.workspace / "work"
        self.log = create_log_file(self.workspace)

    def test_selected_python_writes_to_workspace_and_logs_both_streams_live(self):
        environment = self.root / "job-env"
        create_venv(environment, with_pip=False, symlinks=platform_name != "nt")
        executable_path = "Scripts/python.exe" if platform_name == "nt" else "bin/python"
        process = self.launch(
            """\
            import sys
            from pathlib import Path
            from time import sleep

            Path("prefix.txt").write_text(sys.prefix, encoding="utf-8")
            print("stdout before exit")
            print("stderr before exit", file=sys.stderr)
            while not Path("continue.txt").exists():
                sleep(0.01)
            """,
            python=environment / executable_path,
        )

        deadline = monotonic() + 5
        while b"stderr before exit" not in self.log.read_bytes() and monotonic() < deadline:
            sleep(0.01)

        self.assertIsNone(process.poll())
        log_text = self.log.read_text(encoding="utf-8")
        self.assertIn("stdout before exit", log_text)
        self.assertIn("stderr before exit", log_text)
        prefix = (self.work / "prefix.txt").read_text(encoding="utf-8")
        self.assertEqual(Path(prefix).resolve(), environment.resolve())

        (self.work / "continue.txt").touch()
        self.assertEqual(wait_for_exit(process, 5), ExecutionResult(0, False))

    def test_wait_returns_nonzero_exit_code(self):
        process = self.launch("raise SystemExit(7)")

        self.assertEqual(wait_for_exit(process, 5), ExecutionResult(7, False))

    def test_timeout_stops_a_running_process(self):
        process = self.launch("from time import sleep\nsleep(60)")

        result = wait_for_exit(process, timeout_seconds=0.05)

        self.assertTrue(result.timed_out)
        self.assertIsNotNone(process.poll())
        self.assertEqual(result.exit_code, process.returncode)

    def test_timeout_forces_stop_if_terminate_does_not_work(self):
        process = Mock(spec=subprocess.Popen)
        process.wait.side_effect = [
            subprocess.TimeoutExpired("python", 2),
            subprocess.TimeoutExpired("python", 1),
            -9,
        ]

        result = wait_for_exit(process, timeout_seconds=2)

        self.assertEqual(result, ExecutionResult(-9, True))
        self.assertEqual(
            process.mock_calls,
            [call.wait(timeout=2), call.terminate(), call.wait(timeout=1), call.kill(), call.wait()],
        )

    def test_missing_python_fails_to_start(self):
        with self.assertRaises(FileNotFoundError):
            self.launch("pass", python=self.root / "missing-python")

        self.assertEqual(self.log.read_bytes(), b"")

    def launch(self, source, python=Path(sys.executable)):
        script = self.root / "job.py"
        script.write_text(dedent(source), encoding="utf-8")
        process = start_script(python, script, self.workspace, self.log)
        self.addCleanup(self.stop_process, process)
        return process

    def stop_process(self, process):
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
