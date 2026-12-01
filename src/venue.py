import uuid
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class Venue:
    name: str
    address_line1: str
    city: str
    region: str
    postal_code: str
    country_code: str
    timezone: str
    address_line2: str
    latitude: float 
    longitude: float
    id: uuid.UUID = field(default_factory=uuid.uuid7)

    def __post_init__(self) -> None:
        for attr in ("name", "address_line1", "city", "region", "postal_code"):
            if not getattr(self, attr).strip():
                raise ValueError(f"{attr} cannot be empty")

        code = self.country_code
        if len(code) != 2 or not code.isalpha() or not code.isupper():
            raise ValueError("country_code must be two uppercase letters, e.g. 'US'")

        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"Unknown timezone: {self.timezone}")

        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if self.latitude is not None:
            if not -90 <= self.latitude <= 90:
                raise ValueError("latitude must be between -90 and 90")
            if not -180 <= self.longitude <= 180:
                raise ValueError("longitude must be between -180 and 180")

    @property
    def tzinfo(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)