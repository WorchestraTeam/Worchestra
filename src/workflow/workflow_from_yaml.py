from typing import Dict, Set

from yaml import safe_load

from src.workflow.workflow import Workflow
from src.workflow.workflow_loader import WorkflowLoader
from src.workflow.parse_exception import ParseException
from src.job.job import Job
from src.common.virtualenv import Virtualenv


class WorkflowFromYaml(WorkflowLoader, Workflow):
    file_name: str
    raw: Dict

    def __init__(self, file_name: str):
        self.file_name = file_name

    def load(self):
        self._load_raw()

        try:
            self.name = self.raw["name"]
        except KeyError:
            raise ParseException(f"Incorrect YAML format in file: {self.file_name}. At: name")

        self.description = self.raw.get("description", "")
        self._load_env()
        self._load_virtualenvs()

        try:
            self._load_jobs()
        except ParseException as e:
            raise ParseException(f"Incorrect YAML format in file: {self.file_name}. {e}")
        except KeyError:
            raise ParseException(f"Incorrect YAML format in file: {self.file_name}. At: jobs")

    def get(self):
        return Workflow(self.name, self.description, self.env, self.virtualenvs, self.jobs)

    def _load_env(self):
        env = self.raw.get("env", {})
        self.env = []
        
        for name, value in env.items():
            self.env.append(f"{name}={value}")

    def _load_virtualenvs(self):
        virtualenvs = self.raw.get("virtualenvs", {})
        self.virtualenvs = []

        for id, spec in virtualenvs.items():
            self.virtualenvs.append(Virtualenv.from_spec(id, spec))

    def _load_jobs(self):
        jobs = self.raw["jobs"]
        self.jobs = []

        for name, value in jobs.items():
            self.jobs.append(Job.from_spec(name, value))

    def _load_raw(self):
        with open(self.file_name, "r", encoding="utf-8") as f:
            self.raw = safe_load(f)

