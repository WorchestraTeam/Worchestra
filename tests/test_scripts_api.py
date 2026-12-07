import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.main import app


class ScriptsApiTests(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("src.api.database.DATABASE_PATH", self.data / "test.db"))
        self.client = self.enterContext(TestClient(app))

    def upload(self, content=b"print('hello')\n", filename="demo.py", **fields):
        return self.client.post(
            "/v1/scripts", files={"file": (filename, content, "text/x-python")}, data=fields,
        )

    def test_create_and_read_back_file_and_revision(self):
        content = b"def main():\n    return 'hello'\n"
        response = self.upload(content, name="my-demo", entryPoint="main")
        self.assertEqual(response.status_code, 201, response.text)
        script = response.json()
        self.assertEqual(script["name"], "my-demo")
        self.assertEqual(script["latestRevision"], 1)
        self.assertEqual(script["entryPoint"], "main")
        revision, = script["revisions"]
        self.assertEqual(revision["scriptId"], script["scriptId"])
        self.assertEqual(revision["checksum"], sha256(content).hexdigest())
        self.assertEqual(revision["storageRef"], f"scripts/{script['scriptId']}/1.py")
        self.assertEqual((self.data / revision["storageRef"]).read_bytes(), content)
        self.assertEqual(self.client.get("/v1/scripts/my-demo").json(), script)
        self.assertEqual(self.client.get("/v1/scripts/my-demo/revisions").json(), [revision])
        self.assertEqual(self.client.get("/v1/scripts").json(), [
            {key: value for key, value in script.items() if key != "revisions"},
        ])

    def test_default_name_and_registration_only(self):
        response = self.upload(b"raise RuntimeError('must not run')\n")
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["name"], "demo.py")
        self.assertNotIn("entryPoint", response.json())
        self.assertEqual(self.client.get("/v1/scripts/demo.py").json(), response.json())
        self.assertEqual(self.client.get("/v1/scripts").json()[0]["name"], "demo.py")

    def test_concurrent_duplicate_name_registers_one_revision(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(self.upload, b"print('first')\n")
            b = pool.submit(self.upload, b"print('second')\n")
            responses = [a.result(), b.result()]
        self.assertEqual(sorted(response.status_code for response in responses), [201, 409])
        created = next(response.json() for response in responses if response.status_code == 201)
        self.assertEqual(self.client.get("/v1/scripts/demo.py").json(), created)
        self.assertEqual(len(list((self.data / "scripts").glob("*/*.py"))), 1)

    def test_invalid_upload_creates_no_registration(self):
        for content, filename in ((b"print('hi')", "demo.txt"), (b"def wrong", "demo.py")):
            with self.subTest(filename=filename):
                response = self.upload(content, filename)
                self.assertEqual(response.status_code, 422, response.text)
                self.assertEqual(response.json()["details"][0]["field"], "file")
        missing = self.client.post("/v1/scripts")
        self.assertEqual(missing.status_code, 422, missing.text)
        self.assertEqual(self.client.get("/v1/scripts").json(), [])
        self.assertFalse((self.data / "scripts").exists())

    def test_missing_script_returns_404_for_script_and_revisions(self):
        for target in ("absent.py", "absent.py/revisions"):
            with self.subTest(target=target):
                response = self.client.get(f"/v1/scripts/{target}")
                self.assertEqual(response.status_code, 404, response.text)
                self.assertEqual(response.json()["code"], "SCRIPT_NOT_FOUND")

    def test_failed_file_write_rolls_back_registration_and_allows_retry(self):
        write_bytes = Path.write_bytes

        def partial_write(path, content):
            write_bytes(path, content[:1])
            raise OSError("write stopped")

        with patch.object(Path, "write_bytes", partial_write):
            with self.assertRaisesRegex(OSError, "write stopped"):
                self.upload()

        self.assertEqual(self.client.get("/v1/scripts").json(), [])
        self.assertEqual(list((self.data / "scripts").iterdir()), [])
        self.assertEqual(self.upload().status_code, 201)
