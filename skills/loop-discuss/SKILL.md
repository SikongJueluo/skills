---
name: loop-discuss
description: Cuts a vague idea down to the current minimum closed loop through step-by-step, high signal-to-noise dialogue focused on the working principle, irreversible decisions, and automation-first core acceptance, and writes it to disk as a closed-loop contract once settled. Use when starting a new requirement, exploring a feature, or defining the next loop.
argument-hint: "[idea or requirement: describe it in natural language]"
---

# loop-discuss

## Philosophy

Aim high on the big circle, cut tight on the small one. The edge of the endpoint usually hides in the unknown, and trying to draw the full circle in one step tends to step into air, so draw one complete, verifiable small circle at a time to ground each step and light the way to the next. At the same time, set an ambitious final goal that raises the ceiling, so a conservative target does not box in the architecture.

## Hard constraints

* **Filter before presenting**: human attention is limited. Never open by laying out the whole current state, the full plan, and every test. Each turn presents only distilled key information and says in plain language "what is most worth your thought this turn, and why it matters".
* **Allocate space by importance**: keep the discussion strictly on three high-value items; handle internal implementation details and routine code design by project convention without spelling them out:
  1. **Working principle and irreversible decisions**: roughly how the approach works, data structures, storage and where things land, and architecture choices that are hard to roll back.
  2. **External boundaries and key interfaces**: show minimal call and return samples only when an interface fixes an external contract or carries a real tradeoff; do not expand routine internal signatures.
  3. **Automation-first core acceptance**: the critical paths and core assertions that decide success or failure; do not lay out trivial routine tests.
* **Minimise manual acceptance**: assign everything verifiable by scripts, tests, headless rendering, log assertions, or an independent sub-agent to automated acceptance; **omit manual acceptance by default**. Keep a manual item only for strong aesthetic/subjective judgement or an output that cannot be automated yet a human can judge at a glance, and have the agent hand over the sample directly (such as 1–2 screenshots or a minimal excerpt). Assume the user works in a remote terminal; never ask the human to run commands, switch environments, or inspect local GUI windows.
* **Make the big circle ambitious**: the final goal raises the ceiling rather than hedging safely. If the user starts with a conservative ultimate goal (such as "remove 1% of redundant code"), propose an ambitious, quantified version of the big circle in the first turn (such as "cut code size in half with zero feature loss") for confirmation, while still cutting the current small loop to the tightest verifiable first step toward it.
* **One block at a time**: each turn advances only one focus. Explain the background and tradeoffs, give a recommended plan, then stop immediately and wait for a reply. Never pour scope, interface, and acceptance into one turn.
* **Every question carries a recommendation**: each point awaiting confirmation must come with a preferred recommendation and a short reason, so the user can accept the recommendation as is or change only part of it; never ask a bare question.
* **Recap concrete scope in one short paragraph before freezing**: once all focuses are settled and before writing the contract file, restate in **one plain-language paragraph of 2–4 sentences** what this loop will change, what it will produce, and what it explicitly leaves out, so the user can sanity-check alignment at a glance — never turn it into a wall of spec items. Until the user has directly confirmed every focus and this recap, never write the contract file and never ask to start work.
* **The discussion draft is only material**: earlier discussions or design drafts are not decisions. When cutting the minimum closed loop, actively subtract: pick out the non-core mechanisms and propose cutting or deferring them.
* **Measure before pinning a number**: when Acceptance pins a threshold or expected value, run a throwaway probe first and fill in the measured number; if it cannot be measured yet, write an explicit placeholder ("measure during implementation and backfill") instead of guessing. A guessed bound can be physically unreachable and costs a rework round. Name the observer at each end of the interval (client call site, service log, filesystem watch) and give intervals measured from different observers distinct field names; a duration whose start point is undefined turns into a blocking rework.
* **Keep the three sections consistent**: when Endpoint, Interface, and Acceptance describe the same object, their wording must agree — "synthetic frame" cannot become "None allowed" one section later. Reread all three before freezing; a self-contradicting contract turns straight into a blocking rework.
* **Check solvability before tuning an algorithm**: when an interface involves numerical optimisation (IK, QP, calibration), probe solvability first — Jacobian rank, conditioning, singular configurations — before writing the iterative solver; damping parameters cannot rescue a singular configuration.
* **Default behaviour belongs in acceptance**: the contract's Acceptance must state what the user sees or gets by default after install or enablement — what is on by default, which configuration it needs, and how it degrades when a dependency is missing — and verify it automatically whenever possible. Have the user confirm any irreversible default in one sentence before freezing.

## Pacing

1. **Survey first, but report only key facts**: investigate the code, docs, and host capabilities yourself (use `loop-research` when external docs or interfaces need deeper verification); if background research is running, wait for it to come back before replying. Do not paste the full research report to the user. Distill only the **2 to 3 key facts that affect decisions**, and alongside them give an ambitious one-sentence big circle draft, a subtracted draft for this loop (with its rough working principle), and the **irreversible decision** that must be settled first, then stop.
2. **Then align on working principle and key boundaries**: once scope and irreversible decisions are settled, explain in plain language roughly how this loop works; present minimal call and return samples and the recommended approach only when an external contract or key interface has a real design tradeoff, then stop. If no interface fork needs confirmation, move straight to the next step.
3. **Settle core acceptance**: align only on the critical automated scenarios and expected assertions; if a genuinely non-automatable aesthetic or glanceable item remains, state how the sample will be handed over, otherwise omit manual acceptance. Leave trivial boundary tests for the contract to cover instead of flooding the conversation with them.
4. **Re-cut and route**: if the current small loop still throws up too many undecided forks on its core items, the circle was cut too large — stop and propose cutting again. When an unfamiliar concept comes up, propose `loop-teach` and come back once it lands.
5. **Short recap, then freeze and write**: after all focuses are confirmed, summarize in **2–4 sentences** what this loop will concretely do, produce, and exclude for the user to verify; once confirmed, write the contract file and stop to wait for agreement before starting work.

## Contract file

Write to `docs/plans/<date-final-goal>/<index-minimum-closed-loop>.md`, for example `docs/plans/20260606-implement-skill-eval-framework/1-initial-dev-environment.md`. Ignore other planning directories in the repository; create the directory if it does not exist, and if it cannot be created, write nearby and note the path.

Omit sections that do not apply (omit Manual when there are no manual acceptance items), but the wrap-up and review must stay:

```markdown
# Loop contract: <task name>

## Final goal
<one sentence anchoring an ambitious long-term direction that prevents drift and raises the ceiling>

## Starting point
- <key current state that affects this loop>

## Minimum closed loop
- Endpoint: <capability or output once it runs>
- Boundary: <explicitly excluded or deferred items>

## Principle and decisions
- <rough working principle, confirmed irreversible decisions, necessary key interface samples, and default decisions>

## Acceptance
- Automated:
  - Command: <check command; include the repository-wide typecheck and lint — e.g. `pnpm typecheck` and `npx oxlint` — not only package-scoped ones>
  - Cases: <each input or scenario → expected assertion>
- Default behaviour: <what the user sees or gets by default after install or enablement, which configuration it needs, and how it degrades when a dependency is missing; verified automatically where possible>
- Manual (keep only for strong aesthetics or glanceable judgement): <preferences, red lines, and how the agent hands over samples such as 1–2 screenshots>

## Key path
1. <core change and its self-check steps>
2. Independent review: once the implementation and the automated acceptance pass, start an independent sub-agent that took no part in writing it to review the code and tests against this contract; on blocking issues, fix them and review again until it passes, at most 3 rework rounds. Record the exact change/commit id under review and freeze that layer until the verdict lands — rewriting the layer under an in-flight review invalidates it. After the third rework round, allow one verification round that only rechecks the blocking findings that round raised; the verification round does not count toward the cap. If it still has not converged, stop immediately and report instead of forcing further changes.
3. Hand off to the loop review: once the independent review passes (and, if the contract has manual acceptance items, after handing over samples for the user to confirm), proactively prompt moving into `loop-iterate`.
```

This contract is the baseline `loop-iterate` reviews against; the review appends to the end of the same page.

When implementation produces the real numbers for a threshold, direction or magnitude, write them back into this page's Acceptance **immediately** (with the measured value and how it was measured). That is a contract update, not a later relaxation; `loop-iterate` reviews against the new numbers.
