"""Customer accounts, including deactivated ones."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Customer:
    """A customer account."""

    id: str
    name: str


CUSTOMERS: dict[str, Customer | None] = {
    "c1": Customer("c1", "Ada Lovelace"),
    "c2": Customer("c2", "Grace Hopper"),
    "c3": None,
}


def get_customer(customer_id: str) -> Customer | None:
    """Return the account, or None when deactivated. Unknown ids raise KeyError."""
    return CUSTOMERS[customer_id]
