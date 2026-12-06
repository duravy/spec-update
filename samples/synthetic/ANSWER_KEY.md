# Answer key (EVAL ONLY — never include in an LLM prompt)

Ground truth is generated from `CR_TRANSFORMS` in `tools/gen_synthetic_spec.py`.
Each list below was checked by a text diff of base vs expected PDF on 2026-12-06. Only the listed lines differ, apart from page-flow and TOC noise.

## CR-01: value change in a nested table (ambiguity trap)

- MUST change: Table 4 → row "Tier 2 (Business)" → nested table → row "Wire transfer" → "Daily limit": `USD 50,000` → `USD 75,000`.
- MUST NOT change:
  - Tier 2 **ACH** daily limit. It is also `USD 50,000` and sits in the same nested table, one row below.
  - "Rapid movement of funds … USD 50,000 in 5 days" in Table 8.
- Tests: anchoring by table row key plus column header, not by matching the value.

## CR-02: insert a section, which renumbers later sections and breaks references

- MUST add:
  - new heading 4.3 "Real-Time Payments" with 2 paragraphs, between 4.2 and the old 4.3;
  - a row in Table 3 (channels), at the end;
  - a row in Appendix C (revision history).
- After the insert, old 4.3 → 4.4 and old 4.4 → 4.5. Three kinds of reference must follow:
  - **REF fields** (update automatically when fields refresh): "exceptions described in 4.4" (2.1); "cut-off in 4.5" (5.1).
  - **Literal text, which must be rewritten**: "(see Section 4.4)" in 6.3, was 4.3; "See Section 4.5." in the Glossary "Cut-off Time" row, was 4.4.
  - **TOC** entries.
- MUST NOT change:
  - "Section 4.2" in REQ-ROL-001 (2.1). 4.2 does not move.
  - the "4.2" REF in 4.3/4.4.
- Tests: field update, deriving literal-reference fixes, inserting at a position relative to a heading.

## CR-03: insert table rows at semantic positions

- MUST add:
  - Fee table: `Instant payment fee | USD 0.50 | Per transaction`, directly after "Domestic wire fee". The request says "50 cents", so the engine must normalise it to the table's format, `USD 0.50`.
  - Glossary: `Instant Payment | A credit transfer settled within seconds, available 24x7.`, between "EDD" and "Recall" (alphabetical).
- MUST NOT change: anything else. No renumbering happens.
- Tests: position defined by a rule ("alphabetical order"), and matching the existing format of a table.

## CR-04: one fact stated in several places ("update everywhere")

- MUST change all 3 places:
  1. 3.4 REQ-CDD-010 text: "reviewed every 12 months" → "every 6 months".
  2. Table 2, High row: "Every 12 months" → "Every 6 months".
  3. Appendix B nested checklist, High step 1: "(every 12 months)" → "(every 6 months)".
- MUST NOT change: "retained for 12 months after closure" (3.5), which is the same number with a different meaning.
- Tests: finding every occurrence of a *fact* (recall) without false positives (precision). This is where an LLM-only "find" is weakest.

## CR-05: delete a section that is the target of a REF field

- MUST remove:
  - Section 5.2 "Cheque Imaging" (heading + 2 paragraphs);
  - the "Cheque image retrieval fee" row.
- Old 5.3 → 5.2.
- MUST fix the REF field that pointed at the deleted section: in 5.2 (was 5.3) the SME **deleted the sentence** "Returned cheques are handled as described in 5.2."
  - **Acceptable variant**: any edit that leaves no reference to removed content. A dangling REF must block (invariant 7).
- MUST rewrite literal text: Glossary "Recall … See Section 5.3." → "5.2".
- MUST NOT change: "retained for 7 years" in 3.5. That phrase also appeared in the deleted REQ-PRC-010.
- Tests: blocking on a dangling REF, fixes that need judgement (the SME confirms them), deleting a whole section with its children.
