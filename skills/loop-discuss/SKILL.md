---
name: loop-discuss
description: Cuts a vague idea down to the current minimum closed loop through multi-turn dialogue, aligning the endpoint, the interface shape, and concrete acceptance cases, and writes it to disk as a closed-loop contract once settled. Use when starting a new requirement, exploring a feature, or defining the next loop.
argument-hint: "[idea or requirement: describe it in natural language]"
---

# loop-discuss

## Philosophy

The edge of the endpoint usually hides in the unknown. Trying to reach it in one step and draw the full circle tends to step into air; drawing one complete small circle at a time looks like the longer road, yet it grounds every step and lights the way to the next loop.

## Hard constraints

* **Talk it through before writing anything down**: until the scope, the external interface shape, the concrete acceptance cases, and the key tradeoffs are all confirmed with the user in person, never write the contract file and never ask to start work.
* **Multi-turn, pausing in stages**: each turn advances only the current focus, then stops for the user right after the draft and the questions. Never run the whole flow in a single turn.
* **Every question carries a recommendation**: each open question must come with a preferred recommendation and a short reason, so the user can decide by taking the recommendation or changing only part of it; never ask a bare question.
* **The discussion draft is only material**: a design draft or earlier discussion the user supplies is not a decision. When cutting the minimum closed loop, actively subtract: pick out the non-core mechanisms and propose cutting or deferring them.
* **Separate defaults from must-discuss**: internal code structure and project convention can be defaulted. The loop's endpoint and its not-doing boundary, the external tool and interface shape, the core tradeoffs, and the concrete test cases are must-discuss items and must not be folded into defaults.
* **No abstract generalities**: discussing an interface requires real call and return samples; discussing automated acceptance requires concrete inputs and expected assertions, never just "covers the main paths and boundaries".

## Discussion rhythm

1. **Survey and cut the loop**: investigate the code, docs, host capabilities, and current state yourself first; if background research is running, wait for it to come back before replying to the user. The first turn does only three things and then stops: list the verified starting facts, restate the big circle in one sentence and propose a subtracted draft for this loop, and ask about scope and tradeoffs with recommended answers.
2. **Talk through the interface and acceptance**: once scope is settled, work through the external interface samples, the key design tradeoffs, and the concrete acceptance criteria. For the automatable part, settle test input, assertion, and check command one by one; for the rest, align on reference works, core preferences, and red lines, and judge quickly with a prototype.
3. **Re-cut and route**: if the current small loop spawns open questions beyond control, the circle was cut too large — stop and propose cutting again. When the user is unfamiliar with a concept, propose `loop-teach` and come back once it lands.
4. **Freeze and write**: only after every must-discuss item is confirmed without objection, write the contract document and stop; start work only after the user agrees.

## Contract file

Write to `docs/plan/<date-final-goal>/<index-minimum-closed-loop>.md`, for example `docs/plan/20260606-implement-skill-eval-framework/1-initial-dev-environment.md`. Ignore other planning directories in the repository; create the directory if it does not exist, and if it cannot be created, write nearby and note the path.

Omit sections that do not apply, but the **wrap-up and review** must stay:

```markdown
# Loop contract: <task name>

## Final goal
<one sentence anchoring the long-term direction, only to prevent drift>

## Starting point
- <verified current state>

## Minimum closed loop
- Endpoint: <capability or output once it runs>
- Boundary: <explicitly excluded or deferred items>

## Interface and decisions
- <confirmed interface samples, key tradeoffs, and default decisions>

## Acceptance
- Automated:
  - Command: <check command>
  - Cases: <each input/scenario → expected assertion>
- Manual: <reference works, core preferences, red lines, and how to verify>

## Key path
1. <core change and its self-check steps>
2. Independent review: once the implementation and the automated acceptance pass, start an independent sub-agent that took no part in writing it to review the code and tests against this contract; on blocking issues, fix them and review again until it passes, at most 3 rounds. If it has not converged after 3 rounds, stop immediately and report instead of forcing further changes.
3. Hand off to the loop review: once the independent review passes and the manual acceptance items are handed to the user to confirm, proactively prompt moving into `loop-iterate`.
```

This contract is the baseline `loop-iterate` reviews against; the review appends to the end of the same page.
