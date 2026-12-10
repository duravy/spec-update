# Track B: apply and revisions: feature document

Owner: _(name)_. Part of the spec amendment engine. This file is self-contained for your track.
Shared rules (landing order, file ownership, how a PR is verified, PR-0 contracts) are in `implementation-plan.md`. Read its sections 'Landing order', 'Who may touch which files', 'How each PR is verified' and 'PR-0' first.
Tool wrappers for your stages are specified in `agent-tools.md`. Decisions and invariants are in `architecture.md`.
Fixtures and the expected results are described in `samples/synthetic/README.md` and `ANSWER_KEY.md`.

## Foundation item

### F1: port OOXML and revisions (Track B)

- [ ] Depends on: PR-0.
- [ ] Files: `src/specamend/ooxml.py` and `src/specamend/revisions.py`, from `spikes/synth/engine/`, with their tests.
- [ ] Builds: the Package (zip and lxml, raw bytes kept for untouched parts), TextMap, Field, accept-all and reject-all as file-to-file functions.
- [ ] Result you see: `specamend accept <tracked> <out>` and `specamend reject <tracked> <out>`.
- [ ] Unit:
  - open and save without edits leaves every part byte-identical (I1 round trip);
  - for each `tracked/CR-0N_tracked.docx`, reject-all gives the base body, compared by the scorer's own `reject_all`;
  - accept-all gives no `w:ins`, `w:del`, `w:moveFrom` or `w:moveTo`.
- [ ] Live: run `specamend reject` on `CR-05_tracked.docx`. Pass: `tests/score/score.py` reports I2 PASS on the output.
- [ ] Perf: accept-all on CR-02 stays at or under 0.2 s.

## Track B: apply and revisions

**Track goal:** a `ResolvedChangeSet` becomes a tracked DOCX by author "Spec Engine". The input is always `fixtures/resolved/*.json`, so this track never needs Track A's code.

The gate for every B PR:
- `score.py --tracked-only` passes: I2 reject-all equals the base, the tracked file is well formed, and only `word/document.xml` changed;
- the accept-all text equals the accept-all text of `fixtures/tracked/CR-0N_tracked.docx`.

### B1: ReplaceText, including cells and nested cells (SME opens it in Word)

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/apply/__init__.py`, `apply/text.py`, `tests/apply/test_replace.py`.
- [ ] Builds: tracked `w:del` and `w:ins` within runs:
  - run splitting at offsets;
  - a span that crosses a field result becomes `w:delInstrText` and is never left as `w:instrText`;
  - formatting of the replaced run is kept.
- [ ] Result you see: `specamend apply fixtures/resolved/CR-04.resolved.json <base> out.docx`.
- [ ] Unit:
  - CR-01 and CR-04 pass the B gate;
  - for a span across a REF field, `score.py` tracked well-formedness passes;
  - a split-run mutant (the same text in three runs with different rsids) gives the same accept-all text.
- [ ] Live: an SME opens the CR-04 tracked file in Word. Pass:
  - no repair prompt;
  - three redlines visible, including one in the nested limits table.
- [ ] Perf: apply on CR-04 takes 0.1 s or less.

### B2: InsertNode and DeleteNode, including sections (SME opens it in Word)

- [ ] Depends on: B1.
- [ ] Files: `apply/blocks.py`, `tests/apply/test_blocks.py`.
- [ ] Builds:
  - inserted headings and paragraphs, with styles taken from a sibling template, new unique `w14:paraId` values, and a tracked paragraph mark;
  - section delete, with the paragraph-mark `w:del` as the first child of `rPr`;
  - the pending-insertion guard (G2): `Blocked(APPLY, PendingRevision)`.
- [ ] Unit:
  - CR-02's op cr02-1 and CR-05's op cr05-1 pass the B gate;
  - the G2 mutant blocks;
  - new paragraphs get `paraId` values that are unique across the package.
- [ ] Live: an SME opens the CR-02 and CR-05 tracked files in Word. Pass: the inserted section shows as one insertion, and the deleted section as one deletion.
- [ ] Perf: apply on CR-02 takes 0.1 s or less.

### B3: InsertRow and DeleteRow (SME opens it in Word)

- [ ] Depends on: B1. It can be open at the same time as B2.
- [ ] Files: `apply/rows.py`, `tests/apply/test_rows.py`.
- [ ] Builds:
  - tracked rows through `trPr/w:ins` and `trPr/w:del`;
  - cell properties copied from the neighbor row;
  - `before` and `after` positions.
- [ ] Unit: CR-02's ops cr02-2 and cr02-3, CR-03, and CR-05's op cr05-2 pass the B gate.
- [ ] Live: an SME opens the CR-03 tracked file in Word. Pass: two inserted rows show as tracked, and *Reject All* restores the table.
- [ ] Perf: apply on CR-03 takes 0.1 s or less.

### B4: hardening for real documents

- [ ] Depends on: B2, B3.
- [ ] Files: `apply/**`, `tests/apply/test_realdoc_mutants.py`.
- [ ] Builds: handling for the risks the spike notes list. Each case below either works or gives a precise `Blocked`; none may be silently wrong.
  - a target inside a body-level content control (`w:sdt`);
  - a target inside existing comment ranges;
  - targets inside existing tracked changes by another author;
  - `w:smartTag` and `w:customXml` wrappers;
  - hyperlink runs.
- [ ] Unit: one mutant of the base per case, asserting the outcome.
- [ ] Live: run all mutants through `specamend apply`, then open the ones that are not BLOCKED in Word. Pass: no repair prompt.
- [ ] Perf: no regression against B3.
