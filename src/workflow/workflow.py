from pydantic import MISSING

from src.common.generated.models import WorkflowDefinition
from src.common.virtualenv import Virtualenv
from src.job.job import job_repr


def workflow_repr(workflow: WorkflowDefinition, indent=0) -> str:
    result = f"{' ' * indent}NAME: {'' if workflow.name is MISSING else workflow.name}\n"
    result += f"{' ' * indent}DESCRIPTION: {'' if workflow.description is MISSING else workflow.description}\n"

    result += f"{' ' * indent}ENV_VARS:\n"
    if workflow.env is not MISSING:
        for name, value in workflow.env.items():
            result += f"{' ' * indent}  {name}={value}\n"

    result += f"{' ' * indent}VENVS:\n"
    virtualenvs = getattr(workflow, "virtualenvs", [])
    if isinstance(virtualenvs, dict):
        virtualenvs = [Virtualenv.from_spec(name, spec) for name, spec in virtualenvs.items()]
    for venv in virtualenvs:
        result += venv.repr(indent=indent+2)

    result += f"{' ' * indent}JOBS:\n"
    for job in [] if workflow.jobs is MISSING else workflow.jobs:
        result += job_repr(job, indent=indent+2)

    return result
