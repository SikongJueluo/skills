"""Blind pairwise review of one complete twelve-cell code-craft pilot.

`prepare` turns the cached cells into six anonymous A/B pairs plus a private
mapping and `reveal` reads the filled-in judgments back; `serve` hands the same
blind pairs to a human in a browser and writes only their `判断：` lines. None of
them executes model code, and only `reveal` ever opens `mapping.json`.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.cases import load_case  # noqa: E402
from evals.packages import REPO_ROOT  # noqa: E402

SKILL = "code-craft"
CASES = (1, 2)
REPLICATES = (1, 2, 3)
CONDITIONS = ("none", "en")
SIDES = ("A", "B")
ARTIFACT_ROOT = REPO_ROOT / "evals/.cache/craft"
FIXTURES = REPO_ROOT / "skills/code-craft/evals/fixtures"
JUDGMENT = "判断："
REASON = "理由："
TEMPLATE_HEAD = "A / B / 平"
TEMPLATE_JUDGMENT = f"{JUDGMENT}{TEMPLATE_HEAD}  {REASON}"
PAIR_HEADING = re.compile(
    r"^## 第 (\d+)/6 对（case-(\d+)，第 (\d+) 轮）\s*$", re.MULTILINE
)
PART_HEADING = re.compile(r"^### (任务|契约（[^）]*）|[AB])\s*$", re.MULTILINE)
NO_CHANGES = "（无改动）"
CHOICES = ("A", "B", "平")
REASON_LIMIT = 2000
BODY_LIMIT = 16384
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")

INSTRUCTIONS = """\
# code-craft 盲评单

共 6 对匿名 diff。每一对是同一用例、同一轮次下的两份实现；A/B 的位置和每对的先后顺序都按 run_id 随机打乱。

- 评判只看命名、结构、整体干净程度，以及是否实现了该用例的契约；不要猜测两份实现的来历。
- 每对末尾有一行 `判断：A / B / 平  理由：`：把 A、B、平 之一填进 `判断：`，再在 `理由：` 后写一两句依据。
- 除这一行外不要改动本文件；6 对都填完后再运行 `reveal` 汇总。
"""


def case_prompt(case_id: int) -> str:
    """The task shown to the model, read from the skill's behavior cases."""
    return load_case(SKILL, case_id)["prompt"]


def case_contract(case_id: int) -> str:
    """The `shop/customers.py` contract the two implementations were written against."""
    path = FIXTURES / f"case-{case_id}" / "shop" / "customers.py"
    return path.read_text(encoding="utf-8")


def _cell_name(case_id: int, replicate: int, condition: str) -> str:
    return f"case{case_id}-r{replicate}-{condition}"


def _validate_cell(name, checks, run_id, case_id, replicate, condition):
    if not isinstance(checks, dict):
        raise ValueError(f"{name}: checks.json is not an object")
    for key, expected in (("run_id", run_id), ("case_id", case_id),
                          ("replicate", replicate), ("condition", condition)):
        actual = checks.get(key)
        if actual != expected or type(actual) is not type(expected):
            raise ValueError(f"{name}: checks.json {key} is {actual!r}, expected {expected!r}")
    for key in ("protocol_digest", "model_id"):
        if not isinstance(checks.get(key), str) or not checks[key]:
            raise ValueError(f"{name}: checks.json needs a non-empty {key}")
    if type(checks.get("gate")) is not bool:
        raise ValueError(f"{name}: checks.json gate must be a boolean")


def _load_cells(run_dir: Path, run_id: str) -> dict:
    cells = {}
    missing = []
    for case_id in CASES:
        for replicate in REPLICATES:
            for condition in CONDITIONS:
                directory = run_dir / _cell_name(case_id, replicate, condition)
                checks_path = directory / "checks.json"
                diff_path = directory / "changes.diff"
                if not checks_path.is_file() or not diff_path.is_file():
                    missing.append(directory.name)
                    continue
                try:
                    checks = json.loads(checks_path.read_text(encoding="utf-8"))
                except ValueError as error:
                    raise ValueError(f"{directory.name}: invalid checks.json: {error}") from error
                _validate_cell(directory.name, checks, run_id, case_id, replicate, condition)
                cells[case_id, replicate, condition] = {
                    "checks": checks,
                    "diff": diff_path.read_text(encoding="utf-8"),
                }
    if missing:
        raise ValueError(f"run {run_id} is incomplete; missing cells: {missing}")
    digests = {cell["checks"]["protocol_digest"] for cell in cells.values()}
    models = {cell["checks"]["model_id"] for cell in cells.values()}
    if len(digests) != 1 or len(models) != 1:
        raise ValueError(
            f"run {run_id} mixes protocol_digest {sorted(digests)} "
            f"or model_id {sorted(models)}"
        )
    return cells


def _pairs(run_id: str) -> list[dict]:
    """Six pairs in a run-specific order, with a run-specific A/B side per pair."""
    rng = random.Random(run_id)
    pairs = [{"case_id": case_id, "replicate": replicate}
             for case_id in CASES for replicate in REPLICATES]
    rng.shuffle(pairs)
    for k, pair in enumerate(pairs, start=1):
        sides = list(CONDITIONS)
        rng.shuffle(sides)
        pair.update(k=k, A=sides[0], B=sides[1])
    return pairs


def _render(pairs: list[dict], cells: dict) -> str:
    lines = [INSTRUCTIONS]
    for pair in pairs:
        case_id, replicate = pair["case_id"], pair["replicate"]
        lines += ["", f"## 第 {pair['k']}/6 对（case-{case_id}，第 {replicate} 轮）", "",
                  "### 任务", "", case_prompt(case_id), "",
                  "### 契约（`shop/customers.py`）", "",
                  "```python", case_contract(case_id).rstrip("\n"), "```", ""]
        for side in SIDES:
            diff = cells[case_id, replicate, pair[side]]["diff"].strip("\n")
            lines += [f"### {side}", ""]
            lines += ["```diff", diff, "```"] if diff else ["（无改动）"]
            lines.append("")
        lines.append(TEMPLATE_JUDGMENT)
    return "\n".join(lines) + "\n"


def _side(pair: dict, side: str, cells: dict) -> dict:
    condition = pair[side]
    cell = _cell_name(pair["case_id"], pair["replicate"], condition)
    return {"condition": condition, "cell": cell,
            "gate": cells[pair["case_id"], pair["replicate"], condition]["checks"]["gate"]}


def _mapping(run_id: str, pairs: list[dict], cells: dict) -> dict:
    checks = next(iter(cells.values()))["checks"]
    return {
        "run_id": run_id,
        "skill": SKILL,
        "protocol_digest": checks["protocol_digest"],
        "model_id": checks["model_id"],
        "pairs": [
            {"k": pair["k"], "case_id": pair["case_id"], "replicate": pair["replicate"],
             **{side: _side(pair, side, cells) for side in SIDES}}
            for pair in pairs
        ],
    }


def prepare(run_id: str, root: Path = ARTIFACT_ROOT) -> dict:
    """Write `review/review.md` and `review/mapping.json` for one complete run."""
    run_dir = Path(root) / run_id
    review_dir = run_dir / "review"
    if review_dir.exists():
        raise ValueError(f"refusing to overwrite existing review directory: {review_dir}")
    cells = _load_cells(run_dir, run_id)
    pairs = _pairs(run_id)
    document = _render(pairs, cells)
    mapping = _mapping(run_id, pairs, cells)
    review_dir.mkdir(parents=True)
    (review_dir / "review.md").write_text(document, encoding="utf-8")
    (review_dir / "mapping.json").write_text(
        json.dumps(mapping, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return {"run_id": run_id, "review": str(review_dir / "review.md"),
            "mapping": str(review_dir / "mapping.json"),
            "cells": len(cells), "pairs": len(pairs)}


def _sections(text: str) -> dict:
    """Pair sections keyed by k, after rejecting a repeated pair section."""
    sections = {}
    matches = list(PAIR_HEADING.finditer(text))
    for index, match in enumerate(matches):
        k, case_id, replicate = (int(group) for group in match.groups())
        if k in sections:
            raise ValueError(f"pair {k}: review.md has two sections for it")
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections[k] = (case_id, replicate, text[match.end():end])
    return sections


def _read_judgment(k: int, section: str) -> tuple[str, str]:
    choice, reason = _parse_judgment(k, section)
    if choice is None:
        raise ValueError(f"pair {k}: review.md still has the untouched 判断 template")
    return choice, reason


def _verdict(gates: dict) -> str:
    """Pre-registered rules; overlaps resolve harmful -> useful -> no_difference."""
    if gates["en"]["total"] < gates["none"]["total"] or \
            gates["en"]["case-2"] < gates["none"]["case-2"]:
        return "harmful"
    if gates["en"]["total"] >= gates["none"]["total"] + 2:
        return "useful"
    return "no_difference"


def reveal(run_id: str, root: Path = ARTIFACT_ROOT) -> dict:
    """Report gate passes, the pre-registered verdict and the human judgments."""
    review_dir = Path(root) / run_id / "review"
    mapping = json.loads((review_dir / "mapping.json").read_text(encoding="utf-8"))
    if mapping.get("run_id") != run_id:
        raise ValueError(f"mapping.json in {review_dir} belongs to run {mapping.get('run_id')!r}")
    pairs = {pair["k"]: pair for pair in mapping["pairs"]}
    sections = _sections((review_dir / "review.md").read_text(encoding="utf-8"))
    for k in sorted(pairs):
        if k not in sections:
            raise ValueError(f"pair {k}: review.md has no section for it")
    for k in sorted(sections):
        if k not in pairs:
            raise ValueError(f"pair {k}: review.md has a section that mapping.json lacks")

    judgments = []
    for k in sorted(pairs):
        pair = pairs[k]
        case_id, replicate, section = sections[k]
        if (case_id, replicate) != (pair["case_id"], pair["replicate"]):
            raise ValueError(f"pair {k}: heading does not match mapping.json")
        choice, reason = _read_judgment(k, section)
        judgments.append({
            "k": k, "case_id": case_id, "replicate": replicate,
            "A": pair["A"], "B": pair["B"], "choice": choice,
            "chosen_condition": None if choice == "平" else pair[choice]["condition"],
            "reason": reason,
        })

    gates = {condition: {"case-1": 0, "case-2": 0, "total": 0} for condition in CONDITIONS}
    for pair in pairs.values():
        for side in SIDES:
            if pair[side]["gate"]:
                gates[pair[side]["condition"]][f"case-{pair['case_id']}"] += 1
                gates[pair[side]["condition"]]["total"] += 1

    human = {"wins": 0, "ties": 0, "losses": 0}
    agreement = {"pairs": 0, "agreeing": 0}
    for judgment in judgments:
        chosen = judgment["chosen_condition"]
        human["ties" if chosen is None else "wins" if chosen == "en" else "losses"] += 1
        a, b = judgment["A"], judgment["B"]
        if a["gate"] != b["gate"]:
            agreement["pairs"] += 1
            if judgment["choice"] == ("A" if a["gate"] else "B"):
                agreement["agreeing"] += 1
    agreement["rate"] = (
        agreement["agreeing"] / agreement["pairs"] if agreement["pairs"] else None
    )

    return {
        "run_id": run_id,
        "skill": SKILL,
        "protocol_digest": mapping["protocol_digest"],
        "model_id": mapping["model_id"],
        "gate_passes": gates,
        "gate_totals": {f"case-{case_id}": len(REPLICATES) for case_id in CASES}
                       | {"total": len(CASES) * len(REPLICATES)},
        "verdict": _verdict(gates),
        "human": human,
        "gate_agreement": agreement,
        "judgments": judgments,
        "interpretation": "Pilot signal only; not a statistical claim.",
    }


def _parse_judgment(k: int, section: str) -> tuple[str | None, str]:
    """The pair's choice and reason, with `None` for the untouched template."""
    lines = [line.strip() for line in section.splitlines() if line.strip().startswith(JUDGMENT)]
    if not lines:
        raise ValueError(f"pair {k}: review.md has no 判断 line")
    if len(lines) > 1:
        raise ValueError(f"pair {k}: review.md has {len(lines)} 判断 lines")
    head, _, reason = lines[0][len(JUDGMENT):].partition(REASON)
    if head.strip() == TEMPLATE_HEAD:
        return None, reason.strip()
    choice = head.strip().rstrip("。.，,；;：:")
    if choice not in CHOICES:
        raise ValueError(f"pair {k}: 判断 must be A, B or 平, not {choice!r}")
    return choice, reason.strip()


def _one_line(reason: str) -> str:
    """Collapse every whitespace run so the judgment stays on one line."""
    return " ".join(reason.split())


def _replace_judgment(text: str, k: int, choice: str, reason: str) -> str:
    """Rewrite exactly one pair's 判断 line, leaving every other byte alone."""
    matches = list(PAIR_HEADING.finditer(text))
    for index, match in enumerate(matches):
        if int(match.group(1)) != k:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        section = text[start:end]
        replacement = f"{JUDGMENT}{choice}  {REASON}{reason}"
        lines = section.splitlines(keepends=True)
        for position, line in enumerate(lines):
            if not line.strip().startswith(JUDGMENT):
                continue
            indent = line[:len(line) - len(line.lstrip())]
            ending = line[len(line.rstrip("\r\n")):]
            lines[position] = f"{indent}{replacement}{ending or chr(10)}"
            return text[:start] + "".join(lines) + text[end:]
        raise ValueError(f"pair {k}: review.md has no 判断 line")
    raise ValueError(f"pair {k}: review.md has no section for it")


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>code-craft 盲评</title>
<style>
  :root { color-scheme: light dark; --line: #8884; --add: #1a7f37; --del: #cf222e; }
  * { box-sizing: border-box; }
  body { margin: 0 auto; padding: 1rem; max-width: 1100px; font: 15px/1.55 system-ui, sans-serif; }
  h1 { font-size: 1.25rem; margin: 0 0 .25rem; }
  #progress { position: sticky; top: 0; z-index: 1; padding: .5rem 0;
              background: Canvas; border-bottom: 1px solid var(--line); }
  #done { display: none; margin: .75rem 0; padding: .75rem 1rem; border-radius: 6px;
          background: #1a7f37; color: #fff; font-weight: 600; }
  article { margin: 1.5rem 0; padding-top: 1rem; border-top: 1px solid var(--line); }
  h2 { font-size: 1rem; margin: 0 0 .5rem; }
  h3 { font-size: .85rem; margin: 1rem 0 .35rem; opacity: .75; }
  pre { margin: 0; padding: .5rem .6rem; overflow-x: auto; border-radius: 6px;
        background: #8881; font-size: 12.5px; line-height: 1.45; }
  pre div { min-height: 1.45em; }
  .sides { display: grid; gap: .75rem; grid-template-columns: minmax(0, 1fr); }
  @media (min-width: 720px) { .sides { grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); } }
  .add { color: var(--add); } .del { color: var(--del); } .meta { color: #888; }
  .empty { margin: 0; padding: .5rem .6rem; color: #888; font-style: italic; }
  .picks { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; margin-top: .75rem; }
  button { padding: .4rem .9rem; border: 1px solid var(--line); border-radius: 6px;
           background: #8881; color: inherit; font: inherit; cursor: pointer; }
  button[aria-pressed="true"] { background: #0969da; border-color: #0969da; color: #fff; font-weight: 600; }
  button:disabled { opacity: .5; cursor: default; }
  textarea { width: 100%; margin-top: .5rem; padding: .5rem; border: 1px solid var(--line);
             border-radius: 6px; background: Canvas; color: inherit; font: inherit; resize: vertical; }
  .saved { font-size: .85rem; color: #888; }
  .error { color: var(--del); }
</style>
</head>
<body>
<h1>code-craft 盲评</h1>
<p class="meta">只看命名、结构、整体干净程度，以及是否实现了契约；不要猜两份实现的来历。理由写一两句即可。</p>
<div id="progress">已评 <b id="count">0</b>/6 对</div>
<div id="done">6 对都已评完，回到对话告诉 lead 揭晓</div>
<div id="pairs"></div>
<script>
const CHOICES = ["A", "B", "平"];
const state = { pairs: [], editing: {} };

function el(tag, props, ...kids) {
  const node = Object.assign(document.createElement(tag), props || {});
  for (const kid of kids) node.append(kid);
  return node;
}

function save(k, choice, reason, status, button) {
  status.className = "saved";
  status.textContent = "保存中…";
  button.disabled = true;
  fetch("/judge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ k: k, choice: choice, reason: reason }),
  })
    .then(async (response) => {
      const body = await response.json();
      if (!response.ok) throw new Error(body.error || "保存失败");
      delete state.editing[k];
      apply(body);
    })
    .catch((error) => {
      status.className = "saved error";
      status.textContent = String(error.message || error);
      button.disabled = false;
    });
}

function code(text, language) {
  if (!text) return el("p", { className: "empty", textContent: "（无改动）" });
  const pre = el("pre");
  for (const line of text.split("\\n")) {
    const kind = language !== "diff" ? "" :
      /^(@@|\\+\\+\\+ |--- )/.test(line) ? "meta" :
      line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "";
    pre.append(el("div", { className: kind, textContent: line }));
  }
  return pre;
}

function pairView(pair) {
  const editing = state.editing[pair.k];
  const current = editing ? editing.choice : pair.choice;
  const buttons = CHOICES.map((choice) => {
    const pick = el("button", {
      type: "button",
      textContent: choice,
      onclick: () => {
        state.editing[pair.k] = { choice: choice, reason: box.value };
        render();
      },
    });
    pick.setAttribute("aria-pressed", String(current === choice));
    return pick;
  });
  const box = el("textarea", { rows: 2, maxLength: 2000, placeholder: "理由（可选）：一两句依据" });
  box.value = editing ? editing.reason : pair.reason;
  box.oninput = () => {
    state.editing[pair.k] = { choice: current, reason: box.value };
  };
  const status = el("span", { className: "saved" });
  const saved = pair.choice
    ? "已保存：" + pair.choice + (pair.reason ? "  理由：" + pair.reason : "")
    : "尚未评";
  const button = el("button", {
    type: "button", textContent: "保存",
    disabled: !current,
    onclick: () => save(pair.k, current, box.value, status, button),
  });
  return el("article", {},
    el("h2", { textContent: "第 " + pair.k + "/6 对（case-" + pair.case_id + "，第 " + pair.replicate + " 轮）" }),
    el("h3", { textContent: "任务" }), el("p", { textContent: pair.task }),
    el("h3", { textContent: "契约（shop/customers.py）" }), code(pair.contract, "python"),
    el("div", { className: "sides" },
      el("section", {}, el("h3", { textContent: "A" }), code(pair.A, "diff")),
      el("section", {}, el("h3", { textContent: "B" }), code(pair.B, "diff"))),
    el("div", { className: "picks" }, ...buttons, button),
    box,
    el("div", {}, el("span", { className: "saved", textContent: saved }), status));
}

function apply(body) {
  state.pairs = body.pairs;
  document.getElementById("count").textContent = body.completed;
  document.getElementById("done").style.display = body.completed === body.total ? "block" : "none";
  render();
}

function render() {
  document.getElementById("pairs").replaceChildren(...state.pairs.map(pairView));
}

fetch("/state")
  .then((response) => response.json())
  .then(apply)
  .catch((error) => {
    document.getElementById("pairs").replaceChildren(
      el("p", { className: "error", textContent: "读取失败：" + error }));
  });
</script>
</body>
</html>
"""


class Review:
    """`review.md` only: the browser must never see the private mapping."""

    def __init__(self, run_id: str, root: Path = ARTIFACT_ROOT):
        self.run_id = run_id
        self.path = Path(root) / run_id / "review" / "review.md"
        self.lock = threading.Lock()

    def state(self) -> dict:
        text = self.path.read_text(encoding="utf-8")
        sections = _sections(text)
        if sorted(sections) != list(range(1, len(sections) + 1)):
            raise ValueError(f"pair sections in {self.path} are not numbered 1..n")
        pairs = []
        for k in sorted(sections):
            case_id, replicate, section = sections[k]
            task, contract, diffs = _pair_fields(k, section)
            choice, reason = _parse_judgment(k, section)
            pairs.append({"k": k, "case_id": case_id, "replicate": replicate,
                          "task": task, "contract": contract,
                          "A": diffs["A"], "B": diffs["B"],
                          "choice": choice, "reason": reason})
        return {"pairs": pairs,
                "completed": sum(1 for pair in pairs if pair["choice"] is not None),
                "total": len(pairs)}

    def judge(self, k: int, choice: str, reason: str = "") -> dict:
        if choice not in CHOICES:
            raise ValueError("choose A, B or 平")
        if not isinstance(reason, str) or len(reason) > REASON_LIMIT:
            raise ValueError(f"reason must be text, at most {REASON_LIMIT} characters")
        with self.lock:
            document = _replace_judgment(self.read(), k, choice, _one_line(reason))
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(document, encoding="utf-8")
            temporary.replace(self.path)
            return self.state()

    def read(self) -> str:
        return self.path.read_text(encoding="utf-8")


def _pair_fields(k: int, section: str) -> tuple[str, str, dict]:
    """`(task, contract, {"A": diff, "B": diff})` for one pair section."""
    parts = {}
    matches = list(PART_HEADING.finditer(section))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(section)
        heading = match.group(1)
        name = {"任务": "task", "A": "A", "B": "B"}.get(heading, "contract")
        parts[name] = _before_judgment(section[match.end():end])
    if sorted(parts) != ["A", "B", "contract", "task"]:
        raise ValueError(f"pair {k}: review.md section is missing a heading")
    return (parts["task"].strip(), _fenced(k, "契约", parts["contract"], "python"),
            {side: _side_diff(k, side, parts[side]) for side in SIDES})


def _before_judgment(body: str) -> str:
    lines = body.splitlines()
    for index, line in enumerate(lines):
        if line.strip().startswith(JUDGMENT):
            return "\n".join(lines[:index])
    return body


def _fenced(k: int, name: str, body: str, language: str) -> str:
    match = re.fullmatch(rf"```{language}\n(.*)\n```", body.strip(), re.DOTALL)
    if not match:
        raise ValueError(f"pair {k}: {name} is not a fenced {language} block")
    return match.group(1)


def _side_diff(k: int, side: str, body: str) -> str:
    if body.strip() == NO_CHANGES:
        return ""
    return _fenced(k, side, body, "diff")


def make_server(run_id: str, root: Path = ARTIFACT_ROOT,
                host: str = "127.0.0.1", port: int = 8078) -> HTTPServer:
    review = Review(run_id, root)
    review.state()  # fail before binding if review.md is missing or malformed
    origin = f"http://{host}:%d"

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, content, content_type="application/json; charset=utf-8"):
            if not isinstance(content, bytes):
                content = json.dumps(content, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            self.wfile.write(content)

        def expected_origin(self):
            return origin % self.server.server_port

        def permitted(self):
            expected = self.expected_origin()
            return (self.headers.get("Host") == expected[len("http://"):]
                    and self.headers.get("Origin", expected) == expected)

        def do_GET(self):
            if not self.permitted():
                return self.reply(403, {"error": "unexpected host or origin"})
            path = urlsplit(self.path).path
            if path == "/":
                return self.reply(200, PAGE.encode(), "text/html; charset=utf-8")
            if path == "/state":
                try:
                    return self.reply(200, review.state())
                except ValueError as error:
                    return self.reply(400, {"error": str(error)})
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.permitted():
                return self.reply(403, {"error": "unexpected host or origin"})
            if urlsplit(self.path).path != "/judge":
                return self.reply(404, {"error": "not found"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Content-Type") != "application/json" or \
                        not 0 < size <= BODY_LIMIT:
                    raise ValueError(f"send a JSON judgment of at most {BODY_LIMIT} bytes")
                vote = json.loads(self.rfile.read(size))
                if not isinstance(vote, dict):
                    raise ValueError("expected a judgment object")
                state = review.judge(vote.get("k"), vote.get("choice"), vote.get("reason", ""))
            except (ValueError, TypeError) as error:
                return self.reply(400, {"error": str(error)})
            self.reply(200, state)

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "reveal"):
        command = commands.add_parser(name)
        command.add_argument("--run-id", required=True)
        command.add_argument("--root", type=Path, default=ARTIFACT_ROOT,
                             help=f"artifact root (default: {ARTIFACT_ROOT})")
    command = commands.add_parser("serve")
    command.add_argument("--run-id", required=True)
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=8078)
    command.add_argument("--root", type=Path, default=ARTIFACT_ROOT,
                         help=f"artifact root (default: {ARTIFACT_ROOT})")
    args = parser.parse_args(argv)
    if args.command == "serve":
        with make_server(args.run_id, args.root, args.host, args.port) as server:
            print(f"Review: http://{args.host}:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return None
    operation = prepare if args.command == "prepare" else reveal
    print(json.dumps(operation(args.run_id, args.root), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
