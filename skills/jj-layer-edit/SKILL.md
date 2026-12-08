---
name: jj-layer-edit
description: Safety checks and step order for editing an existing Jujutsu layer (a non-tip commit): the working-copy snapshot trap, large untracked files, single-writer discipline, and how to verify and roll back. Use before `jj edit` / `squash` / `split` / `restore` / `abandon` on a historical layer, or whenever a described commit's content must be corrected.
argument-hint: "[the layer to edit: change-id | revset | @-]"
allowed-tools: Bash(jj *), Bash(git check-ignore *)
---

# jj-layer-edit

Editing an existing layer. jj snapshots the working copy into `@` before every command, so "jump to a layer and change one thing" is not just a jump; without knowing this, unrelated files on disk ride along into that layer.

## Hard constraints

* **Single writer**: send one jj command at a time and wait for it to exit. Read-only commands snapshot too; never run jj commands in parallel.
* **Edit only your own layer**: when the target layer already has a description, stop and confirm — it records someone else's work. Overwriting it rewrites that commit and rebases every descendant.
* **Read-only confirmation first**: before touching anything, use one log command to see whether the target is empty and whether it is described.
* Always pass `--no-pager` and `--color=never` so output cannot hang or become unreadable.

* **Stay non-interactive**: batch rewrites (`jj squash`, `jj describe`) open a description editor, and with `EDITOR` set to vim the command hangs. Use `--use-destination-message` to keep the destination's description and then `jj describe --stdin` for the merged one, or set `JJ_EDITOR=true`.
* **Return to the tip**: after `jj edit <layer>`, run `jj new <former tip>`; a `jj new` made mid-chain creates a sibling branch and loses the commits above it.
* **Open a layer before adding files**: run `jj new` first; writing into an already-described `@` stacks the new work onto that layer. `jj describe` only changes text and never separates content — if you stacked by mistake, move the files out, restore the description, then `jj new` and move them back.
* **Check for empty layers at the end**: after `jj squash`, `jj abandon`, or `jj describe`, run `jj log` and confirm no stray empty commits remain; empty layers travel into history with the push.
* **Open a new layer right after describing**: run `jj describe` and then `jj new` immediately; writing more into an already-described `@` folds the next piece of work into that recorded layer — `jj describe` changes text only and never separates content. Skipping this step mixed a review record and a policy edit into one commit twice in one session.
* **Open a new layer right after describing**: run `jj describe` and then `jj new` immediately; writing more into an already-described `@` folds the next piece of work into that recorded layer — `jj describe` changes text only and never separates content. Skipping this step mixed a review record and a policy edit into one commit twice in one session.
## The snapshot trap

`jj edit <ancestor>` does two things: it snapshots the entire current `@`, then switches to the target layer. If the disk holds unignored files at that moment (downloaded assets, build output, scratch scripts), they enter the **target layer**, and then:

- `jj diff -r <target>` shows them;
- `jj diff -r <target>::@` does **not** (they are already in the ancestor);
- plain `jj st` gives no hint.

Prevention:

- `jj st` must be clean before the edit; if a large unignored directory exists, move it out of the working copy first and put it back afterwards.
- Ignore rules belong to a **layer**: when `.gitignore` lives in a descendant, the same files may become unignored once you jump to an ancestor. Prepare for editing the bottom-most layer as if the disk held nothing.
- When a repository's `.gitignore` is generated (devenv's `integrations.gitnr`, scaffolders), hand edits disappear on the next generation; add the rule to the generator config instead.

Self-check afterwards, at least one of:

```
jj file list -r <target> <suspicious-dir>
jj diff -r <target> --stat
```

## Step order

1. **Read-only target check**:
   ```
   jj --no-pager --color=never log -r '<target>' --no-graph \
     -T 'change_id.short() ++ " | empty=" ++ empty ++ " | " ++ description.first_line() ++ "\n"'
   ```
2. `jj edit <target>`, make the change, then review the scope with `jj diff -r <target>`.
3. **Put the working copy back**: `jj new <former @ or tip layer>`. Do not keep stacking new work on a described layer.
4. **Verify the chain**:
   ```
   jj --no-pager log -r '<bottom>::@'
   ```
   Confirm the commit order and descriptions survived, then run the tests for the affected layers.

## Rollback

- Restore specific paths: `jj restore --from @- <path>`; this also deletes files that layer added from disk.
- Undo the last jj command: `jj undo`. It undoes exactly one command, so a run of operations needs a run of undos, and it does not replay hand edits to files.
- `jj abandon`, `jj new`, and `jj rebase` are not recovery tools; when jj reports divergence or concurrent writes, stop and report.

## A real incident

Before editing a contract layer, the working copy still held a 52 MB downloaded asset directory. `jj edit` snapshotted it into the contract layer; `jj diff -r <contract>::@` showed nothing, and only `jj file list -r <contract> data` revealed it. The fix was `jj restore --from @-` plus rebasing every descendant. Searching the whole repository for "why is there a binary in this commit" is far more expensive than preparing the working copy beforehand.