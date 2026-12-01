from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from src.run.log_collector import read_available


class LogCollectorTests(TestCase):
    def setUp(self):
        temporary_dir = TemporaryDirectory()
        self.addCleanup(temporary_dir.cleanup)
        self.log = Path(temporary_dir.name) / "execution.log"

    def test_resume_reading_at_the_returned_offset(self):
        self.log.write_bytes(b"first\n")
        first, offset = read_available(self.log)
        self.assertEqual((first, offset), (b"first\n", 6))
        self.assertEqual(read_available(self.log, offset), (b"", offset))

        with self.log.open("ab") as log:
            log.write(b"second\n")

        self.assertEqual(read_available(self.log, offset), (b"second\n", 13))

    def test_chunk_boundary_preserves_multibyte_text(self):
        chunk_size = 64 * 1024
        contents = b"x" * (chunk_size - 1) + "я\n".encode("utf-8")
        self.log.write_bytes(contents)

        first, offset = read_available(self.log)
        self.assertEqual(offset, chunk_size)
        second, offset = read_available(self.log, offset)

        self.assertEqual(first + second, contents)
        self.assertEqual(read_available(self.log, offset), (b"", len(contents)))

    def test_empty_and_missing_logs_are_distinct(self):
        with self.assertRaises(FileNotFoundError):
            read_available(self.log)

        self.log.touch()
        self.assertEqual(read_available(self.log), (b"", 0))
