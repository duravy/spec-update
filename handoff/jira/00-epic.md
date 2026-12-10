# Epic: Spec Amendment Engine

**Issue type:** Epic. **Labels:** `spec-amend`. **Confluence:** parent page "Spec Amendment Engine" (all pages are children of it).

## Description

Build an engine that applies a free-text change request to a banking spec DOCX as tracked changes, proves nothing else changed, and delivers a clean DOCX and PDF after SME approval. Expose it as tools for M365 Copilot, Claude Code, Codex CLI and custom agent flows.

Read these Confluence pages before you start a story: Problem and scope, Architecture, Decisions and invariants, Test strategy.

## Tracks and owners

| Component and label | Owner | Stories |
|---|---|---|
| `track-a`: interpret and resolve | _(name)_ | F2, A1 to A6 |
| `track-b`: apply and revisions | _(name)_ | F1, B1 to B4 |
| `track-c`: verify, finalize, migrate | _(name)_ | F3, C1 to C5 |
| `integration`: lead, rotating | _(name)_ | PR-0, INT-1 to INT-3 |

One developer is the lead. The lead does PR-0 first, because every track waits for it.

## Definition of done (applies to every story)

- [ ] **Unit:** tests assert observable behavior and pass in `python tools/check.py`.
- [ ] **Live:** the stage's real command ran on a reference document. The command and its output are pasted in the pull request.
- [ ] **Perf:** the stage's wall time is measured and recorded in the pull request.
- [ ] A pull request edits only the files its track owns (see file ownership below).
- [ ] One reviewer approves. A change under `contracts/` needs all three developers to approve.
- [ ] If the story has a human gate (SME in Word, or operator), the named person signed off in a comment.

## File ownership

| Owner | Files |
|---|---|
| Lead (PR-0) | `pyproject.toml`, `src/specamend/contracts/**`, `src/specamend/cli.py`, `src/specamend/tools/registry.py`, `schemas/**`, `tests/fixtures/**`, `tests/contracts/**` |
| Track A | `ingest.py`, `numbering.py`, `resolve.py`, `outline.py`, `interpret/**`, `tools/{outline,interpret,resolve}.py`, and their tests |
| Track B | `ooxml.py`, `revisions.py`, `apply/**`, `tools/apply.py`, and their tests |
| Track C | `verify.py`, `impact.py`, `finalize.py`, `export.py`, `migrate/**`, `tools/{verify,derive_xrefs,finalize,migrate_pdf}.py`, `tests/score/**`, `tools/check.py`, and their tests |
| Integration | `pipeline.py`, `tools/run.py`, `tests/e2e/**` |

`cli.py` and the tool registry load each command by module name. A track adds its commands without editing them.

## Rules for a pull request

- Use `git worktree add ../spec-update-<story> <branch>` for each story.
- A change to a shared contract is its own pull request, and it regenerates the golden fixtures in the same pull request.
- No exception crosses a stage boundary. A stage returns its result or a `Blocked` with reason codes.
