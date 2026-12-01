from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from src.run.artifacts import publish_output_file
from src.run.run_workspace import create_workspace


class ArtifactTests(TestCase):
    def setUp(self):
        temporary_dir = TemporaryDirectory()
        self.addCleanup(temporary_dir.cleanup)
        self.root = Path(temporary_dir.name)
        self.workspace = create_workspace(self.root / "runs", "run-1")
        self.artifacts = self.root / "artifacts"
        self.output = self.workspace / "work" / "report.json"

    def test_published_file_survives_removal_of_working_copy(self):
        self.output.write_bytes(b'{"total": 67}')

        published = self.publish_report()
        self.output.unlink()

        self.assertEqual(published, self.artifacts / "run-1" / self.output.name)
        self.assertEqual(published.read_bytes(), b'{"total": 67}')

    def test_existing_artifact_is_preserved(self):
        self.output.write_bytes(b"first version")
        published = self.publish_report()
        self.output.write_bytes(b"second version")

        with self.assertRaises(OSError):
            self.publish_report()

        self.assertEqual(published.read_bytes(), b"first version")

    def test_required_output_must_be_a_file(self):
        with self.assertRaisesRegex(FileNotFoundError, "Required output file not found"):
            self.publish_report()

        self.output.mkdir()
        with self.assertRaises(FileNotFoundError):
            self.publish_report()

        self.assertFalse(self.artifacts.exists())

    def test_output_name_must_be_a_plain_filename(self):
        for name in ("", ".", "..", "../report.json", "nested/report.json", str(self.output)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                publish_output_file(self.workspace, name, self.artifacts)

        self.assertFalse(self.artifacts.exists())

    def test_output_symlink_is_rejected(self):
        external_file = self.root / "external.json"
        external_file.write_bytes(b"{}")
        try:
            self.output.symlink_to(external_file)
        except (NotImplementedError, OSError) as error:
            self.skipTest(f"Cannot create a symlink: {error}")

        with self.assertRaisesRegex(ValueError, "regular file"):
            self.publish_report()

        self.assertFalse(self.artifacts.exists())

    def test_failed_copy_leaves_no_published_or_temporary_files(self):
        self.output.write_bytes(b"{}")

        def fail_after_partial_write(source, destination):
            destination.write_bytes(b"partial")
            raise OSError("copy failed")

        with patch("src.run.artifacts.copyfile", side_effect=fail_after_partial_write):
            with self.assertRaisesRegex(OSError, "copy failed"):
                self.publish_report()

        self.assertEqual(list(self.artifacts.iterdir()), [])

    def publish_report(self):
        return publish_output_file(self.workspace, self.output.name, self.artifacts)
