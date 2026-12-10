# Test strategy

Reference page. A story is done only when all three checks pass: unit, live and perf. Passing tests alone is not enough.

## Test data

Test data comes from the **Reference documents** page. Each real change request has a base document and the SME's resulting document, which is the ground truth.

Until the real set is approved, a story may use small hand-made mutants of any one real or redacted spec. A story's live check is not done until it has run on a real document.

## Three checks per story

1. **Unit.** Tests assert what a caller can observe: output files, `Blocked` reasons and invariant results. They do not assert private helpers.
2. **Live.** Run the stage's real command on a reference document, in your own git worktree. Paste the command and its output into the pull request.
3. **Perf.** Measure the wall time of the stage on a reference document. Record the baseline on your machine first. A story fails when it runs more than 2 times slower than that baseline, unless the story sets its own limit.

## Invariants as tests

| ID | Check |
|---|---|
| I1 | Opening and saving with no ops leaves every part byte-identical. Only `word/document.xml` may change, and only inside edits. |
| I2 | Rejecting all tracked changes gives a document equal to the base. |
| I3 | After accept-all, only touched nodes and their ancestors' text aggregates differ from the base. |
| I4 | `apply` accepts only a `ResolvedChangeSet`. An unresolved, unconfirmed or overlapping op cannot reach it. |
| I5 | A ChangeSet written against an old version is re-resolved on the head version, or blocked with `StaleBase`. |
| I6 | The same inputs give byte-identical tracked and clean DOCX files. |
| I7 | The clean output has no `w:ins`, `w:del`, `w:moveFrom` or `w:moveTo`, and no newly dangling REF field. |
| I8 | The PDF text equals the clean DOCX text, independent of pages. |

## Human gates

A story marked **SME opens it in Word** cannot close until a named SME opens the tracked or clean file in Word. They confirm that no repair prompt appears and that the redline reads correctly.

A story marked **Operator review** cannot close until the operator has approved the prompt and a sample output.

## Mutation tests

Each track adds mutants of a real document: a duplicated paragraph ID, a quote that appears twice, a field code inside a deleted run, a pre-existing broken REF. A mutant must give either a correct result or a precise `Blocked`. Silent wrong output fails the story.

## Command

`python tools/check.py` runs the unit tests, the schema check and the scorer. `python tools/check.py --perf` runs the perf probe.
