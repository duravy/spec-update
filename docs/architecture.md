# Spec Amendment Engine — Architecture Sketch

Status: DRAFT v0.3 (2026-12-05). Stack trade-offs are in `stack-tradeoffs.md`. The stack is not chosen yet: types are written in Python only as notation.
Deviations log: see the bottom of this file. Update the log when a change is accepted, and record who accepted it.

## Problem

Apply free-text change requests (amending instructions) to banking spec documents (DOCX, with some PDF).
Each change must land at exactly the right place, and every node outside the declared targets must stay unchanged.

## Systems touched

None exist yet; this is greenfield. External systems:

- The DOCX file (OOXML zip). This is the source of truth.
- The PDF file. It is read-only and used only to locate targets (see Decision D5).
- The LLM API. It is used to interpret requests and nothing else.
- The SME. Their job changes from editing the document to approving changes.
- A document store with versions. Today this is likely SharePoint or a file share; still to confirm.

## Two shapes considered

### Shape A: agent edits the document

The LLM gets tools (`find`, `replace_text`, `insert_after`, ...) and edits the document over several turns. Verification runs at the end.

- The document state is mutated by an agent that can't be predicted. Who owns the mutation? The LLM.
- There is no artifact between "request" and "edited doc" that a human or a test can inspect.
- Retrying is not idempotent, because tool calls are applied directly.
- Simpler to start with. Behavior is hard to audit, and wrong edits are hard to stop *before* they happen.

### Shape B: compile pipeline (CHOSEN)

```
request ──► Interpret (LLM) ──► ChangeSet ──► Resolve ──► ResolvedChangeSet ──► Apply ──► candidate .docx
                 ▲                (data)       (pure)        (typed gate)        (OOXML)        │
             DocOutline                                                                        ▼
                 ▲                                                                Verify (structural diff
             Ingest ◄── base .docx (immutable version)                              + reject-all round-trip
                                                                                    + xref impact)
                                                                                            │
                                                                                   SME review (redline)
```

- The LLM's only output is **data** (a `ChangeSet`). It never touches the document.
- Each stage is a function from one artifact to the next. Every artifact is saved, so you can audit it, replay it and diff it.
- Bad anchors are caught at Resolve, *before* anything is written.

**Why B:** each piece of state has one owner. There is one path to a modified document, through `ResolvedChangeSet` and Apply. Callers need to know only `amend(base, request)`.

## Core types

```python
# ---- identity & versions -------------------------------------------------
VersionId = NewType("VersionId", str)        # sha256 of the .docx bytes
NodeId    = NewType("NodeId", str)           # stable WITHIN one version (see D3)

@dataclass(frozen=True)
class DocVersion:
    id: VersionId
    path: Path
    parent: VersionId | None
    applied_requests: tuple[RequestId, ...]

# ---- document model (read side) ------------------------------------------
class NodeKind(Enum):
    HEADING, PARAGRAPH, LIST_ITEM, TABLE, ROW, CELL, FOOTNOTE, APPENDIX_ROOT

@dataclass(frozen=True)
class Node:
    id: NodeId
    kind: NodeKind
    heading_path: tuple[str, ...]      # ("4 Payments", "4.2 Limits")
    text: str                          # text flattened across runs, with tracked changes accepted
    children: tuple[NodeId, ...]
    para_id: str | None                # w14:paraId, if present
    table_coords: TableCoords | None   # (table_id, row_idx, col_idx, row_key, col_header)

@dataclass(frozen=True)
class DocIndex:
    version: VersionId
    nodes: Mapping[NodeId, Node]
    root: NodeId
    xrefs: tuple[XRef, ...]            # REF/PAGEREF fields, bookmarks, hyperlinks, literal "see Section 4.2"

@dataclass(frozen=True)
class XRef:
    source: NodeId
    target: NodeId | None              # None means the reference is unresolved
    kind: Literal["field", "bookmark", "hyperlink", "literal_text"]

# ---- change set (LLM output; pure data) ----------------------------------
@dataclass(frozen=True)
class Selector:
    heading_path: tuple[str, ...]      # narrows the search scope
    quote: str                         # exact target text ("" means the whole node)
    prefix: str                        # context before the quote, roughly 30 chars
    suffix: str                        # context after the quote, roughly 30 chars
    kind: NodeKind
    table: TableSelector | None        # caption/row_key/col_header, NOT indexes

Operation = (
      ReplaceText(new_text: str)                  # within the quoted span
    | InsertNode(position: Literal["before","after","first_child","last_child"], content: Block)
    | DeleteNode()
    | InsertRow(position: Literal["before","after"], cells: tuple[str, ...])
    | DeleteRow()
)

@dataclass(frozen=True)
class EditOp:
    op_id: str
    selector: Selector
    operation: Operation
    source_span: str                   # verbatim slice of the request this op came from (for traceability)

@dataclass(frozen=True)
class ChangeSet:
    request_id: RequestId
    base: VersionId                    # the version the ops were written against
    ops: tuple[EditOp, ...]

# ---- resolution (deterministic) ------------------------------------------
Resolution = (
      Exact(node: NodeId, span: tuple[int, int])
    | Fuzzy(node: NodeId, span: tuple[int, int], score: float)   # never auto-applied
    | Ambiguous(candidates: tuple[NodeId, ...])
    | NotFound(nearest: tuple[NodeId, ...])
)

@dataclass(frozen=True)
class ResolvedOp:
    op: EditOp
    node: NodeId
    span: tuple[int, int]
    confirmed_by: Literal["exact"] | SmeId     # a Fuzzy match becomes Resolved only after SME confirmation

class ResolvedChangeSet:
    """Can be built only through resolve_all(). Holds a value only if EVERY op resolved.
    Spans must not overlap. Apply accepts only this type."""
    base: VersionId
    ops: tuple[ResolvedOp, ...]

# ---- verification ---------------------------------------------------------
@dataclass(frozen=True)
class VerifyReport:
    unexpected_changes: tuple[NodeDiff, ...]   # must be empty to pass
    reject_all_matches_base: bool              # must be True to pass
    impacted_xrefs: tuple[XRef, ...]           # sent to the SME; does not block
    touched: frozenset[NodeId]
```

## Module boundaries and signatures

| Module | Signature | Owns | Never does |
|---|---|---|---|
| `ingest` | `index_docx(path) -> DocIndex`<br>`index_pdf(path) -> DocIndex` (read-only) | Parsing; NodeId assignment; xref graph | Writing |
| `interpret` | `interpret(request: str, outline: DocOutline, base: VersionId) -> ChangeSet` | Prompt, schema, LLM call | Opening the .docx |
| `resolve` | `resolve(op, index) -> Resolution`<br>`resolve_all(cs, index, confirmations) -> ResolvedChangeSet \| Blocked` | Anchor matching, fuzz policy, overlap check | LLM calls; I/O |
| `apply` | `apply(rcs: ResolvedChangeSet, docx: Path, author: str) -> Path` | OOXML mutation as `w:ins`/`w:del`; splitting runs | Deciding *where* to edit |
| `verify` | `verify(base: DocIndex, candidate: Path, rcs) -> VerifyReport` | Structural diff; reject-all round-trip; xref impact | Changing the doc |
| `store` | `put(path) -> DocVersion`, `get(id)`, `append_audit(event)` | Immutable versions + audit log | Business logic |
| `pipeline` | `amend(base: VersionId, request: Request) -> AmendmentResult` | Running the stages in order; the review gate | Anything else |

`DocOutline` is a projection of `DocIndex` that fits in the LLM context: the heading tree, table captions and headers, and the text of candidate sections. `interpret` asks for more text through a retrieval tool that only reads. It never gets write access.

## Invariants (each becomes a test)

1. **Round-trip:** `apply(empty_rcs, doc)` produces an `index_docx` result equal to `index_docx(doc)`. The same holds at the XML level for every part except `docProps/core.xml`.
2. **Reject-all equals base:** rejecting every tracked change in the candidate gives a document whose index equals the base index. This proves that every change was tracked.
3. **Locality:** after accept-all, `diff(base, candidate)` touches only nodes that are in `rcs.touched`, plus their ancestors' text aggregates.
4. **Gate:** `apply` cannot be called with an op that is unresolved, fuzzy but unconfirmed, or overlapping. This is enforced by the `ResolvedChangeSet` type.
5. **Staleness:** if `ChangeSet.base` differs from the current head version, resolution is re-run against the head. The original is never applied blindly.
6. **Idempotence:** `amend(base, request)` with the same inputs gives the same `ResolvedChangeSet`. The LLM output is cached by `(request_id, base)`.

## Decisions

- **D1:** The LLM outputs edit operations. It does not output an edited document. *Why:* it keeps the LLM away from bytes that must not change, and it gives an inspectable artifact.
- **D2:** Selectors are semantic: heading path, quote, prefix/suffix, and table row key / column header. They never use positional indexes. *Why:* the LLM can't count reliably, and positions shift.
- **D3:** `NodeId` is scoped to a version. It is `paraId` when Word wrote one, otherwise a structural path such as `body/tbl[3]/tr[2]/tc[1]/p[0]`. *Why:* `paraId` isn't always present, and a structural path is stable within one immutable version. We never need IDs to persist *across* versions, because selectors handle that.
- **D4:** Fuzz is 0 by default. A `Fuzzy` result always needs SME confirmation. *Why:* a regulated domain; a missed edit costs less than a wrong one.
- **D5 (revised again, v0.3):** **DOCX is the master for every spec from now on, and PDF is produced only on demand** (user, 2026-12-05).
  - Existing PDF-only specs go through a **one-time migration**: PDF→DOCX conversion, then SME certification. After that they are DOCX masters.
  - Finding the original DOCX was ruled out ("difficult to find").
  - **PDF-P (in-place PDF patch) is removed.** The `pdf_patch` module is dropped, and all edits go through DOCX.
  - The v0.2 text is kept below for the record.
- *(superseded)* D5 v0.2: PDF is supported in two modes, chosen for each document:
  - **Mode PDF-M (master conversion, the default).** Find the source DOCX the PDF was exported from. If none exists, convert the PDF to DOCX once and have the SME certify the result. From then on that DOCX is the master, and each new PDF is exported from it.
  - **Mode PDF-P (in-place patch, restricted).** Use this only for a `ReplaceText` op whose new text fits the old text's bounding box. It works by redacting the old text and inserting the new text. Any other op type on a PDF is `Blocked` with "needs PDF-M".
  - *Why:* PDF has no reflow. Inserting paragraphs or table rows across pages cannot be done in place without breaking the guarantee that everything else stays unchanged. Vendors document overlap and auto-shrink caveats for text replacement (see stack-tradeoffs.md).
- **D6 (revised, v0.2):** Review uses tracked changes. **Delivery is a clean document**, produced by `finalize()`: accept all revisions, update fields, then export the clean DOCX (and PDF if needed). *Why:* the SME approves in Word, invariant 2 is still checked on the tracked version, and downstream gets a clean file.
- **D7 (revised, v0.2):** There are two kinds of cross-reference:
  - **Field xrefs** (REF/PAGEREF to a bookmark; the ones you Ctrl+click). After the edit, fields are updated during `finalize()`. Verify **blocks** the result if any field's bookmark target was deleted, because that would be a broken link.
  - **Literal xrefs** ("see Section 3.12" as plain text). `impact` computes old→new numbering and **proposes** a *derived ChangeSet* of `ReplaceText` ops. The SME approves the derived set separately. Nothing is rewritten without approval.
  - *Why:* both kinds of reference exist in the specs (user, 2026-12-05). Derived ops go through the same resolve/apply/verify path, so there is still only one way to modify a document.
- **D8:** A `ChangeSet` is all or nothing. If any op is blocked, nothing is applied, and the SME sees the whole set. *Why:* half-applied regulatory changes are worse than none.

## Added in v0.2

| Module | Signature | Owns |
|---|---|---|
| ~~`pdf_patch`~~ | Removed in v0.3 (D5) | — |
| `migrate` | `pdf_to_docx(pdf) -> Path` (one time per legacy PDF; the SME certifies; this is a separate tool, outside `amend()`) | Legacy PDF migration |
| `impact` | `derive_xref_ops(base_idx, cand_idx) -> ChangeSet` | Renumbering map; proposed literal-xref fixes |
| `finalize` | `finalize(approved_docx) -> CleanOutput(docx, pdf?)` | Accept-all, field update, export |

New invariant 7: `finalize` output has no `w:ins`, `w:del` or `w:moveFrom`/`w:moveTo` elements, and has no REF field whose bookmark is missing.

## Open questions (owner: user/SME)

- ~~Q1~~ Answered: both DOCX and PDF exist, so D5 is revised.
- ~~Q2~~ Answered: downstream needs clean documents, so D6 is revised.
- Q3: Can two change requests target the same base at the same time? The current answer is to serialize per document (invariant 5).
- ~~Q4~~ Answered: data stays in the bank's Azure tenant, and OpenAI GPT models are allowed. So `interpret` calls an Azure OpenAI GPT deployment in the tenant, and the engine is hosted in the same tenant.
  - Still to confirm with compliance: whether Copilot Studio's own orchestration model, which only sees the chat and not the document, is acceptable.
- ~~Q5~~ Answered: both field xrefs and literal xrefs exist, so D7 is revised.
- ~~Q6~~ Answered: the original DOCX is hard to find. Legacy PDFs will be migrated once, and DOCX is the master from then on (D5 v0.3).
- Q8: We need representative samples. See the "Samples" section below.

## Samples

- `samples/data1.pdf` and `samples/data2.pdf` are **byte-identical** (same sha256).
- Their content is a filled-in **telecom customer contract** (5 pages, printed by PDFium). It has **no** heading hierarchy, bookmarks, links, cross-references or appendix, and only 2 simple tables.
- It also contains **personal data**: name, address, account number, phone number and IMEI.
- **Resolved 2026-12-06:** no real samples are available, so the user approved a synthetic test set. It is in `samples/synthetic/` (see its README and ANSWER_KEY), generated by `tools/gen_synthetic_spec.py` through real Word.
- Originally it was therefore **not usable** to evaluate the design, and we needed:
  1. one representative banking spec, redacted, ideally in its legacy PDF form and its DOCX form if either exists;
  2. 3–5 real change requests (text);
  3. for each request, the SME's resulting document. This is the ground truth for evals.
- ~~Q7~~ Answered: downstream needs both. `finalize` always outputs a clean DOCX plus a PDF exported from that DOCX.
  - New check (invariant 8): the text of the PDF matches the text of the clean DOCX, page-independent.

## Unresolved disagreements

None yet.

## Deviations log

| Date | Change | Accepted by |
|---|---|---|
| 2026-12-05 | D5: PDF changed from read-only to two modes, PDF-M (master conversion) and PDF-P (restricted patch) | User requirement ("solution should support both") |
| 2026-12-05 | D5 v0.3: DOCX is the master going forward; legacy PDFs migrated once; PDF-P removed | User ("maintain the docx format as original and create pdf when the downstream demands") |
| 2026-12-05 | D6: clean delivery added through `finalize()`; tracked changes kept for review | User requirement ("downstream needs the clean document") |
| 2026-12-05 | D7: literal xrefs changed from report-only to a derived ChangeSet the SME approves; broken field xrefs now block | User answer (both xref kinds exist) |
