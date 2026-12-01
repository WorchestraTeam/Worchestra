from dataclasses import dataclass
from typing import List
from src.common.virtualenv import Virtualenv
from src.job.job import Job

@dataclass
class Workflow:
    name: str
    desciption: str
    env: List[str]
    virtualenvs: List[Virtualenv]
    jobs: List[Job]

    def repr(self, indent=0) -> str:
        result = ""
        result += f"{' ' * indent}NAME: {self.name}\n"
        result += f"{' ' * indent}DESCRIPTION: {self.desciption}\n"

        result += f"{' ' * indent}ENV_VARS:\n"
        for var in self.env:
            result += f"{' ' * indent}  {var}\n"

        result += f"{' ' * indent}VENVS:\n"
        for venv in self.virtualenvs:
            result += venv.repr(indent=indent+2)

        result += f"{' ' * indent}JOBS:\n"
        for job in self.jobs:
            result += job.repr(indent=indent+2)

        return result

    def __repr__(self):
        return self.repr()
