# Stories: Track A, interpret and resolve

Owner: _(name)_. Component and label: `track-a`. A free-text change request becomes a `ResolvedChangeSet` or a `Blocked` with reasons. The track never guesses (D2, D4). Confluence: Architecture, Decisions and invariants, Test strategy.

## F2: ingest and numbering

- **Blocked by:** PR-0, F1. **Files:** `ingest.py`, `numbering.py`, `tests/foundation/test_ingest*.py`.
- **Description:** `index(docx) -> DocIndex` with deterministic NodeIds and evaluated list labels. A caption below a table belongs to that table. A caption between two tables is ambiguous.
- **Acceptance criteria:**
  1. `specamend index <docx>` prints `nodes.json`, equal to the golden fixture.
  2. Indexing twice gives identical ids.
  3. A mutant with a duplicated `w14:paraId` falls back to XPath ids for both paragraphs.
  4. A caption between two tables gives `caption=None` on both.
  5. On a real spec, the list labels match what Word shows.
  6. Perf: record indexing time per spec.

## A1: resolve to NodeId anchors

- **Blocked by:** F2. **Files:** `resolve.py`, `tests/resolve/**`.
- **Description:** `resolve_all` matches selectors by heading path, quote with prefix and suffix, and table caption with row key and column header. It handles nested tables. Fuzz is 0.
- **Acceptance criteria:**
  1. `specamend resolve <changeset.json> <docx>` writes `resolved.json` or prints the `Blocked` reasons.
  2. Output equals the golden fixture for each reference change request.
  3. A quote that appears twice gives `Ambiguous`.
  4. A renamed caption gives `NotFound` with the nearest candidates.
  5. Two ops on one cell give `Overlap`.
  6. A malformed ChangeSet gives `Blocked(VALIDATE, Malformed)`, never an exception.

## A2: fuzzy results and SME confirmations (D4)

- **Blocked by:** A1. **Files:** `resolve.py`, `tests/resolve/test_fuzzy.py`.
- **Description:** Whitespace, quote-character and case-normalized matches return `Fuzzy(score)` and never resolve on their own. A `confirmations` map turns a Fuzzy match into a resolved op with `confirmed_by=SmeId`.
- **Acceptance criteria:**
  1. An unconfirmed Fuzzy match gives `Blocked(RESOLVE, Unconfirmed)` with the candidate text.
  2. The same input with a confirmation resolves to the same anchor as the exact match.
  3. An exact match never shows up as Fuzzy.

## A3: staleness (I5)

- **Blocked by:** A1. **Files:** `resolve.py`, `tests/resolve/test_stale.py`.
- **Description:** When `ChangeSet.base` is not the head version, re-resolve against the head. If anchors moved, return `Blocked(RESOLVE, StaleBase)` with old and new anchors.
- **Acceptance criteria:**
  1. A change request whose targets are unaffected by a later version re-resolves on the head.
  2. A change request whose section numbers moved blocks with `StaleBase`.
  3. No extra cost when the versions match. Measure it.

## A4: DocOutline for the LLM

- **Blocked by:** F2. **Files:** `outline.py`, `tests/interpret/test_outline.py`.
- **Description:** `outline(idx) -> DocOutline` holds the heading tree with labels, table captions and headers, and row keys. `read_section(idx, heading_path)` is a read-only retrieval tool.
- **Acceptance criteria:**
  1. `specamend outline <docx>` prints the outline and its token count.
  2. Every heading path, caption and row key that a reference change request uses appears in the outline.
  3. Record the token count for a real spec. If it is over the model's budget, the outline must be trimmed with a retrieval call, not truncated.

## A5: interpret with Azure OpenAI structured output

- **Blocked by:** A4. **Files:** `interpret/**`, `tests/interpret/**`. **Human gate:** operator.
- **Description:** Prompt plus a call to the tenant's Azure OpenAI GPT deployment, with `schemas/changeset.schema.json` as the strict response schema. Parse only through `ChangeSet.model_validate`. Cache by `(request_id, base)` (I6).
- **Acceptance criteria:**
  1. With a recorded model response and no network, a second call hits the cache.
  2. A malformed recorded response gives `Blocked(VALIDATE, Malformed)`.
  3. Live, with the endpoint and key in the environment (the operator's action): every reference change request gives output that parses.
  4. Record model latency and token counts as the baseline. They do not fail the story.
  5. The operator approves the prompt and a sample output.

## A6: interpret evaluation

- **Blocked by:** A5, A1. **Files:** `tests/interpret/eval_interpret.py`.
- **Description:** Run interpret then resolve on each reference change request. Compare with the golden resolved file by anchor and operation, not by selector wording.
- **Acceptance criteria:**
  1. The comparison logic is unit-tested on hand-made equal and unequal pairs.
  2. Run the eval 3 times per change request. Set the pass bar with the operator after the first run, and record it here. A miss must give `Blocked`, never a different anchor.
  3. The report states cost per run.
