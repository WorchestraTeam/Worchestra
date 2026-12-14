import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.main import app
from src.api.workflow_dag import build_dependency_graph


class WorkflowDagApiTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch("src.api.database.DATABASE_PATH", directory / "dag.db"))
        self.client = self.enterContext(TestClient(app))

    def create(self, text: str) -> str:
        response = self.client.post("/v1/workflows", json={"yaml": text})
        self.assertEqual(response.status_code, 201, response.text)
        return f"/v1/workflows/{response.json()['id']}"

    def test_kolya_example_and_new_revision(self):
        example = Path(__file__).resolve().parents[1] / "examples/basic_workflow.yaml"
        original = example.read_text(encoding="utf-8")
        path = self.create(original)
        self.assertEqual(self.client.get(path).json()["yaml"], original)
        self.assertEqual(self.client.get(path + "/dag").status_code, 404)

        first = self.client.post(path + "/dag")
        self.assertEqual(first.status_code, 200, first.text)
        graph = first.json()
        self.assertEqual(graph["workflowRevision"], 1)
        self.assertEqual({n["jobId"] for n in graph["nodes"]}, {"setup", "gui", "build", "finalize"})
        self.assertEqual({(e["producerId"], e["consumerId"], e["outputName"]) for e in graph["edges"]}, {
            ("setup", "build", "cwd"), ("setup", "gui", "exec_flags"),
            ("gui", "finalize", "exe"), ("build", "finalize", "lib"),
        })
        self.assertEqual(self.client.get(path + "/dag").json(), graph)
        self.assertEqual(self.client.get(path).json()["dagStatus"], "valid")

        edited = original.replace("job.output: build.lib", "job.output: setup.cwd", 1)
        response = self.client.put(path, json={"yaml": edited})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["dagStatus"], "notBuilt")
        self.assertEqual(self.client.get(path + "/dag").status_code, 404)

        second = self.client.post(path + "/dag")
        self.assertEqual(second.status_code, 200, second.text)
        revised = second.json()
        self.assertEqual(revised["workflowRevision"], 2)
        self.assertIn({"producerId": "setup", "consumerId": "finalize", "outputName": "cwd"}, revised["edges"])
        self.assertNotIn({"producerId": "build", "consumerId": "finalize", "outputName": "lib"}, revised["edges"])
        self.assertEqual(self.client.get(path + "/dag").json(), revised)

    def test_existing_list_format_and_independent_job(self):
        path = self.create("""\
name: list-example
jobs:
  - id: independent
    scriptName: test.py
  - id: produce
    scriptName: test.py
    outputs:
      - name: data
  - id: consume
    scriptName: test.py
    inputs:
      - name: input
        sourceKind: jobOutput
        sourceRef: produce/data
""")
        response = self.client.post(path + "/dag")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual({n["jobId"] for n in response.json()["nodes"]}, {"independent", "produce", "consume"})
        self.assertEqual(response.json()["edges"], [
            {"producerId": "produce", "consumerId": "consume", "outputName": "data"},
        ])

    def test_validation_errors_are_saved_for_the_current_revision(self):
        for expected, reference in (("missingProducer", "absent.data"), ("cycle", "example.data")):
            with self.subTest(expected=expected):
                path = self.create(f"""\
name: {expected}
jobs:
  example:
    src: test.py
    inputs:
      first:
        type: file
        job.output: {reference}
    outputs:
      data:
        type: file
""")
                response = self.client.post(path + "/dag")
                self.assertEqual(response.status_code, 422, response.text)
                self.assertFalse(response.json()["valid"])
                self.assertEqual(response.json()["errors"][0]["kind"], expected)
                self.assertEqual(self.client.get(path + "/dag").json(), response.json())
                self.assertEqual(self.client.get(path).json()["dagStatus"], "invalid")

    def test_graph_built_for_a_concurrently_replaced_revision_is_rejected(self):
        path = self.create("name: concurrent\njobs: []\n")

        def update_during_build(row, definition):
            updated = self.client.put(path, json={"yaml": "name: concurrent\njobs: []\n# changed\n"})
            self.assertEqual(updated.status_code, 200, updated.text)
            return build_dependency_graph(row, definition)

        with patch("src.api.workflows.build_dependency_graph", side_effect=update_during_build):
            response = self.client.post(path + "/dag")
        self.assertEqual(response.status_code, 409, response.text)
        self.assertEqual(self.client.get(path).json()["revision"], 2)
        self.assertEqual(self.client.get(path).json()["dagStatus"], "notBuilt")
        self.assertEqual(self.client.get(path + "/dag").status_code, 404)
