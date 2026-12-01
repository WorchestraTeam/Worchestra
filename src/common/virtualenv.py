from dataclasses import dataclass
from typing import List, Dict
from src.workflow.parse_exception import ParseException

@dataclass
class Virtualenv:
    id: str
    name: str
    requirements: List[str]

    def repr(self, indent=0) -> str:
        result = ""
        result += f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}NAME: {self.name}\n"

        result += f"{' ' * indent}REQUIREMENTS:\n"
        for requirement in self.requirements:
            result += f"{' ' * indent}  - {requirement}\n"

        return result

    def __repr__(self):
        return self.repr()

    @staticmethod
    def from_spec(id: str, spec: Dict):
        name = spec.get("name", id)

        try:
            requirements = spec["requirements"]
        except KeyError:
            raise ParseException(f"At: virtualenvs.{id}.requirements")

        return Virtualenv(id, name, requirements)

