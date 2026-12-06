# C3 "aspose": Python + Aspose.Words for Python via .NET 26.11.0, in EVALUATION MODE (no licence)

Word was not used, either in the pipeline or by hand to look at results. LibreOffice was not used.

## TL;DR

- **Evaluation mode cannot process the synthetic spec.**
  - It truncates every document to about 200 paragraphs, on load and again on save.
  - The base has 291 `w:p`. Everything after the "Alert thresholds" caption in 6.2 never reaches the engine: the rest of chapter 6, chapter 7 and Appendices A–C.
  - The resolver therefore correctly reports `NotFound`, and D8 blocks CR-02..CR-05.
  - CR-01 resolves, but finalize blocks it: REF fields into the truncated tail render "Error! Reference source not found."
  - Result: **every scorer check FAILs, and 100% of those FAILs come from evaluation mode** (truncation plus watermark text). Stripping the watermark recovers nothing, because the content is gone.
- **On fixtures small enough for evaluation mode, the engine is correct on all 5 CRs.** These fixtures are trimmed copies of the base: the same chapters and headings, with the bodies of untouched chapters dropped (see `make_probe_fixture.py`).
  - Tracked edits, TOC, REF `\w` renumbering, derived literal xrefs, section/row delete, nested cells and the CR-05-noref BLOCK all work.
  - Every remaining diff is explained by the fixture or by the evaluation watermark. Details below.
- **Fidelity cost (I1):** Aspose re-serialises every part from its own model.
  - All 17 shared parts change. `footnotes.xml`/`endnotes.xml` are dropped, `rsid*` attributes are stripped, and settings and compat elements are lost.
  - 0% of untouched paragraphs are byte- or structurally identical. 55–65% are identical once `rsid*` attributes are ignored.
- To judge Aspose for real, someone needs to request the **free 30-day temporary licence** (a business email address is required; that is a user action) and re-run `python run.py out`. No code change should be needed.

## 1. Scorer

`out/`: the real run on the full base. Only `CR-01_tracked.docx` exists; every other artifact was blocked.

```
CR     docx_text pdf_text  I2        I7         parts changed in tracked.docx
CR-01  FAIL      FAIL      FAIL      FAIL       [all 17 shared parts except theme1.xml] +[header1..3.xml.rels, media/image1.png] -[endnotes.xml, footnotes.xml]
CR-02  FAIL      FAIL      FAIL      FAIL       - +[] -[]
CR-03  FAIL      FAIL      FAIL      FAIL       - +[] -[]
CR-04  FAIL      FAIL      FAIL      FAIL       - +[] -[]
CR-05  FAIL      FAIL      FAIL      FAIL       - +[] -[]
```

`out-eval-artifacts-stripped/`: the same files after `strip_eval.py`. This is a separate post-process that removes only the known evaluation artifacts (listed in §1a).

```
CR-01  FAIL      FAIL      FAIL      FAIL       [same 17 parts] +[] -[endnotes.xml, footnotes.xml]
CR-02..05  FAIL x4 (MISSING files, blocked)
```

How to read each FAIL:

| CR | Why it fails | Evaluation noise? |
|---|---|---|
| CR-01 | `docx_text`, `pdf_text` and `I7`: clean files are MISSING because finalize BLOCKED. Truncated REF targets (`_Ref_appB`, `_Ref_s6_1`, …) rendered "Error! Reference source not found." `I2` diff: everything from 6.2's table onwards is missing (truncated). | 100% |
| CR-02 | `cr02-3` NotFound: the Revision History appendix was truncated away | 100% |
| CR-03 | `cr03-1`/`cr03-2` NotFound: Fees and Glossary truncated | 100% |
| CR-04 | `cr04-3` NotFound: Appendix B truncated | 100% |
| CR-05 | `cr05-2` NotFound: Fees truncated | 100% |

The engine never guessed. Every truncated target became `NotFound` (D2/D4), and D8 kept the whole set unapplied.

**Probe (informational, not scored against ground truth).**
- Command: `python run.py probe/out --probe` on `probe/fixtures/CR-0N_base.docx`.
- Each fixture keeps the front matter and TOC, every heading paragraph (so numbering and REF bookmarks are unchanged), the chapters the CR's selectors name, and the Glossary.
- I diffed each fixture base against its clean output with my own block-text diff, after the eval strip, with TOC page numbers and SEQ table numbers excluded (both are fixture artefacts). The complete list of changes:

| CR | Changes in the clean output (fixture base → clean) |
|---|---|
| CR-01 | Tier 2 / Wire transfer / Daily limit: `USD 50,000` → `USD 75,000`. Nothing else. |
| CR-02 | New 4.3 "Real-Time Payments" heading and 2 paragraphs, with the TOC regenerated (4.3 RTP, 4.4 Limit Exceptions, 4.5 Cut-off Times). RTP row added after Cheque. Revision-history row 3.3 added. Derived op: Glossary "See Section 4.4" → "4.5". In a second fixture that keeps chapter 5, REF `\w` "cut-off in 4.4" → "4.5". |
| CR-03 | Fee row after "Domestic wire fee". Glossary row "Instant Payment" before "Recall". |
| CR-04 | 12 → 6 in REQ-CDD-010, in table cell "Every 12 months", and in nested App. B cell "(every 12 months)". |
| CR-05 | 5.2 Cheque Imaging (heading + 2 paragraphs) deleted. 5.3 → 5.2 (TOC and heading). Fee row deleted. " Returned cheques are handled as described in 5.2." deleted including the whole REF field. Derived op: Glossary "See Section 5.3" → "5.2". |
| CR-05 without cr05-3 | **BLOCKED**: `I7_new_dangling_refs: ['REF _Ref_s5_2 \w \h']` (see `out/CR-05_noref-fix.result.txt`) |

- Scoring the probe with `score.py` gives `I7` PASS ×5, and `docx_text`/`pdf_text`/`I2` FAIL ×5. In those FAILs, every "+" line is a fixture artefact: SEQ "Table N" renumbered because tables were dropped, and TOC page numbers.
- There are two exceptions. Both were real and are explained below:
  - U+200E in REF results. I found it and fixed it.
  - "Per-transaction" wraps as "Per- transaction" in one narrow nested column. This is a layout difference, in the same family as the known "Channel Cut-off Notes" noise.

### 1a. What evaluation mode does (observed on 26.11.0, cross-checked with docs.aspose.com/words/python-net/licensing/)

The docs say: "inserts an evaluative watermark at the top of the document upon loading and saving and limits the maximum document size to a few hundred paragraphs." The observed details:

- **Truncation.**
  - A synthetic docx with 100/150/200/250/400 plain paragraphs loads as 103/153/202/202/202 paragraphs. The limit is about 200, and Aspose's own added paragraphs count against it.
  - A document built in memory with 400 paragraphs is cut to 200 on save.
  - Each save of a document above the limit appends another "This document was truncated here because it was created in the Evaluation Mode." paragraph. The probe CR-02 clean output had 7 of them.
  - This is not cosmetic. It deletes content, so no post-process can undo it.
- **Body.** The first paragraph says "Created with an evaluation copy of Aspose.Words. To remove all limitations, you can use Free Temporary License" with a hyperlink (+1 relationship in `document.xml.rels`).
- **Headers.** Every header gets an anchored, behind-text picture of the Aspose logo: `word/media/image1.png` plus `word/_rels/headerN.xml.rels`.
- **Footers.** Every footer gets a red paragraph: "Evaluation Only. Created with Aspose.Words. Copyright 2003-2026 Aspose Pty Ltd."
- **PDF.** The same texts are rendered, and the logo watermark appears on every page.
- **docProps.** No evaluation marker. The PDF Producer is "Aspose.Words for Python via .NET 26.11.0", which also happens when licensed. `document.xml` gets the comment `<!-- Generated by Aspose.Words for Python via .NET 26.11.0 -->`.
- Not documented, so assumed licensed-mode behaviour: the dropped `footnotes.xml`/`endnotes.xml` (they held only separator footnotes) and the other re-serialisation effects in §2.

## 2. Invariants

### I1: package fidelity

Aspose loads into its own DOM and writes everything back. Even a load/save with no edits on a fixture produces the following:

- Every part except `theme1.xml` changes. `footnotes.xml`/`endnotes.xml` are removed, together with `w:footnotePr`/`w:endnotePr` in settings.
- **`settings.xml` loses** the `m:mathPr` block (`brkBin`, `smallFrac`, `dispDef`, `lMargin`, …), `w:shapeDefaults`/`o:shapelayout`, `w:decimalSymbol` and `w:listSeparator`. The `rsids` list collapses to one `w:rsid`.
- **`document.xml`:**
  - All `w:rsidR`/`w:rsidRDefault`/`w:rsidRPr` attributes are dropped (107 `rsidRDefault` in one fixture).
  - `w:lastRenderedPageBreak` is dropped.
  - TOC runs lose `w:webHidden`/`w:noProof`, and runs are merged.
  - `w:fldSimple` becomes complex `fldChar` fields.
  - Tables gain `w:tblPrEx`/`tblW`/`tblLayout`/`tblLook`, and their `tblLook` attributes are rewritten (`firstRow`… → `w:val` hex).
  - The namespace declarations are re-ordered and trimmed.
- **`numbering.xml`:** `w:lvlRestart w:val="0"` is dropped. That is harmless here (level 0), but it shows the numbering definitions are regenerated, not preserved.
- **Paragraph level** (tracked output vs base, matched by `w14:paraId`, which Aspose preserves):
  - **0** untouched paragraphs are structurally identical.
  - Ignoring `rsid*`, 105/161 (CR-01), 63/107 (CR-03), 74/133 (CR-04) and 58/113 (CR-05) are identical.
  - The rest are mostly TOC entries, captions (SEQ `fldSimple`) and table cells.
- So **document.xml is not byte-identical outside touched nodes**, and it cannot be with this stack. "Only the touched nodes changed" can only be proven at the model and text level (I3), not at the XML level.

### I2, I3, I7, I8

- **I2.** The engine checks it itself with Aspose `revisions.reject_all()` on a clone, comparing block text with the base. It passes for all 5 CRs on the fixtures. The scorer's own reject-all fails on the probe, only because the probe base is not the full base. On the full base, CR-01's tracked docx is truncated, so it fails too.
- **I3 (locality).** Paragraphs are tagged with `Node.custom_node_id` before editing. After accept-all, every base paragraph whose text changed must be in the op's touched set. It passes for all 5 CRs. I caught a real bug with it: cloned template paragraphs inherit `custom_node_id`, so new nodes must have it reset to 0.
- **I7.** Checked twice:
  - In verify: accept-all, then `update_fields()` (regenerates the TOC so its stale PAGEREF to a deleted heading goes away), then every REF/PAGEREF target must be in `Range.bookmarks`. Only REFs that are newly dangling compared with the base count.
  - In finalize: no revisions left, and no new "Error! Reference source not found".
  - The scorer's I7 passes on all 5 probe outputs.
- **I8.** Not checked by the scorer. On the probe, the PDF text matches the docx text, apart from line-wrap hyphenation in a narrow nested column.

## 3. Capabilities: how and how hard

- **Tracked insert/delete/replace in runs.**
  - `Document.start_track_revisions(author, date)`, then plain node API calls (`insert_after`, `Node.remove()`). Aspose records them as Word revisions.
  - I split runs myself (clone the run, then set `text`) with tracking off, so the split itself isn't a revision.
  - Output is Word-style: `<w:del><w:r><w:delText>12</w:delText></w:r></w:del><w:ins><w:r><w:t>6</w:t></w:r></w:ins>`, with run formatting cloned.
  - Easy, roughly 40 lines.
- **`Range.replace` vs node-level.**
  - `Range.replace` and `replace_regex` are tracked, and .NET look-behind works: `(?<=prefix)12(?=suffix)` gives exactly one tracked `del`/`ins`.
  - A plain literal replace deletes and re-inserts the whole matched string, not the minimal span.
  - **Across a field it is unsafe.**
    - With default options, a quote spanning the REF never matches, because field codes are part of the range text.
    - With `ignore_field_codes=True` it matches, but only the result runs are deleted. An empty `REF _Ref_s5_2` skeleton is left behind, which dangles.
  - So the engine uses node-level edits, and widens a span over whole fields. It refuses to cut a field in half.
- **Field deletion (cr05-3).** `Node.remove()` on the FieldStart/code/separator/result/end nodes under tracking gives one `w:del` per node, with `w:delInstrText` for the code. Word would usually wrap them in one `w:del`, but it is semantically the same.
- **Nested-table cells.**
  - Resolved by caption paragraph, then row key (first-cell text), then column header (header-row text), then `cell.get_child_nodes(TABLE)`, then the same row/column match again.
  - Ambiguous and NotFound are reported at each step.
  - Easy with Aspose's typed `Table`/`Row`/`Cell` model.
- **Row insert/delete as tracked revisions.**
  - Insert: clone the key row with tracking off, set the cell texts, then `insert_after` under tracking.
  - Aspose writes `w:trPr/w:ins`, plus a paragraph-mark `w:ins`, plus run `w:ins`, **plus `w:cellIns` in every `w:tcPr`**. Word itself does not emit `cellIns` for a row insert. Whether Word's Accept/Reject handles it cleanly is **unverified**, because I did not open Word.
  - Delete: `row.remove()` gives `w:trPr/w:del` plus `w:cellDel` plus `delText`.
- **Section delete.** `remove()` on each top-level node from the heading to the next heading of the same or higher level. Paragraph marks get `w:rPr/w:del`. After `accept_all_revisions()` the `_Ref_s5_2` and `_Toc…` bookmarks are gone.
- **Accept-all.** `accept_all_revisions()`. Trivial.
- **REF field update.**
  - `update_fields()` recomputes REF `\w` correctly after renumbering: "cut-off in 4.4" → "4.5" after CR-02.
  - **Gotcha:** by default, every REF `\w` result came back as **U+200E + "4.2"** (an invisible LRM that is not in Word's output). Setting `doc.field_options.is_bidi_text_supported_on_update = True` removes it. That is counter-intuitive, and I found it empirically.
  - A REF to a deleted bookmark does not raise anything. Aspose silently writes "Error! Reference source not found.", so the engine has to check itself.
- **TOC update.**
  - `update_fields()` regenerates the TOC (it honoured `\o "1-3" \t "Appendix Heading,1"`). Then `update_page_layout()` and a second `update_fields()` fill in the PAGEREF page numbers.
  - The docs say update_fields does not update page-layout fields (PAGE, PAGES, PAGEREF) until rendering or `update_page_layout()`.
  - The docs also say "This method does not update all field types". The fields here (TOC, REF, PAGEREF, SEQ, HYPERLINK, PAGE) were all updated correctly.
  - Visually the TOC matches Word's except for page numbers (fixture) and ligatures.
- **List-number evaluation (D7).**
  - `update_list_labels()` then `paragraph.list_label.label_string` gives "4.2" and "Appendix B".
  - Old→new map: label every heading in the base. Apply on a clone, `accept_all_revisions()`, re-label, and join on `custom_node_id`. A deleted heading maps to None.
  - Literal "Section N.N"/"Appendix X" outside field results becomes derived ReplaceText ops. Each op has a generated semantic selector (heading path, quote, 30-character prefix/suffix, and table caption/row/column, nested if needed), and goes through the same `resolve_all` → `apply` path.
  - A literal reference to a deleted heading is flagged for the SME, not rewritten.
  - This is the strongest point for Aspose: about 30 lines, and no numbering.xml evaluation to write.
- **PDF export.**
  - `save(path, SaveFormat.PDF)` from the clean doc. I rendered pages to PNG at 60 dpi (`probe/render/`) and compared them with the base PDF.
  - Same fonts, styles, header/footer, table borders, nested tables and TOC leaders.
  - Differences:
    - No "ti" ligatures (Word uses them).
    - One narrow nested column wraps "Per-transaction limit" onto 3 lines instead of 2.
    - In evaluation mode, the red footer text and a faint ASPOSE logo appear across the body.
  - Fidelity is good.

## 4. Size, time, processes, licences

- **Code I wrote:**
  - `engine.py`: 500 non-blank, non-comment lines.
  - `run.py`: 46.
  - `strip_eval.py`: 97 (measurement only).
  - `make_probe_fixture.py`: 55 (test fixture only).
- **Wall time:** about 1.5 h of agent time, including investigating evaluation mode. Pipeline run time is 4.7 s for all CRs on the full base (all blocked early) and 9.7 s on the probe. About 3 s of that is .NET runtime start-up on the first document.
- **External processes:** none. Aspose runs in-process: a .NET runtime embedded in the wheel, so no .NET install is needed.
- **Licences in the pipeline:**
  - Aspose.Words for Python via .NET: commercial.
  - lxml: BSD. Used only in the fixture and strip tools.
  - PyMuPDF: AGPL. Used only in `strip_eval.py` and for rendering, never in the pipeline.
- **Pricing**, from purchase.aspose.com, fetched 2026-12-06. Two pages disagree, so re-check before quoting.
  - Perpetual licence with 1 year of updates. Support beyond the free forum is paid ("from US$399/yr", or "from US$1,797/yr" for OEM).
  - `/pricing/words/python-net`:
    - Developer Small Business US$1,199 ("1 developer and 1 deployment location")
    - Developer OEM US$3,597 ("unlimited deployment locations")
    - Site Small Business US$5,995
    - Site OEM US$16,786
  - `/pricing/words/family` lists higher figures (Developer Small Business US$1,679, OEM US$5,037) plus Metered "from US$1,999/month".
- **Deployment terms** (purchase.aspose.com/policies/license-types):
  - A "Location" is "the physical location where a derived work is used; each distinct address or office building".
  - Developer Small Business "does not support … public facing websites/applications, extranets, multi-site intranets or SaaS project usage scenarios. Only OEM Licenses support this form of distribution."
  - Azure and "cloud" are not mentioned anywhere I read. An internal engine in the bank's Azure tenant, called from Copilot Studio by staff at many offices, could count as a "multi-site intranet". **Get a written answer from Aspose sales on whether Small Business or OEM is needed.**
- **Metered licence:** it needs internet access to Aspose's servers. "If the metered licensing mechanism fails to communicate with the Aspose servers for 24 hours, Aspose.Words will exit licensed mode and switch to evaluation mode." In evaluation mode, documents of this size are truncated. That is a hard risk in a locked-down bank tenant: prefer a licence file, which works offline.
- **Temporary licence:** a "full 30-day license", requested on purchase.aspose.com/temporary-license. It needs a business email address, and there is a limit of 3 per customer per 12 months. I did not request one, because that is a user action.
- **Linux/Azure containers:** the docs list GCC-6 runtime libraries and the ".NET Core runtime dependencies" (no .NET install needed). Fonts must be installed in the container for PDF fidelity. That is not tested here, because this run was on Windows.

## 5. Alternatives considered and rejected

- **Running the CRs in chunks** (split the document, process the parts, merge them) to get around the evaluation limit. Rejected: it would be circumventing licence restrictions. The trimmed fixtures are used only to probe capabilities and are never presented as results.
- **`Range.replace` for ReplaceText.** Rejected because of the field-skeleton problem in §3, and because it is not minimal (it replaces the whole literal match).
- **Re-loading the saved tracked .docx in finalize** (closer to `finalize(approved_docx)`). In evaluation mode every load adds another evaluation paragraph and re-truncates, so finalize clones the in-memory document instead. With a licence, it should re-load the approved file.
- **lxml patching of the Aspose output to restore the original XML** (Aspose for computation, lxml for writing). Possible later as a hybrid: use Aspose only for list labels, field results, TOC and PDF, and write `w:ins`/`w:del` with lxml to keep I1. That is the obvious next spike if I1 matters to the bank.

## 6. What breaks first on a real 50-page spec edited for years

1. **The evaluation limit:** about 200 paragraphs is roughly 7 pages. A licence is mandatory, even for a pilot.
2. **I1 / diff noise:**
   - Every save strips rsids, compat settings and math properties, and rewrites tables and numbering.
   - SMEs comparing versions in Word (Compare Documents) or a DMS doing binary diffs will see churn.
   - Content controls, custom XML parts and `w14`/`w15` extensions Aspose doesn't model are the most likely to be silently changed. Not exercised here.
3. **Split runs and tracked history already in the doc:**
   - `visible()` ignores existing `w:ins`/`w:del` state and smart tags. A base that already has revisions should be rejected or normalised first.
   - Quotes spanning hyperlinks or content controls (runs not directly under the paragraph) currently raise in `_span_nodes`, so they block rather than mis-edit.
4. **Numbering overrides and restarts** (`w:lvlOverride`, `startOverride`, manual numbering typed as text): `list_label` handles real list numbering, but headings with typed numbers are invisible to D7.
5. **Captions after tables, merged cells, and header rows that span 2 rows:** `_find_table` assumes a caption paragraph directly before the table, and `_col` assumes row 0 is the header. Both report NotFound rather than guess, but they will block more often.
6. **`w:cellIns`:** Word's handling of Aspose's row-insert markup needs a manual check in Word before SMEs rely on it.
7. **Literal-xref regex:** "Sections 4.3 and 4.4", "§4.3" and "clause 4.3" are not matched.

## Files

- `engine.py`: resolve / apply / impact / verify / finalize, and `amend()`
- `run.py`: drives CR-01..05 and the CR-05 noref run
- `out/`: the real run (evaluation-truncated). Holds `CR-0N.log.txt`, `CR-01_tracked.docx` and `CR-05_noref-fix.result.txt`.
- `out-eval-artifacts-stripped/`: `out/` after `strip_eval.py`
- `probe/fixtures/`: trimmed bases
- `probe/out/` and `probe/out-eval-artifacts-stripped/`: full outputs per CR on the fixtures
- `probe/render/`: PNG page comparisons
- `strip_eval.py`, `make_probe_fixture.py`: measurement and fixture tools, not part of the pipeline
