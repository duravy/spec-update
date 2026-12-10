# Architecture

Status: v0.3. Parent page: Spec Amendment Engine. Decisions are on the Decisions page.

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

## Added in v0.2

| Module | Signature | Owns |
|---|---|---|
| ~~`pdf_patch`~~ | Removed in v0.3 (D5) | — |
| `migrate` | `pdf_to_docx(pdf) -> Path` (one time per legacy PDF; the SME certifies; this is a separate tool, outside `amend()`) | Legacy PDF migration |
| `impact` | `derive_xref_ops(base_idx, cand_idx) -> ChangeSet` | Renumbering map; proposed literal-xref fixes |
| `finalize` | `finalize(approved_docx) -> CleanOutput(docx, pdf?)` | Accept-all, field update, export |

New invariant 7: `finalize` output has no `w:ins`, `w:del` or `w:moveFrom`/`w:moveTo` elements, and has no REF field whose bookmark is missing.
