# Historical Layer Editing Safety

Read this reference before modifying an existing layer (a non-tip commit). jj snapshots the working copy into `@` before every command, so jumping to a layer to change one thing is not just a jump; without preparing first, unrelated files on disk ride along into that layer.

## Additional hard constraints

- **Edit only your own layer**: if the target layer already has a description, stop and confirm — it may record someone else's work or a frozen layer under review. Rewriting it mutates that commit and rebases every descendant.
- **Read-only confirmation first**: before touching anything, run one log command to inspect whether the target is empty and whether it is described.
- **Return to the tip**: after `jj edit <layer>`, run `jj new <former tip>`; running `jj new` mid-chain creates a sibling branch and strands the commits above it.

## The snapshot trap

`jj edit <ancestor>` does two things: it snapshots the entire current `@`, then switches to the target layer. If unignored files exist on disk at that moment (downloaded assets, build output, scratch scripts), they enter the **target layer**, and then:

- `jj diff -r <target>` shows them;
- `jj diff -r <target>::@` does **not** (they are already in the ancestor);
- plain `jj st` gives no hint.

Prevention:

- `jj st` must be clean before the edit; if a large unignored directory exists, move it out of the working copy first and restore it afterwards.
- Ignore rules belong to a **layer**: when `.gitignore` lives in a descendant, those files become unignored once you jump to an ancestor. Prepare for editing the bottom-most layer as if the disk held nothing.
- When a repository's `.gitignore` is generated (devenv's `integrations.gitnr`, scaffolders), hand edits vanish on the next generation; add the rule to the generator config instead.

Self-check afterwards, running at least one of:

```bash
jj --no-pager --color=never file list -r <target> <suspicious-dir>
jj --no-pager --color=never diff -r <target> --stat
```

## Step order

1. **Read-only target check**:
   ```bash
   jj --no-pager --color=never log -r '<target>' --no-graph \
     -T 'change_id.short() ++ " | empty=" ++ empty ++ " | " ++ description.first_line() ++ "\n"'
   ```
2. **Jump and edit**: run `jj edit <target>`, make the change, and review the exact scope with `jj --no-pager --color=never diff -r <target> --git`.
3. **Return the working copy to the tip**: run `jj new <former @ or tip layer>`. Do not keep stacking new work on a described layer.
4. **Verify the chain**:
   ```bash
   jj --no-pager --color=never log -r '<bottom>::@'
   ```
   Confirm commit order and descriptions survived with no stray empty commits, then run the tests for the affected layers.

## Rollback

- Restore specific paths: `jj restore --from @- <path>` (this also removes files added by that layer from disk).
- Undo the last jj command: `jj undo`. It undoes exactly one command, so a sequence requires multiple undos, and it does not replay manual filesystem edits.
- `jj abandon`, `jj new`, and `jj rebase` are not recovery tools; when jj reports divergence (`xyz??`) or concurrent writes, stop and report.

## A real incident

Before editing a contract layer, the working copy still held a 52 MB downloaded asset directory. `jj edit` snapshotted it into the contract layer; `jj diff -r <contract>::@` showed nothing, and only `jj file list -r <contract> data` revealed it. Cleaning it required `jj restore --from @-` plus rebasing every descendant. Preparing a clean working copy beforehand is far cheaper than repairing history later.
