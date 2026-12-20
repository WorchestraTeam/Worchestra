from src.workflow.dag import DAG, DAGException
from src.workflow.workflow import Workflow
from src.common.input import InputSrc
from src.common.generated.models import ArtifactType
from typing import Dict, Set, Tuple
import networkx as nx


class DAGBuilder(DAG):
    workflow: Workflow

    def __init__(self, workflow: Workflow):
        self.workflow = workflow

    def build(self):
        # Building
        self.jobs = {
            job.id: job
            for job in self.workflow.jobs
        }
        self.links: Dict[str, Set[str]] = {}

        # wants[job output] = Set[job ids, that require this output with required type]
        wants: Dict[InputSrc.JobOutput, Set[Tuple[str, ArtifactType, str]]] = {}

        for job in self.workflow.jobs:
            for inp in job.inputs:
                if not isinstance(inp.src, InputSrc.JobOutput):
                    continue

                wants[inp.src] = wants.get(inp.src, set())
                wants[inp.src].add((job.id, inp.type_, inp.id))

        found: Set[InputSrc.JobOutput] = set()
        for job in self.workflow.jobs:
            self.links[job.id] = set()

            for out in job.outputs:
                src = InputSrc.JobOutput(f"{job.id}.{out.id}")
                found.add(src)

                for want_job_id, inp_type, inp_id in wants.get(src, set()):
                    if inp_type != out.type_:
                        raise DAGException(f"Type mismatch at {want_job_id}.inputs.{inp_id}.type "
                                           f"and {job.id}.outputs.{out.id}.type: {inp_type} vs {out.type_}")

                    self.links[job.id].add(want_job_id)

        # Validation
        missed = set(wants.keys()).difference(found)
        for art in missed:
            for job in self.workflow.jobs:
                for inp in job.inputs:
                    if inp.src != art:
                        continue

                    if inp.required:
                        raise DAGException(f"Could not find artifact: {art}")

        graph = nx.DiGraph(self.links)
        if not nx.is_directed_acyclic_graph(graph):
            raise DAGException("Resulting graph is not a DAG")

        # Ordering
        self.ordered = list(nx.topological_sort(graph))

    def get(self):
        return DAG(self.jobs, self.links, self.ordered)


