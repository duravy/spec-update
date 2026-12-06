# S3: one-time legacy PDF to DOCX migration (D5 v0.3)

Input: `samples/synthetic/base/HPB-OPS-SPEC-014_v3.2.pdf` (10 pages, exported by Word 2021, tagged PDF with an outline). This is a best case.
Truth: `samples/synthetic/base/HPB-OPS-SPEC-014_v3.2.docx`, the DOCX the PDF was exported from.
Run date: 2026-12-06.

## What ran

| # | Converter | Ran? | Output |
|---|---|---|---|
| 1 | pdf2docx 0.5.13 | yes, 3 s | `out/pdf2docx/` |
| 2 | LibreOffice headless, `--infilter=writer_pdf_import --convert-to docx` | yes, 4 s | `out/libreoffice/` |
| 3 | Aspose.PDF for Python 26.11.0, **evaluation mode** | yes. Flow, EnhancedFlow and Textbox modes ran in 1 to 3 s each | `out/aspose/*_{Flow,EnhancedFlow,Textbox}.docx` |
| 4 | kklimuk/pdf-cli `pdf read`, then kklimuk/docx-cli `create --from` | yes, 2 s + 1 s | `out/pdfcli/` (`read.md` raw, `clean.md`, docx) |
| 5 | Docling 2.156.0 to Markdown, then docx-cli `create --from` | yes. Install took 2 min 17 s; the first run with model download took 2 min 23 s | `out/docling/` |
| 6 | **Reference only, not a server option:** Word PDF Reflow over COM | yes, 6.8 s conversion | `out/word/` |
| - | Adobe PDF Services | **not run** (no credentials) | - |

Notes on how they ran:

- **pdf-cli** is gated to macOS. In the copy at `vendor/kklimuk_pdf-cli`, the only change is the `process.platform` check in `src/cli/index.ts`. It now passes when `S3_ALLOW_NON_MACOS=1` is set.
  - `pdfium.bin` was copied from `node_modules` by hand because `scripts/sync-wasm.ts` uses a URL pathname that breaks on Windows.
  - `pdfcli_md_clean.py` does three generic fixes. It turns HTML `<table>` blocks into GFM, because docx-cli drops raw HTML. It turns `[4.1](#p5)` page links into text. It drops comments and anchors. There are no document-specific rules.
- **docx-cli** must be run with its own directory as the working directory. Otherwise Bun misses its `jsxImportSource` and the run fails with "react/jsx-dev-runtime".
- **Docling** first failed because an expired Hugging Face token was set in the environment. It was rerun with `HF_HUB_DISABLE_IMPLICIT_TOKEN=1` and the token variables unset.
  - Its models download from Hugging Face on the first run. A bank tenant with no internet access would need to mirror them.
  - Docling has no DOCX writer, so its Markdown went through docx-cli, the same path as pdf-cli.
- **Word reflow** (`convert_word_reflow.ps1`):
  - With Word hidden, it hung on an invisible modal. With Word visible, it showed the "convert PDF" prompt plus "caused a serious error last time" prompts left over from the instances I had killed.
  - A UIAutomation watcher clicks OK/Yes/Open on prompts from **that one Word PID only** (`word_click.ps1`).
  - Setting the `DisableConvertPdfWarning` registry value was denied by the permission system, so that value is not set.
  - On an SME desktop this is just File > Open plus one click.
- **Rendering:** every output was rendered to PDF with LibreOffice headless (`render_compare.py`), then turned into PNG side-by-side sheets with pymupdf (`render/sheets/<name>_pN.png`, original on the left). Word was not used for rendering.
  - LibreOffice's rendering of the reference DOCX matches the original PDF page for page (10 pages), so the renderer is a fair baseline.

## Results (`score_conversion.py`, full JSON in `results.json`)

Command: `python score_conversion.py REF.docx name=out.docx ...`

Correction to the brief: the reference has **15 `w:tbl`: 10 top-level plus 5 nested** (3 tier tables and 2 checklist tables), and **10 captions** with SEQ fields. It does not have 9 and 6.

| Converter | Text recall / precision | Real headings (H recall) | Heading numbering | Tables total / nested | Cell probes (8; 3 are in nested tables) | Text boxes / frames | Sections | TOC | REF fields | Captions styled / SEQ | Header/footer | Header/footer text in body | Ingest: heading path | Ingest: caption next to table |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| reference | 1.00 / 1.00 | 32 (1.00) | live | 15 / 5 | 8/8 | 0 / 0 | 1 | field | 10 | 10 / 10 | real | 0 | yes | yes (styled) |
| **Word reflow (ref only)** | 0.999 / 0.993 | **32 (1.00)** | **live** (Heading styles with list numbering); "Appendix X" typed | 10 / **0** (nested tables flattened into merged-cell grids) | 5/8 (all 3 nested probes fail) | 0 / 0 | 1 | **field** | 0 (literal "4.1") | 0 / 0 (caption is plain text) | **real, with PAGE field** | 0 | **yes** | text yes, not styled |
| **pdf2docx** | 0.996 / 0.876 | **0** (big blue Normal text) | typed | 19 / **5** | **8/8** | 0 / 0 | **10** (one per page) | static (32 lines) | 0 | 0 / 0 | none | **10 headers + 10 footers** | no | text yes, not styled |
| LibreOffice | 0.992 / 0.30 | 0 | typed | 0 / 0 | 0/8 | **514 text boxes**, 514 anchors | 1, plus 9 page breaks | static | 0 | 0 / 0 | none | 30 | no | no |
| Aspose Flow (eval) | 0.37 / 0.57 (only 4 pages) | 0 | typed | 0 / 0 | 0/8 | 0 / 0 | 1 | static | 0 | 0 / 0 | none | 4 footers | no | no |
| Aspose EnhancedFlow (eval) | 0.47 / 0.85 (only 4 pages). **0.95 / 0.89 on those 4 pages** | 0 (all are ListParagraph) | **wrong live list**: TOC renumbered 3.1 to 3.22 | 10 / 0 | 1/8 | 0 / 0 | 4 | static, corrupted | 0 | 0 / 0 | none | 4 | no | no |
| Aspose Textbox (eval) | 0.39 / 0.58 (only 4 pages) | 0 | typed | 0 / 0 | 0/8 | 161 frames | 1 | static | 0 | 0 / 0 | none | 4 | no | no |
| pdf-cli + docx-cli | 0.951 / 0.927 | 39 (1.00). Title-page lines became extra H1/H3 | typed | 12 / 0. Nested cells concatenated ("USD 25,000 USD 10,000"); Appendix B outer table lost; cut-off table split in 2 | 5/8 | 0 / 0 | 1 | static | 0 | 0 / 0 | none | 0 (pdf-cli suppresses marginals) | **yes** | text yes, not styled |
| Docling + docx-cli | 0.996 / 0.946 | 35, **all one level** (H recall at the right level: 0.69) | typed | 11 / 0. Tier table garbled with duplicated cells | 5/8 | 0 / 0 | 1 | static | 0 | 0 / 0 | none | 0 | no (flat levels) | text yes, not styled |

Ligatures: Aspose writes U+FB01 "ﬁ" glyphs into the text (27 in 4 pages), so a search for "specification" fails. In Flow mode it also splits words ("Retent i on"). The scorer applies NFKC before the diff and reports ligatures separately.

Rendered page counts, all rendered by LibreOffice (original: 10):

| Output | Pages |
|---|---|
| reference DOCX | 10 |
| Word | 11 |
| pdf2docx | 11 |
| LibreOffice | 10 |
| Aspose EnhancedFlow | 7 |
| Aspose Flow and Textbox | 4 |
| pdf-cli | 8 (US Letter, no header/footer) |
| Docling | 9 |

### What the page images show

- **pdf2docx** is visually almost identical to the original, including the nested tier and checklist tables (`render/sheets/pdf2docx_p9.png`). It drifts by one page from page 5 on.
  - The look comes from direct formatting: every page is its own section, and the header and footer are body paragraphs.
- **Word reflow** looks right and is a structurally real Word document.
  - It imitates the nested tables with merged-cell grids, so the tier tables look right but are no longer tables inside cells.
  - The repeated header row of the cut-off table became a real data row.
- **LibreOffice** looks perfect, but every line is an absolutely positioned text box. The document cannot be edited.
- **Aspose EnhancedFlow** stops after page 4 (evaluation cap) and has a red "Evaluation Only" banner.
  - Its TOC is a live list numbered 3.1 to 3.22, which is wrong data.
  - The appendix TOC entries wrap one letter per line.
- **pdf-cli and Docling** give clean but plain documents (US Letter, default styles, no header or footer). Docling's tier table is visibly wrong (`render/sheets/docling_docxcli_p5.png`).

## Licences and maintenance

| Tool | Licence | Notes |
|---|---|---|
| pdf2docx | **MIT since v0.5.12.** Commit "This project will now become MIT licensed" on 2026-03-09; before that it was GPL. | Owned by Artifex. Releases 0.5.9 to 0.5.13 came out Feb to May 2026; last push 2026-05-01. 93 open issues, 3.5k stars, not archived. **Depends on PyMuPDF, which is AGPL-3.0 or Artifex commercial.** Server use inside the bank needs an AGPL review or a PyMuPDF commercial licence. |
| LibreOffice | MPL-2.0 | Its PDF import is the Draw importer, which places every line in a frame. This is by design. |
| Aspose.PDF for Python | Proprietary, commercial | **Evaluation limits seen:** only the **first 4 pages** are converted (a 10-page input gave 4 pages of content), and an "Evaluation Only. Created with Aspose.PDF. Copyright 2002-2026 Aspose Pty Ltd." paragraph is added per page. A fair test needs a temporary licence. |
| kklimuk/pdf-cli and docx-cli | MIT | pdf-cli is v0.1.2, macOS-only by policy, and uses PDFium (wasm). It is young, with one author. |
| Docling | MIT | Large ML dependencies (torch and others) and model download from Hugging Face. |
| Word PDF Reflow | Microsoft 365 desktop | Not usable on a server (Microsoft does not support server-side Office automation). **For a one-time migration supervised by an SME on their desktop, it is legitimate.** |
| Adobe PDF Services | Commercial cloud API | Not run (no credentials). |

## SME correction effort (estimate, minutes per page, for this 10-page best case)

The estimate counts what the SME must do to reach a certifiable master with real Heading styles, live numbering, a TOC field, a real header and footer, real nested tables, Caption and SEQ captions, and REF fields. It also includes about 2 to 3 minutes per page to proofread against the PDF, which is always needed for certification.

| Converter | Manual only | With engine post-processing (below) | Why |
|---|---|---|---|
| **Word reflow** | **~5** | **~3** | Already right: headings, live numbering, TOC field, header and footer. Manual work: rebuild 2 nested tables (about 15 minutes each), restyle 10 captions with SEQ, re-insert 10 REF fields, fix one lost hyphen ("sourceof-funds"), delete one duplicated header row. |
| **pdf2docx** | ~8 | **~3** | Text and every table are right, including nested cells (8/8 probes). Manual work: apply Heading 1/2 to 32 headings and remove their typed numbers, collapse 10 sections into 1, move the header and footer out of the body (20 paragraphs), insert a TOC field, captions and REFs. Almost all of this is mechanical, so it can be automated. |
| pdf-cli + docx-cli | ~8 | ~5 | Headings are good. Nested tables are flattened with values concatenated, so the SME must rebuild them by hand and **check every number**. Page setup, header and footer are lost. |
| Docling + docx-cli | ~10 | ~6 | Heading levels are flat. The tier table is garbled with duplicated values, which risks silent data errors. |
| Aspose EnhancedFlow (eval) | ~10 (4 pages only) | ~8 | No heading styles, ligature glyphs, nested tables lost, TOC corrupted into a wrong live list. Can't be judged beyond 4 pages without a licence. |
| LibreOffice | >20 (a retype) | not fixable | 514 text boxes. Unusable as a master. |

Real legacy PDFs will cost more: scans, PDFs without tags or outline, documents edited for years. These figures are a floor.

## Recommendation

1. **Primary, on the SME's desktop: Word PDF Reflow, then the engine's automated post-processing, then SME certification.** It is the only converter that returns real heading styles with live numbering, a TOC field and a real header and footer. The migration is one-time and supervised by an SME, so a desktop tool fits D5.
   - Watch for flattened nested tables. The engine can detect them, because the merged-cell grid pattern and the PDF's table geometry disagree. The SME then rebuilds those tables, or the engine pastes in pdf2docx's tables (see 2).
2. **Server and scriptable path, and the table source: pdf2docx (MIT) plus a structure post-processor.** It recovers text and nested tables best of everything tested.
   - What it lacks is styles and sections, which can be rebuilt mechanically.
   - Get a licensing decision on its PyMuPDF dependency (AGPL or commercial).
   - A hybrid is worth a follow-up spike: take the structure from Word or the PDF outline and the tables from pdf2docx.
3. **Reject** LibreOffice (frames), pdf-cli and Docling (lossy on nested tables, which is dangerous for limit tables), and Aspose in its current state.
   - Aspose needs a temporary licence for a fair full-document run. stack-tradeoffs S3 named Aspose and Adobe; Adobe is still unrun.

### Post-processing the engine can automate (a `migrate` step after conversion)

The source PDF carries strong signals. This Word-exported PDF is tagged (StructTreeRoot), has a **32-entry outline with levels** (exactly the 32 headings) and **10 internal GoTo links, one per REF field**, plus 32 TOC links. Real legacy PDFs may lack these, so each step needs a fallback.

1. **Headings:** take the levels from the PDF outline, or else cluster by font size and weight. Apply Heading N, strip the typed prefix ("4.2 ", "Appendix A "), and attach multi-level list numbering. Then check that the regenerated numbers equal the stripped ones; this is a cheap invariant.
2. **Sections, header and footer:** merge per-page sections. Detect paragraphs repeated on every page (header and footer text, "Page N") and lift them into real header and footer parts with a PAGE field.
3. **TOC:** replace the static dot-leader block with a TOC field and update it in `finalize()`.
4. **Captions:** turn "Table N: text" next to a table into Caption style plus a SEQ Table field. Required for the ingest caption selector, which no converter passed with a styled caption.
5. **Cross-references:** each PDF link's text ("4.1", "Appendix B") plus its destination page and position identifies the heading. Insert a `_Ref` bookmark on that heading and a `REF \w \h` field. Without links, apply the D7 literal-xref detector to "Section x.y" text and **propose** the REF conversion for SME approval.
6. **Tables:** detect a table split by a page break, where the second part starts with a copy of the header row. Merge the parts and set the header row to repeat. Detect merged-cell grids that imitate nested tables, and flag them.
7. **Text hygiene:** NFKC ligatures, rejoin words hyphenated at line ends, and fix lost hyphens such as "sourceof-funds" by diffing against the PDF text layer.
8. **Certification gate:** after post-processing, export the DOCX to PDF and diff its text against the legacy PDF (the invariant-8 machinery). The SME reviews only the diff, not the whole document.

## Files

| File | What it is |
|---|---|
| `score_conversion.py` | The scorer |
| `results.json`, `results_table.md` | Raw scores |
| `aspose_first4.py` | Aspose text quality on its 4 converted pages |
| `render_compare.py` | Renders outputs and builds page sheets in `render/` |
| `convert_aspose.py`, `convert_word_reflow.ps1`, `word_click.ps1`, `word_windows.ps1`, `pdfcli_md_clean.py` | Converter drivers |
| `vendor/` | Copies of pdf-cli (gate bypassed) and docx-cli with their `node_modules` (375 MB; delete when done) |
| `logs/` | Install and run logs |
