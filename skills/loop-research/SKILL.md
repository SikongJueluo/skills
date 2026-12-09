---
name: loop-research
description: Investigates libraries, CLIs, configuration options, or technical choices against primary sources: checks the curated authoritative source directory first, escalates through Context7, DeepWiki, grep.app, local tooling, and targeted official-doc search, and asks the human for their go-to doc portal whenever primary definitions cannot be found — then captures new portals back into the directory. Use during loop-discuss surveying, unfamiliar API lookups, or version-behaviour verification.
argument-hint: "[tool, API, option, or technical question to verify]"
---

# loop-research

Gather **verified primary-source facts** that directly support decisions and implementation (exact APIs, option names, version-specific behaviour, and hard constraints), rather than secondary blog summaries. For standalone research or large lookups, delegate to an independent sub-agent with a fresh context window and report the distilled result back.

## Hard constraints

* **Primary sources only; never guess interfaces from memory**: option names, CLI flags, function signatures, and default behaviours must be verified against official docs, source code, schemas, release notes, or real output from local tools. Secondary tutorials are never authoritative, and missing facts must never be invented from memory.
* **Align on version first**: check the version pinned by the project (`flake.lock`, `uv.lock`, `package.json`, `--version`, etc.) before querying, and pass that version explicitly so old or unreleased behaviour is not mixed in.
* **Check the source directory before searching blind**: read [Authoritative Source Directory](references/sources.md) first to see whether the target ecosystem already has a direct lookup portal or local CLI introspection command.
* **Ask the human when primary sources come up empty, then record the portal**: if the research ladder still fails to yield a primary definition or surfaces conflicting sources, stop and ask the user: "For `<tool/ecosystem>`, where do you usually look up official interfaces or docs?" After completing the lookup with that portal, propose adding it to [Authoritative Source Directory](references/sources.md) so the directory compounds over time.
* **Separate verified facts from unknowns**: attach a source URL or verification command and a status (`verified` / `conflicting` / `unverified`) to every key claim; never present speculation as fact.

## Four-tier research ladder

Escalate in order; stop as soon as an earlier tier provides an authoritative primary definition:

1. **Source directory + local ground truth**:
   - Check [Authoritative Source Directory](references/sources.md) for the ecosystem's official reference and search portals.
   - If the tool or library is installed locally, inspect `--help`, local source code (`.venv`, `node_modules`, nix store), or schema files first.
2. **Structured primary-source tools**:
   - **Library / framework / CLI docs**: call `Context7` (`resolve-library-id` → `query-docs`, passing language and version).
   - **GitHub repository architecture and internals**: call `DeepWiki` (`read_wiki_structure` → `ask_wiki_question`).
   - **Real-world code cross-checks**: call `grep.app` (`searchGitHub` with literal API names, config keys, or code patterns, not natural-language questions).
3. **Targeted web search**:
   - Scope queries with `site:<official-doc-domain>`, or inspect the official repository's Releases, Issues, or RFCs.
   - When sources disagree, settle the conflict in the target version's source code or release notes.
4. **Ask the human for the doc portal**:
   - If the three tiers above still do not yield a primary definition, stop guessing, state which channels were checked and which exact option/API is unresolved, and ask the user for their go-to portal.
   - Once verified through the new portal, offer to add that entry to [Authoritative Source Directory](references/sources.md).

## Output and persistence

- **Reporting to the human or returning to `loop-discuss`**: lead with **2–3 decision-shaping key facts** (each with version, source, and status), followed by a separate list of **open risks or unverified items**. Never dump raw search transcripts into the conversation.
- **Persist on demand**: for standalone research or findings reused across loops, write to the repository's existing research folder (or `docs/research/<date-topic>.md` if none exists) with three sections and report the path:
  1. **Summary**: 2–4 decision-oriented takeaways.
  2. **Primary evidence**: item-by-item API/option/behaviour, applicable version, source URL or verification command, and status (`verified` / `conflicting` / `unverified`).
  3. **Open questions and next checks**: remaining gaps and how to verify them.
