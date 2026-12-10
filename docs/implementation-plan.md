# Implementation plan: spec amendment engine

Status: PLAN v1 (2026-12-06). Nothing here is implemented yet. Work starts when the team lead says go.
Inputs: `docs/architecture.md` (v0.3), `spikes/SYNTHESIS.md`, and the base engine `spikes/synth/` at commit `cd683b8`.

## What changes

The spike engine in `spikes/synth/` becomes the product package `src/specamend/`.
Three people build it at the same time, in three tracks. They share one set of contracts, which lands first.

- **Track A: interpret and resolve.** Turn a change request into a validated ChangeSet, then anchor every op to the document.
- **Track B: apply and revisions.** Write each resolved op into the DOCX as a tracked change. Nothing outside the edit changes.
- **Track C: verify, finalize and migration.** Prove the tracked file is correct. Produce the clean DOCX and PDF. Migrate legacy PDFs.

The tracks meet only at the contract types and at files on disk. Each stage reads one artifact and writes the next one:

```
request.txt ─A─► changeset.json ─A─► resolved.json ─B─► tracked.docx ─C─► report.json ─C─► clean.docx + clean.pdf
```

Because every artifact is a file, each track tests against checked-in fixture files.
No track waits for another track's code.

## Done means

- `python tools/check.py` passes. It runs the unit tests, the schema check, the graft mutation tests, and the neutral scorer.
- The scorer `tests/score/score.py` reports 25/25 PASS on the five synthetic CRs. Only `word/document.xml` changes.
- CR-05 without op `cr05-3` is BLOCKED at verify, with reason `DanglingRef _Ref_s5_2`.
- The same inputs produce byte-identical tracked and clean DOCX files (I6). The spike already does this. Measured on 2026-12-06: two runs gave identical `.docx` bytes. Only the log timings and the PDF timestamps differed.

## Landing order and dependency graph

| PR | Track | Owner | Depends on | Review gate |
|---|---|---|---|---|
| **PR-0** contracts | all | lead | none | all three approve |
| F1 OOXML + revisions port | B | B | PR-0 | 1 reviewer |
| F2 ingest + numbering port | A | A | PR-0, F1 | 1 reviewer |
| F3 scorer as a library, `tools/check.py` | C | C | PR-0 | 1 reviewer |
| A1 resolve port to NodeId anchors | A | A | F2 | 1 reviewer |
| A2 Fuzzy results and SME confirmations (D4) | A | A | A1 | 1 reviewer |
| A3 staleness: re-resolve on head (I5) | A | A | A1 | 1 reviewer |
| A4 DocOutline for the LLM | A | A | F2 | 1 reviewer |
| A5 interpret: Azure OpenAI structured output | A | A | A4 | **operator** (prompt and output) |
| A6 interpret eval on the CR texts | A | A | A5, A1 | 1 reviewer |
| B1 ReplaceText, including cells and nested cells | B | B | F2 | **SME opens it in Word** |
| B2 InsertNode and DeleteNode, including sections | B | B | B1 | **SME opens it in Word** |
| B3 InsertRow and DeleteRow | B | B | B1 | **SME opens it in Word** |
| B4 real-document hardening | B | B | B2, B3 | 1 reviewer |
| C1 verify: I1, I2, I3, I7 | C | C | F2, F3 | 1 reviewer |
| C2 impact: literal cross-reference ops (D7) | C | C | F2 | 1 reviewer |
| C3 finalize: accept-all, REF, SEQ and TOC | C | C | F2, F3 | **SME opens it in Word** |
| C4 PDF export and I8 | C | C | C3 | 1 reviewer |
| C5 migrate: legacy PDF to DOCX | C | C | F3 | **SME certifies** |
| INT-1 pipeline and `specamend amend` | lead | rotate | A1, B3, C1, C2, C3, C4 | all three approve |
| INT-2 retire the spike engine | lead | rotate | INT-1 | 1 reviewer |
| INT-3 first redacted real spec | all | lead | INT-1, plus a real spec from the business | operator + SME |

```
PR-0 ─┬─ F1 ── F2 ─┬─ A1 ─┬─ A2
      │            │      ├─ A3
      │            │      └──────────── A6
      │            ├─ A4 ── A5 ──────── A6
      │            ├─ B1 ─┬─ B2 ─┬─ B4
      │            │      └─ B3 ─┘
      │            ├─ C1   (also F3)
      │            ├─ C2
      │            └─ C3 ── C4         (C3 also F3)
      └─ F3 ── C5
A1 + B3 + C1 + C2 + C3 + C4 ── INT-1 ── INT-2
                                   └── INT-3 (needs a real spec)
```

Week 1 is PR-0, then F1 to F3. After that the three tracks run in parallel.
B2 and B3 are independent and can be open at the same time. A2, A3 and A4 can run at the same time too.

## Who may touch which files

A PR edits only the files its track owns. A change to anything under `contracts/` is its own PR, all three approve it, and it regenerates the golden fixtures in the same PR.

| Owner | Files |
|---|---|
| PR-0 (lead) | `pyproject.toml`, `src/specamend/contracts/**`, `src/specamend/cli.py`, `schemas/changeset.schema.json`, `schemas/tools/**`, `src/specamend/tools/registry.py`, `tests/fixtures/**`, `tests/contracts/**`, `tools/make_golden.py`, the deviations log in `docs/architecture.md` |
| Track A | `src/specamend/tools/{outline,interpret,resolve}.py`, `src/specamend/ingest.py`, `src/specamend/numbering.py` (F2), `src/specamend/resolve.py`, `src/specamend/outline.py`, `src/specamend/interpret/**`, `tests/foundation/test_ingest*.py`, `tests/resolve/**`, `tests/interpret/**` |
| Track B | `src/specamend/tools/apply.py`, `src/specamend/ooxml.py`, `src/specamend/revisions.py` (F1), `src/specamend/apply/**`, `tests/foundation/test_ooxml*.py`, `tests/foundation/test_revisions*.py`, `tests/apply/**` |
| Track C | `src/specamend/tools/{verify,derive_xrefs,finalize,migrate_pdf}.py`, `tests/score/**`, `tools/check.py` (F3), `src/specamend/verify.py`, `src/specamend/impact.py`, `src/specamend/finalize.py`, `src/specamend/export.py`, `src/specamend/migrate/**`, `tests/verify/**`, `tests/finalize/**`, `tests/migrate/**` |
| INT (lead, rotating) | `src/specamend/pipeline.py`, `src/specamend/tools/run.py`, `tests/e2e/**`, removal of `spikes/synth/` |

`cli.py` loads each subcommand by module name, so the tracks add commands without editing it.
For example, `specamend resolve` imports `specamend.resolve` and calls its `main()`.

## How each PR is verified

A PR is verified only when all three boxes below are checked. Tests alone are not enough.

- **Unit:** `python tools/check.py` passes. New tests assert behavior that a caller can observe: output files, `Blocked` reasons, and scorer results. They do not assert private helpers.
- **Live:** run the stage's real subcommand on the synthetic spec in your own worktree (`git worktree add ../spec-update-<pr> <branch>`). The PR section names the scenario and the pass predicate. Paste the command and its output into the PR description.
- **Perf:** the metric is the wall time of `amend()` plus `finalize()` without PDF export, on the synthetic spec. The probe is `python tools/check.py --perf`, the median of 3 runs per CR. The trunk baseline was measured on 2026-12-06 on the dev laptop with the spike engine: 0.40 s for CR-01, 0.41 s for CR-02 and 0.44 s for CR-05. **A PR fails at more than 0.8 s for any CR.** PDF export by LibreOffice took 3 to 6 s per CR, and the full run of 6 jobs took 19.2 s. **Export fails at more than 10 s for any CR.** Re-measure the trunk baseline on your own machine before you compare.

PRs marked "SME opens it in Word" change what the SME sees. They wait for an SME to open the tracked file in Word and confirm that it opens without a repair prompt and that the redline reads correctly.

---

## PR-0: shared contracts

**Owner:** lead, with all three in the design review. **Goal:** fix every type that crosses a track boundary, so that A, B and C can build against fixtures from day one.

### Two shapes considered

1. **Live object references (the spike's shape).** `ResolvedOp` holds lxml elements from an in-memory `DocIndex`, and `apply` mutates that same tree.
   - Resolve and apply must run in one process on one object.
   - Track B cannot test without running Track A's code.
   - A resolved set cannot be saved for audit or replay.
2. **Serializable, NodeId-addressed artifacts (CHOSEN).** `ResolvedChangeSet` is plain data: `VersionId`, then ops anchored by `NodeId` (D3) and a character span. `apply` indexes the base itself, looks up each `NodeId`, and refuses a version mismatch.
   - Every stage boundary is a JSON or DOCX file, so each track tests against golden fixtures.
   - Every artifact can be stored and replayed (architecture "Why B").
   - I4 is enforced by construction, and I6 can be checked by comparing bytes.
   - **Cost:** NodeIds must be deterministic. F2 owns that, with a test that indexing a file twice gives identical IDs, and a fallback for duplicate `w14:paraId` values.

Each piece of state has one owner. The ChangeSet belongs to A, the bytes of `tracked.docx` to B, and the report and clean output to C.

### Types (`src/specamend/contracts/`)

```python
# ids.py
VersionId = NewType("VersionId", str)   # sha256 of the .docx bytes
NodeId    = NewType("NodeId", str)      # w14:paraId if unique in the version, else the XPath of the element (D3)
RequestId = NewType("RequestId", str)
OpId      = NewType("OpId", str)

# changeset.py: pydantic v2 models. This is the ONLY parser of LLM output (boundary discipline).
# JSON Schema exported to schemas/changeset.schema.json; Track A sends it as the structured-output schema.
class NestedSelector(BaseModel):  row_key: str; col_header: str
class TableSelector(BaseModel):   caption: str; row_key: str; col_header: str | None; nested: NestedSelector | None
class Selector(BaseModel):
    heading_path: tuple[str, ...]; kind: Literal["HEADING", "PARAGRAPH", "CELL", "ROW"]
    quote: str; prefix: str; suffix: str; table: TableSelector | None
    # model validator: CELL and ROW require table; HEADING and PARAGRAPH forbid it (graft G1, now a parse rule)
class Block(BaseModel):           kind: Literal["HEADING", "PARAGRAPH"]; level: int | None; text: str
class ReplaceText(BaseModel):     type: Literal["ReplaceText"]; new_text: str
class InsertNode(BaseModel):      type: Literal["InsertNode"]; position: Literal["before", "after", "after_section"]; content: tuple[Block, ...]
class DeleteNode(BaseModel):      type: Literal["DeleteNode"]; scope: Literal["node", "section"]
class InsertRow(BaseModel):       type: Literal["InsertRow"]; position: Literal["before", "after"]; cells: tuple[str, ...]
class DeleteRow(BaseModel):       type: Literal["DeleteRow"]
Operation = Annotated[ReplaceText | InsertNode | DeleteNode | InsertRow | DeleteRow, Field(discriminator="type")]
class EditOp(BaseModel):          op_id: OpId; source_span: str; selector: Selector; operation: Operation
class ChangeSet(BaseModel):       request_id: RequestId; base: VersionId; notes: str = ""; ops: tuple[EditOp, ...]

# anchors.py: what resolve hands to apply. Frozen dataclasses; JSON round-trip via to_json/from_json.
@dataclass(frozen=True) class TextSpan:      node: NodeId; start: int; end: int          # ReplaceText (paragraph, heading, cell paragraph)
@dataclass(frozen=True) class NodeAnchor:    node: NodeId                                # InsertNode before/after, DeleteNode scope=node
@dataclass(frozen=True) class SectionAnchor: heading: NodeId; members: tuple[NodeId, ...] # after_section insert point; DeleteNode scope=section
@dataclass(frozen=True) class RowAnchor:     row: NodeId                                 # InsertRow neighbor, DeleteRow
Anchor = TextSpan | NodeAnchor | SectionAnchor | RowAnchor

Confirmation = Literal["exact"] | SmeId           # Fuzzy matches become ResolvedOps only with an SmeId (D4)

@dataclass(frozen=True)
class ResolvedOp:
    op: EditOp
    anchor: Anchor
    touches: frozenset[NodeId]                       # everything the op may modify; used for overlap and I3
    confirmed_by: Confirmation

class ResolvedChangeSet:                             # built only by resolve.resolve_all (private constructor token)
    request_id: RequestId; base: VersionId; ops: tuple[ResolvedOp, ...]
    # constructor check: no two ops share a NodeId in `touches` (I4)

# index.py: the read surface of DocIndex. Implemented by ingest in F2; resolve, apply and verify depend only on this.
class NodeView(Protocol):
    id: NodeId; kind: Literal["HEADING", "PARAGRAPH", "CAPTION", "TOC"]
    heading_path: tuple[str, ...]; text: str; level: int | None; label: str | None   # label = displayed number, e.g. "4.3"
class TableView(Protocol):
    id: NodeId; caption: str | None; heading_path: tuple[str, ...]; header: tuple[str, ...]
    rows: tuple[RowView, ...]; parent_cell: CellView | None
class DocIndex(Protocol):
    version: VersionId
    def nodes(self) -> Sequence[NodeView]: ...
    def tables(self) -> Sequence[TableView]: ...       # nested tables included
    def node(self, id: NodeId) -> NodeView: ...        # KeyError means a stale or foreign id
    def bookmarks(self) -> Mapping[str, NodeId]: ...
    def refs(self) -> Sequence[FieldRefView]: ...      # REF and PAGEREF fields with their target bookmark
    def element(self, id: NodeId) -> etree._Element: ...   # write side: only apply, verify and finalize may call it

# result.py: no exception crosses a stage boundary. Each stage returns T | Blocked.
class Stage(Enum): VALIDATE, RESOLVE, APPLY, VERIFY, FINALIZE, EXPORT
ReasonCode = Literal["Malformed", "NotFound", "Ambiguous", "Overlap", "Unconfirmed", "StaleBase",
                     "PendingRevision", "PartsChanged", "RejectAllMismatch", "Locality", "DanglingRef"]
@dataclass(frozen=True) class Reason:  code: ReasonCode; op_id: OpId | None; detail: str
@dataclass(frozen=True) class Blocked: stage: Stage; reasons: tuple[Reason, ...]      # D8: one Blocked stops the whole set

@dataclass(frozen=True)
class VerifyReport:
    other_parts_changed: tuple[str, ...]; untouched_changed: tuple[NodeId, ...]       # I1
    reject_all_matches_base: bool; reject_all_diff: tuple[str, ...]                   # I2
    unexpected_changes: tuple[NodeId, ...]                                            # I3
    dangling_refs: tuple[str, ...]                                                    # I7, new ones only (G3)
    impacted_field_xrefs: tuple[str, ...]                                             # for the SME; does not block
    def blocked(self) -> Blocked | None: ...

@dataclass(frozen=True) class CleanOutput: docx: Path; pdf: Path; log: tuple[str, ...]
@dataclass(frozen=True)
class Amended:
    request_id: RequestId; tracked: Path; report: VerifyReport
    derived: ChangeSet | None; clean: CleanOutput | None; log: tuple[str, ...]
AmendmentResult = Amended | Blocked
```

### Stage signatures (`contracts/stages.py`, as `Protocol`s; implemented by the tracks)

| Stage | Signature | Track |
|---|---|---|
| ingest | `index(docx: Path) -> DocIndex` | A (F2) |
| interpret | `interpret(request: str, outline: DocOutline, base: VersionId) -> ChangeSet \| Blocked` | A |
| resolve | `resolve_all(cs: ChangeSet, idx: DocIndex, confirmations: Mapping[OpId, SmeId] = {}) -> ResolvedChangeSet \| Blocked` | A |
| apply | `apply(rcs: ResolvedChangeSet, base: Path, out: Path, author: str, date: str) -> frozenset[NodeId] \| Blocked` | B |
| accept / reject | `accept_all(docx: Path, out: Path)`, `reject_all(docx: Path, out: Path)` | B (F1) |
| verify | `verify(base: Path, tracked: Path, touched: frozenset[NodeId]) -> VerifyReport` | C |
| impact | `derive_xref_ops(base: DocIndex, cand: DocIndex, request_id: RequestId) -> ChangeSet` | C |
| finalize | `finalize(tracked: Path, out: Path, preexisting: frozenset[str]) -> Path \| Blocked` | C |
| export | `to_pdf(clean: Path, out: Path) -> CleanOutput` | C |
| migrate | `pdf_to_docx(pdf: Path, out_dir: Path) -> Path` (a separate tool, outside `amend()`) | C |

### Golden fixtures (`tests/fixtures/`)

`tools/make_golden.py` generates them from the spike engine at `cd683b8`. The script and its output are both checked in.

| Fixture | Produced by | Consumed by |
|---|---|---|
| `base/HPB-OPS-SPEC-014_v3.2.docx` | copy of `samples/synthetic/base` | all |
| `changesets/CR-0N.json` | moved from `spikes/shared/changesets`, validated against the schema | A1, B (as op content), INT |
| `resolved/CR-0N.resolved.json` | the spike's resolve, translated to NodeId anchors | **B** input, **A1** expected output |
| `index/nodes.json` | ingest: id, kind, heading_path, label and text per node | **F2** expected output |
| `tracked/CR-0N_tracked.docx`, `tracked/CR-0N.touched.json` | spike output | **C** input, **B** expected behavior |
| `derived/CR-02.derived.json` | spike impact | **C2** expected output |
| `changesets/CR-05_noref.json` | CR-05 without `cr05-3` | C1, INT |

### PR-0 checklist

- [ ] Depends on: nothing.
- [ ] Files: listed under "Who may touch which files".
- [ ] Builds: the contract modules, the exported JSON Schema, the fixtures, `make_golden.py`, a `cli.py` dispatcher, and `pyproject.toml` (Python 3.13; lxml, pydantic, pypdf; pytest as a dev dependency).
- [ ] Records in the architecture deviations log:
  - `InsertNode.position` gains `after_section`;
  - `DeleteNode` gains `scope`;
  - `NodeKind` gains `CAPTION` and `TOC`;
  - stages return `Blocked` and do not raise.
- [ ] Result you see: `python -c "import specamend.contracts"` works, and the schema file exists.
- [ ] Unit:
  - all five CR fixtures parse;
  - each of 6 malformed mutants is rejected with `Malformed`: CELL without `table`, a non-string `quote`, an unknown op type, ROW with `nested`, a missing `op_id`, and `InsertNode` with empty content;
  - every resolved fixture survives a `from_json` / `to_json` round trip unchanged;
  - building a `ResolvedChangeSet` with overlapping `touches` raises.
- [ ] Live: `python tools/make_golden.py --check` regenerates every fixture into a temporary folder and finds them byte-identical to the checked-in ones.
- [ ] Perf: n/a, no runtime path yet.

---

## Foundation (week 1, after PR-0)

## Foundation and track sections

These moved into one file per owner. Each file holds the foundation item and the track PRs.

- Track A (F2, A1 to A6): `tracks/track-a.md`
- Track B (F1, B1 to B4): `tracks/track-b.md`
- Track C (F3, C1 to C5): `tracks/track-c.md`

---

## Integration

### INT-1: pipeline and `specamend amend`

- [ ] Depends on: A1, B3, C1, C2, C3, C4.
- [ ] Files: `src/specamend/pipeline.py`, `tests/e2e/**`.
- [ ] Builds: `amend(base, changeset) -> AmendmentResult`, wiring resolve, apply, impact, the derived ops (held for SME approval with a flag to auto-approve in tests), verify, finalize and export. Every artifact is written to an out folder, in the layout the scorer reads.
- [ ] Result you see: `specamend amend <base> <changeset.json> --out out/` writes the tracked, clean and PDF files, plus the log.
- [ ] Unit: `tests/e2e/test_spike_parity.py` checks that each of the 5 CRs gives tracked and clean DOCX files byte-identical to the spike's output in `fixtures/`.
- [ ] Live: `python tools/check.py` gives 25/25 from the scorer. `CR-05_noref` gives `Blocked(VERIFY, DanglingRef)`. Two consecutive runs give byte-identical DOCX files (I6).
- [ ] Perf: `amend()` plus `finalize()` takes 0.8 s or less per CR, against the 0.40 s baseline.
- [ ] Agent tools: `tests/e2e/test_tools.py` passes on the CLI, MCP stdio and MCP HTTP transports (see `docs/agent-tools.md`).

### INT-2: retire the spike engine

- [ ] Depends on: INT-1.
- [ ] Builds:
  - delete `spikes/synth/engine/` and point `make_golden.py` at `specamend`;
  - regenerate the fixtures, which must be byte-identical;
  - archive the C1, C2, C3 and S3 spikes as read-only history. No second engine stays alive.
- [ ] Unit and live: `tools/check.py` passes, and `make_golden.py --check` is clean.

### INT-3: first redacted real spec (operator and SME)

- [ ] Depends on: INT-1, and **a redacted real spec with 3 to 5 real change requests and the SME's resulting documents (architecture Q8)**.
- [ ] Builds: the real spec as new fixtures; failures become tracked issues for the owning track.
- [ ] Pass: every CR either scores PASS or blocks with a correct reason. No wrong edit is applied silently.

---

## Not in this plan

- `store`: immutable versions and the audit log. Its location (SharePoint or a file share) is still open in the architecture. It gets its own plan once that is decided.
- Hosting: the Azure tenant deployment, the Copilot Studio front end, and the compliance question on Copilot Studio orchestration (architecture Q4).
- Concurrent change requests on one document (Q3). Today they run one at a time per document.

## What stays unproven until INT-3

- All evidence comes from one clean, 10-page synthetic spec made by Word. Long specs edited over years may still break the engine through:
  - `numbering.xml` `lvlOverride` variants;
  - TOC switch variants;
  - content controls;
  - comments;
  - years of rsid fragmentation.
- TOC page numbers come from LibreOffice's layout and can drift from Word's on long documents. C3's dirty-TOC option is a mitigation that has not been tested on a long spec.
- The quality of LLM interpretation on real change requests: A6 uses only five synthetic requests.
- A pdf2docx path on a server needs a legal decision on PyMuPDF (AGPL).
- Aspose as a numbering and TOC check at test time needs its 30-day temporary licence.
