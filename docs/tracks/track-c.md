# Track C: verify, finalize and migration: feature document

Owner: _(name)_. Part of the spec amendment engine. This file is self-contained for your track.
Shared rules (landing order, file ownership, how a PR is verified, PR-0 contracts) are in `implementation-plan.md`. Read its sections 'Landing order', 'Who may touch which files', 'How each PR is verified' and 'PR-0' first.
Tool wrappers for your stages are specified in `agent-tools.md`. Decisions and invariants are in `architecture.md`.
Fixtures and the expected results are described in `samples/synthetic/README.md` and `ANSWER_KEY.md`.

## Foundation item

### F3: scorer as a library, and `tools/check.py` (Track C)

- [ ] Depends on: PR-0.
- [ ] Files: `tests/score/**`, `tools/check.py`.
- [ ] Builds:
  - `spikes/shared/score.py` moves to `tests/score/score.py`, with modes `--tracked-only` (I2, tracked well-formedness, I1 parts) and `--clean-only` (DOCX text, PDF text, I7);
  - `check.py` runs pytest, the schema export check, the score gate once `pipeline.py` exists, and `--perf`.
- [ ] Result you see: `python tools/check.py` prints one summary table.
- [ ] Unit: the scorer passes its own calibration again:
  - the SME expected files score all PASS;
  - the untouched base fails with exactly the ANSWER_KEY diffs;
  - the dangling-REF mutant fails I7;
  - the `instrText` inside `w:del` mutant fails tracked well-formedness.
- [ ] Live: `python tests/score/score.py spikes/synth/out` gives 25/25, the same as before the move.
- [ ] Perf: n/a, test tooling only.

## Track C: verify, finalize and migration

**Track goal:**
- prove the tracked file is exactly the resolved change and nothing else;
- deliver the clean DOCX and PDF;
- migrate legacy PDFs once.

The input is always `fixtures/tracked/*`, so this track never needs Track B's code.

### C1: verify (I1, I2, I3, I7)

- [ ] Depends on: F2, F3.
- [ ] Files: `src/specamend/verify.py`, `tests/verify/**`.
- [ ] Builds: `verify(base, tracked, touched) -> VerifyReport`:
  - I1 part bytes and untouched body children;
  - I2 normalised reject-all;
  - I3 locality;
  - I7 with only new dangling references blocking (G3).
- [ ] Result you see: `specamend verify <base> <tracked> --touched touched.json` prints the report as JSON.
- [ ] Unit:
  - all five fixtures verify clean;
  - `CR-05_noref` blocks with `DanglingRef _Ref_s5_2`;
  - the G3 mutant (a pre-existing dangling REF) does not block CR-01;
  - one byte changed in an untouched paragraph fails I1;
  - an untracked edit fails I2.
- [ ] Live: verify the five tracked fixtures and the noref case. Pass: 5 clean and 1 BLOCKED, with the reason above.
- [ ] Perf: verify on CR-02 takes 0.15 s or less.

### C2: impact and literal cross-reference ops (D7)

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/impact.py`, `tests/verify/test_impact.py`.
- [ ] Builds: `derive_xref_ops` returns a ChangeSet that the SME approves separately. It contains:
  - the old-to-new numbering map;
  - `ReplaceText` ops for literal "see Section 4.3" text, skipping text the request itself inserted.
- [ ] Unit:
  - for CR-02, the output equals `fixtures/derived/CR-02.derived.json`;
  - the derived ChangeSet validates against the PR-0 schema;
  - CR-04, which renumbers nothing, derives no ops.
- [ ] Live: `specamend impact <base> <CR-02_tracked>`. Pass: the list of proposed fixes matches the fixture.
- [ ] Perf: 0.05 s or less.

### C3: finalize: accept-all, REF, SEQ and TOC (SME opens it in Word)

- [ ] Depends on: F2, F3.
- [ ] Files: `src/specamend/finalize.py`, `tests/finalize/**`.
- [ ] Builds:
  - accept-all, using `revisions` from F1;
  - REF results from list labels;
  - SEQ caption numbers;
  - TOC entries;
  - leaving pre-existing broken REFs as they are, with a log line;
  - a `w:updateFields` / dirty-TOC option, so Word refreshes page numbers on open. This covers the open risk of TOC page drift.
- [ ] Result you see: `specamend finalize <tracked> clean.docx`.
- [ ] Unit: `score.py --clean-only` on the five clean outputs gives DOCX text PASS and I7 PASS.
- [ ] Live: an SME opens the CR-02 clean file in Word and presses F9 on the TOC. Pass: no number changes, except page numbers if LibreOffice pagination drifts. Record any drift.
- [ ] Perf: finalize on CR-02 takes 0.15 s or less.

### C4: PDF export and I8

- [ ] Depends on: C3.
- [ ] Files: `src/specamend/export.py`, `tests/finalize/test_export.py`.
- [ ] Builds:
  - headless LibreOffice export with an isolated profile, and the `SOFFICE` path from the environment;
  - TOC page numbers taken from the PDF outline through pypdf (G5, not the AGPL PyMuPDF), with up to 3 pagination rounds;
  - an I8 check that the PDF text equals the clean DOCX text, independent of pages;
  - a Dockerfile stage for the Azure container image.
- [ ] Unit: `score.py` PDF-text checks PASS on all five. Report the known CR-02 noise from the repeated table header row; do not chase it.
- [ ] Live: export all five inside the container image. Pass: 25/25 together with C3's clean files.
- [ ] Perf: export takes 10 s or less per CR. The baseline is 3 to 6 s.

### C5: migrate legacy PDF to DOCX (SME certifies)

- [ ] Depends on: F3.
- [ ] Files: `src/specamend/migrate/**`, `tests/migrate/**`.
- [ ] Builds: the S3 recommendation, which is a separate tool outside `amend()`:
  - a clean-up script for a Word PDF Reflow output: restore heading styles and numbering, rebuild REF fields from literal "Section N" text, and remove frame and text-box artifacts;
  - `specamend migrate-diff <legacy.pdf> <migrated.docx>`, a text diff the SME signs;
  - a pdf2docx nested-table path behind a flag, **disabled until the AGPL / PyMuPDF decision**.
- [ ] Unit: on `samples/synthetic/base/*.pdf` converted by Word Reflow, `migrate-diff` reports 0 missing words, and the 8 cell checks from `spikes/s3-pdf2docx/score_conversion.py` pass.
- [ ] Live: an SME runs Word Reflow on their own desktop, then the clean-up and the diff. Pass: the SME signs the diff. Then CR-04 applies to the migrated file with no `Blocked`.
- [ ] Perf: n/a, this is a one-time tool.
