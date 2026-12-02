from src.workflow.dag import DAG, DAGException
from src.workflow.workflow import Workflow
from typing import Dict, Set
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
        self.links = {}
        wants: Dict[str, Set[str]] = {}

        for job in self.workflow.jobs:
            for inp in job.inputs:
                wants[inp.id] = wants.get(inp.id, set())
                wants[inp.id].add(job.id)

        for job in self.workflow.jobs:
            self.links[job.id] = set().union(*(wants.get(out.id, set()) for out in job.outputs))

        # Validation
        graph = nx.DiGraph(self.links)
        if not nx.is_directed_acyclic_graph(graph):
            raise DAGException("Resulting graph is not a DAG")

        # Ordering
        self.ordered = list(nx.topological_sort(graph))

    def get(self):
        return DAG(self.jobs, self.links, self.ordered)


