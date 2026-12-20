from typing import Dict

from yaml import safe_load

from src.common.generated.models import WorkflowDefinition
from src.workflow.workflow_loader import WorkflowLoader
from src.workflow.parse_exception import ParseException
from src.job.job import from_spec
from src.common.virtualenv import Virtualenv


class WorkflowFromYaml(WorkflowLoader):
    file_name: str
    raw: Dict
    workflow: WorkflowDefinition

    def __init__(self, file_name: str):
        self.file_name = file_name

    def load(self):
        self._load_raw()

        if "name" not in self.raw:
            raise ParseException(f"Incorrect YAML format in file: {self.file_name}. At: name")

        self._load_virtualenvs()

        try:
            self._load_jobs()
            self.workflow = WorkflowDefinition.model_validate({
                **self.raw, "virtualenvs": self.virtualenvs, "jobs": self.jobs,
            })
        except (ParseException, ValueError, TypeError) as e:
            raise ParseException(f"Incorrect YAML format in file: {self.file_name}. {e}")
        except KeyError:
            raise ParseException(f"Incorrect YAML format in file: {self.file_name}. At: jobs")

    def get(self) -> WorkflowDefinition:
        return self.workflow

    def _load_virtualenvs(self):
        virtualenvs = self.raw.get("virtualenvs", {})
        self.virtualenvs = []

        for id, spec in virtualenvs.items():
            self.virtualenvs.append(Virtualenv.from_spec(id, spec))

    def _load_jobs(self):
        jobs = self.raw["jobs"]
        self.jobs = []

        if isinstance(jobs, dict):
            for name, value in jobs.items():
                self.jobs.append(from_spec(name, value))
        elif isinstance(jobs, list):
            for job in jobs:
                self.jobs.append(from_spec(job["id"], job))
        else:
            raise ParseException("At: jobs")

    def _load_raw(self):
        with open(self.file_name, "r", encoding="utf-8") as f:
            self.raw = safe_load(f)

