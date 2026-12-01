from dataclasses import dataclass
from typing import Dict

@dataclass
class Artifact:
    id: str
    name: str
    needed: bool

    def repr(self, indent=0) -> str:
        result = ""
        result += f"{' ' * indent}ID: {self.id}\n"
        indent += 2
        result += f"{' ' * indent}NAME: {self.name}\n"
        result += f"{' ' * indent}NEEDED: {self.needed}\n"
        return result

    def __repr__(self):
        return self.repr()

    @staticmethod
    def from_spec(id: str, spec: Dict):
        if spec is None:
            return Artifact(id, id, True)

        name = spec.get("name", id)
        needed = spec.get("needed", True)

        return Artifact(id, name, needed)
