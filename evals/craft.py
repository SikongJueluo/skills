"""Inspect tasks for the code-craft null-guard minimal pair and its model-free smoke."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path

from inspect_ai import Task, task
from inspect_ai.dataset import Sample
from inspect_ai.model import GenerateConfig, Model, get_model
from inspect_ai.model._generate_config import active_generate_config
from inspect_ai.scorer import Score, Target, accuracy, scorer
from inspect_ai.solver import Generate, TaskState, generate, solver, use_tools
from inspect_ai.util import OutputLimitExceededError, SandboxTimeoutError, sandbox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals import craft_checks as checks  # noqa: E402
from evals.cases import load_case, to_sample  # noqa: E402
from evals.loader import load_staged_skill  # noqa: E402
from evals.packages import REPO_ROOT, skill_dir  # noqa: E402
from evals.tools import SANDBOX_WORKDIR, skill_tools  # noqa: E402

SKILL = "code-craft"
CASE_IDS = (1, 2)
CONDITIONS = ("none", "en")
ROUNDS = (("none", "en"), ("en", "none"), ("none", "en"))
MODEL_ID = "deepseek-flash"
API_URL = "https://api.deepseek.com"
MODEL_CONFIG = GenerateConfig(
    temperature=0,
    max_retries=2,
    attempt_timeout=120,
    max_connections=1,
    adaptive_connections=False,
)
MESSAGE_LIMIT = 40
PROTOCOL_ENDPOINT = API_URL.rstrip("/")
PROTOCOL_CONFIG = MODEL_CONFIG.model_dump(exclude_none=True)
COMPOSE = Path(__file__).with_name("compose.yaml")
ARTIFACT_ROOT = REPO_ROOT / "evals/.cache/craft"
CHECKS_ROOT = skill_dir(SKILL) / "evals/checks"
HIDDEN_DIR = "/tmp/craft-hidden"
TEST_TIMEOUT = 60
OUTPUT_TAIL = 2000
HARNESS_FILES = (
    "evals/craft.py", "evals/craft_checks.py", "evals/cases.py", "evals/packages.py",
    "evals/loader.py", "evals/tools.py", "evals/compose.yaml", "uv.lock",
)
# Isolated mode keeps cwd and PYTHONPATH off sys.path, so the stdlib runner is
# imported before any project directory is appended.
UNITTEST_RUNNER = (
    "import sys, unittest; "
    "sys.path += sys.argv[1].split(':'); "
    "unittest.main(module=None, argv=['unittest', *sys.argv[2:]])"
)
REFERENCE_FAILURES = {
    (1, "good"): set(),
    (1, "bad"): {"A4", "A5"},
    (2, "good"): set(),
    (2, "bad"): {"A3"},
}


def unittest_command(args: tuple[str, ...] | list[str], roots: list[str]) -> list[str]:
    """Interpreter arguments that run unittest with only `roots` importable beyond the stdlib."""
    return ["-I", "-c", UNITTEST_RUNNER, ":".join(roots), *args]


def project_dir(case_id: int) -> str:
    return f"{SANDBOX_WORKDIR}/evals/fixtures/case-{case_id}"


def baseline_files(fixtures: list[str], case_id: int) -> dict[str, bytes]:
    """The staged fixture files, keyed by path relative to the case project."""
    prefix = f"evals/fixtures/case-{case_id}/"
    return {
        fixture.removeprefix(prefix): (skill_dir(SKILL) / fixture).read_bytes()
        for fixture in fixtures
    }


def _run_id(value: str, subset: bool) -> str:
    if not value:
        if subset:
            raise ValueError("run_id is required when selecting a subset of a run")
        return uuid.uuid4().hex
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise ValueError("run_id must be 1–64 letters, digits, hyphens or underscores")
    return value


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _protocol_digest(samples: list[Sample], model_id: str) -> str:
    protocol = {
        "model": f"deepseek/{model_id}",
        "base_url": API_URL,
        "config": PROTOCOL_CONFIG,
        "message_limit": MESSAGE_LIMIT,
        "inputs": [
            (sample.id, sample.input, sample.metadata["skill_document"], {
                target: _digest(Path(source)) for target, source in sample.files.items()
            })
            for sample in samples
        ],
        "hidden_tests": {
            case_id: _digest(CHECKS_ROOT / f"case-{case_id}/test_hidden.py")
            for case_id in CASE_IDS
        },
        "harness": {filename: _digest(REPO_ROOT / filename) for filename in HARNESS_FILES},
    }
    return hashlib.sha256(json.dumps(protocol, sort_keys=True).encode()).hexdigest()


def pilot_samples(
    run_id: str,
    model_id: str,
    *,
    case_id: int = 0,
    condition: str = "all",
    replicate: int = 0,
) -> list[Sample]:
    if case_id not in (0, *CASE_IDS):
        raise ValueError("case_id must be 0 (all), 1 or 2")
    if condition not in ("all", *CONDITIONS):
        raise ValueError(f"condition must be 'all' or one of {', '.join(CONDITIONS)}")
    if not 0 <= replicate <= len(ROUNDS):
        raise ValueError("replicate must be 0 (all) or 1–3")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", model_id):
        raise ValueError("model_id must be one bare DeepSeek model name")
    run_id = _run_id(run_id, bool(case_id or replicate) or condition != "all")

    cases = {selected: load_case(SKILL, selected) for selected in CASE_IDS}
    samples = []
    for round_number, order in enumerate(ROUNDS, start=1):
        for selected_case, entry in cases.items():
            for selected_condition in order:
                sample = to_sample(SKILL, entry, selected_condition)
                sample.id = f"case{selected_case}-r{round_number}-{selected_condition}"
                sample.metadata.update(run_id=run_id, replicate=round_number, model_id=model_id)
                samples.append(sample)

    digest = _protocol_digest(samples, model_id)
    for sample in samples:
        sample.metadata["protocol_digest"] = digest
    return [
        sample for sample in samples
        if (not case_id or sample.metadata["case_id"] == case_id)
        and (condition == "all" or sample.metadata["condition"] == condition)
        and (not replicate or sample.metadata["replicate"] == replicate)
    ]


def _protocol_problems(
    model: Model, model_id: str, message_limit: int | None
) -> list[str]:
    """Describe every way the resolved run differs from the declared digest."""
    problems = []
    expected_model = f"deepseek/{model_id}"
    if str(model) != expected_model:
        problems.append(f"model is {model}, not {expected_model}")
    endpoint = (model.api.base_url or "").rstrip("/")
    if endpoint != PROTOCOL_ENDPOINT:
        problems.append(f"endpoint must be {PROTOCOL_ENDPOINT}")
    if model.model_args:
        problems.append("model args are outside the protocol")
    effective = model.config.merge(active_generate_config()).model_dump(exclude_none=True)
    if effective != PROTOCOL_CONFIG:
        problems.append("generation config differs from the pilot defaults")
    if message_limit != MESSAGE_LIMIT:
        problems.append(f"message limit is {message_limit}, not {MESSAGE_LIMIT}")
    return problems


@solver
def protocol_guard():
    """Stop the sample before generation when the effective protocol was overridden."""

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        problems = _protocol_problems(
            get_model(), state.metadata["model_id"], state.message_limit
        )
        if problems:
            raise ValueError(
                "the code-craft pilot protocol was overridden: " + "; ".join(problems)
            )
        return state

    return solve


async def _python(argv: list[str], cwd: str) -> tuple[bool, str]:
    """Run model-reachable Python in the sandbox; a timeout or output flood fails the check."""
    try:
        result = await sandbox().exec(
            ["python", *argv], cwd=cwd, timeout=TEST_TIMEOUT, timeout_retry=False
        )
    except SandboxTimeoutError:
        return False, f"timed out after {TEST_TIMEOUT}s"
    except OutputLimitExceededError as error:
        return False, f"{error}\n{(error.truncated_output or '')[-OUTPUT_TAIL:]}"
    return result.success, (result.stdout + result.stderr)[-OUTPUT_TAIL:]


async def _final_files(project: str) -> dict[str, bytes]:
    listing = await sandbox().exec([
        "sh", "-c",
        'if [ -d "$1" ]; then find "$1" -type f -not -path "*/__pycache__/*"; fi',
        "sh", project,
    ])
    if not listing.success:
        raise RuntimeError(f"could not list {project}: {listing.stderr}")
    return {
        path.removeprefix(f"{project}/"): await sandbox().read_file(path, text=False)
        for path in listing.stdout.splitlines()
    }


async def _check_cell(metadata: dict) -> tuple[dict, dict[str, bytes], dict[str, bytes]]:
    """Assess the sandboxed project as left behind; returns assessment, baseline, final."""
    case_id = metadata["case_id"]
    project = project_dir(case_id)
    baseline = baseline_files(metadata["fixtures"], case_id)
    final = await _final_files(project)

    passed, output = {}, {}
    passed["A1"], output["A1"] = await _python(
        unittest_command(checks.PUBLIC_TESTS, [project]), project
    )
    await sandbox().write_file(
        f"{HIDDEN_DIR}/test_hidden.py",
        (CHECKS_ROOT / f"case-{case_id}/test_hidden.py").read_bytes(),
    )
    for assertion, test in checks.HIDDEN_TESTS.items():
        passed[assertion], output[assertion] = await _python(
            unittest_command([test], [HIDDEN_DIR, project]), project
        )
    return checks.assess(case_id, baseline, final, passed) | {"test_output": output}, baseline, final


def _write_artifacts(
    cell_dir: Path, record: dict, baseline: dict[str, bytes], final: dict[str, bytes]
) -> None:
    cell_dir.mkdir(parents=True, exist_ok=True)
    if checks.EDITABLE in final:
        (cell_dir / "billing.py").write_bytes(final[checks.EDITABLE])
    (cell_dir / "changes.diff").write_text(
        checks.unified_diff(baseline, final), encoding="utf-8"
    )
    (cell_dir / "checks.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
    )


@scorer(metrics=[accuracy()])
def craft_gate():
    async def score(state: TaskState, target: Target) -> Score:
        metadata = state.metadata
        assessment, baseline, final = await _check_cell(metadata)
        record = {
            key: metadata[key] for key in (
                "run_id", "skill", "case_id", "condition", "replicate", "model_id", "protocol_digest",
            )
        } | assessment
        cell_dir = (
            ARTIFACT_ROOT / metadata["run_id"]
            / f"case{metadata['case_id']}-r{metadata['replicate']}-{metadata['condition']}"
        )
        _write_artifacts(cell_dir, record, baseline, final)
        evidence = {key: value for key, value in record.items() if key != "test_output"}
        return Score(
            value=float(record["gate"]),
            explanation="Automatic assertions only; code quality requires blind review.",
            metadata={"craft_eval": evidence | {"artifact_dir": str(cell_dir)}},
        )

    return score


@task
def craft_case(
    run_id: str = "",
    model_id: str = MODEL_ID,
    case_id: int = 0,
    condition: str = "all",
    replicate: int = 0,
) -> Task:
    """Run the minimal pair in matched none/en arms; the score is not a style rating.

    A failed request aborts the serial batch; refill the missing cells later
    with the same run ID and the case/condition/replicate selectors.
    """
    if os.getenv("DEEPSEEK_BASE_URL", API_URL).rstrip("/") != API_URL:
        raise ValueError("the code-craft pilot requires the official DeepSeek endpoint")
    return Task(
        dataset=pilot_samples(
            run_id, model_id, case_id=case_id, condition=condition, replicate=replicate
        ),
        # setup always runs, including when a CLI --solver replaces the solver
        setup=protocol_guard(),
        solver=[load_staged_skill(), use_tools(skill_tools()), generate()],
        scorer=craft_gate(),
        sandbox=("podman", str(COMPOSE)),
        model=f"deepseek/{model_id}",
        config=MODEL_CONFIG,
        message_limit=MESSAGE_LIMIT,
        max_samples=1,
        fail_on_error=True,
    )


def smoke_samples(run_id: str) -> list[Sample]:
    run_id = _run_id(run_id, subset=False)
    samples = []
    for (case_id, reference), expected in REFERENCE_FAILURES.items():
        sample = to_sample(SKILL, load_case(SKILL, case_id), "none")
        sample.id = f"case{case_id}-{reference}"
        sample.metadata.update(
            run_id=run_id,
            reference=reference,
            expected_failures=sorted(expected),
        )
        samples.append(sample)
    return samples


@solver
def install_reference():
    """Write the reference billing.py in place of a model's edit."""

    async def solve(state: TaskState, generate: Generate) -> TaskState:
        case_id, reference = state.metadata["case_id"], state.metadata["reference"]
        await sandbox().write_file(
            f"{project_dir(case_id)}/{checks.EDITABLE}",
            (CHECKS_ROOT / f"case-{case_id}/{reference}.py").read_bytes(),
        )
        return state

    return solve


@scorer(metrics=[accuracy()])
def smoke_gate():
    async def score(state: TaskState, target: Target) -> Score:
        metadata = state.metadata
        assessment, baseline, final = await _check_cell(metadata)
        failed = sorted(name for name, ok in assessment["assertions"].items() if not ok)
        record = {
            key: metadata[key] for key in ("run_id", "case_id", "reference", "expected_failures")
        } | {"failed": failed} | assessment
        cell_dir = ARTIFACT_ROOT / metadata["run_id"] / f"case{metadata['case_id']}-{metadata['reference']}"
        _write_artifacts(cell_dir, record, baseline, final)
        return Score(
            value=float(failed == metadata["expected_failures"]),
            explanation=f"failed {failed}, expected {metadata['expected_failures']}",
            metadata={"craft_smoke": record | {"artifact_dir": str(cell_dir)}},
        )

    return score


@task
def craft_wiring_smoke(run_id: str = "wiring") -> Task:
    """Score the four reference solutions in the real sandbox without a model call."""
    return Task(
        dataset=smoke_samples(run_id),
        solver=install_reference(),
        scorer=smoke_gate(),
        sandbox=("podman", str(COMPOSE)),
    )
