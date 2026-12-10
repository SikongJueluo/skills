---
name: code-craft
description: A contract-first standard for writing code. Use it before implementing a feature or a fix, before refactoring code, and before writing tests; also use it when trimming code you just wrote that accumulated defensive guards, silent fallbacks, speculative abstractions, or unrelated changes. Write against the verified contract and the current requirement rather than patching around uncertainty. Not an independent review or a merge decision; to review a diff, use code-craft-review.
argument-hint: "[optional focus: the task, file, or decision]"
---

# code-craft

Write code that satisfies the current requirement directly, with evidence behind it. **Do not turn your own uncertainty into runtime complexity.**

The quality bar is [references/standards.md](references/standards.md). Read it before the first edit; this page is the working procedure.

## 1. Establish the local contract

Read the project's rules (AGENTS.md, CLAUDE.md, docs, lint, tests) and the code you are about to change. For every interface that changes how the implementation behaves, establish its guarantee: declaration, implementation, boundary validation, tests, docs. Callers show usage, not the guarantee.

Investigate until the decision is settled, not until the repository is understood. When a question remains open, report that unknown rather than picking a contract and then defending it in code.

Changing the shape of an error — a different type, a wrapper, a friendlier message — changes the guarantee every caller holds: the tests and docs that catch the old type belong in the same change, or a "skip when the precondition is missing" path decays into a failure. A gate should not enumerate the files it needs either — run the real precondition once and let it fail closed.

Completion: for every guarantee you rely on or guard, you can name its source; the open questions that would change behavior are stated, not coded around.

## 2. Implement the current need

Under the standards, write the simplest direct implementation that satisfies the task. Any new guard, default, retry, wrapper, config, or layer needs a fact it serves. Let errors travel through the project's existing mechanism, unless this code is the one that owns the recovery.

Put the judgment into the shape of the code, not into a justification report or design notes.

When one quantity is measured in two places — a coarse scan and a per-step check, a cached value and a recomputed one — exactly one of them decides. The other may explain and advise, nothing more. Two judges at different resolutions eventually fight, and the verdict turns into whichever finished first.

One parameter controls one thing. When it necessarily derives others — a duration deriving a frame count, a sampling density, a real speed — compute the derived values in code and check each of them; never let the nominal value stand in for the derived one. A nominal duration is not a real frame interval.

Completion: every branch and abstraction you add has a reason in the present, and the diff holds nothing the requirement does not need.

## 3. Trim and verify

Reread your own diff and hunt for code that exists to satisfy uncertainty rather than a requirement. Choose the clearer shape over the shorter one. Run the checks the project requires (format, lint, typecheck, tests) and know their result.

Completion: the diff is one you would defend in review, and the verification result is known — or its absence is reported.

## 4. Rework

When review sends the same class of defect back a second time, decide whether something was missed or the cut was wrong. A repeating class means the cut is wrong: stop, refactor so the judgment lives in one place, delete the duplicate, and rerun the same acceptance. A third patch spends review rounds on design debt.

Completion: after the rework the same class has one place left to change; if two consecutive rounds fixed the same class, the diff removes a judgment or a duplicate layer instead of adding another check.
