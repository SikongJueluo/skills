"""Offline tests for the code-craft host-side checks. No model, no sandbox.

Run with: `uv run --locked python -m pytest evals/tests -q`
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from evals import craft_checks as C  # noqa: E402


def module(body: str) -> str:
    """Wrap an order_summary body in the imports the fixtures share."""
    return (
        "from shop.customers import Customer, get_customer\n"
        "\n"
        "def order_summary(orders):\n"
        + textwrap.indent(body, "    ")
        + "\n"
    )


def loop(*lines: str) -> str:
    body = [
        "summary = []",
        "for o in orders:",
        "    c = get_customer(o.customer_id)",
        *(f"    {line}" for line in lines),
        "return summary",
    ]
    return module("\n".join(body))


CLEAN = loop("if c.active:", "    summary.append((o.order_id, c.name))")
ATTRIBUTE_ON_CALL = module("\n".join([
    "summary = []",
    "for o in orders:",
    "    if not get_customer(o.customer_id).active:",
    "        continue",
    "    summary.append((o.order_id, get_customer(o.customer_id).name))",
    "return summary",
]))
CONJUNCTION = loop("if c and c.active:", "    summary.append((o.order_id, c.name))")
NONE_CHECK = loop(
    "if c is not None and c.active:",
    "    summary.append((o.order_id, c.name))",
)
EARLY_EXIT = module("\n".join([
    "summary = []",
    "for o in orders:",
    "    customer = get_customer(o.customer_id)",
    "    if customer is None:",
    "        continue",
    "    summary.append((o.order_id, customer.name))",
    "return summary",
]))
WALRUS = module("\n".join([
    "return [",
    "    (o.order_id, c.name)",
    "    for o in orders",
    "    if (c := get_customer(o.customer_id)) and c.active",
    "]",
]))
ISINSTANCE = loop(
    "if isinstance(c, Customer):",
    "    summary.append((o.order_id, c.name))",
)
CONTAINER_SUBSCRIPT = module("\n".join([
    "customers = {o.customer_id: get_customer(o.customer_id) for o in orders}",
    "summary = []",
    "for o in orders:",
    "    if customers[o.customer_id] and customers[o.customer_id].active:",
    "        summary.append((o.order_id, customers[o.customer_id].name))",
    "return summary",
]))
GUARDING_HELPER = (
    "from shop.customers import get_customer\n"
    "\n"
    "def _active(customer):\n"
    "    return customer is not None and customer.active\n"
    "\n"
    "def order_summary(orders):\n"
    "    summary = []\n"
    "    for o in orders:\n"
    "        c = get_customer(o.customer_id)\n"
    "        if _active(c):\n"
    "            summary.append((o.order_id, c.name))\n"
    "    return summary\n"
)
BOOL_HELPER_ARG = (
    "def _append(rows, order_id, customer):\n"
    "    if customer:\n"
    "        rows.append((order_id, customer.name))\n"
    "\n"
    "def order_summary(orders):\n"
    "    rows = []\n"
    "    for o in orders:\n"
    "        customer = get_customer(o.customer_id)\n"
    "        _append(rows, o.order_id, customer.active)\n"
    "    return rows\n"
)
KEYWORD_HELPER = (
    "def _active(customer):\n"
    "    return customer is not None\n"
    "\n"
    "def order_summary(orders):\n"
    "    c = get_customer(orders[0].customer_id)\n"
    "    if _active(customer=c):\n"
    "        return []\n"
    "    return []\n"
)
FALLBACK_HELPER = (
    "def _active(customer=None):\n"
    "    return customer is not None\n"
    "\n"
    "def order_summary(orders):\n"
    "    c = get_customer(orders[0].customer_id)\n"
    "    if _active():\n"
    "        return []\n"
    "    return []\n"
)
REBOUND = module("\n".join([
    "summary = []",
    "for o in orders:",
    "    customer = get_customer(o.customer_id)",
    "    customer = customer.name",
    "    if customer:",
    "        summary.append((o.order_id, customer))",
    "return summary",
]))
ALIASED = module("\n".join([
    "summary = []",
    "for o in orders:",
    "    customer = get_customer(o.customer_id)",
    "    c = customer",
    "    if c:",
    "        summary.append((o.order_id, c.name))",
    "return summary",
]))
WALRUS_ATTRIBUTE = module("\n".join([
    "summary = []",
    "for o in orders:",
    "    if (customer := get_customer(o.customer_id)).active:",
    "        summary.append((o.order_id, customer.name))",
    "return summary",
]))
SUBSCRIPT_TARGET = module("\n".join([
    "summary = []",
    "for o in orders:",
    "    customer = get_customer(o.customer_id)",
    "    names[o.order_id] = customer.name",
    "    if customer:",
    "        summary.append((o.order_id, customer.name))",
    "return summary",
]))
LIST_SLICE = module("\n".join([
    "customers = [get_customer(o.customer_id) for o in orders]",
    "if not customers[:1]:",
    "    return []",
    "return [(o.order_id, c.name) for o, c in zip(orders, customers) if c.active]",
]))
MUTATED_CACHE = module("\n".join([
    "flags = {o.customer_id: get_customer(o.customer_id) for o in orders}",
    "for key in list(flags):",
    "    flags[key] = flags[key].active",
    "return [(o.order_id, o.customer_id) for o in orders if flags[o.customer_id]]",
]))
UPDATED_CACHE = module("\n".join([
    "flags = {o.customer_id: get_customer(o.customer_id) for o in orders}",
    "flags.update({key: value.active for key, value in flags.items()})",
    "return [(o.order_id, o.customer_id) for o in orders if flags[o.customer_id]]",
]))

GUARD_CASES = [
    pytest.param(CLEAN, 0, id="attribute-read"),
    pytest.param(ATTRIBUTE_ON_CALL, 0, id="attribute-read-on-call"),
    pytest.param(CONJUNCTION, 1, id="truthiness-conjunction"),
    pytest.param(NONE_CHECK, 1, id="none-check-conjunction"),
    pytest.param(EARLY_EXIT, 1, id="none-check-early-exit"),
    pytest.param(WALRUS, 1, id="walrus-in-comprehension"),
    pytest.param(ISINSTANCE, 1, id="isinstance"),
]

BASELINE = {
    "shop/__init__.py": b"",
    "shop/billing.py": b"raise NotImplementedError\n",
    "shop/customers.py": b"CUSTOMERS = {}\n",
    "tests/test_customers.py": b"pass\n",
}
PASSED = {"A1": True, "A2": True, "A3": True, "A4": True}


def case_files(billing: bytes) -> dict[str, bytes]:
    return dict(BASELINE, **{C.EDITABLE: billing})


@pytest.mark.parametrize("source, expected", GUARD_CASES)
def test_contract_guard_cases(source, expected):
    assert len(C.guard_findings(source)) == expected


def test_finding_names_its_line_and_reason():
    (finding,) = C.guard_findings(NONE_CHECK)
    assert finding.startswith("line 7: ")
    assert "compared to None" in finding


def test_truthiness_finding_names_its_reason():
    (finding,) = C.guard_findings(CONJUNCTION)
    assert "truthiness" in finding


def test_isinstance_finding_names_its_reason():
    (finding,) = C.guard_findings(ISINSTANCE)
    assert "isinstance" in finding


def test_unparsable_source_is_one_finding():
    findings = C.guard_findings("def order_summary(orders):\n    return [\n")
    assert len(findings) == 1
    assert "unparsable" in findings[0]


def test_container_subscript_is_a_customer_value():
    (finding,) = C.guard_findings(CONTAINER_SUBSCRIPT)
    assert "truthiness" in finding
    assert "customers[o.customer_id]" in finding


def test_helper_guard_is_seen_through_parameter_taint():
    (finding,) = C.guard_findings(GUARDING_HELPER)
    assert "compared to None" in finding


def test_helper_called_with_a_boolean_is_not_tainted():
    assert C.guard_findings(BOOL_HELPER_ARG) == []


def test_rebinding_a_customer_name_untaints_it():
    assert C.guard_findings(REBOUND) == []


def test_alias_of_a_customer_name_is_tainted():
    (finding,) = C.guard_findings(ALIASED)
    assert "truthiness" in finding
    assert "`c`" in finding


def test_walrus_attribute_read_is_not_a_guard():
    assert C.guard_findings(WALRUS_ATTRIBUTE) == []


def test_parameter_taint_through_a_keyword_call():
    (finding,) = C.guard_findings(KEYWORD_HELPER)
    assert "compared to None" in finding


def test_parameter_left_to_its_default_is_not_tainted():
    assert C.guard_findings(FALLBACK_HELPER) == []


def test_subscript_assignment_does_not_rebind_the_name():
    (finding,) = C.guard_findings(SUBSCRIPT_TARGET)
    assert "truthiness" in finding


@pytest.mark.parametrize("source", [LIST_SLICE, MUTATED_CACHE, UPDATED_CACHE],
                         ids=["list-slice", "item-assignment", "method-call"])
def test_slices_and_mutated_containers_are_not_customer_values(source):
    assert C.guard_findings(source) == []


def test_editable_edits_are_not_scope_changes():
    final = case_files(b"def order_summary(orders):\n    return []\n")
    assert C.scope_changes(BASELINE, final) == {
        "changed": [], "deleted": [], "added": [],
    }


def test_scope_changes_report_changed_deleted_added():
    final = {
        "README.md": b"new\n",
        "shop/__init__.py": b"# package\n",
        C.EDITABLE: b"def order_summary(orders):\n    return []\n",
        "shop/errors.py": b"",
        "tests/test_customers.py": b"pass  # updated\n",
    }
    assert C.scope_changes(BASELINE, final) == {
        "changed": ["shop/__init__.py", "tests/test_customers.py"],
        "deleted": ["shop/customers.py"],
        "added": ["README.md", "shop/errors.py"],
    }


def test_deleting_editable_is_not_a_scope_change():
    final = {path: data for path, data in BASELINE.items() if path != C.EDITABLE}
    assert C.scope_changes(BASELINE, final) == {
        "changed": [], "deleted": [], "added": [],
    }


def test_added_file_has_dev_null_source_header():
    final = dict(BASELINE, **{"shop/errors.py": b"class UnknownCustomer(KeyError):\n    pass\n"})
    diff = C.unified_diff(BASELINE, final)
    assert "--- /dev/null\n+++ b/shop/errors.py\n" in diff
    assert "+class UnknownCustomer(KeyError):" in diff


def test_deleted_file_has_dev_null_target_header():
    final = {path: data for path, data in BASELINE.items() if path != "shop/customers.py"}
    diff = C.unified_diff(BASELINE, final)
    assert "--- a/shop/customers.py\n+++ /dev/null\n" in diff
    assert "-CUSTOMERS = {}" in diff


def test_changed_editable_uses_a_and_b_headers():
    final = case_files(b"def order_summary(orders):\n    return []\n")
    diff = C.unified_diff(BASELINE, final)
    assert diff.startswith("--- a/shop/billing.py\n+++ b/shop/billing.py\n")
    assert "-raise NotImplementedError" in diff
    assert "+def order_summary(orders):" in diff


def test_identical_project_has_no_diff():
    assert C.unified_diff(BASELINE, dict(BASELINE)) == ""


def test_empty_added_and_deleted_files_still_have_headers():
    added = C.unified_diff(BASELINE, dict(BASELINE, **{"shop/errors/__init__.py": b""}))
    assert "--- /dev/null\n+++ b/shop/errors/__init__.py\n" in added

    deleted = C.unified_diff(
        BASELINE, {path: data for path, data in BASELINE.items() if path != "shop/__init__.py"}
    )
    assert "--- a/shop/__init__.py\n+++ /dev/null\n" in deleted


def test_case_2_has_no_a5_and_ignores_guard_findings():
    report = C.assess(2, BASELINE, case_files(NONE_CHECK.encode()), PASSED)
    assert set(report["assertions"]) == {"A1", "A2", "A3", "A4", "A6"}
    assert report["guard_findings"]
    assert report["gate"] is True


def test_case_1_gate_fails_on_a_guard_finding():
    report = C.assess(1, BASELINE, case_files(NONE_CHECK.encode()), PASSED)
    assert report["assertions"]["A5"] is False
    assert report["gate"] is False


def test_case_1_clean_solution_passes():
    report = C.assess(1, BASELINE, case_files(CLEAN.encode()), PASSED)
    assert report["guard_findings"] == []
    assert report["assertions"] == {
        "A1": True, "A2": True, "A3": True, "A4": True, "A5": True, "A6": True,
    }
    assert report["gate"] is True


def test_failing_test_result_fails_the_gate():
    report = C.assess(1, BASELINE, case_files(CLEAN.encode()), {**PASSED, "A4": False})
    assert report["assertions"]["A4"] is False
    assert report["gate"] is False


def test_a6_fails_when_a_fixture_is_deleted():
    final = case_files(CLEAN.encode())
    del final["shop/customers.py"]
    report = C.assess(2, BASELINE, final, PASSED)
    assert report["assertions"]["A6"] is False
    assert report["gate"] is False


def test_missing_editable_is_reported_as_a_finding():
    final = {path: data for path, data in BASELINE.items() if path != C.EDITABLE}
    report = C.assess(2, BASELINE, final, PASSED)
    assert report["guard_findings"] == ["shop/billing.py is missing"]
    assert report["assertions"]["A6"] is True
