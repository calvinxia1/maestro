from datetime import datetime
import uuid
from dataclasses import dataclass, field


@dataclass
class User:
    first_name: str
    last_name: str
    email: str
    _user_id: uuid.UUID = field(default_factory=uuid.uuid7, init=False)
    _created_at: datetime = field(default_factory=datetime.now, init=False, repr=False)

    def __post_init__(self):
        # Re-run property setters during dataclass initialization so validation is preserved.
        if not isinstance(self.first_name, str) or not self.first_name.strip():
            raise ValueError("First name cannot be empty")
        if not isinstance(self.last_name, str) or not self.last_name.strip():
            raise ValueError("Last name cannot be empty")
        if not isinstance(self.email, str) or not self.email.strip():
            raise ValueError("Email cannot be empty")
