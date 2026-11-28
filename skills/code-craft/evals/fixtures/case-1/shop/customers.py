"""Customer accounts, including deactivated ones."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Customer:
    """A customer account. Deactivated accounts stay listed with active=False."""

    id: str
    name: str
    active: bool


CUSTOMERS: dict[str, Customer] = {
    "c1": Customer("c1", "Ada Lovelace", True),
    "c2": Customer("c2", "Grace Hopper", True),
    "c3": Customer("c3", "Alan Turing", False),
}


def get_customer(customer_id: str) -> Customer:
    """Return the account; deactivated accounts keep active=False. Unknown ids raise KeyError."""
    return CUSTOMERS[customer_id]
