# Stories: Track C, verify, finalize and migration

Owner: _(name)_. Component and label: `track-c`. Prove that the tracked file is exactly the resolved change and nothing else. Deliver the clean DOCX and PDF. Migrate legacy PDFs once. The input is always the golden tracked files, so this track never needs Track B's code.

## F3: scorer as a library and `tools/check.py`

- **Blocked by:** PR-0. **Files:** `tests/score/**`, `tools/check.py`.
- **Description:** A neutral scorer with modes `--tracked-only` (I2, tracked well-formedness, I1 parts) and `--clean-only` (DOCX text, PDF text, I7). `check.py` runs pytest, the schema export check, the scorer, and `--perf`.
- **Acceptance criteria:**
  1. `python tools/check.py` prints one summary table.
  2. The scorer passes its own calibration: the SME's expected files all pass, the untouched base fails with exactly the expected diffs, a dangling-REF mutant fails I7, and a mutant with `instrText` inside `w:del` fails tracked well-formedness.

## C1: verify (I1, I2, I3, I7)

- **Blocked by:** F2, F3. **Files:** `verify.py`, `tests/verify/**`.
- **Description:** `verify(base, tracked, touched) -> VerifyReport`. I7 blocks only on newly dangling references, so an old broken REF does not block every request.
- **Acceptance criteria:**
  1. `specamend verify <base> <tracked> --touched touched.json` prints the report as JSON.
  2. Every golden tracked file verifies clean.
  3. A deleted bookmark target with a live REF blocks with `DanglingRef` and the bookmark name.
  4. A pre-existing dangling REF does not block.
  5. One changed byte in an untouched paragraph fails I1.
  6. An untracked edit fails I2.

## C2: impact and literal cross-reference ops (D7)

- **Blocked by:** F2. **Files:** `impact.py`, `tests/verify/test_impact.py`.
- **Description:** `derive_xref_ops` returns a ChangeSet that the SME approves separately. It holds the old-to-new numbering map and `ReplaceText` ops for literal text such as "see Section 4.3". It skips text that the request itself inserted.
- **Acceptance criteria:**
  1. For a request that renumbers sections, the output equals the golden derived file and validates against the schema.
  2. A request that renumbers nothing derives no ops.
  3. `specamend impact <base> <tracked>` lists the proposed fixes.

## C3: finalize: accept-all, REF, SEQ and TOC

- **Blocked by:** F2, F3. **Files:** `finalize.py`, `tests/finalize/**`. **Human gate:** SME opens it in Word.
- **Description:** Accept-all using F1's `revisions`. Recompute REF results from list labels, SEQ caption numbers and TOC entries. Leave pre-existing broken REFs unchanged and log them. Offer a dirty-TOC option so Word refreshes page numbers on open.
- **Acceptance criteria:**
  1. `specamend finalize <tracked> clean.docx` works. The scorer in clean-only mode passes DOCX text and I7.
  2. SME in Word: press F9 on the TOC. No number changes, except page numbers if pagination drifts. Record any drift.

## C4: PDF export and I8

- **Blocked by:** C3. **Files:** `export.py`, `tests/finalize/test_export.py`.
- **Description:** Headless LibreOffice export with an isolated profile and the `SOFFICE` path from the environment. TOC page numbers come from the PDF outline through `pypdf`, with up to 3 pagination rounds. A Dockerfile stage for the Azure container image.
- **Acceptance criteria:**
  1. I8 passes: the PDF text equals the clean DOCX text, independent of pages.
  2. Export runs inside the container image.
  3. Record export time per document. Fail the story above 10 seconds per document, unless real specs show that the limit is wrong. Then agree a new limit with the lead.

## C5: migrate legacy PDF to DOCX

- **Blocked by:** F3. **Files:** `migrate/**`, `tests/migrate/**`. **Human gate:** SME certifies.
- **Description:** A separate tool outside `amend()`. A clean-up script for the output of Word PDF Reflow: restore heading styles and numbering, rebuild REF fields from literal "Section N" text, and remove frame and text-box artifacts. `specamend migrate-diff <legacy.pdf> <migrated.docx>` gives a text diff that the SME signs. A `pdf2docx` nested-table path stays behind a flag, disabled until open question Q12 is answered.
- **Acceptance criteria:**
  1. On a real legacy PDF converted by Word Reflow, `migrate-diff` reports 0 missing words, or each missing word is explained.
  2. Nested table cells match the PDF in a spot check of at least 8 cells.
  3. The SME signs the diff.
  4. A change request then applies to the migrated file with no `Blocked`.
