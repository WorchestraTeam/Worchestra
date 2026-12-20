from src.workflow.dag import DAG, DAGException
from src.job.job import job_output_ref
from src.common.generated.models import ArtifactType, WorkflowDefinition
from typing import Dict, Set, Tuple
import networkx as nx
from pydantic import MISSING


class DAGBuilder(DAG):
    workflow: WorkflowDefinition

    def __init__(self, workflow: WorkflowDefinition):
        self.workflow = workflow

    def build(self):
        # Building
        jobs = [] if self.workflow.jobs is MISSING else self.workflow.jobs
        self.jobs = {job.id: job for job in jobs}
        self.links: Dict[str, Set[str]] = {}

        # wants[job output] = Set[job ids, that require this output with required type]
        wants: Dict[Tuple[str, str], Set[Tuple[str, ArtifactType, str]]] = {}

        for job in jobs:
            for inp in [] if job.inputs is MISSING else job.inputs:
                ref = job_output_ref(inp)
                if ref is None:
                    continue

                inp_type = ArtifactType.file if inp.type is MISSING else inp.type
                wants[ref] = wants.get(ref, set())
                wants[ref].add((job.id, inp_type, inp.name))

        found: Set[Tuple[str, str]] = set()
        for job in jobs:
            self.links[job.id] = set()

            for out in [] if job.outputs is MISSING else job.outputs:
                src = (job.id, out.name)
                found.add(src)
                out_type = ArtifactType.file if out.type is MISSING else out.type

                for want_job_id, inp_type, inp_id in wants.get(src, set()):
                    if inp_type != out_type:
                        raise DAGException(f"Type mismatch at {want_job_id}.inputs.{inp_id}.type "
                                           f"and {job.id}.outputs.{out.name}.type: {inp_type} vs {out_type}")

                    self.links[job.id].add(want_job_id)

        # Validation
        missed = set(wants.keys()).difference(found)
        for art in missed:
            for job in jobs:
                for inp in [] if job.inputs is MISSING else job.inputs:
                    if job_output_ref(inp) != art:
                        continue

                    if inp.required:
                        raise DAGException(f"Could not find artifact: {art[0]}.{art[1]}")

        graph = nx.DiGraph(self.links)
        if not nx.is_directed_acyclic_graph(graph):
            raise DAGException("Resulting graph is not a DAG")

        # Ordering
        self.ordered = list(nx.topological_sort(graph))

    def get(self):
        return DAG(self.jobs, self.links, self.ordered)


