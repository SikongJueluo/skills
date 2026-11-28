"""Blind pairwise review of one complete twelve-cell code-craft pilot.

`prepare` turns the cached cells into six anonymous A/B pairs plus a private
mapping; `reveal` reads the filled-in judgments and reports the pre-registered
verdict. Both work offline and never execute model code.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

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
    lines = [line.strip() for line in section.splitlines() if line.strip().startswith(JUDGMENT)]
    if not lines:
        raise ValueError(f"pair {k}: review.md has no 判断 line")
    if len(lines) > 1:
        raise ValueError(f"pair {k}: review.md has {len(lines)} 判断 lines")
    head, _, reason = lines[0][len(JUDGMENT):].partition(REASON)
    choice = head.strip().rstrip("。.，,；;：:")
    if head.strip() == TEMPLATE_HEAD:
        raise ValueError(f"pair {k}: review.md still has the untouched 判断 template")
    if choice not in ("A", "B", "平"):
        raise ValueError(f"pair {k}: 判断 must be A, B or 平, not {choice!r}")
    return choice, reason.strip()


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


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "reveal"):
        command = commands.add_parser(name)
        command.add_argument("--run-id", required=True)
        command.add_argument("--root", type=Path, default=ARTIFACT_ROOT,
                             help=f"artifact root (default: {ARTIFACT_ROOT})")
    args = parser.parse_args(argv)
    operation = prepare if args.command == "prepare" else reveal
    print(json.dumps(operation(args.run_id, args.root), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
