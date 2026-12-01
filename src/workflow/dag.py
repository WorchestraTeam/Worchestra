from dataclasses import dataclass
from src.job.job import Job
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
                job_out_ids = set(map(lambda x: x.id, self.jobs[job_id].outputs))
                next_job_inp_ids = set(map(lambda x: x.id, self.jobs[next_job_id].inputs))
                common = job_out_ids.intersection(next_job_inp_ids)

                for art_id in common:
                    result += f"{job_id} ->{art_id}-> {next_job_id}\n"

        result += f"\n{' -> '.join(self.ordered)}\n"
        return result

    def __repr__(self) -> str:
        return self.repr()


class DAGException(Exception):
    pass
