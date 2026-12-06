# C2 "docx-cli": spike notes

Stack: **kklimuk/docx-cli** (bun-docx 0.29.0, MIT, TypeScript on Bun 1.4.5) is the apply engine. It is built from source at commit `4f61487` into `docx-cli/dist/index.js` and pinned there. A **Python 3.13 + lxml** orchestrator calls it as a subprocess and does resolve, impact, verify and finalize. **LibreOffice** headless does the PDF export only.
Run it with `python run.py`. That writes `out/`. Then score with `python spikes/shared/score.py spikes/c2-docx-cli/out`.

## 1. Scorer

```
CR     docx_text pdf_text  I2        I7         parts changed in tracked.docx
CR-01  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-02  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-03  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-04  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-05  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
```

There are no FAILs, and CR-02's PDF did not show the known "Channel Cut-off Notes" noise. Two caveats:

- **The scorer's I7 is name-only.** I ran CR-05 without `cr05-3` and let docx-cli accept-all naively. The scorer's `i7_problems()` then reports `[]`, although a REF still points at Cheque Imaging. docx-cli's accept keeps the `_Ref_s5_2` bookmark, collapsed into an empty paragraph, so the name still exists. My engine blocks this case because its I7 check also requires the bookmarked text to survive in the accepted view (`engine/verify.py: dangling_refs`). The blocked run is in `out/CR-05_noref-fix.result.txt`: `BLOCKED at finalize: invariant 7: REF _Ref_s5_2: bookmarked content is deleted`.
- **CR-05 leaves an empty paragraph.** The clean CR-05 has an empty paragraph where 5.2 was, visible as an extra blank line on PDF page 6. docx-cli's range delete keeps the last paragraph's mark (see section 3). The scorer ignores empty paragraphs.

Manual check: I opened every tracked docx in Word (COM, scratch script, **not** part of the pipeline). I counted revisions, checked that the author is "Spec Engine", ran Word's own RejectAll and compared the result with the base text. All 5 match. This check found a real docx-cli bug (finding 1).

## 2. Invariants

**I1.**

- Raw docx-cli output, measured on a single span edit:
  - **Every XML part it loads is re-serialised**, including styles, numbering, headers/footers, settings, footnotes and `[Content_Types]`, even though the edit touched none of them.
  - The changes are semantically harmless but not byte-identical:
    - the CRLF after the XML declaration is dropped;
    - `"` and `'` in text become `&quot;`/`&apos;`;
    - in core.xml, `<a></a>` becomes `<a/>`;
    - the zip gains directory entries (`word/`, `word/_rels/`, `docProps/`), uses a different deflate level and gets new timestamps.
  - Attribute quoting and order were preserved.
  - The README's "everything else passes through untouched" holds at the XML-info-set level, not at the byte level.
- With my glue (`apply.restore_untouched_bytes`, about 60 LOC):
  - Base zip order, compression and timestamps are restored.
  - Any part that is C14N-equal to the base gets the base bytes back.
  - `document.xml` is token-spliced: wherever docx-cli's token equals the base token after entity normalisation, the base bytes are emitted. The splice is accepted only if its C14N equals docx-cli's output.
- Result: **only `word/document.xml` differs, and it is byte-identical outside the touched runs/rows/paragraphs.** For example, CR-01 has 4 changed token regions, all inside the one edited cell. Even `settings.xml` is untouched, because I use per-command `--track` rather than `track-changes on`.

**I2.**

- Checked in three ways, and all pass:
  - docx-cli `reject --all`, compared with my own lxml reader;
  - the scorer's independent reject;
  - Word RejectAll (manual).
- Caveat: docx-cli's reject does **not** turn `w:delInstrText` back into `w:instrText` (see finding 1). A docx-cli-rejected file therefore contains a stray delInstrText. Text comparison passes anyway.

**I3 (locality).**

- How it is checked: accept-all via docx-cli, then a block-level sequence diff against the base. Every changed base block must be in some resolved op's `touched` set, and every insertion must sit next to a touched block.
- Derived-op block indexes from the tracked stage-1 file are mapped back to base indexes (`DocIndex.to_baseline_indexes`).
- All 5 CRs pass.

**I7.**

- Before finalize: no visible REF/PAGEREF outside the TOC may point at a missing bookmark, or at a bookmark whose accepted-view text is empty.
- After finalize: the same check, plus no ins/del/moveFrom/moveTo elements.
- The TOC's own PAGEREFs are excluded, because finalize rebuilds the TOC.

**I8.**

- The scorer's pdf_text matches the SME PDF, including heading numbers, REF results and TOC lines.
- I also inspected page images:
  - base page 2 against CR-02 page 2: TOC with the new 4.3, and 4.4/4.5 shifted;
  - CR-02 page 5: new section and new channel row;
  - CR-05 page 6: 5.3 renumbered to 5.2, sentence with the REF removed.
- I did not separately check that the PDF text matches the clean docx text as an order-insensitive multiset.

## 3. Capabilities

| Capability | How | Difficulty / notes |
|---|---|---|
| Tracked replace in runs | `edit --at pN:S-E --text NEW --track` | Easy. It splits the run, emits `w:del`+`w:ins` and keeps `sz`. Offsets are docx-cli's accepted-view char offsets; my index reproduces them exactly (checked against `read --ast` on every run). It replaces the whole quote rather than word-diffing (word diff only happens on whole-paragraph markdown edits, which would risk the REF fields). `--text ""` leaves an empty `<w:ins><w:r><w:t/></w:r></w:ins>` (harmless noise). |
| Nested-table cells | Locator `t3:r2c1:t0:r1c1:p0:4-10` | Easy once resolved. The locator grammar chains to any depth. |
| Tracked row insert | `tables insert-row --at tN --position R --cells "a,b" --track` | Works, and emits `trPr/w:ins`. **`--cells` splits on commas with no escape**, so cells containing a comma are inserted empty and then filled by a tracked `edit` (CR-03 glossary). New rows lack `tcPr/tcW`, and cell runs are not wrapped in `w:ins`; Word accepts and rejects them correctly anyway. Only takes `tN`: **no row ops on nested tables**. |
| Tracked row delete | `tables delete-row --at tN:rR --track` | Emits only `trPr/w:del`; the cell runs are not wrapped in `w:del` (Word handles it). The AST then shows the row's runs as normal text, which my AST cross-check had to special-case. |
| Section delete | `delete --at pA-pB --track` | Works. **It did NOT refuse to delete bookmarked headings** (the "points to" guard is about comments etc.), so it neither blocks CR-05 nor provides I7. It keeps the LAST paragraph's mark, so after accept an empty paragraph remains, holding the orphaned `_Ref`/`_Toc` bookmarks. The cross-paragraph span form `pA:0-pB:0` that would fix this returns BLOCK_NOT_FOUND for `edit` and `delete`. Sections containing tables are not handled (spike raises). |
| Field inside a deleted span (cr05-3) | Same span edit | It deletes the whole field (begin, instr, separate, result, end), each run in its own `w:del`. **Bug: it keeps `w:instrText` inside `w:del`, and Word refuses to open the file ("corrupted")**. `docx validate` says valid. Glue (`apply.fix_deleted_field_codes`) renames it to `w:delInstrText`; after that, Word opens, counts and rejects correctly. |
| Insert section | `insert --batch` with `{"after":anchor,"text":..,"style":"Heading2"}` lines | Easy. It stacks in order, gives tracked paragraph marks, and the heading picks up auto-numbering from the style. I used `text`, not markdown, to avoid markdown parsing of spec text. New paragraphs get no `w14:paraId`. |
| Accept-all | `track-changes accept --all` | Works (row/para/run). Bookmarks in deleted content survive, collapsed. |
| REF field update | **Mine** (`finalize.update_fields`) | docx-cli has no field update. I compute the `\w` result from my numbering evaluator, plain REF from bookmark text, and SEQ counters. About 40 LOC. |
| TOC update | **Mine** (`finalize.rebuild_toc`) + LibreOffice for page numbers | I rebuild entries from headings using `\o`/`\t` switches, clone existing entry paragraphs as templates, and add a `_Toc` bookmark to new headings. Page numbers come from a first LibreOffice render (each heading located in the PDF), then a second render. About 120 LOC and the most fragile part (it assumes the Word-style TOC layout: hyperlink, number, tab, title, tab, PAGEREF). |
| List numbers old→new | **Mine** (`ooxml.list_labels`) | docx-cli's AST and `read` expose **no list labels, no fields and no bookmarks**. `outline` even omits the AppendixHeading headings. I wrote a numbering.xml evaluator (abstractNum, style-linked numPr, lvlText, start/startOverride, formats) and run it over one tracked tree in two views (baseline/accepted). That gives `{'4.3':'4.4','4.4':'4.5'}` (CR-02) and `{'5.2':None,'5.3':'5.2'}` (CR-05). |
| Literal xref ops (D7) | **Mine** (`impact.py`) | Regex `Section N` / `Appendix X` over accepted text, with REF results masked out. Emits a semantic ChangeSet (`out/CR-0N_derived_xref_ops.json`), which is resolved and applied through the same path. CR-02 derived 2 ops (Escalation "Section 4.3", Glossary "Section 4.4"); CR-05 derived 1 (Glossary "Section 5.3"). A literal pointing at a deleted section is reported for the SME, not auto-fixed. |
| PDF export | LibreOffice `--convert-to pdf`, private `-env:UserInstallation` per call | Text-perfect against the SME PDF; the visual look matches Word's closely (fonts, numbering, nested tables, repeat header). About 3.5 s per render × 2 renders per CR. |

**Translation layer (semantic → positional).**

- `ooxml.DocIndex` walks `document.xml` and assigns exactly docx-cli's ids (`pN` counts top-level paragraphs, `tN` top-level tables, `tN:rRcC:pK` / `:tK` inside cells).
- On every version it resolves against, `check_against_ast` asserts that each id names the same text in docx-cli's `read --ast` output. This found the row-delete AST quirk immediately.
- Resolution is exact: heading path (full path, or a unique suffix), caption with the label stripped, row key (first cell), column header (row 0), optional nested row/column, and quote+prefix+suffix that must hit exactly once. Anything else becomes `Ambiguous`/`NotFound`, and the whole ChangeSet blocks (D8). Overlapping ops block too.
- All locators come from one read of the version. Ops are applied **bottom-up**, one docx-cli call each. Tracked edits never remove blocks, so the only ids that shift are later ones, and those were already used.

## 4. Size, time, processes, licences

- **Code I wrote:** 1,182 non-blank, non-comment lines of Python (1,399 with blanks/comments): `run.py` 100, `ooxml` 443, `resolve` 235, `finalize` 256, `apply` 155, `impact` 82, `verify` 75, `dcli` 53. Plus a 20-line PowerShell script for the manual Word check (scratch, not pipeline).
- **How much docx-cli replaced:**
  - It replaced the **OOXML mutation** (run splitting, w:ins/w:del, tracked rows and paragraph marks), **accept/reject-all** and **XSD validate**. That is roughly the "apply" module, and it is the hardest-to-get-right 30% of an engine.
  - Everything else is glue or my own code: resolve, the index and locator translation, numbering evaluation, field/TOC update, impact, verify, I1 byte restore, and two bug workarounds (delInstrText, comma cells).
  - Without docx-cli, apply would have been about 300–400 more lines of lxml.
- **Wall time:** about 60 s for all 6 runs. Per CR it is about 11 s: about 3 s for 8–10 docx-cli calls (about 0.3 s each, mostly Bun start plus parse/serialise of the whole package) and about 7 s for two LibreOffice renders. The noref run takes 3.8 s and stops before finalize. Spike effort was about one working session, including probing docx-cli.
- **External processes:** `bun.exe` (one process per docx-cli verb; I call `bun.exe` directly, because the npm `.cmd` shim would re-quote arguments through cmd.exe) and `soffice.exe` (PDF).
- **Licences:**
  - docx-cli: MIT. Its dependencies are MIT/BSD/ISC-style: fast-xml-parser, jszip (MIT/GPLv3 dual, used under MIT), libxml2-wasm, `@hyzyla/pdfium` (Apache-2.0/BSD, only for `render`). I did not audit all 133 packages.
  - Bun: MIT.
  - lxml: BSD.
  - pymupdf: AGPL. It is used only to read the rendered PDF for TOC page numbers and for my visual check; it would need replacing (e.g. pypdf/pdfminer) or a licence.
  - LibreOffice: MPL-2.0.

## 5. Alternatives considered and rejected

- **Importing docx-cli's TypeScript core as a library** (`@core/...`) instead of the CLI. The tsconfig path aliases and the custom JSX runtime make it run only from inside the repo (`bun src/index.ts` failed outside it with `react/jsx-dev-runtime`). Its internal API has no stability promise. The CLI plus `--batch` and `--json`/`--ast` is the supported surface.
- **Single-batch apply** (all ops from one read in one `--batch`). docx-cli batches only within one verb (edit, insert or delete), and `tables` verbs and range deletes are not batchable. Bottom-up sequential calls were simpler and correct.
- **Whole-paragraph markdown `edit`** (word-level diff). It rewrites the paragraph through its markdown model, which risks REF fields and formatting. Span edits were exact.
- **LibreOffice for field/TOC update** (UNO `updateAll()` + index update, then save as docx). It would rewrite the whole package through LO's DOCX filter, so the clean docx would drift from Word's original markup. I kept LO for rendering only.
- **`track-changes on`** in the document. It changes settings.xml (I1); per-command `--track` gives the same markup.

## 6. What breaks first on a real 50-page spec edited for years

1. **Process-per-op cost and re-serialising everything.** Each verb re-parses and re-writes the whole package (about 0.3 s here; it scales with document size). A 50-page doc with 20 ops is about 20 full round-trips. The byte-restore splice uses `difflib` over about 15k tokens per part; it will get slow (O(n²) worst case) on 500k-token documents.
2. **Fields docx-cli doesn't understand.**
   - The delInstrText bug shows that field-in-revision cases are untested upstream.
   - Nested fields, `fldSimple`, PAGEREF-in-body and STYLEREF, and REF switches beyond `\w`/`\h` (`\r`, `\n`, `\p`) are only partly handled by my updater.
   - Hyperlinked REF fields split across runs with different formatting will make `_set_result` collapse formatting.
3. **Numbering overrides.**
   - My evaluator handles abstractNum, style numPr and startOverride.
   - It does not handle `lvlOverride/lvl` redefinitions, `isLgl`, legacy numbering, or lists continued across num instances with different restart rules.
   - Literal-xref derivation depends on the evaluator being exactly right.
4. **TOC rebuild assumptions.** It assumes Word's hyperlink + tab + PAGEREF entry layout, with the TOC end in its own paragraph (the spike raises otherwise). A TOC inside an `sdt` content control, custom TOC styles, or `\n`/`\p` switches will break it.
5. **Locator translation.**
   - The translation assumes my walk counts blocks exactly like docx-cli. Content controls (`sdt`) wrapping paragraphs or rows, text boxes, `altChunk`, tracked changes already in the base, and `moveFrom`/`moveTo` are all places the two models can disagree.
   - The AST cross-check will catch the disagreement and block, but it will block often.
   - Split runs and rsids are fine: offsets are over flattened text, and docx-cli splits runs itself.
6. **Sections containing tables, and mixed table+paragraph deletes.** These are not supported, and the range delete leaves an empty paragraph plus orphaned bookmarks behind.
7. **Pre-1.0, single maintainer, CLI-first.**
   - Version 0.29 with breaking changes in recent minors (`feat(images)!`).
   - For a Python/Azure service, docx-cli would be a pinned, vendored Bun binary (`bun build --compile` is available), called as a subprocess.
   - It is acceptable as an apply backend behind our own resolve/verify gates (which caught or worked around every defect found here). It is not something to trust without those gates. Any upgrade needs the full eval plus the Word-open check.
