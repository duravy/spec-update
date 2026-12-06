# Arena synthesis: engine stack and PDF→DOCX migration (2026-12-06)

The decision these spikes answer is in `docs/stack-tradeoffs.md`, "What the arena should decide" (S1, S2, S3).
Inputs: the synthetic spec in `samples/synthetic/`. ChangeSets are hand-written in `shared/changesets/` and stand in for the LLM step; the LLM is not tested here.
The neutral scorer is `shared/score.py`. It was calibrated as follows:
- the SME ground truth scores all PASS;
- the untouched base fails with exactly the ANSWER_KEY diffs;
- a mutant with a dangling REF fails I7.

## Result

| | C1 open-source Python + lxml | C2 docx-cli (+ Python glue) | C3 Aspose.Words (evaluation mode) |
|---|---|---|---|
| Scorer, real base (25 checks) | **25/25** | **25/25** | 0/25: evaluation mode truncates at ~200 paragraphs, and the base has 291 |
| CR-05 without the REF fix | BLOCKED (verify, I7) | BLOCKED (finalize) | blocked, but for the wrong reason (truncation NotFound) |
| Parts changed, tracked docx | `document.xml` only, byte-identical outside the edits | same, but only through a ~60-line byte-restore after docx-cli. The **clean** docx re-serialises 15 parts | all 17 parts rewritten; footnotes and endnotes dropped; rsids stripped |
| External runtimes | LibreOffice (PDF + TOC page numbers only) | Bun + ~133 npm packages + LibreOffice | .NET (embedded) |
| Engine code | ~1,550 lines, 11 modules matching architecture.md | ~1,180 lines of glue + docx-cli + 2 bug workarounds | ~500 lines, one file |
| Cross-judge (Fable) average | **4.5** | 2.8 | 2.2 |

- **Base: C1.** Both the cross-judge and I picked it independently. It is the only stack that meets I1 without fighting its own tool. It has one external process, and its modules map one-to-one onto architecture.md.
- **C2 rejected as the engine.** docx-cli replaced only the apply step, and the glue still needed its own numbering, fields, TOC and byte restoration. It also wrote a file Word refuses to open: a field code inside a deletion was left as `w:instrText` instead of `w:delInstrText`, and docx-cli's own XSD `validate` passed it.
- **C3 not judgeable.** It needs the 30-day temporary licence (a form on Aspose's site, business email; you have to request it).
  - Even licensed, every save rewrites the whole package, so **I1 cannot hold with Aspose**.
  - What a licence would buy is a test-time oracle: compare our numbering, REF and TOC results against Aspose's on real specs.

## Grafts into `synth/` (a copy of C1; each one proven by `synth/test_grafts.py`, 6/6)

| # | Graft | Source | Why |
|---|---|---|---|
| G1 | Validate the ChangeSet's shape before resolving | my adversarial probe on C1 | A CELL selector with no table crashed C1 with a `TypeError` instead of blocking. The ChangeSet is untrusted LLM output |
| G2 | Refuse to delete a region that holds another author's pending `w:ins` | cross-judge finding on C1 | C1 skipped such runs, so they would have survived accept-all. Now BLOCKED (D4) |
| G3 | I7 blocks only on REFs that are *newly* dangling | C3 (`engine.py:533,546`) | Otherwise any legacy spec with one old broken REF blocks every CR. The test also exposed a crash in `update_refs` on such REFs, which is now fixed |
| G4 | Captions below a table are attributed to it | C2 (`ooxml.py:caption_of`) | C1 handled captions above only |
| G5 | pypdf (BSD) replaces PyMuPDF (AGPL) for the PDF outline | licence review | AGPL in a bank's delivery pipeline needs a legal decision; pypdf does the same job |
| — | `ApplyError` → BLOCKED instead of an exception escaping `amend()` | found while testing G2 | D8: block the whole set |

**Not grafted:**
- C2's empty-bookmark I7 net. C1's accept-all already removes a deleted paragraph's bookmarks, and the scorer now checks this independently.
- C3's `update_fields()`. It refreshes *every* field, which violates locality.

**Untested:**
- G4's rule that a caption touching two tables counts as ambiguous.

## Verification of the synthesis

- `python spikes/shared/score.py spikes/synth/out` gives 25/25 PASS. Only `word/document.xml` changes.
- `python spikes/synth/test_grafts.py` gives 6/6.
- CR-05 without cr05-3 is BLOCKED on `REF _Ref_s5_2`.

## S3: PDF→DOCX migration (details in `s3-pdf2docx/NOTES.md`)

| Converter | Verdict |
|---|---|
| **Word PDF Reflow** (desktop) | **Best structure**: live heading numbering, TOC field, real header and footer. It flattens nested tables and loses REF fields. Fine for a one-time migration that an SME supervises; not a server option. |
| **pdf2docx** (MIT, but depends on AGPL PyMuPDF) | **Best content**: 8/8 cell checks, nested tables kept. All its structural losses can be fixed by script. The scriptable path. |
| LibreOffice | Rejected: 514 text boxes |
| pdf-cli → docx-cli, Docling | Rejected: they corrupt nested-table values (limits run together) |
| Aspose.PDF (evaluation) | Not judgeable: 4-page cap |
| Adobe PDF Services | Not run: needs credentials |

Recommendation: run Word Reflow on the SME desktop, then an automated clean-up step, then SME certification against a text diff of the legacy PDF. Use pdf2docx as the source for nested tables. The clean-up steps are listed in the S3 notes.

## What the reference projects contributed

- **Anthropic `docx` skill** (Apache-2.0 in the current repo):
  - Its OOXML XSD validator and redlining validator were used by C1 and caught a real bug: the paragraph-mark `w:del` must come first in `rPr`.
  - Do not use its `merge_runs.py` across a whole part: it strips rsids and re-serialises.
  - It has no code for fields or list numbering.
- **Anthropic `pdf` skill:** reading, forms and OCR only. No PDF→DOCX.
- **docx-cli:** good ideas (word-level tracked diffs, nested-table locators, all-or-nothing batches). Its positional locators conflict with D2, and it re-serialises every part. Not adopted.
- **pdf-cli:** macOS-gated and has no DOCX output. As a reader it lost nested-table structure on this spec. Not adopted.

## Open risks before a real spec (from the C1 notes and the cross-judge)

- `numbering.xml` `lvlOverride/lvl` variants and TOC switch variants are untested.
- Body-level content controls and existing comments are untested.
- TOC page numbers come from LibreOffice's layout, which can drift from Word's on long specs. Mitigation: mark the TOC dirty so Word refreshes it on open, or accept the drift.
- New TOC paragraphs get no `w14:paraId`.
- Everything here ran on a clean, Word-generated, 10-page document. Run the same scorer on one real redacted spec before committing.
