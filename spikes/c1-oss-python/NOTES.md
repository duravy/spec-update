# C1 "oss-python": Python + lxml on document.xml, LibreOffice headless for PDF only

Run: `python run_spike.py` (from this folder). Each run writes `out/`, with a per-CR `CR-0N.log.txt` that records the resolution, the derived ops, the verify report and the finalize/pdf log.
Word was **not** used, either in the pipeline or by hand. I checked the results with the neutral scorer, with the OOXML XSD and redlining validators from the Anthropic docx skill, and by rendering PDFs to PNG and looking at them.

## 1. Scorer

```
CR     docx_text pdf_text  I2        I7         parts changed in tracked.docx
CR-01  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-02  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-03  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-04  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
CR-05  PASS      PASS      PASS      PASS       ['word/document.xml'] +[] -[]
```

There were no FAILs. The known "Channel Cut-off Notes" repeated-header noise did not occur: LibreOffice's page flow happened to match Word's (10 pages, same breaks).
`CR-05_noref-fix.result.txt`: verify **BLOCKED** with `I7: REF _Ref_s5_2 in 2BFAAF47 ('Returned wires and ACH entries …') points at a deleted bookmark`. Nothing was finalized.

Caveat on the PASSes: the CR-02/CR-05 literal-xref ops (D7) were derived correctly (4.3→4.4, 4.4→4.5, 5.3→5.2). The spike then **auto-approves** them. In production they wait for SME approval (`amend(..., auto_approve_derived=False)` stops before applying them).

## 2. Invariants

- **I1.** Every part except `word/document.xml` is byte-identical in the tracked and clean outputs. The scorer and my own check agree.
  - Inside `document.xml`, every paragraph and table row that holds no touched paragraph serialises to identical bytes. The check matches them by `w14:paraId` (`verify.check_bytes`): 0 untouched-but-changed in all CRs. So does everything outside `<w:body>`.
  - How this works: lxml reproduces Word's serialisation exactly, apart from the XML declaration. `Package.serialise` keeps the original declaration bytes, and parts that were never parsed are written back raw.
  - A test confirms that an empty apply re-saves all 20 parts byte-identically.
  - Limit: paragraphs without a paraId and `w:tbl`-level properties are only covered by the I2/I3 checks, not by the byte check.
- **I2.** I wrote my own reject-all in lxml (`revisions.reject_all`). The check compares reject-all(tracked) with the base as **normalised XML** of the whole body, not just text. Normalisation merges adjacent identical runs, which undoes my run splits, and drops empty pPr/rPr/trPr. It passes for all CRs, and the scorer's independent reject passes too.
- **I3.** After accept-all, the node-by-node diff by NodeId against the base touches only paraIds in `touched` (apply + derived ops). Result: 0 unexpected changes.
- **I7.**
  - verify checks the accepted view before finalize. A REF whose bookmark sits only in a paragraph that vanishes on accept counts as dangling. TOC PAGEREFs are excluded, because finalize regenerates the TOC.
  - finalize checks again after regenerating the TOC, this time including PAGEREFs.
  - Clean outputs have 0 `w:ins/w:del/w:moveFrom/w:moveTo`.
- **I8.**
  - The PDF is exported from the delivered clean DOCX. pdf_text passes against Word's expected PDF.
  - I don't run a separate docx-vs-pdf text check: pdf_text plus docx_text passing implies it for this doc.
- **I6 (bonus).** The revision date and paraIds are deterministic, so two runs give the same bytes (sha256 checked for CR-02 and CR-05).
- **Schema.** All tracked and clean docx pass the docx skill's ISO 29500 XSD validation and its redlining validator (author "Spec Engine"). That validator caught one real bug: `w:ins`/`w:del` must be the *first* children of `pPr/rPr` (CT_ParaRPr). It is fixed.

## 3. Capabilities

| Capability | How | Difficulty |
|---|---|---|
| Tracked replace in runs | `ooxml.text_map` maps each visible char to its `w:t`, skipping `w:del` and field codes. Split the runs at the span edges, wrap the covered runs in `w:del` (t→delText, instrText→delInstrText), then add `w:ins` with the first deleted run's rPr | Medium. The text map is the core abstraction, and everything else reuses it |
| Quote spanning a field (cr05-3) | If the span overlaps a field result, it must cover the whole result. The deletion then grows to the field's begin..end runs, so the REF is deleted whole. A partial cover raises ApplyError | Medium |
| Nested-table cells | Ingest builds Table→Row(key=first cell)→Cell(col_header from the header row)→nested Table. The selector is caption → row_key → col_header → nested row_key/col_header | Easy |
| Row insert/delete | Clone the anchor data row. Strip tblHeader, give it fresh paraIds, add `trPr/w:ins`, and mark the runs and paragraph marks as `w:ins`. Delete = `trPr/w:del` plus all runs in `w:del` | Easy |
| Section delete | Heading plus following siblings up to the next heading of the same or higher level. Each paragraph gets all runs in `w:del` and its mark deleted (`pPr/rPr/w:del`); tables get every row deleted. Accept-all drops the emptied paragraphs together with their bookmarks. That is what makes the dangling REF visible | Medium. The bookmark semantics on accept are the subtle part |
| Section insert | New paragraphs after the section's last element, with an inserted paragraph mark and an inserted run. pPr/rPr come from a same-level heading or the section's first body paragraph | Easy |
| Accept-all | lxml (`revisions.py`): drop rows marked deleted, drop `w:del`/moveFrom, unwrap `w:ins`/moveTo, merge paragraphs with a deleted mark into the next one, drop `*PrChange` and orphan bookmarks. One skeleton serves accept and reject. It is deterministic and only touches revision-bearing nodes. I did not use LibreOffice's AcceptAllTrackedChanges | Medium |
| List-number evaluation | `numbering.py`: numPr from the paragraph or the style chain, ilvl from the `lvl/pStyle` link, lvlText `%n`, numFmt (decimal, letter, roman), start/startOverride, lvlRestart, isLgl, one hop of numStyleLink. Counters are per abstractNum. Gives "4.3" and "Appendix A" exactly | Medium (~150 LOC). It is the base for both REF `\w` and the D7 renumbering map |
| REF update | Result = the target heading's computed label (`\w`, `\r`; `\n` gives the last level only) or the bookmark text. Written into the cached result runs | Easy once numbering exists |
| SEQ update | Counted per identifier in document order (`\r`, `\c`, `\h`) | Easy |
| TOC update | Done in lxml: parse `\o "1-3"` and `\t "Appendix Heading,1"`, keep existing entry paragraphs byte-identical when their bookmark still exists, renumber them, create new ones from a same-level template (with a new `_Toc` bookmark on the heading), and remove entries for deleted headings. **Page numbers:** export with LibreOffice, read heading pages from the PDF outline LibreOffice writes, write them into the PAGEREF results, export again, and repeat until stable (CR-02 and CR-05 needed 2 rounds) | Hardest part, but tractable. Page numbers are LibreOffice's layout, not Word's. They matched Word on this document |
| D7 literal xrefs | `impact.py`: map old→new labels by heading paraId, regex `Section N.N` / `Appendix X` over original text (not field results, not this CR's insertions), and emit ReplaceText ops with quote, 30-char prefix/suffix and a table selector. They go through the same resolve → apply → verify path. A reference to a deleted heading becomes a warning for the SME | Medium |
| PDF export fidelity | LibreOffice 26.8 `--convert-to pdf`. I rendered base pages 2, 5 and 9 next to CR-01/CR-02 at 60 dpi and looked at them: fonts, nested tables, header/footer, TOC leaders and page breaks are near-identical to Word's PDF. Same page count (10) | Good on this doc. Calibri-like metrics were available |

Measured side finding: LibreOffice **recomputes REF `\w` at layout**. An accept-only DOCX with stale caches still prints "4.5" in its PDF. It does **not** regenerate the TOC: the RTP entry was missing and the old numbers stayed.
So doing REF/TOC in lxml is needed for the DOCX that Word users open, and LibreOffice alone would hide stale caches in the PDF.

## 4. Size, time, processes, licences

- **Size.** About 1,550 non-blank lines of Python: `engine/` has 11 modules (ooxml 216, apply 315, finalize 265, ingest 204, resolve 183, numbering 158, verify 137, revisions 109, pipeline 100, impact 74, lo 67), plus `run_spike.py` and `alt/lo_update_all.py` (51, measurement only).
- **Pipeline wall time.** 26 s for all 5 CRs plus the blocked run. That is about 0.3–0.5 s per CR for ingest → resolve → apply → impact → verify → finalize in lxml, and 2.5–8 s per CR in LibreOffice (1–2 PDF exports; the first launch is slower).
- **Build time.** About 3 hours of hands-on work, not counting the wait for the LibreOffice install and the rate-limit pause.
- **External processes.** Only `soffice --headless --convert-to pdf`. It reads the DOCX and never writes it.
- **Licences.**
  - lxml: BSD.
  - LibreOffice: MPL-2.0.
  - PyMuPDF: **AGPL-3.0 or commercial**. It is used only to read the PDF outline for TOC page numbers, and by the scorer. pypdf (BSD) could replace it, because it reads outlines too. Check with legal before using PyMuPDF in a service.
  - defusedxml (PSF) and the docx skill validators (Apache-2.0) were used only for validation, outside the pipeline.

## 5. Alternatives considered

- **LibreOffice updates fields and indexes, then saves the DOCX** (`alt/lo_update_all.py`, UNO). I measured it on CR-02 and rejected it:
  - It rewrote 17 of 20 parts, dropped `footnotes.xml`, `endnotes.xml` and `webSettings.xml`, and added `custom.xml`.
  - It stripped all 353 `w14:paraId` and 1,319 rsid attributes. That destroys D3 NodeIds and I1.
  - It **duplicated the three Appendix entries** in the TOC, because it honoured both `\o` and `\t` for "Appendix Heading".
  - In the scorer, CR-02 docx_text and pdf_text FAIL with it.
- **LibreOffice `.uno:AcceptAllTrackedChanges`** (docx skill `accept_changes.py`): same full-file re-save cost. The docx skill's SKILL.md also notes that it mishandles deleted paragraph marks. Rejected in favour of lxml accept-all.
- **docx skill `merge_runs.py`.** It re-serialises the whole part through minidom and strips rsids, which breaks I1. I didn't need it, because the I2 check merges runs only in its comparison copy.
- **python-docx.** It has no tracked-change API and adds nothing over lxml for this work. Not used.
- **Computing TOC page numbers myself.** That needs a layout engine; I measure them in LibreOffice's PDF instead.

## 6. What breaks first on a real 50-page spec edited for years

1. **Split runs, rsids, proofErr, smartTags, bookmarks mid-sentence.**
   - The text map already concatenates across runs and splits only at span edges, so quotes that cross runs work. My test document has no such splits.
   - `_groups` wraps only *adjacent* sibling runs. A `w:proofErr`/`w:bookmarkStart` between two deleted runs makes two `w:del`s, which is fine. But runs inside `w:smartTag`/`w:sdt`/`w:customXml` are untested.
2. **Existing tracked changes or comments in the base.** Quotes that overlap someone else's `w:ins` are refused (ApplyError). Comment ranges (`commentRangeStart`) inside a deleted section are left in place, which needs a cleanup rule.
3. **Numbering edge cases.** Heading numbering with `w:lvlOverride/w:lvl` redefinitions, several `w:num` sharing an abstractNum with restarts, legacy numbering, manually typed numbers ("4.3 " in the text), and numbered headings in tables. My evaluator covers the common path only. It should be checked against Word's cached numbers (`w:lastRenderedPageBreak` doesn't help here) on real specs.
4. **TOC variants.** These are unhandled: `\n`, `\p`, `\u`; custom TOC styles; TOCs inside an `sdt` (docPartObj); several TOCs or a table of figures; a TOC whose last entry paragraph also holds the field end. In those cases I raise or don't update.
5. **Layout-dependent output.**
   - Page numbers come from LibreOffice, so they can disagree with Word's on long documents (font metrics, keep-with-next, table header repeat). PAGEREF outside the TOC, NUMPAGES and the like get the same treatment.
   - Fonts must be installed in the container (Azure), or both the PDF and the page numbers drift.
6. **Selectors.**
   - Captions are taken from the paragraph *before* the table; captions placed below tables are not.
   - Tables without captions can only be selected through nesting.
   - Row keys must be unique, and "Ambiguous" is reported correctly but will be common in real specs (repeated "Total" rows).
7. **Content controls and fields with inner structure** (nested IF/REF, fields spanning paragraphs): a quote touching them is refused rather than handled.
