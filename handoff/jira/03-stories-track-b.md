# Stories: Track B, apply and revisions

Owner: _(name)_. Component and label: `track-b`. A `ResolvedChangeSet` becomes a tracked DOCX by author "Spec Engine". The input is always the golden resolved files, so this track never needs Track A's code.

**Gate for every Track B story:** the scorer in tracked-only mode passes. That means I2 holds (reject-all equals the base), the tracked file is well formed, and only `word/document.xml` changed. The accept-all text equals the golden accept-all text.

## F1: OOXML package and revisions

- **Blocked by:** PR-0. **Files:** `ooxml.py`, `revisions.py`, `tests/foundation/test_ooxml*.py`, `test_revisions*.py`.
- **Description:** A package that opens a DOCX as zip plus lxml and keeps the raw bytes of untouched parts. A text map, fields, and file-to-file accept-all and reject-all.
- **Acceptance criteria:**
  1. Open and save with no edits leaves every part byte-identical (I1).
  2. `specamend accept <tracked> <out>` and `specamend reject <tracked> <out>` work.
  3. Reject-all on each golden tracked file gives the base body.
  4. Accept-all output has no `w:ins`, `w:del`, `w:moveFrom` or `w:moveTo`.
  5. Perf: record accept-all time on a real spec.

## B1: ReplaceText, including cells and nested cells

- **Blocked by:** F2. **Files:** `apply/text.py`, `tests/apply/test_replace.py`. **Human gate:** SME opens it in Word.
- **Description:** Tracked `w:del` and `w:ins` within runs. Split runs at offsets. A span that crosses a field result uses `w:delInstrText` and never `w:instrText`. Keep the formatting of the replaced run.
- **Acceptance criteria:**
  1. `specamend apply <resolved.json> <base> out.docx` passes the Track B gate for each text-replace reference change request.
  2. A span across a REF field passes tracked well-formedness.
  3. A split-run mutant (the same text in three runs with different rsids) gives the same accept-all text.
  4. An SME opens a tracked file in Word: no repair prompt, and every redline is visible, including one in a nested table.

## B2: InsertNode and DeleteNode, including sections

- **Blocked by:** B1. **Files:** `apply/blocks.py`, `tests/apply/test_blocks.py`. **Human gate:** SME opens it in Word.
- **Description:** Inserted headings and paragraphs take styles from a sibling, get new unique `w14:paraId` values, and carry a tracked paragraph mark. A section delete puts the paragraph-mark `w:del` first in `rPr`. A pending insertion by another author in the delete range blocks the set (`Blocked(APPLY, PendingRevision)`).
- **Acceptance criteria:**
  1. Insert and delete reference change requests pass the Track B gate.
  2. The pending-insertion mutant blocks.
  3. New paragraphs get `paraId` values unique across the package.
  4. SME in Word: an inserted section shows as one insertion, and a deleted section as one deletion.

## B3: InsertRow and DeleteRow

- **Blocked by:** B1 (can run beside B2). **Files:** `apply/rows.py`, `tests/apply/test_rows.py`. **Human gate:** SME opens it in Word.
- **Description:** Tracked rows through `trPr/w:ins` and `trPr/w:del`. Copy cell properties from the neighbor row. Support `before` and `after`.
- **Acceptance criteria:**
  1. Row reference change requests pass the Track B gate.
  2. SME in Word: inserted rows show as tracked, and Reject All restores the table.

## B4: hardening for real documents

- **Blocked by:** B2, B3. **Files:** `apply/**`, `tests/apply/test_realdoc_mutants.py`.
- **Description:** Each case below either works or gives a precise `Blocked`. None may be silently wrong.
- **Acceptance criteria:** one mutant of a real document per case, with the expected outcome asserted:
  1. a target inside a body-level content control (`w:sdt`);
  2. a target inside existing comment ranges;
  3. a target inside existing tracked changes by another author;
  4. `w:smartTag` and `w:customXml` wrappers;
  5. hyperlink runs.
  Mutants that are not blocked open in Word with no repair prompt.
