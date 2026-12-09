# Workspaces Reference

A **workspace** is a working copy plus its associated repo. One repo can have multiple workspaces — each with its own working directory and working-copy commit (`@`) — sharing the same commits, operation log, and bookmarks. This is jj's equivalent of `git worktree`.

Useful for running a long build or test in one directory while editing in another. Consult the [official docs](https://docs.jj-vcs.dev/latest/working-copy/#workspaces) for anything beyond the basics below.

## Common commands

```bash
# Create a new workspace (defaults: name = path basename, parent = current @'s parent)
jj workspace add ../my-tests
jj workspace add --name tests -r <change-id> ../my-tests

# Inspect and locate
jj --no-pager --color=never workspace list
jj workspace root [--name <ws>]

# Remove (does NOT delete files on disk — remove the directory separately)
jj workspace forget [<ws>]

# Rename current workspace
jj workspace rename <new-name>
```

In `jj log`, each workspace's `@` appears as `<workspace-name>@`.

## Key semantics

- **Isolation by default**: `jj workspace add` gives the new workspace a fresh empty commit; workspaces do not start out sharing `@`, and on-disk files are never live-mirrored between them.
- **Propagation at command boundaries**: each jj command snapshots the current workspace's files and reads the op log, so it sees commits and bookmarks from other workspaces. There is no background filesystem watcher.
- **Stale working copy**: if another workspace rewrites this workspace's `@` (e.g. via `squash`, `rebase`, `abandon`) or a command is interrupted mid-update, jj refuses further commands until you run `jj workspace update-stale`.
- **Shared `@` is sharp-edged**: `jj edit <id>` allows two workspaces to point at the same commit without warning. When one mutates it, the other goes stale; if the stale workspace had un-snapshotted edits, `update-stale` creates a **divergent commit** (same Change ID, shown as `xyz??` in `jj log`). Avoid sharing `@` unless both workspaces are read-only.

## Agent constraints

- Always pass `--no-pager --color=never` to `jj workspace list`.
- Never `jj edit` a commit that another workspace already has as its `@` — the main cause of accidental divergence.
- Run `jj workspace forget <name>` before deleting a workspace directory; do not only `rm -rf`.
