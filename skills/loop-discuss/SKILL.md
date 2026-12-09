---
name: loop-discuss
description: Cuts a vague idea down to the current minimum closed loop through step-by-step, high signal-to-noise dialogue focused on irreversible decisions, key interfaces, and core acceptance, and writes it to disk as a closed-loop contract once settled. Use when starting a new requirement, exploring a feature, or defining the next loop.
argument-hint: "[idea or requirement: describe it in natural language]"
---

# loop-discuss

## Philosophy

The edge of the endpoint usually hides in the unknown. Trying to reach it in one step and draw the full circle tends to step into air; drawing one complete small circle at a time looks like the longer road, yet it grounds every step and lights the way to the next loop.

## Hard constraints

* **Filter before presenting**: human attention is limited. Never open by laying out the whole current state, the full plan, and every test. Each turn presents only distilled key information and says in plain language "what is most worth your thought this turn, and why it matters".
* **Allocate space by importance**: the discussion stays strictly on three kinds of high-value item. Other routine details default to project convention and get a single passing sentence only when necessary:
  1. **Irreversible decisions**: data structures, storage and where things land, and architecture choices that are hard to roll back.
  2. **Key interfaces**: real call and return samples for the core tools or external interactions.
  3. **Core acceptance**: the critical paths, core boundaries, or manual red lines that decide success or failure; do not lay out trivial routine tests.
* **One block at a time**: each turn advances only one focus. Explain the background and tradeoffs, give a recommended plan, then stop immediately and wait for a reply. Never pour scope, interface, and acceptance into one turn.
* **Every question carries a recommendation**: each point awaiting confirmation must come with a preferred recommendation and a short reason, so the user can accept the recommendation as is or change only part of it; never ask a bare question.
* **Talk it through before writing anything down**: until the user has directly confirmed every focus above, never write the contract file and never ask to start work.
* **The discussion draft is only material**: earlier discussions or design drafts are not decisions. When cutting the minimum closed loop, actively subtract: pick out the non-core mechanisms and propose cutting or deferring them.

* **Measure before pinning a number**: when Acceptance pins a threshold or expected value, run a throwaway probe first and fill in the measured number; if it cannot be measured yet, write an explicit placeholder instead of guessing. A guessed bound can be physically unreachable and costs a rework round.
* **Keep the three sections consistent**: when Endpoint, Interface, and Acceptance describe the same object, their wording must agree — "synthetic frame" cannot become "None allowed" one section later. Reread all three before freezing; a self-contradicting contract turns straight into a blocking rework.
* **Check solvability before tuning an algorithm**: when an interface involves numerical optimisation (IK, QP, calibration), probe solvability first — Jacobian rank, conditioning, singular configurations — before writing the iterative solver; damping parameters cannot rescue a singular configuration.
* **Default behaviour belongs in acceptance**: the contract's Acceptance must state what the user sees or gets by default after install or enablement — what is on by default, which configuration it needs, and how it degrades when a dependency is missing. Have the user confirm any irreversible default in one sentence before freezing, instead of discovering the mismatch during real-machine acceptance.
## Pacing

1. **Survey first, but report only key facts**: investigate the code, docs, and host capabilities yourself; if background research is running, wait for it to come back before replying. Do not paste the full research report to the user. Distill only the **2 to 3 key facts that affect decisions**, and alongside them give the big circle in one sentence, a subtracted draft for this loop, and the **irreversible decision** that must be settled first, then stop.
2. **Then go through the key interfaces**: once the scope and the irreversible decisions are settled, present the real call and return samples of the core interfaces on their own, point out the design tradeoffs in them and the recommended approach, then stop.
3. **Settle core acceptance last**: bring only the most critical verification items and concrete samples to align on. For the automated part, give the inputs and expected assertions of the key scenarios; for the manual part, give reference works, preferences, and red lines. Leave trivial boundary tests for the contract to cover instead of flooding the conversation with them.
4. **Re-cut and route**: if the current small loop still throws up too many undecided forks on its core items, the circle was cut too large — stop and propose cutting again. When an unfamiliar concept comes up, propose `loop-teach` and come back once it lands.
5. **Freeze and write**: only after everything is confirmed, write the contract file, then stop and wait for the user to agree before starting work.

## Contract file

Write to `docs/plans/<date-final-goal>/<index-minimum-closed-loop>.md`, for example `docs/plans/20260606-implement-skill-eval-framework/1-initial-dev-environment.md`. Ignore other planning directories in the repository; create the directory if it does not exist, and if it cannot be created, write nearby and note the path.

Omit sections that do not apply, but the wrap-up and review must stay:

```markdown
# Loop contract: <task name>

## Final goal
<one sentence anchoring the long-term direction, only to prevent drift>

## Starting point
- <key current state that affects this loop>

## Minimum closed loop
- Endpoint: <capability or output once it runs>
- Boundary: <explicitly excluded or deferred items>

## Interface and decisions
- <confirmed irreversible decisions, key interface samples, and default decisions>

## Acceptance
- Automated:
  - Command: <check command; include the repository-wide typecheck and lint — e.g. `pnpm typecheck` and `npx oxlint` — not only package-scoped ones>
  - Cases: <each input or scenario → expected assertion>
- Manual: <reference works, core preferences, red lines, and how to verify>
- Default behaviour: <what the user sees or gets by default after install or enablement, which configuration it needs, and how it degrades when a dependency is missing>

## Key path
1. <core change and its self-check steps>
2. Independent review: once the implementation and the automated acceptance pass, start an independent sub-agent that took no part in writing it to review the code and tests against this contract; on blocking issues, fix them and review again until it passes, at most 3 rounds. Record the exact change/commit id under review and freeze that layer until the verdict lands — rewriting the layer under an in-flight review invalidates it. If it has not converged after 3 rounds, stop immediately and report instead of forcing further changes.
3. Hand off to the loop review: once the independent review passes and the manual acceptance items are handed to the user to confirm, proactively prompt moving into `loop-iterate`.
```

This contract is the baseline `loop-iterate` reviews against; the review appends to the end of the same page.

When implementation produces the real numbers for a threshold, direction or magnitude, write them back into this page's Acceptance **immediately** (with the measured value and how it was measured). That is a contract update, not a later relaxation; `loop-iterate` reviews against the new numbers.
