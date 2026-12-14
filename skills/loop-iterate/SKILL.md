---
name: loop-iterate
description: Checks results against the previous loop's contract, discusses and repairs environment and harness friction, and connects to the next loop's definition after appending the review. Use after a loop is implemented and accepted.
argument-hint: "[the loop just finished: task name or scope]"
---

# loop-iterate

Check the real output against the previous loop's contract, fix the exposed environment friction in the infrastructure, and set the starting point for the next loop.

## Hard constraints

* **Check and discuss before touching files**: until the review conclusions and the environment repairs are confirmed with the user in person, never modify any environment, configuration, convention, or skill file, never append the review record, and never open the next loop on your own.
* **Check against each contract item, no blanket verdicts**: give checking evidence for the previous contract's endpoint, boundary, and every acceptance item; never write only "basically met".
* **Never sign off manual items for the human; skip when there are none**: gather evidence for code changes and automated tests yourself; only when the contract explicitly includes manual acceptance items, hand over glanceable samples directly (such as screenshots or output excerpts) for the user to give the real result and feel — never ask the user to run commands themselves. If the contract has no manual acceptance items, skip manual confirmation.
* **Do not change business code**: business rework either folds into the next loop or returns to `loop-discuss` for a new contract; do not slip business code fixes into the review.

## Review rhythm

1. **Gather evidence and present**: read the previous contract, the actual code changes, test results, the independent review record, and the execution process. State the exact revision each review round covered; a layer rewritten mid-review is a process defect, not a verdict. The first turn lists the item-by-item facts, the independent review rounds and verdict, any manual acceptance items with their samples awaiting the user, and the environment or harness friction found along with repair proposals, then stops for the reply. If no independent review was run or it took more than 3 rework rounds (the single verification round that rechecks fixes does not count), flag that explicitly as a signal of a process problem or a loop cut too large.
2. **Align decisions**: confirm with the user which items count as not met or carried debt, which environment repairs land now, and whether new facts require revising the big circle.
3. **Write and hand off**: after the user decides, execute the approved environment repairs first, then append the review to the end of the previous contract page, and finally ask whether to move into `loop-discuss` for the next loop.

## Review template

Append the review to the end of the previous contract page `docs/plans/<date-final-goal>/<index-minimum-closed-loop>.md`; do not create a separate document. Leave the contract body untouched. An acceptance criterion found wrong in hindsight is recorded in the review, not edited back, or the next loop loses its baseline.

Omit sections that do not apply:

```markdown
## Review

### Reviewed revision
- <change/commit id each independent review round covered, and whether the layer moved afterwards>

### Against expectations
- Met: <each output that passed acceptance>
- Not met: <exactly where it fell short, and why>
- Carried: <old debt decided into the next loop>

### Environment and harness
- <approved and landed toolchain, script, convention, or skill repairs>

### Input to the next loop
- Big circle: <stands, or the revision new facts require>
- New starting point: <where to cut in from the current state>
```
