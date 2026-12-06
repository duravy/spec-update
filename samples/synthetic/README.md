# Synthetic test set: HPB-OPS-SPEC-014 (fictional bank)

All content is made up. "Harbor Point Bank" is fictional, and there is no personal data.
Regenerate everything with `python tools/gen_synthetic_spec.py`. This needs Microsoft Word on Windows, because the documents are rendered by real Word through COM.

| Path | What it is | Who may read it |
|---|---|---|
| `base/HPB-OPS-SPEC-014_v3.2.docx` | Master DOCX (the input to the engine) | Engine |
| `base/HPB-OPS-SPEC-014_v3.2.pdf` | The same document as PDF. Use it as the "legacy PDF" input for the PDF→DOCX migration spike (S3) | Engine / migration |
| `change-requests/CR-0N.txt` | Free-text requests, written loosely like the real ones | Engine |
| `expected/CR-0N_expected.{docx,pdf}` | SME ground truth: clean output after the CR | **Eval only** |
| `ANSWER_KEY.md` | What each CR must and must not change | **Eval only. Never put this in an LLM prompt** |

## What the document contains

- 10 pages: title page, Word TOC, 7 numbered chapters (multi-level auto-numbering linked to Heading 1–3), and Appendices A–C (a separate lettered list).
- **10 real cross-references**: REF `\w \h` fields to hidden `_Ref_*` bookmarks, which Ctrl+click follows.
- **Literal cross-references** typed as text, such as "see Section 6.1", "(Section 3)" and "See Section 4.4." in the glossary.
- 9 captioned tables (SEQ fields), **6 of them nested**: per-tier limits and the review checklist.
- Header/footer with a PAGE field, and `w14:paraId` on paragraphs.

## Known differences from a real legacy spec

- The PDF was produced by Word, so it is cleaner than a real scanned or legacy PDF. S3 results on it are a **best case**.
- 10 pages, not 50+. Scaling and performance are not exercised.
- Formatting runs are simple. Real documents edited for years have text split across many runs, and the generator does not simulate that.
