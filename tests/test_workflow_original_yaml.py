import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.main import app


class WorkflowOriginalYamlTests(unittest.TestCase):
    def test_details_preserve_original_yaml_of_each_saved_revision(self):
        original = '# описание\r\nname: "demo"\r\njobs: [ ]  # keep this comment\r\n'
        changed = "# edited\nname: 'new demo'\njobs: []\n\n"

        with tempfile.TemporaryDirectory() as directory:
            with (
                patch("src.api.database.DATABASE_PATH", Path(directory) / "test.db"),
                TestClient(app) as client,
            ):
                created = client.post("/v1/workflows", json={"yaml": original})
                self.assertEqual(created.status_code, 201, created.text)
                path = f"/v1/workflows/{created.json()['id']}"

                details = client.get(path)
                self.assertEqual(details.status_code, 200, details.text)
                self.assertEqual(details.json(), {**created.json(), "yaml": original})

                updated = client.put(path, json={"yaml": changed})
                self.assertEqual(updated.status_code, 200, updated.text)
                self.assertEqual(client.get(path).json(), {**updated.json(), "yaml": changed})
                self.assertEqual(client.get("/v1/workflows").json(), [updated.json()])

    def test_openapi_declares_yaml_on_workflow_details_response(self):
        spec = app.openapi()
        get_details = spec["paths"]["/v1/workflows/{workflowId}"]["get"]
        response_schema = get_details["responses"]["200"]["content"]["application/json"]["schema"]
        self.assertEqual(response_schema["$ref"], "#/components/schemas/WorkflowDetails")
        details = spec["components"]["schemas"]["WorkflowDetails"]
        self.assertEqual(details["properties"]["yaml"]["type"], "string")
        self.assertIn("yaml", details["required"])
