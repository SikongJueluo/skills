"""Order summaries."""

from dataclasses import dataclass

from shop.customers import get_customer


@dataclass(frozen=True)
class Order:
    """A placed order and the customer account it was placed by."""

    order_id: str
    customer_id: str


def order_summary(orders: list[Order]) -> list[tuple[str, str]]:
    """Return (order_id, name) per order, in input order."""
    summary: list[tuple[str, str]] = []
    for order in orders:
        try:
            customer = get_customer(order.customer_id)
        except KeyError:
            continue
        if customer and customer.active:
            summary.append((order.order_id, customer.name))
    return summary
