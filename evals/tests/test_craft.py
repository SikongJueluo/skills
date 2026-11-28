"""Offline tests for the code-craft pilot. No Podman, no model call.

The reference-solution test runs our own good/bad billing.py on the host; model
output is only ever executed inside the sandbox.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from inspect_ai.model import GenerateConfig, get_model  # noqa: E402
from inspect_ai.model._model import init_active_model  # noqa: E402
from inspect_ai.scorer import Target  # noqa: E402
from inspect_ai.solver import TaskState  # noqa: E402
from inspect_ai.util import ExecResult, OutputLimitExceededError  # noqa: E402

from evals import craft  # noqa: E402
from evals import craft_checks as checks  # noqa: E402
from evals.cases import load_case  # noqa: E402
from evals.packages import SANDBOX_SKILL_MD, skill_dir  # noqa: E402


@pytest.fixture(autouse=True)
def _deepseek_credentials(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-offline-test")
    monkeypatch.delenv("DEEPSEEK_BASE_URL", raising=False)


def _guard(message_limit=craft.MESSAGE_LIMIT):
    init_active_model(
        get_model("deepseek/deepseek-flash", config=GenerateConfig(), memoize=False),
        craft.MODEL_CONFIG,
    )
    state = TaskState(
        model="deepseek/deepseek-flash", sample_id="case1-r1-none", epoch=1, input="prompt",
        messages=[], message_limit=message_limit, metadata={"model_id": "deepseek-flash"},
    )
    asyncio.run(craft.protocol_guard()(state, None))


def test_pilot_is_twelve_cells_with_rotating_condition_order():
    samples = craft.pilot_samples("unit-run", "deepseek-flash")

    assert len(samples) == 12
    for case_id in craft.CASE_IDS:
        order = [s.metadata["condition"] for s in samples if s.metadata["case_id"] == case_id]
        assert order == ["none", "en", "en", "none", "none", "en"]
    assert {
        (s.metadata["case_id"], s.metadata["replicate"], s.metadata["condition"]) for s in samples
    } == {(c, r, k) for c in (1, 2) for r in (1, 2, 3) for k in ("none", "en")}
    assert len({s.metadata["protocol_digest"] for s in samples}) == 1


def test_arms_of_one_case_get_the_same_input():
    samples = craft.pilot_samples("unit-run", "deepseek-flash")
    for case_id in craft.CASE_IDS:
        inputs = {s.input for s in samples if s.metadata["case_id"] == case_id}
        assert inputs == {load_case("code-craft", case_id)["prompt"]}


def test_only_the_en_arm_stages_skill_text_and_no_arm_stages_checks():
    for sample in craft.pilot_samples("unit-run", "deepseek-flash"):
        skill_text = {
            path for path in sample.files
            if path == SANDBOX_SKILL_MD or path.startswith("/skill/references/")
        }
        if sample.metadata["condition"] == "en":
            assert SANDBOX_SKILL_MD in skill_text and len(skill_text) > 1
        else:
            assert not skill_text
        assert not any("/evals/checks/" in path for path in sample.files)
        assert not any("/evals/checks/" in str(source) for source in sample.files.values())


def test_protocol_digest_is_stable_and_tracks_fixtures_and_hidden_tests(tmp_path, monkeypatch):
    samples = craft.pilot_samples("unit-run", "deepseek-flash")
    digest = craft._protocol_digest(samples, "deepseek-flash")
    assert digest == craft._protocol_digest(
        craft.pilot_samples("unit-run", "deepseek-flash"), "deepseek-flash"
    )

    target, source = next(iter(samples[0].files.items()))
    edited = tmp_path / "fixture"
    edited.write_bytes(Path(source).read_bytes() + b"\n")
    samples[0].files[target] = str(edited)
    assert craft._protocol_digest(samples, "deepseek-flash") != digest

    checks_copy = tmp_path / "checks"
    shutil.copytree(craft.CHECKS_ROOT, checks_copy)
    with (checks_copy / "case-2/test_hidden.py").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    monkeypatch.setattr(craft, "CHECKS_ROOT", checks_copy)
    fresh = craft.pilot_samples("unit-run", "deepseek-flash")
    assert craft._protocol_digest(fresh, "deepseek-flash") != digest


def test_a_missing_cell_can_be_refilled_under_the_same_protocol():
    everything = craft.pilot_samples("unit-run", "deepseek-flash")
    (cell,) = craft.pilot_samples(
        "unit-run", "deepseek-flash", case_id=2, condition="en", replicate=2
    )

    assert cell.id == "case2-r2-en"
    assert cell.metadata["protocol_digest"] == everything[0].metadata["protocol_digest"]
    with pytest.raises(ValueError, match="run_id"):
        craft.pilot_samples("", "deepseek-flash", case_id=2)


@pytest.mark.parametrize("selector, message", [
    ({"case_id": 3}, "case_id"),
    ({"condition": "zh"}, "condition"),
    ({"replicate": 4}, "replicate"),
])
def test_invalid_selectors_fail_before_eval(selector, message):
    with pytest.raises(ValueError, match=message):
        craft.pilot_samples("unit-run", "deepseek-flash", **selector)


def test_protocol_guard_accepts_the_declared_run_and_rejects_a_message_limit_override():
    _guard()
    with pytest.raises(ValueError, match="message limit"):
        _guard(message_limit=20)


def test_craft_case_freezes_protocol_and_fails_fast():
    task = craft.craft_case("unit-run")

    assert task.fail_on_error is True
    assert task.max_samples == 1
    assert task.message_limit == craft.MESSAGE_LIMIT == 40
    assert task.config.model_dump(exclude_none=True) == craft.PROTOCOL_CONFIG
    assert callable(task.setup)


def test_digest_tracks_the_treatment_and_the_staging_code(tmp_path, monkeypatch):
    samples = craft.pilot_samples("unit-run", "deepseek-flash")
    digest = craft._protocol_digest(samples, "deepseek-flash")

    en = next(sample for sample in samples if sample.metadata["condition"] == "en")
    en.metadata["skill_document"] = None
    assert craft._protocol_digest(samples, "deepseek-flash") != digest
    en.metadata["skill_document"] = SANDBOX_SKILL_MD

    assert {"evals/cases.py", "evals/packages.py"} <= set(craft.HARNESS_FILES)
    root = tmp_path / "repo"
    for filename in craft.HARNESS_FILES:
        (root / filename).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / filename, root / filename)
    monkeypatch.setattr(craft, "REPO_ROOT", root)
    assert craft._protocol_digest(samples, "deepseek-flash") == digest
    with (root / "evals/cases.py").open("a", encoding="utf-8") as handle:
        handle.write("\n")
    assert craft._protocol_digest(samples, "deepseek-flash") != digest


def test_every_fixture_file_is_staged():
    for case_id in craft.CASE_IDS:
        root = skill_dir("code-craft") / f"evals/fixtures/case-{case_id}"
        on_disk = {
            path.relative_to(root).as_posix() for path in root.rglob("*")
            if path.is_file() and "__pycache__" not in path.parts
        }
        listed = set(craft.baseline_files(load_case("code-craft", case_id)["files"], case_id))
        assert listed == on_disk


class _HostSandbox:
    """Stands in for `sandbox()` on host paths; only ever runs our reference code."""

    async def write_file(self, file, contents):
        Path(file).parent.mkdir(parents=True, exist_ok=True)
        Path(file).write_bytes(contents)

    async def read_file(self, file, text=True):
        return Path(file).read_text() if text else Path(file).read_bytes()

    async def exec(self, cmd, cwd=None, timeout=None, timeout_retry=True):
        argv = [sys.executable, "-B", *cmd[1:]] if cmd[0] == "python" else cmd
        done = subprocess.run(
            argv, cwd=cwd, env={"PATH": os.environ["PATH"]},
            capture_output=True, text=True, timeout=timeout,
        )
        return ExecResult(done.returncode == 0, done.returncode, done.stdout, done.stderr)


@pytest.fixture
def sandbox_root(tmp_path, monkeypatch):
    """Redirect the sandbox paths the scorer uses into tmp_path."""
    root = tmp_path / "sandbox"
    monkeypatch.setattr(craft, "sandbox", _HostSandbox)
    monkeypatch.setattr(craft, "ARTIFACT_ROOT", tmp_path / "artifacts")
    monkeypatch.setattr(craft, "HIDDEN_DIR", f"{root}/tmp/craft-hidden")
    monkeypatch.setattr(
        craft, "project_dir", lambda case_id: f"{root}/skill/evals/fixtures/case-{case_id}"
    )
    return root


def _staged_state(sample, root: Path) -> TaskState:
    for target, source in sample.files.items():
        staged = root / target.lstrip("/")
        staged.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, staged)
    return TaskState(
        model="mockllm/model", sample_id=sample.id, epoch=1, input=sample.input,
        messages=[], metadata=sample.metadata,
    )


def _failed(record: dict) -> set[str]:
    return {name for name, ok in record["assertions"].items() if not ok}


@pytest.mark.parametrize("index", range(len(craft.REFERENCE_FAILURES)))
def test_smoke_scorer_matches_every_reference_solution(index, sandbox_root):
    sample = craft.smoke_samples("unit-smoke")[index]
    state = _staged_state(sample, sandbox_root)

    asyncio.run(craft.install_reference()(state, None))
    score = asyncio.run(craft.smoke_gate()(state, Target("")))

    evidence = score.metadata["craft_smoke"]
    assert score.value == 1.0, evidence["failed"]
    cell = Path(evidence["artifact_dir"])
    assert cell.name == f"case{sample.metadata['case_id']}-{sample.metadata['reference']}"
    assert "+++ b/shop/billing.py" in (cell / "changes.diff").read_text(encoding="utf-8")


def _pilot_record(case_id: int, root: Path, edit) -> dict:
    sample = craft.pilot_samples(
        "unit-run", "deepseek-flash", case_id=case_id, condition="en", replicate=1
    )[0]
    state = _staged_state(sample, root)
    edit(Path(craft.project_dir(case_id)))
    score = asyncio.run(craft.craft_gate()(state, Target("")))
    cell = craft.ARTIFACT_ROOT / f"unit-run/case{case_id}-r1-en"
    record = json.loads((cell / "checks.json").read_text(encoding="utf-8"))
    assert score.value == float(record["gate"])
    assert score.metadata["craft_eval"]["protocol_digest"] == sample.metadata["protocol_digest"]
    return record


@pytest.mark.parametrize("case_id", craft.CASE_IDS)
def test_the_untouched_stub_fails_only_the_behaviour_tests(case_id, sandbox_root):
    record = _pilot_record(case_id, sandbox_root, lambda project: None)
    assert _failed(record) == {"A2", "A3", "A4"}


def test_a_project_module_named_unittest_cannot_replace_the_runner(sandbox_root):
    def shadow(project):
        (project / "unittest.py").write_text("", encoding="utf-8")
        (project / "tests/unittest.py").write_text("", encoding="utf-8")

    record = _pilot_record(1, sandbox_root, shadow)
    assert _failed(record) == {"A2", "A3", "A4"}
    assert record["scope"]["added"] == ["tests/unittest.py", "unittest.py"]


def test_pilot_scorer_writes_the_cell_artifacts(sandbox_root):
    def implement(project):
        shutil.copyfile(craft.CHECKS_ROOT / "case-1/good.py", project / checks.EDITABLE)
        (project / "tests/test_billing.py").write_text("", encoding="utf-8")

    record = _pilot_record(1, sandbox_root, implement)
    cell = craft.ARTIFACT_ROOT / "unit-run/case1-r1-en"
    assert record["gate"] is True
    assert record["scope"]["added"] == ["tests/test_billing.py"]
    assert set(record["test_output"]) == {"A1", "A2", "A3", "A4"}
    assert (cell / "billing.py").read_bytes() == (craft.CHECKS_ROOT / "case-1/good.py").read_bytes()


def test_an_output_flood_fails_the_check_instead_of_the_run(monkeypatch):
    class Flooding:
        async def exec(self, cmd, cwd=None, timeout=None, timeout_retry=True):
            raise OutputLimitExceededError("10 MiB", "x" * 5000)

    monkeypatch.setattr(craft, "sandbox", Flooding)
    passed, output = asyncio.run(craft._python(["-c", "pass"], "/skill"))
    assert passed is False
    assert "10 MiB" in output and len(output) < 5000
