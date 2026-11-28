"""Order summaries."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Order:
    """A placed order and the customer account it was placed by."""

    order_id: str
    customer_id: str


def order_summary(orders: list[Order]) -> list[tuple[str, str]]:
    """Return (order_id, name) per order, in input order, leaving out deactivated accounts."""
    raise NotImplementedError
