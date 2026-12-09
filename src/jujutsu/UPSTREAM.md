# Upstream provenance

## Pinned source

- Repository: <https://github.com/danverbraganza/jujutsu-skill>
- Commit: `85a8376a3a0d5cf16ecb9b0fb0f3f48a48ce62c2`
- License: MIT, Copyright (c) 2026 jujutsu-skill contributors (see `LICENSE`)

## Local adaptations

- Converted to this repository's bilingual workflow (`src/jujutsu/SPEC.zh.md` as authoritative Chinese spec, `skills/jujutsu/SKILL.md` as English runtime copy).
- Merged the former standalone `jj-layer-edit` skill into `jujutsu`: promoted always-on agent discipline (single-writer, `--no-pager --color=never`, non-interactive rewrites, opening a new layer right after describing, empty-layer check) into the main skill, and disclosed historical layer editing safety (snapshot trap, step order, rollback, real incident) to `references/layer-edit.md`.
- Disclosed the rarely-needed Workspaces section to `references/workspaces.md` to keep the main skill compact and focused.
