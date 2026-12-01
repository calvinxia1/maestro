from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, Optional

@dataclass
class Order:
    order_id: str
    customer_id: str
    items: Dict[str, int] = field(default_factory=dict)
    status: str = "pending"
    total: Decimal = Decimal("0.00")

    def add_item(self, item_id: str, quantity: int = 1) -> None:
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero")

        self.items[item_id] = self.items.get(item_id, 0) + quantity

    def remove_item(self, item_id: str, quantity: Optional[int] = None) -> None:
        if item_id not in self.items:
            raise KeyError(f"Item '{item_id}' is not in the order")

        if quantity is None or quantity >= self.items[item_id]:
            del self.items[item_id]
        elif quantity <= 0:
            raise ValueError("Quantity must be greater than zero")
        else:
            self.items[item_id] -= quantity