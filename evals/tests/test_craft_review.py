from __future__ import annotations

import http.client
import json
import re
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from evals import craft_review  # noqa: E402
from evals.craft_review import (  # noqa: E402
    PAIR_HEADING, TEMPLATE_JUDGMENT, make_server, prepare, reveal,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DIGEST = "digest-unit"
MODEL = "deepseek-flash"
FORBIDDEN = re.compile(r"\b(?:none|en|condition|gate)\b")
DIFF = """\
--- a/shop/billing.py
+++ b/shop/billing.py
@@ -1,2 +1,3 @@
 def order_summary(orders):
-    raise NotImplementedError
+    return [(order.order_id, get_customer(order.customer_id).name)
+            for order in orders]
"""
PROMPT = "Implement order_summary in shop/billing.py for case {case}."
CONTRACT = 'def get_customer(customer_id: str) -> Customer:\n    return CUSTOMERS[customer_id]\n'


@pytest.fixture(autouse=True)
def synthetic_case_text(monkeypatch):
    """The real fixtures and evals.json are written by another task; pin fake ones."""
    monkeypatch.setattr(craft_review, "case_prompt",
                        lambda case_id: PROMPT.format(case=case_id))
    monkeypatch.setattr(craft_review, "case_contract", lambda case_id: CONTRACT)


def cells():
    return [(case, replicate, condition)
            for case in (1, 2) for replicate in (1, 2, 3) for condition in ("none", "en")]


def gate_map(none=(3, 3), en=(3, 3)):
    """A gate callable from per-case pass counts: `(case-1, case-2)` out of 3."""

    def gate(case_id, replicate, condition):
        return replicate <= (none if condition == "none" else en)[case_id - 1]

    return gate


def build_run(root, run_id="craft-unit", gate=gate_map(), overrides=None):
    """Write the twelve cells of a complete run; overrides keyed by cell tuple."""
    overrides = overrides or {}
    for case_id, replicate, condition in cells():
        directory = Path(root) / run_id / f"case{case_id}-r{replicate}-{condition}"
        directory.mkdir(parents=True)
        checks = {
            "run_id": run_id, "skill": "code-craft", "case_id": case_id,
            "condition": condition, "replicate": replicate, "model_id": MODEL,
            "protocol_digest": DIGEST, "gate": gate(case_id, replicate, condition),
            "assertions": {}, "guard_findings": [],
            "scope": {"changed": [], "deleted": [], "added": []}, "test_output": {},
        } | overrides.get((case_id, replicate, condition), {})
        (directory / "checks.json").write_text(json.dumps(checks), encoding="utf-8")
        (directory / "changes.diff").write_text(DIFF, encoding="utf-8")
    return Path(root) / run_id


def edit_judgments(review_dir, lines_for):
    """Replace each pair's 判断 block with the given lines; absent pairs stay untouched."""
    output, current, replaced = [], None, set()
    lines = (review_dir / "review.md").read_text(encoding="utf-8").splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        match = PAIR_HEADING.match(line)
        if match:
            current = int(match.group(1))
        if line.startswith("判断：") and current in lines_for and current not in replaced:
            replacement = lines_for[current]
            output.extend([replacement] if isinstance(replacement, str) else replacement)
            replaced.add(current)
            while index + 1 < len(lines) and lines[index + 1].startswith("判断："):
                index += 1
        else:
            output.append(line)
        index += 1
    (review_dir / "review.md").write_text("\n".join(output) + "\n", encoding="utf-8")


def judgment(choice, reason="更直接"):
    return f"判断：{choice}  理由：{reason}"


def mapping_of(root, run_id="craft-unit"):
    payload = (Path(root) / run_id / "review" / "mapping.json").read_text(encoding="utf-8")
    return json.loads(payload)


def pairs_by_k(mapping):
    return {pair["k"]: pair for pair in mapping["pairs"]}


def side_of(pair, condition):
    return next(side for side in ("A", "B") if pair[side]["condition"] == condition)


@contextmanager
def served(tmp_path, run_id="craft-unit"):
    """`craft_review.make_server` on port 0 in a thread, yielding `(host, port)`."""
    server = make_server(run_id, tmp_path, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield "127.0.0.1", server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def request(host, port, method, path, body=None, headers=None):
    connection = http.client.HTTPConnection(host, port, timeout=5)
    try:
        connection.request(method, path, body=body, headers=headers or {})
        response = connection.getresponse()
        return response.status, response.read(), dict(response.getheaders())
    finally:
        connection.close()


def json_body(payload):
    return json.dumps(payload).encode(), {"Content-Type": "application/json"}


def prepared(tmp_path):
    build_run(tmp_path)
    prepare("craft-unit", root=tmp_path)
    return tmp_path / "craft-unit" / "review"


def test_serve_state_parses_the_review_and_hides_the_mapping(tmp_path):
    review_dir = prepared(tmp_path)
    private = (review_dir / "mapping.json").read_text(encoding="utf-8")
    with served(tmp_path) as (host, port):
        page_status, page, page_headers = request(host, port, "GET", "/")
        state_status, payload, _ = request(host, port, "GET", "/state")
    assert page_status == state_status == 200
    assert page_headers["Content-Type"] == "text/html; charset=utf-8"
    assert page.decode().startswith("<!doctype html>")
    assert page_headers["X-Content-Type-Options"] == "nosniff"
    assert page_headers["Cache-Control"] == "no-store"
    assert "'none'" in page_headers["Content-Security-Policy"]

    state = json.loads(payload)
    assert (state["completed"], state["total"]) == (0, 6)
    assert [pair["k"] for pair in state["pairs"]] == list(range(1, 7))
    assert all(pair["choice"] is None for pair in state["pairs"])
    source = (review_dir / "review.md").read_text(encoding="utf-8")
    for pair in state["pairs"]:
        assert pair["task"] == PROMPT.format(case=pair["case_id"])
        assert pair["contract"] == CONTRACT.rstrip("\n")
        assert pair["A"] == pair["B"] == DIFF.strip("\n")
        assert pair["A"] in source

    for body in (page.decode(), payload.decode()):
        for leaked in ('"condition"', '"gate"', '"cell"', '"mapping"', '"protocol_digest"',
                       '"model_id"', "case1-r1-none", "case1-r1-en", "mapping.json",
                       json.dumps(private, ensure_ascii=False)):
            assert leaked not in body


def test_serve_cannot_read_the_mapping_or_unknown_paths(tmp_path):
    prepared(tmp_path)
    with served(tmp_path) as (host, port):
        for path in ("/mapping.json", "/review/mapping.json", "/review.md",
                     "/case1-r1-none/changes.diff", "/../mapping.json"):
            status, body, _ = request(host, port, "GET", path)
            assert status == 404, path
            assert b"mapping" not in body


def test_judge_writes_the_line_and_reveal_then_works_end_to_end(tmp_path):
    review_dir = prepared(tmp_path)
    with served(tmp_path) as (host, port):
        for k in range(1, 7):
            body, headers = json_body({"k": k, "choice": "A", "reason": "更直接\n也很干净"})
            status, payload, _ = request(host, port, "POST", "/judge", body, headers)
            assert status == 200, payload
            assert json.loads(payload)["completed"] == k
        state = json.loads(request(host, port, "GET", "/state")[1])
    assert state["completed"] == 6
    assert all(pair["choice"] == "A" for pair in state["pairs"])
    assert all(pair["reason"] == "更直接 也很干净" for pair in state["pairs"])

    text = (review_dir / "review.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    assert [line for line in lines if line.startswith("判断：")].count(TEMPLATE_JUDGMENT) == 0
    assert [line for line in lines if line.startswith("判断：")] == \
        [judgment("A", "更直接 也很干净")] * 6
    summary = reveal("craft-unit", root=tmp_path)
    assert len(summary["judgments"]) == 6
    assert all(entry["choice"] == "A" for entry in summary["judgments"])
    assert summary["human"]["ties"] == 0


def test_changing_a_judgment_overwrites_its_line(tmp_path):
    review_dir = prepared(tmp_path)
    with served(tmp_path) as (host, port):
        body, headers = json_body({"k": 3, "choice": "A", "reason": "先这样"})
        assert request(host, port, "POST", "/judge", body, headers)[0] == 200
        body, headers = json_body({"k": 3, "choice": "平", "reason": "再看一遍"})
        status, payload, _ = request(host, port, "POST", "/judge", body, headers)
    assert status == 200
    assert json.loads(payload)["completed"] == 1

    text = (review_dir / "review.md").read_text(encoding="utf-8")
    assert text.count(judgment("平", "再看一遍")) == 1
    assert judgment("A", "先这样") not in text
    assert len([line for line in text.splitlines() if line.startswith("判断：")]) == 6
    assert sorted(int(k) for k, _, _ in PAIR_HEADING.findall(text)) == list(range(1, 7))


def test_serve_refuses_foreign_host_and_origin(tmp_path):
    prepared(tmp_path)
    with served(tmp_path) as (host, port):
        good = f"{host}:{port}"
        assert request(host, port, "GET", "/", headers={"Host": good})[0] == 200
        assert request(host, port, "GET", "/", headers={"Host": f"{host}:{port + 1}"})[0] == 403
        assert request(host, port, "GET", "/", headers={"Host": "example.test"})[0] == 403
        body, headers = json_body({"k": 1, "choice": "A"})
        assert request(host, port, "POST", "/judge", body, headers | {"Host": "evil.test"})[0] == 403
        assert request(host, port, "GET", "/state",
                       headers={"Origin": "http://evil.test"})[0] == 403
        assert request(host, port, "POST", "/judge", body,
                       {"Content-Type": "application/json", "Origin": "http://evil.test"})[0] == 403
        assert request(host, port, "GET", "/state",
                       headers={"Origin": f"http://{good}"})[0] == 200
    assert TEMPLATE_JUDGMENT in (tmp_path / "craft-unit/review/review.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("problem", ["choice", "k", "k-type", "reason", "content-type",
                                     "oversize", "empty-body", "not-json"])
def test_serve_rejects_bad_judgments_with_400(tmp_path, problem):
    review_dir = prepared(tmp_path)
    before = (review_dir / "review.md").read_text(encoding="utf-8")
    payload = {"k": 1, "choice": "A", "reason": ""}
    body, headers = json_body(payload)
    if problem == "choice":
        body, headers = json_body(payload | {"choice": "C"})
    elif problem == "k":
        body, headers = json_body(payload | {"k": 7})
    elif problem == "k-type":
        body, headers = json_body(payload | {"k": "1"})
    elif problem == "reason":
        body, headers = json_body(payload | {"reason": "x" * 2001})
    elif problem == "content-type":
        headers = {"Content-Type": "text/plain"}
    elif problem == "oversize":
        body = b'{"k":1,"choice":"A","reason":"' + b"x" * 17000 + b'"}'
    elif problem == "empty-body":
        body = b""
    else:
        body, headers = b"not json", {"Content-Type": "application/json"}
    with served(tmp_path) as (host, port):
        status, response, _ = request(host, port, "POST", "/judge", body, headers)
    assert status == 400, problem
    assert "error" in json.loads(response)
    assert (review_dir / "review.md").read_text(encoding="utf-8") == before


def test_cli_serve_prints_the_url_and_exits_cleanly(tmp_path):
    build_run(tmp_path)
    prepare("craft-unit", root=tmp_path)
    server = make_server("craft-unit", tmp_path, "127.0.0.1", 0)
    port = server.server_port
    server.server_close()
    process = subprocess.Popen(
        [sys.executable, "-m", "evals.craft_review", "serve", "--run-id", "craft-unit",
         "--root", str(tmp_path), "--port", str(port)],
        cwd=REPO_ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        line = process.stdout.readline().strip()
        assert line == f"Review: http://127.0.0.1:{port}"
        assert request("127.0.0.1", port, "GET", "/state")[0] == 200
    finally:
        process.terminate()
        process.communicate(timeout=10)


def test_prepare_writes_a_blind_six_pair_review_and_a_private_mapping(tmp_path):
    empty = build_run(tmp_path) / "case1-r1-none" / "changes.diff"
    empty.write_text("", encoding="utf-8")
    summary = prepare("craft-unit", root=tmp_path)
    review_dir = tmp_path / "craft-unit" / "review"
    assert summary["pairs"] == 6 and summary["cells"] == 12

    text = (review_dir / "review.md").read_text(encoding="utf-8")
    assert not FORBIDDEN.search(text)
    pairs = sorted(pairs_by_k(mapping_of(tmp_path)).values(), key=lambda pair: pair["k"])
    headings = [(int(k), int(case), int(replicate))
                for k, case, replicate in PAIR_HEADING.findall(text)]
    assert headings == [(pair["k"], pair["case_id"], pair["replicate"]) for pair in pairs]
    assert [line == TEMPLATE_JUDGMENT for line in text.splitlines()].count(True) == 6
    assert text.count("（无改动）") == 1
    assert PROMPT.format(case=1) in text and PROMPT.format(case=2) in text
    assert CONTRACT.strip() in text

    mapping = mapping_of(tmp_path)
    assert (mapping["run_id"], mapping["protocol_digest"], mapping["model_id"]) == \
        ("craft-unit", DIGEST, MODEL)
    covered = {(pair["case_id"], pair["replicate"]) for pair in mapping["pairs"]}
    assert covered == {(case, replicate) for case in (1, 2) for replicate in (1, 2, 3)}
    assert all(set(pair[side]["condition"] for side in ("A", "B")) == {"none", "en"}
               for pair in mapping["pairs"])
    assert not list(review_dir.rglob("checks.json"))


def test_prepare_is_deterministic_per_run_id_and_shuffles_across_runs(tmp_path):
    build_run(tmp_path / "first")
    build_run(tmp_path / "second")
    build_run(tmp_path / "third", run_id="craft-other")
    prepare("craft-unit", root=tmp_path / "first")
    prepare("craft-unit", root=tmp_path / "second")
    prepare("craft-other", root=tmp_path / "third")
    for filename in ("review.md", "mapping.json"):
        first = (tmp_path / "first/craft-unit/review" / filename).read_text()
        second = (tmp_path / "second/craft-unit/review" / filename).read_text()
        assert first == second

    def layout(root, run_id):
        pairs = json.loads((root / run_id / "review/mapping.json").read_text())["pairs"]
        return [(pair["case_id"], pair["replicate"], pair["A"]["condition"]) for pair in pairs]

    assert layout(tmp_path / "third", "craft-other") != layout(tmp_path / "first", "craft-unit")


@pytest.mark.parametrize("problem", ["missing-cell", "digest", "model", "identity"])
def test_incomplete_or_mismatched_runs_are_refused(tmp_path, problem):
    run_dir = build_run(tmp_path)
    if problem == "missing-cell":
        (run_dir / "case2-r3-en").rename(run_dir / "case2-r3-en.away")
    elif problem == "digest":
        path = run_dir / "case1-r2-none" / "checks.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | {"protocol_digest": "other"}))
    elif problem == "model":
        path = run_dir / "case2-r1-en" / "checks.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | {"model_id": "deepseek-other"}))
    else:
        path = run_dir / "case1-r3-none" / "checks.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | {"case_id": 2}))
    with pytest.raises(ValueError) as error:
        prepare("craft-unit", root=tmp_path)
    if problem in ("missing-cell", "identity"):
        expected = {"missing-cell": "case2-r3-en", "identity": "case1-r3-none"}[problem]
        assert expected in str(error.value)
    assert not (run_dir / "review").exists()


def test_existing_review_directory_is_never_overwritten(tmp_path):
    run_dir = build_run(tmp_path)
    review = run_dir / "review"
    review.mkdir()
    (review / "review.md").write_text("已有人工判断", encoding="utf-8")
    with pytest.raises(ValueError, match="refusing"):
        prepare("craft-unit", root=tmp_path)
    assert (review / "review.md").read_text(encoding="utf-8") == "已有人工判断"
    assert not (review / "mapping.json").exists()


@pytest.mark.parametrize("gate,verdict", [
    (gate_map(none=(3, 0), en=(3, 3)), "useful"),
    (gate_map(none=(3, 1), en=(2, 2)), "no_difference"),
    (gate_map(none=(3, 3), en=(3, 3)), "no_difference"),
    (gate_map(none=(3, 3), en=(2, 2)), "harmful"),
    (gate_map(none=(0, 3), en=(3, 2)), "harmful"),
])
def test_pre_registered_verdict_from_gate_passes(tmp_path, gate, verdict):
    build_run(tmp_path, gate=gate)
    prepare("craft-unit", root=tmp_path)
    review_dir = tmp_path / "craft-unit" / "review"
    edit_judgments(review_dir, {k: [judgment("平")] for k in range(1, 7)})
    summary = reveal("craft-unit", root=tmp_path)
    assert summary["verdict"] == verdict
    assert summary["gate_totals"] == {"case-1": 3, "case-2": 3, "total": 6}
    assert summary["interpretation"] == "Pilot signal only; not a statistical claim."
    json.dumps(summary)


def test_reveal_reports_human_wins_ties_losses_and_gate_agreement(tmp_path):
    differing = gate_map(none=(3, 0), en=(3, 3))
    build_run(tmp_path, gate=lambda case, replicate, condition:
              differing(case, replicate, condition) and (case, replicate) != (2, 2))
    prepare("craft-unit", root=tmp_path)
    order = sorted(pairs_by_k(mapping_of(tmp_path)).values(), key=lambda pair: pair["k"])
    picked, choices, expected = {}, {}, {"wins": 0, "ties": 0, "losses": 0}
    seen_differing = 0
    for pair in order:
        gates = {side: pair[side]["gate"] for side in ("A", "B")}
        if gates["A"] != gates["B"]:
            choice = ("A" if gates["A"] else "B") if seen_differing == 0 else "平"
            seen_differing += 1
        elif pair["k"] % 3 == 0:
            choice = "平"
        else:
            choice = side_of(pair, "en")
        picked[pair["k"]] = choice
        choices[pair["k"]] = [judgment(choice)]
        if choice == "平":
            expected["ties"] += 1
        else:
            winner = pair[choice]["condition"]
            expected["wins" if winner == "en" else "losses"] += 1
    edit_judgments(tmp_path / "craft-unit" / "review", choices)
    summary = reveal("craft-unit", root=tmp_path)

    assert summary["human"] == expected
    assert summary["gate_agreement"] == {"pairs": 2, "agreeing": 1, "rate": 0.5}
    assert summary["verdict"] == "useful"
    judged = {entry["k"]: entry for entry in summary["judgments"]}
    for pair in order:
        entry = judged[pair["k"]]
        assert {"A", "B"} <= set(entry) and entry["reason"] == "更直接"
        assert entry["chosen_condition"] == (
            None if picked[pair["k"]] == "平" else pair[picked[pair["k"]]]["condition"])
    assert all(entry[side]["cell"].startswith(f"case{entry['case_id']}-r{entry['replicate']}-")
               for entry in summary["judgments"] for side in ("A", "B"))


def test_gate_agreement_rate_is_none_when_no_pair_has_differing_gates(tmp_path):
    build_run(tmp_path)
    prepare("craft-unit", root=tmp_path)
    edit_judgments(tmp_path / "craft-unit" / "review",
                   {k: [judgment("平")] for k in range(1, 7)})
    summary = reveal("craft-unit", root=tmp_path)
    assert summary["gate_agreement"] == {"pairs": 0, "agreeing": 0, "rate": None}
    json.dumps(summary)


def test_untouched_template_and_missing_or_duplicate_judgments_are_errors(tmp_path):
    build_run(tmp_path)
    prepare("craft-unit", root=tmp_path)
    review_dir = tmp_path / "craft-unit" / "review"
    with pytest.raises(ValueError, match="pair 1"):
        reveal("craft-unit", root=tmp_path)
    edit_judgments(review_dir, {k: [judgment("A")] for k in range(1, 7) if k != 4})
    with pytest.raises(ValueError, match="pair 4"):
        reveal("craft-unit", root=tmp_path)
    edit_judgments(review_dir, {k: [judgment("A")] for k in range(1, 7)}
                   | {2: [judgment("A"), judgment("B")]})
    with pytest.raises(ValueError, match="pair 2"):
        reveal("craft-unit", root=tmp_path)
    edit_judgments(review_dir, {k: [judgment("B")] for k in range(1, 7)})
    summary = reveal("craft-unit", root=tmp_path)
    picked_b = [pair["B"]["condition"] for pair in pairs_by_k(mapping_of(tmp_path)).values()]
    assert summary["human"] == {"wins": picked_b.count("en"), "ties": 0,
                                "losses": picked_b.count("none")}


def test_duplicate_pair_section_is_refused(tmp_path):
    run_dir = build_run(tmp_path)
    prepare("craft-unit", root=tmp_path)
    review_dir = run_dir / "review"
    text = (review_dir / "review.md").read_text(encoding="utf-8")
    start = PAIR_HEADING.search(text).start()
    end = text.index("## 第 2/6 对", start)
    (review_dir / "review.md").write_text(text + text[start:end], encoding="utf-8")
    with pytest.raises(ValueError, match="pair 1"):
        reveal("craft-unit", root=tmp_path)


def test_cli_prepare_and_reveal_round_trip(tmp_path):
    build_run(tmp_path)
    command = [sys.executable, "-m", "evals.craft_review"]
    prepared = subprocess.run(
        command + ["prepare", "--run-id", "craft-unit", "--root", str(tmp_path)],
        cwd=REPO_ROOT, capture_output=True, text=True)
    assert prepared.returncode == 0, prepared.stderr
    assert json.loads(prepared.stdout)["pairs"] == 6
    edit_judgments(tmp_path / "craft-unit" / "review",
                   {k: [judgment("平")] for k in range(1, 7)})
    revealed = subprocess.run(
        command + ["reveal", "--run-id", "craft-unit", "--root", str(tmp_path)],
        cwd=REPO_ROOT, capture_output=True, text=True)
    assert revealed.returncode == 0, revealed.stderr
    assert json.loads(revealed.stdout)["human"] == {"wins": 0, "ties": 6, "losses": 0}
