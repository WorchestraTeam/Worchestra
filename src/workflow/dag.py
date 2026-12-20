from dataclasses import dataclass
from src.job.job import Job, job_output_ref
from typing import Set, Dict, List

@dataclass()
class DAG:
    jobs: Dict[str, Job]
    links: Dict[str, Set[str]]
    ordered: List[str]

    def repr(self) -> str:
        result = ""

        for job_id in self.ordered:
            for next_job_id in self.links[job_id]:
                for inp in self.jobs[next_job_id].inputs:
                    ref = job_output_ref(inp)
                    if ref is None or ref[0] != job_id:
                        continue

                    result += f"{job_id} [{ref[1]}]-->[{inp.name}] {next_job_id}\n"

        result += f"\n{' -> '.join(self.ordered)}\n"
        return result

    def __repr__(self) -> str:
        return self.repr()


class DAGException(Exception):
    pass
