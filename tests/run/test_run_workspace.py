from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from src.run.run_workspace import (
    copy_input_file,
    copy_script_to_workspace,
    create_log_file,
    create_workspace,
)


class RunWorkspaceTests(TestCase):
    def setUp(self):
        temporary_dir = TemporaryDirectory()
        self.addCleanup(temporary_dir.cleanup)
        self.root = Path(temporary_dir.name)
        self.runs_dir = self.root / "runs"
        self.workspace = create_workspace(self.runs_dir, "run-1")

    def test_workspace_has_separate_directories_for_each_attempt(self):
        second_workspace = create_workspace(self.runs_dir, "run-2")
        for workspace in (self.workspace, second_workspace):
            self.assertEqual(
                {path.name for path in workspace.iterdir() if path.is_dir()},
                {"inputs", "meta", "work", "logs"},
            )

        first_result = self.workspace / "work" / "result.txt"
        second_result = second_workspace / "work" / "result.txt"
        first_result.write_text("first", encoding="utf-8")
        second_result.write_text("second", encoding="utf-8")

        self.assertEqual(first_result.read_text(encoding="utf-8"), "first")
        self.assertEqual(second_result.read_text(encoding="utf-8"), "second")

    def test_existing_workspace_is_preserved(self):
        result = self.workspace / "work" / "result.txt"
        result.write_bytes(b"existing result")

        with self.assertRaises(FileExistsError):
            create_workspace(self.runs_dir, "run-1")

        self.assertEqual(result.read_bytes(), b"existing result")

    def test_log_starts_empty_and_cannot_be_replaced(self):
        log = create_log_file(self.workspace)

        self.assertEqual(log, self.workspace / "logs" / "execution.log")
        self.assertEqual(log.read_bytes(), b"")
        log.write_bytes(b"existing output\n")

        with self.assertRaises(FileExistsError):
            create_log_file(self.workspace)

        self.assertEqual(log.read_bytes(), b"existing output\n")

    def test_copy_input_keeps_its_own_contents(self):
        source = self.root / "sales data.csv"
        source.write_bytes(b"amount\n67\n")

        copied = copy_input_file(source, self.workspace)
        source.write_bytes(b"amount\n99\n")

        self.assertEqual(copied, self.workspace / "inputs" / source.name)
        self.assertEqual(copied.read_bytes(), b"amount\n67\n")

    def test_missing_input_leaves_no_copy(self):
        with self.assertRaises(FileNotFoundError):
            copy_input_file(self.root / "missing.csv", self.workspace)

        self.assertEqual(list((self.workspace / "inputs").iterdir()), [])

    def test_script_copy_is_verified_and_preserved(self):
        source = self.root / "job.py"
        original = b"print('original')\n"
        source.write_bytes(original)

        copied = copy_script_to_workspace(source, self.workspace, sha256(original).hexdigest())
        source.write_bytes(b"print('changed')\n")

        self.assertEqual(copied, self.workspace / "meta" / "script" / source.name)
        with self.assertRaises(OSError):
            copy_script_to_workspace(source, self.workspace, sha256(source.read_bytes()).hexdigest())
        self.assertEqual(copied.read_bytes(), original)

    def test_checksum_mismatch_leaves_no_script_copy(self):
        source = self.root / "job.py"
        source.write_bytes(b"print('job')\n")

        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            copy_script_to_workspace(source, self.workspace, "0" * 64)

        self.assertEqual(list((self.workspace / "meta").iterdir()), [])
