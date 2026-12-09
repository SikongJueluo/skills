---
name: jujutsu
description: "**REQUIRED** — Always activate FIRST on any git/VCS operation (commit, status, branch, push, editing historical layers), especially when HEAD is detached. If `.jj/` exists, this is a Jujutsu (jj) repo and raw git commands can corrupt state. Covers agent non-interactive safety rules, core workflows, and pointers to historical layer editing and workspace references."
allowed-tools: Bash(jj *), Bash(git check-ignore *)
---

# Jujutsu (jj) Version Control

Use this skill to work safely in Jujutsu (a Git-compatible VCS with mutable commits and automatic rebasing). Verified against **jj v0.46.0**; flags may differ in other versions.

## On-demand references

- **Editing an existing historical layer (non-tip commit)**: before running `jj edit`, `squash`, `split`, `restore`, or `abandon` on a historical layer, or correcting a described commit, read [Historical Layer Editing Safety](references/layer-edit.md) (working-copy snapshot trap, large unignored files, returning to the tip, and rollback).
- **Multiple working copies (Workspaces)**: when working with parallel workspaces or recovering from a `stale working copy`, read [Workspaces Reference](references/workspaces.md).

## Agent hard constraints

1. **Single writer**: send one jj command at a time and wait for it to exit. Read-only commands snapshot the working copy too; never run jj commands in parallel.
2. **Disable pager and color**: always pass `--no-pager --color=never` on output commands so they cannot hang in an interactive pager or emit unreadable ANSI codes:
   ```bash
   jj --no-pager --color=never log
   jj --no-pager --color=never diff --git
   jj --no-pager --color=never show <change-id>
   ```
3. **Stay strictly non-interactive**:
   - Provide commit messages with `-m "..."` or `jj describe --stdin`.
   - Batch rewrites (`jj squash`, `jj describe`) open `EDITOR` and hang in agent environments: use `--use-destination-message` to keep the destination description and then `jj describe --stdin` for the merged message, or set `JJ_EDITOR=true`.
   - Never run interactive flags or commands (`jj squash -i`, `jj split` without paths, `jj resolve`).
4. **Open a new layer right after describing**: once a layer is finished and described with `jj desc -m "..."` (or `jj describe --stdin`), run `jj new` immediately. `jj describe` edits text only and does not isolate content; writing more files onto a described `@` folds the next task into that commit. Before adding new files, if `@` is already described, run `jj new` first.
5. **Verify and check for empty layers**: after `squash`, `abandon`, `rebase`, `restore`, or `describe`, run `jj st` and `jj --no-pager --color=never log` to confirm the result and ensure no stray empty commits remain to be pushed into history.

## Core concepts

- **The working copy is a commit**: your working directory is always a commit (`@`). Every jj command snapshots changes automatically; there is no staging area and no need for `jj commit`.
- **Commits are mutable**: commits can be freely rewritten with `describe`, `squash`, `split`, `absorb`, and `rebase`, and descendants rebase automatically.
- **Change IDs vs Commit IDs**: prefer stable **Change IDs** (e.g. `tqpwlqmp`) that persist across rewrites; Commit IDs (e.g. `3ccf7581`) change when content changes.
- **Common revsets** (use with `-r`, e.g. `jj --no-pager log -r 'trunk()..@'`):
  - `@` working-copy commit; `@-` its parent
  - `::@` `@` and all ancestors; `@::` `@` and all descendants
  - `trunk()..@` commits on your branch since trunk
  - `bookmarks()` all commits with bookmarks

## Core workflows

### Starting and describing work

Check `jj st` first to confirm `@` is empty and undescribed; otherwise run `jj new`. Keep each commit focused on one logical change:

```bash
jj new -m "Add validation to user input forms"
# ... edit files; changes are automatically snapshotted into @ ...
jj st
# Open a fresh empty layer right away to isolate follow-up work
jj new
```

If describing after edits, run `jj desc -m "..."` followed immediately by `jj new`.

### Viewing history and diffs

```bash
jj --no-pager --color=never log
jj --no-pager --color=never log -p
jj --no-pager --color=never show <change-id>
jj --no-pager --color=never diff --git
```

**Note**: default `jj diff` uses side-by-side line numbers (e.g. `26   26:`), which is normal and not corrupted; however, **always pass `--git`** for standard unified `+`/`-` diffs.

### Moving and refining commits

```bash
# Create a new empty commit
jj new
jj new -m "Commit message"

# Jump to an existing commit (read references/layer-edit.md first for historical layers)
jj edit <change-id>
jj prev -e
jj next -e

# Squash current commit into parent (non-interactive, keeping destination message)
jj squash --use-destination-message

# Split commit by paths (both -m and paths are required)
jj split -m "Add search" src/search.txt

# Auto-distribute working-copy changes into matching ancestor commits
jj absorb

# Drop a commit (descendants rebase onto its parent)
jj abandon <change-id>

# Create a commit that reverts another commit (jj backout no longer exists)
jj revert -r <change-id> -B @

# Undo/redo and operation-log recovery
jj undo
jj redo
jj --no-pager --color=never op log
jj op restore <operation-id>

# Rebase (-o is --onto; older -d is deprecated)
jj rebase -o <destination>                  # rebase current branch
jj rebase -r <change-id> -o <destination>   # rebase a single commit
jj rebase -s <change-id> -o <destination>   # rebase commit and all descendants
jj rebase -o main                           # rebase onto trunk
```

### Restoring files and fileset quoting

```bash
jj restore                            # restore whole working copy from parent
jj restore path/to/file.txt           # restore specific file
jj restore --from <change-id> path/to/file.txt
```

jj parses path arguments as fileset expressions: parentheses fail to parse, and a leading `~` means "everything except" (`jj restore ~scratch.txt` discards changes to every file *other than* `scratch.txt`). Wrap such paths as `'file:"..."'`:

```bash
jj restore 'file:"docs/notes (draft).md"' 'file:"~scratch.txt"'
```

### Bookmarks (branches)

```bash
jj bookmark create my-feature -r @
jj bookmark move my-feature --to <change-id>
jj --no-pager --color=never bookmark list
jj bookmark delete my-feature
```

### Git integration and pushing

```bash
jj git clone <url>
jj git init --colocate
jj git fetch                          # or --remote <name> / -b <branch>
jj rebase -o main
```

**Colocated repos only (both `.jj/` and `.git/` exist)**: never run git commands in non-colocated repos. In a colocated repo, if you must switch to git, ensure `jj st` is clean first, run the git operation, then return with `jj edit <change-id>`; the next jj command imports the changes.

**Before pushing**:
1. Push only when the user explicitly requests it.
2. Bookmarks do not auto-advance with new commits; advance them explicitly before pushing:
   ```bash
   # Preferred (jj 0.39+): advance closest bookmark(s) behind @ to @
   jj bookmark advance
   # If @ is an empty working copy (e.g. after jj new), advance to @- so jj does not reject an undescribed empty commit
   jj bookmark advance --to @-
   # Or move a specific bookmark explicitly
   jj bookmark move my-feature --to @-
   jj git push -b my-feature
   ```
   `advance` only moves forward (`jj undo` reverts a mistake). If no bookmark exists yet, create one with `jj bookmark create <name> -r @-`.

### Handling conflicts

jj allows committing conflicts. Never use interactive `jj resolve`: run `jj st` to locate conflicted files, edit them directly to remove conflict markers, then run `jj st` to verify resolution.

## Quick reference

| Action | Command |
|--------|---------|
| Describe commit | `jj desc -m "message"` / `jj describe --stdin` |
| View status | `jj st` |
| View log | `jj --no-pager --color=never log` |
| View diff | `jj --no-pager --color=never diff --git` |
| New layer | `jj new` / `jj new -m "message"` |
| Edit layer | `jj edit <id>` (read `references/layer-edit.md` first) |
| Squash to parent | `jj squash --use-destination-message` |
| Split by path | `jj split -m "message" <paths>` |
| Auto-distribute | `jj absorb` |
| Rebase | `jj rebase -o <destination>` |
| Abandon commit | `jj abandon <id>` |
| Revert commit | `jj revert -r <id> -B @` |
| Undo last op | `jj undo` / `jj op restore <op-id>` |
| Restore files | `jj restore [paths]` |
| Fetch remote | `jj git fetch` |
| Advance bookmark | `jj bookmark advance` (add `--to @-` if `@` is empty) |
| Push bookmark | `jj git push -b <name>` |
