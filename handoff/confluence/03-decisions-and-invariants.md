# Decisions and invariants

## Decisions

- **D1:** The LLM outputs edit operations. It does not output an edited document. *Why:* it keeps the LLM away from bytes that must not change, and it gives an inspectable artifact.
- **D2:** Selectors are semantic: heading path, quote, prefix/suffix, and table row key / column header. They never use positional indexes. *Why:* the LLM can't count reliably, and positions shift.
- **D3:** `NodeId` is scoped to a version. It is `paraId` when Word wrote one, otherwise a structural path such as `body/tbl[3]/tr[2]/tc[1]/p[0]`. *Why:* `paraId` isn't always present, and a structural path is stable within one immutable version. We never need IDs to persist *across* versions, because selectors handle that.
- **D4:** Fuzz is 0 by default. A `Fuzzy` result always needs SME confirmation. *Why:* a regulated domain; a missed edit costs less than a wrong one.
- **D5 (revised again, v0.3):** **DOCX is the master for every spec from now on, and PDF is produced only on demand** (user, 2026-12-05).
  - Existing PDF-only specs go through a **one-time migration**: PDF→DOCX conversion, then SME certification. After that they are DOCX masters.
  - Finding the original DOCX was ruled out ("difficult to find").
  - **PDF-P (in-place PDF patch) is removed.** The `pdf_patch` module is dropped, and all edits go through DOCX.
- **D6 (revised, v0.2):** Review uses tracked changes. **Delivery is a clean document**, produced by `finalize()`: accept all revisions, update fields, then export the clean DOCX (and PDF if needed). *Why:* the SME approves in Word, invariant 2 is still checked on the tracked version, and downstream gets a clean file.
- **D7 (revised, v0.2):** There are two kinds of cross-reference:
  - **Field xrefs** (REF/PAGEREF to a bookmark; the ones you Ctrl+click). After the edit, fields are updated during `finalize()`. Verify **blocks** the result if any field's bookmark target was deleted, because that would be a broken link.
  - **Literal xrefs** ("see Section 3.12" as plain text). `impact` computes old→new numbering and **proposes** a *derived ChangeSet* of `ReplaceText` ops. The SME approves the derived set separately. Nothing is rewritten without approval.
  - *Why:* both kinds of reference exist in the specs (user, 2026-12-05). Derived ops go through the same resolve/apply/verify path, so there is still only one way to modify a document.
- **D8:** A `ChangeSet` is all or nothing. If any op is blocked, nothing is applied, and the SME sees the whole set. *Why:* half-applied regulatory changes are worse than none.


## Invariants (each becomes a test)

1. **Round-trip:** `apply(empty_rcs, doc)` produces an `index_docx` result equal to `index_docx(doc)`. The same holds at the XML level for every part except `docProps/core.xml`.
2. **Reject-all equals base:** rejecting every tracked change in the candidate gives a document whose index equals the base index. This proves that every change was tracked.
3. **Locality:** after accept-all, `diff(base, candidate)` touches only nodes that are in `rcs.touched`, plus their ancestors' text aggregates.
4. **Gate:** `apply` cannot be called with an op that is unresolved, fuzzy but unconfirmed, or overlapping. This is enforced by the `ResolvedChangeSet` type.
5. **Staleness:** if `ChangeSet.base` differs from the current head version, resolution is re-run against the head. The original is never applied blindly.
6. **Idempotence:** `amend(base, request)` with the same inputs gives the same `ResolvedChangeSet`. The LLM output is cached by `(request_id, base)`.


## Deviations log

| Date | Change | Accepted by |
|---|---|---|
| 2026-12-05 | D5: PDF changed from read-only to two modes, PDF-M (master conversion) and PDF-P (restricted patch) | User requirement ("solution should support both") |
| 2026-12-05 | D5 v0.3: DOCX is the master going forward; legacy PDFs migrated once; PDF-P removed | User ("maintain the docx format as original and create pdf when the downstream demands") |
| 2026-12-05 | D6: clean delivery added through `finalize()`; tracked changes kept for review | User requirement ("downstream needs the clean document") |
| 2026-12-05 | D7: literal xrefs changed from report-only to a derived ChangeSet the SME approves; broken field xrefs now block | User answer (both xref kinds exist) |
