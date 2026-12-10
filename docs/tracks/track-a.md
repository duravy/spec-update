# Track A: interpret and resolve: feature document

Owner: _(name)_. Part of the spec amendment engine. This file is self-contained for your track.
Shared rules (landing order, file ownership, how a PR is verified, PR-0 contracts) are in `implementation-plan.md`. Read its sections 'Landing order', 'Who may touch which files', 'How each PR is verified' and 'PR-0' first.
Tool wrappers for your stages are specified in `agent-tools.md`. Decisions and invariants are in `architecture.md`.
Fixtures and the expected results are described in `samples/synthetic/README.md` and `ANSWER_KEY.md`.

## Foundation item

### F2: port ingest and numbering to the DocIndex protocol (Track A)

- [ ] Depends on: PR-0, F1.
- [ ] Files: `ingest.py`, `numbering.py`, `tests/foundation/test_ingest*.py`.
- [ ] Builds: `index(docx) -> DocIndex`, with deterministic NodeIds and list-label evaluation. Captions are attributed above or below their table (G4), and a caption touching two tables counts as ambiguous.
- [ ] Result you see: `specamend index <docx>` prints `nodes.json`.
- [ ] Unit:
  - the output equals `fixtures/index/nodes.json`;
  - indexing twice gives identical ids;
  - a mutant with a duplicated `w14:paraId` falls back to XPath ids for both paragraphs;
  - the caption-below mutant from `spikes/synth/test_grafts.py` (G4) still passes;
  - **new:** a caption between two tables gives `caption=None` on both. This is the case SYNTHESIS lists as untested.
- [ ] Live: `specamend index` on the base spec. Pass: the level-1 labels are 1 to 7, then Appendix A to C (measured with the spike engine). The index has 291 nodes and 10 tables, and no duplicate ids.
- [ ] Perf: indexing the base spec takes 0.15 s or less.

## Track A: interpret and resolve

**Track goal:** a free-text change request becomes a `ResolvedChangeSet` or a `Blocked` with reasons. The track never guesses (D2, D4).

### A1: port resolve to NodeId anchors

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/resolve.py`, `tests/resolve/**`.
- [ ] Builds: `resolve_all` over the DocIndex protocol:
  - selector matching by heading path, quote with prefix and suffix, table caption with row key and column header, and nested tables;
  - the overlap check through `touches`;
  - `NotFound` and `Ambiguous` reasons;
  - fuzz 0.
- [ ] Result you see: `specamend resolve <changeset.json> <docx>` writes `resolved.json` or prints the `Blocked` reasons.
- [ ] Unit:
  - all five outputs equal `fixtures/resolved/CR-0N.resolved.json`;
  - a quote that appears twice gives `Ambiguous`;
  - a renamed caption gives `NotFound`;
  - two ops on one cell give `Overlap`;
  - a mutated heading path gives `NotFound` with the nearest candidates listed.
- [ ] Live: resolve CR-01 to CR-05 on the base spec. Pass: every op resolves, and the files diff clean against the fixtures.
- [ ] Perf: resolve on CR-02 takes 0.05 s or less.

### A2: Fuzzy results and SME confirmations (D4)

- [ ] Depends on: A1.
- [ ] Files: `resolve.py`, `tests/resolve/test_fuzzy.py`.
- [ ] Builds:
  - whitespace, quote-character and case-normalised matching that returns `Fuzzy(score)` and never resolves on its own;
  - a `confirmations` map that turns a Fuzzy match into a `ResolvedOp` with `confirmed_by=SmeId`.
- [ ] Result you see: an unconfirmed Fuzzy match gives `Blocked(RESOLVE, Unconfirmed)` with the candidate text.
- [ ] Unit:
  - a curly-quote mutant of CR-04 gives `Unconfirmed`;
  - the same mutant with a confirmation resolves to the same anchor as the fixture;
  - an Exact match never shows up as Fuzzy.
- [ ] Live: run the mutant through `specamend resolve --confirm cr04-1=sme1`. Pass: `resolved.json` equals the CR-04 fixture.
- [ ] Perf: resolve on CR-04 takes 0.05 s or less.

### A3: staleness (I5)

- [ ] Depends on: A1.
- [ ] Files: `resolve.py`, `tests/resolve/test_stale.py`.
- [ ] Builds: when `ChangeSet.base` is not the head `VersionId`, re-resolve against the head. If the anchors moved, return `Blocked(RESOLVE, StaleBase)` with the old and new anchors. Never apply against the wrong version.
- [ ] Unit:
  - CR-04 written against the base, run on the CR-02 tracked-then-accepted output, re-resolves (its targets are unaffected);
  - CR-05 run on the CR-02 output blocks with `StaleBase`, because section numbers moved.
- [ ] Live: the two scenarios above, through the CLI.
- [ ] Perf: no extra cost when the versions match. Measure it.

### A4: DocOutline for the LLM

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/outline.py`, `tests/interpret/test_outline.py`.
- [ ] Builds:
  - `outline(idx) -> DocOutline`: the heading tree with labels, table captions and headers, and row keys;
  - `read_section(idx, heading_path) -> str`, a read-only retrieval tool. It has no write access.
- [ ] Result you see: `specamend outline <docx>` prints the outline and its token count.
- [ ] Unit:
  - every `heading_path`, caption and row key used by the five CR fixtures appears in the outline;
  - the outline of the base spec is under 4,000 tokens.
- [ ] Live: print the outline of the base spec, and paste it into the PR.
- [ ] Perf: 0.05 s or less.

### A5: interpret with Azure OpenAI structured output (operator review)

- [ ] Depends on: A4.
- [ ] Files: `src/specamend/interpret/**`, `tests/interpret/**`.
- [ ] Builds:
  - the prompt;
  - a call to the bank tenant's Azure OpenAI GPT deployment (architecture Q4), with `schemas/changeset.schema.json` as the strict response schema;
  - parsing through `ChangeSet.model_validate` only;
  - a cache keyed by `(request_id, base)` (I6);
  - `Blocked(VALIDATE, Malformed)` when the output doesn't parse.
- [ ] Result you see: `specamend interpret samples/synthetic/change-requests/CR-02.txt <docx>` writes `changeset.json`.
- [ ] Unit:
  - with a recorded LLM response (no network), the cache hits on a second call;
  - a malformed recorded response gives `Malformed`.
- [ ] Live: needs the deployment endpoint and a key in the environment. **This is the operator's action.** Scenario: interpret CR-01 to CR-05. Pass: every output parses.
- [ ] Perf: report the LLM latency and token counts. They don't fail the PR, but record them as the baseline.

### A6: interpret eval

- [ ] Depends on: A5, A1.
- [ ] Files: `tests/interpret/eval_interpret.py`.
- [ ] Builds: an eval that runs interpret and then resolve on each CR text. It compares the result with the resolved fixture **by anchor and operation**, not by selector wording, because two selectors can resolve to the same place.
- [ ] Unit: the comparison logic is tested on hand-made equal and unequal pairs.
- [ ] Live: run the eval 3 times on CR-01 to CR-05. Pass:
  - at least 14 of 15 runs give anchors equal to the fixture;
  - any miss gives `Blocked` and never a different anchor.
- [ ] Perf: n/a; the evaluation reports cost per run.
