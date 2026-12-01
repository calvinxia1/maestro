

from dataclasses import dataclass,field
import uuid

@dataclass(eq=False)
class Entity:
    id: uuid.UUID = field(default_factory=uuid.uuid7, kw_only=True)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Entity):
            return NotImplemented
        return type(self) is type(other) and self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)
