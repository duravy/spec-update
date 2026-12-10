# Stories: lead and integration

Each story below is one Jira Story. Copy the fields into the Jira form. The Definition of done in the Epic applies to all of them.

## PR-0: shared contracts

- **Component:** integration. **Blocked by:** none. **Blocks:** every other story.
- **Description:** Fix every type that crosses a track boundary, so that three tracks can build against fixtures from day one. Artifacts are plain data, addressed by `NodeId`, not live object references.
- **Acceptance criteria:**
  1. Pydantic models for `ChangeSet`, `Selector`, `EditOp`, the operations, `ResolvedChangeSet`, `VerifyReport`, `Blocked` and `AmendmentResult` exist in `src/specamend/contracts/`. They match the Architecture page.
  2. `schemas/changeset.schema.json` is exported from the models. A check fails when it drifts.
  3. Stage signatures exist as `Protocol` classes in `contracts/stages.py`.
  4. The tool registry and `specamend mcp` exist, and tools load by module name (see Agent tools page).
  5. `cli.py` loads each subcommand by module name.
  6. Golden fixtures from a reference document exist for each stage: index, changeset, resolved, tracked, report, clean. A `make_golden.py --check` command verifies them.
  7. All three developers approve the pull request.
- **Human gate:** all three developers review.
- **Confluence:** Architecture, Decisions and invariants, Agent tools.

## INT-1: pipeline and `specamend amend`

- **Component:** integration. **Blocked by:** A1, B3, C1, C2, C3, C4.
- **Description:** Wire resolve, apply, impact, verify, finalize and export into `amend(base, changeset) -> AmendmentResult`. Hold the derived cross-reference ops for SME approval. Add the tool `amend_run`.
- **Acceptance criteria:**
  1. `specamend amend <base> <changeset.json> --out out/` writes the tracked, clean and PDF files and the log.
  2. On every reference change request, every invariant passes, or the result is `Blocked` with the correct reason.
  3. Two runs on the same inputs give byte-identical DOCX files (I6).
  4. `tests/e2e/test_tools.py` passes on the CLI, MCP stdio and MCP HTTP transports with byte-identical output files.
  5. Perf: record the time for `amend()` plus `finalize()` per change request.
- **Human gate:** all three developers review.

## INT-2: remove temporary scaffolding

- **Component:** integration. **Blocked by:** INT-1.
- **Description:** Make sure only one engine exists. Remove any throwaway code, scripts or fixtures that INT-1 no longer needs.
- **Acceptance criteria:** `python tools/check.py` passes, and `make_golden.py --check` is clean.

## INT-3: first real redacted spec

- **Component:** integration. **Blocked by:** INT-1 and the reference documents (open question Q8).
- **Description:** Run the whole engine on the real redacted spec with its 3 to 5 real change requests and the SME's resulting documents. Turn every failure into a tracked issue for the owning track.
- **Acceptance criteria:** Each change request either passes all invariants and matches the SME's document, or blocks with a correct reason. No wrong edit is applied silently.
- **Human gate:** SME and operator.
