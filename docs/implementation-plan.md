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
| PR-0 (lead) | `pyproject.toml`, `src/specamend/contracts/**`, `src/specamend/cli.py`, `schemas/changeset.schema.json`, `tests/fixtures/**`, `tests/contracts/**`, `tools/make_golden.py`, the deviations log in `docs/architecture.md` |
| Track A | `src/specamend/ingest.py`, `src/specamend/numbering.py` (F2), `src/specamend/resolve.py`, `src/specamend/outline.py`, `src/specamend/interpret/**`, `tests/foundation/test_ingest*.py`, `tests/resolve/**`, `tests/interpret/**` |
| Track B | `src/specamend/ooxml.py`, `src/specamend/revisions.py` (F1), `src/specamend/apply/**`, `tests/foundation/test_ooxml*.py`, `tests/foundation/test_revisions*.py`, `tests/apply/**` |
| Track C | `tests/score/**`, `tools/check.py` (F3), `src/specamend/verify.py`, `src/specamend/impact.py`, `src/specamend/finalize.py`, `src/specamend/export.py`, `src/specamend/migrate/**`, `tests/verify/**`, `tests/finalize/**`, `tests/migrate/**` |
| INT (lead, rotating) | `src/specamend/pipeline.py`, `tests/e2e/**`, removal of `spikes/synth/` |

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

### F1: port OOXML and revisions (Track B)

- [ ] Depends on: PR-0.
- [ ] Files: `src/specamend/ooxml.py` and `src/specamend/revisions.py`, from `spikes/synth/engine/`, with their tests.
- [ ] Builds: the Package (zip and lxml, raw bytes kept for untouched parts), TextMap, Field, accept-all and reject-all as file-to-file functions.
- [ ] Result you see: `specamend accept <tracked> <out>` and `specamend reject <tracked> <out>`.
- [ ] Unit:
  - open and save without edits leaves every part byte-identical (I1 round trip);
  - for each `tracked/CR-0N_tracked.docx`, reject-all gives the base body, compared by the scorer's own `reject_all`;
  - accept-all gives no `w:ins`, `w:del`, `w:moveFrom` or `w:moveTo`.
- [ ] Live: run `specamend reject` on `CR-05_tracked.docx`. Pass: `tests/score/score.py` reports I2 PASS on the output.
- [ ] Perf: accept-all on CR-02 stays at or under 0.2 s.

### F2: port ingest and numbering to the DocIndex protocol (Track A)

- [ ] Depends on: PR-0, F1.
- [ ] Files: `ingest.py`, `numbering.py`, `tests/foundation/test_ingest*.py`.
- [ ] Builds: `index(docx) -> DocIndex`, with deterministic NodeIds and list-label evaluation. Captions are attributed above or below their table (G4), and a caption touching two tables counts as ambiguous.
- [ ] Result you see: `specamend index <docx>` prints `nodes.json`.
- [ ] Unit:
  - the output equals `fixtures/index/nodes.json`;
  - indexing twice gives identical ids;
  - a mutant with a duplicated `w14:paraId` falls back to XPath ids for both paragraphs;
  - the caption-below mutant from `spikes/synth/test_grafts.py` (G4) still passes;
  - **new:** a caption between two tables gives `caption=None` on both. This is the case SYNTHESIS lists as untested.
- [ ] Live: `specamend index` on the base spec. Pass: the level-1 labels are 1 to 7, then Appendix A to C (measured with the spike engine). The index has 291 nodes and 10 tables, and no duplicate ids.
- [ ] Perf: indexing the base spec takes 0.15 s or less.

### F3: scorer as a library, and `tools/check.py` (Track C)

- [ ] Depends on: PR-0.
- [ ] Files: `tests/score/**`, `tools/check.py`.
- [ ] Builds:
  - `spikes/shared/score.py` moves to `tests/score/score.py`, with modes `--tracked-only` (I2, tracked well-formedness, I1 parts) and `--clean-only` (DOCX text, PDF text, I7);
  - `check.py` runs pytest, the schema export check, the score gate once `pipeline.py` exists, and `--perf`.
- [ ] Result you see: `python tools/check.py` prints one summary table.
- [ ] Unit: the scorer passes its own calibration again:
  - the SME expected files score all PASS;
  - the untouched base fails with exactly the ANSWER_KEY diffs;
  - the dangling-REF mutant fails I7;
  - the `instrText` inside `w:del` mutant fails tracked well-formedness.
- [ ] Live: `python tests/score/score.py spikes/synth/out` gives 25/25, the same as before the move.
- [ ] Perf: n/a, test tooling only.

---

## Track A: interpret and resolve

**Track goal:** a free-text change request becomes a `ResolvedChangeSet` or a `Blocked` with reasons. The track never guesses (D2, D4).

### A1: port resolve to NodeId anchors

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/resolve.py`, `tests/resolve/**`.
- [ ] Builds: `resolve_all` over the DocIndex protocol:
  - selector matching by heading path, quote with prefix and suffix, table caption with row key and column header, and nested tables;
  - the overlap check through `touches`;
  - `NotFound` and `Ambiguous` reasons;
  - fuzz 0.
- [ ] Result you see: `specamend resolve <changeset.json> <docx>` writes `resolved.json` or prints the `Blocked` reasons.
- [ ] Unit:
  - all five outputs equal `fixtures/resolved/CR-0N.resolved.json`;
  - a quote that appears twice gives `Ambiguous`;
  - a renamed caption gives `NotFound`;
  - two ops on one cell give `Overlap`;
  - a mutated heading path gives `NotFound` with the nearest candidates listed.
- [ ] Live: resolve CR-01 to CR-05 on the base spec. Pass: every op resolves, and the files diff clean against the fixtures.
- [ ] Perf: resolve on CR-02 takes 0.05 s or less.

### A2: Fuzzy results and SME confirmations (D4)

- [ ] Depends on: A1.
- [ ] Files: `resolve.py`, `tests/resolve/test_fuzzy.py`.
- [ ] Builds:
  - whitespace, quote-character and case-normalised matching that returns `Fuzzy(score)` and never resolves on its own;
  - a `confirmations` map that turns a Fuzzy match into a `ResolvedOp` with `confirmed_by=SmeId`.
- [ ] Result you see: an unconfirmed Fuzzy match gives `Blocked(RESOLVE, Unconfirmed)` with the candidate text.
- [ ] Unit:
  - a curly-quote mutant of CR-04 gives `Unconfirmed`;
  - the same mutant with a confirmation resolves to the same anchor as the fixture;
  - an Exact match never shows up as Fuzzy.
- [ ] Live: run the mutant through `specamend resolve --confirm cr04-1=sme1`. Pass: `resolved.json` equals the CR-04 fixture.
- [ ] Perf: resolve on CR-04 takes 0.05 s or less.

### A3: staleness (I5)

- [ ] Depends on: A1.
- [ ] Files: `resolve.py`, `tests/resolve/test_stale.py`.
- [ ] Builds: when `ChangeSet.base` is not the head `VersionId`, re-resolve against the head. If the anchors moved, return `Blocked(RESOLVE, StaleBase)` with the old and new anchors. Never apply against the wrong version.
- [ ] Unit:
  - CR-04 written against the base, run on the CR-02 tracked-then-accepted output, re-resolves (its targets are unaffected);
  - CR-05 run on the CR-02 output blocks with `StaleBase`, because section numbers moved.
- [ ] Live: the two scenarios above, through the CLI.
- [ ] Perf: no extra cost when the versions match. Measure it.

### A4: DocOutline for the LLM

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/outline.py`, `tests/interpret/test_outline.py`.
- [ ] Builds:
  - `outline(idx) -> DocOutline`: the heading tree with labels, table captions and headers, and row keys;
  - `read_section(idx, heading_path) -> str`, a read-only retrieval tool. It has no write access.
- [ ] Result you see: `specamend outline <docx>` prints the outline and its token count.
- [ ] Unit:
  - every `heading_path`, caption and row key used by the five CR fixtures appears in the outline;
  - the outline of the base spec is under 4,000 tokens.
- [ ] Live: print the outline of the base spec, and paste it into the PR.
- [ ] Perf: 0.05 s or less.

### A5: interpret with Azure OpenAI structured output (operator review)

- [ ] Depends on: A4.
- [ ] Files: `src/specamend/interpret/**`, `tests/interpret/**`.
- [ ] Builds:
  - the prompt;
  - a call to the bank tenant's Azure OpenAI GPT deployment (architecture Q4), with `schemas/changeset.schema.json` as the strict response schema;
  - parsing through `ChangeSet.model_validate` only;
  - a cache keyed by `(request_id, base)` (I6);
  - `Blocked(VALIDATE, Malformed)` when the output doesn't parse.
- [ ] Result you see: `specamend interpret samples/synthetic/change-requests/CR-02.txt <docx>` writes `changeset.json`.
- [ ] Unit:
  - with a recorded LLM response (no network), the cache hits on a second call;
  - a malformed recorded response gives `Malformed`.
- [ ] Live: needs the deployment endpoint and a key in the environment. **This is the operator's action.** Scenario: interpret CR-01 to CR-05. Pass: every output parses.
- [ ] Perf: report the LLM latency and token counts. They don't fail the PR, but record them as the baseline.

### A6: interpret eval

- [ ] Depends on: A5, A1.
- [ ] Files: `tests/interpret/eval_interpret.py`.
- [ ] Builds: an eval that runs interpret and then resolve on each CR text. It compares the result with the resolved fixture **by anchor and operation**, not by selector wording, because two selectors can resolve to the same place.
- [ ] Unit: the comparison logic is tested on hand-made equal and unequal pairs.
- [ ] Live: run the eval 3 times on CR-01 to CR-05. Pass:
  - at least 14 of 15 runs give anchors equal to the fixture;
  - any miss gives `Blocked` and never a different anchor.
- [ ] Perf: n/a; the evaluation reports cost per run.

---

## Track B: apply and revisions

**Track goal:** a `ResolvedChangeSet` becomes a tracked DOCX by author "Spec Engine". The input is always `fixtures/resolved/*.json`, so this track never needs Track A's code.

The gate for every B PR:
- `score.py --tracked-only` passes: I2 reject-all equals the base, the tracked file is well formed, and only `word/document.xml` changed;
- the accept-all text equals the accept-all text of `fixtures/tracked/CR-0N_tracked.docx`.

### B1: ReplaceText, including cells and nested cells (SME opens it in Word)

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/apply/__init__.py`, `apply/text.py`, `tests/apply/test_replace.py`.
- [ ] Builds: tracked `w:del` and `w:ins` within runs:
  - run splitting at offsets;
  - a span that crosses a field result becomes `w:delInstrText` and is never left as `w:instrText`;
  - formatting of the replaced run is kept.
- [ ] Result you see: `specamend apply fixtures/resolved/CR-04.resolved.json <base> out.docx`.
- [ ] Unit:
  - CR-01 and CR-04 pass the B gate;
  - for a span across a REF field, `score.py` tracked well-formedness passes;
  - a split-run mutant (the same text in three runs with different rsids) gives the same accept-all text.
- [ ] Live: an SME opens the CR-04 tracked file in Word. Pass:
  - no repair prompt;
  - three redlines visible, including one in the nested limits table.
- [ ] Perf: apply on CR-04 takes 0.1 s or less.

### B2: InsertNode and DeleteNode, including sections (SME opens it in Word)

- [ ] Depends on: B1.
- [ ] Files: `apply/blocks.py`, `tests/apply/test_blocks.py`.
- [ ] Builds:
  - inserted headings and paragraphs, with styles taken from a sibling template, new unique `w14:paraId` values, and a tracked paragraph mark;
  - section delete, with the paragraph-mark `w:del` as the first child of `rPr`;
  - the pending-insertion guard (G2): `Blocked(APPLY, PendingRevision)`.
- [ ] Unit:
  - CR-02's op cr02-1 and CR-05's op cr05-1 pass the B gate;
  - the G2 mutant blocks;
  - new paragraphs get `paraId` values that are unique across the package.
- [ ] Live: an SME opens the CR-02 and CR-05 tracked files in Word. Pass: the inserted section shows as one insertion, and the deleted section as one deletion.
- [ ] Perf: apply on CR-02 takes 0.1 s or less.

### B3: InsertRow and DeleteRow (SME opens it in Word)

- [ ] Depends on: B1. It can be open at the same time as B2.
- [ ] Files: `apply/rows.py`, `tests/apply/test_rows.py`.
- [ ] Builds:
  - tracked rows through `trPr/w:ins` and `trPr/w:del`;
  - cell properties copied from the neighbor row;
  - `before` and `after` positions.
- [ ] Unit: CR-02's ops cr02-2 and cr02-3, CR-03, and CR-05's op cr05-2 pass the B gate.
- [ ] Live: an SME opens the CR-03 tracked file in Word. Pass: two inserted rows show as tracked, and *Reject All* restores the table.
- [ ] Perf: apply on CR-03 takes 0.1 s or less.

### B4: hardening for real documents

- [ ] Depends on: B2, B3.
- [ ] Files: `apply/**`, `tests/apply/test_realdoc_mutants.py`.
- [ ] Builds: handling for the risks the spike notes list. Each case below either works or gives a precise `Blocked`; none may be silently wrong.
  - a target inside a body-level content control (`w:sdt`);
  - a target inside existing comment ranges;
  - targets inside existing tracked changes by another author;
  - `w:smartTag` and `w:customXml` wrappers;
  - hyperlink runs.
- [ ] Unit: one mutant of the base per case, asserting the outcome.
- [ ] Live: run all mutants through `specamend apply`, then open the ones that are not BLOCKED in Word. Pass: no repair prompt.
- [ ] Perf: no regression against B3.

---

## Track C: verify, finalize and migration

**Track goal:**
- prove the tracked file is exactly the resolved change and nothing else;
- deliver the clean DOCX and PDF;
- migrate legacy PDFs once.

The input is always `fixtures/tracked/*`, so this track never needs Track B's code.

### C1: verify (I1, I2, I3, I7)

- [ ] Depends on: F2, F3.
- [ ] Files: `src/specamend/verify.py`, `tests/verify/**`.
- [ ] Builds: `verify(base, tracked, touched) -> VerifyReport`:
  - I1 part bytes and untouched body children;
  - I2 normalised reject-all;
  - I3 locality;
  - I7 with only new dangling references blocking (G3).
- [ ] Result you see: `specamend verify <base> <tracked> --touched touched.json` prints the report as JSON.
- [ ] Unit:
  - all five fixtures verify clean;
  - `CR-05_noref` blocks with `DanglingRef _Ref_s5_2`;
  - the G3 mutant (a pre-existing dangling REF) does not block CR-01;
  - one byte changed in an untouched paragraph fails I1;
  - an untracked edit fails I2.
- [ ] Live: verify the five tracked fixtures and the noref case. Pass: 5 clean and 1 BLOCKED, with the reason above.
- [ ] Perf: verify on CR-02 takes 0.15 s or less.

### C2: impact and literal cross-reference ops (D7)

- [ ] Depends on: F2.
- [ ] Files: `src/specamend/impact.py`, `tests/verify/test_impact.py`.
- [ ] Builds: `derive_xref_ops` returns a ChangeSet that the SME approves separately. It contains:
  - the old-to-new numbering map;
  - `ReplaceText` ops for literal "see Section 4.3" text, skipping text the request itself inserted.
- [ ] Unit:
  - for CR-02, the output equals `fixtures/derived/CR-02.derived.json`;
  - the derived ChangeSet validates against the PR-0 schema;
  - CR-04, which renumbers nothing, derives no ops.
- [ ] Live: `specamend impact <base> <CR-02_tracked>`. Pass: the list of proposed fixes matches the fixture.
- [ ] Perf: 0.05 s or less.

### C3: finalize: accept-all, REF, SEQ and TOC (SME opens it in Word)

- [ ] Depends on: F2, F3.
- [ ] Files: `src/specamend/finalize.py`, `tests/finalize/**`.
- [ ] Builds:
  - accept-all, using `revisions` from F1;
  - REF results from list labels;
  - SEQ caption numbers;
  - TOC entries;
  - leaving pre-existing broken REFs as they are, with a log line;
  - a `w:updateFields` / dirty-TOC option, so Word refreshes page numbers on open. This covers the open risk of TOC page drift.
- [ ] Result you see: `specamend finalize <tracked> clean.docx`.
- [ ] Unit: `score.py --clean-only` on the five clean outputs gives DOCX text PASS and I7 PASS.
- [ ] Live: an SME opens the CR-02 clean file in Word and presses F9 on the TOC. Pass: no number changes, except page numbers if LibreOffice pagination drifts. Record any drift.
- [ ] Perf: finalize on CR-02 takes 0.15 s or less.

### C4: PDF export and I8

- [ ] Depends on: C3.
- [ ] Files: `src/specamend/export.py`, `tests/finalize/test_export.py`.
- [ ] Builds:
  - headless LibreOffice export with an isolated profile, and the `SOFFICE` path from the environment;
  - TOC page numbers taken from the PDF outline through pypdf (G5, not the AGPL PyMuPDF), with up to 3 pagination rounds;
  - an I8 check that the PDF text equals the clean DOCX text, independent of pages;
  - a Dockerfile stage for the Azure container image.
- [ ] Unit: `score.py` PDF-text checks PASS on all five. Report the known CR-02 noise from the repeated table header row; do not chase it.
- [ ] Live: export all five inside the container image. Pass: 25/25 together with C3's clean files.
- [ ] Perf: export takes 10 s or less per CR. The baseline is 3 to 6 s.

### C5: migrate legacy PDF to DOCX (SME certifies)

- [ ] Depends on: F3.
- [ ] Files: `src/specamend/migrate/**`, `tests/migrate/**`.
- [ ] Builds: the S3 recommendation, which is a separate tool outside `amend()`:
  - a clean-up script for a Word PDF Reflow output: restore heading styles and numbering, rebuild REF fields from literal "Section N" text, and remove frame and text-box artifacts;
  - `specamend migrate-diff <legacy.pdf> <migrated.docx>`, a text diff the SME signs;
  - a pdf2docx nested-table path behind a flag, **disabled until the AGPL / PyMuPDF decision**.
- [ ] Unit: on `samples/synthetic/base/*.pdf` converted by Word Reflow, `migrate-diff` reports 0 missing words, and the 8 cell checks from `spikes/s3-pdf2docx/score_conversion.py` pass.
- [ ] Live: an SME runs Word Reflow on their own desktop, then the clean-up and the diff. Pass: the SME signs the diff. Then CR-04 applies to the migrated file with no `Blocked`.
- [ ] Perf: n/a, this is a one-time tool.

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
