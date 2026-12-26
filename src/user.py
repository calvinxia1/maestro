from dataclasses import dataclass, field
from datetime import datetime, timezone

from entity import Entity
from event import _require_aware


@dataclass(eq=False)
class User(Entity):
    first_name: str
    last_name: str
    email: str  # stored lowercase, so the same address can't register twice
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc), repr=False
    )

    def __post_init__(self) -> None:
        self.first_name = self.first_name.strip()
        self.last_name = self.last_name.strip()
        self.email = self.email.strip().lower()

        if not self.first_name:
            raise ValueError("First name cannot be empty")
        if not self.last_name:
            raise ValueError("Last name cannot be empty")
        if not self.email:
            raise ValueError("Email cannot be empty")
        _require_aware(self.created_at, "created_at")
