from dataclasses import dataclass
from src.job.job import Job
from src.common.input import InputSrc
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
                    if not isinstance(inp.src, InputSrc.JobOutput) or inp.src.job_id != job_id:
                        continue
                    
                    result += f"{job_id} [{inp.src.output}]-->[{inp.id}] {next_job_id}\n"

        result += f"\n{' -> '.join(self.ordered)}\n"
        return result

    def __repr__(self) -> str:
        return self.repr()


class DAGException(Exception):
    pass
