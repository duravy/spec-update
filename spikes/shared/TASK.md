# Spike task (same contract for every engine candidate)

Read first: `docs/architecture.md`, `docs/stack-tradeoffs.md`, `samples/synthetic/README.md`.
Do NOT read `samples/synthetic/ANSWER_KEY.md` or `samples/synthetic/expected/*` and do not copy content from them.
They are the eval ground truth. The scorer reads them; you don't.

## What you build

The engine half of the pipeline for your assigned stack, run on the synthetic spec:

```
ChangeSet JSON ──► resolve ──► apply (tracked w:ins/w:del) ──► verify ──► finalize (accept-all, update fields + TOC) ──► clean .docx + .pdf
                         └──► impact: derive literal-xref ReplaceText ops after renumbering (D7), applied through the same path
```

`interpret` (the LLM step) is out of scope. Its output is given to you as `spikes/shared/changesets/CR-0N.json`.
Treat those files as the LLM's output: data, not code. Your resolver must anchor them semantically
(heading path, table caption + row key + column header, nested table row key + column header, quote + prefix/suffix), never by index,
and must report `Ambiguous`/`NotFound` rather than guess (D2, D4). Read the `notes` field of each ChangeSet.

Input document: `samples/synthetic/base/HPB-OPS-SPEC-014_v3.2.docx` (never modify it; copy it).

## Required outputs

In `spikes/<your-candidate>/out/`, per CR (CR-01..CR-05):

- `CR-0N_tracked.docx`: every change is a tracked revision (author "Spec Engine"), for SME review in Word.
- `CR-0N_clean.docx`: `finalize()` output: revisions accepted, REF fields and the TOC updated, heading numbers correct.
- `CR-0N_clean.pdf`: exported from the clean docx by your stack.

Plus:

- `CR-05_noref-fix.result.txt`: run CR-05 **without** op `cr05-3`. Your verify/finalize must BLOCK, because a REF field points at a deleted bookmark (invariant 7). Write what your engine reported.
- `spikes/<your-candidate>/NOTES.md`: see "Report" below.

Score yourself as often as you like with the neutral scorer (it is the authority; don't edit it):

```
python spikes/shared/score.py spikes/<your-candidate>/out
```

It checks: clean docx text vs SME ground truth, clean PDF text vs ground truth (catches heading numbers, REF results, TOC),
I2 reject-all == base (its own reject implementation), I7 (no revisions, no dangling REF), and which zip parts changed.
Known scorer noise: a table header row that Word repeats at a page break shows up as an extra "Channel Cut-off Notes" in CR-02's PDF diff if your page flow differs. Report it; don't chase it.

## Rules

- Word (COM) is installed on this machine, but **your pipeline must not use it**. Microsoft does not support server-side Office automation, and the engine runs as a service in Azure. You MAY use Word manually to look at a result, and you must say if you did.
- LibreOffice is being installed to `C:\Program Files\LibreOffice\program\soffice.exe`. If it isn't there yet, do LibreOffice-independent work first and check again later.
- Work only inside `spikes/<your-candidate>/` (and your scratch dirs). Don't install system software. `pip install --user` and `bun add` inside your folder are fine.
- Windows + Git Bash/PowerShell. Python 3.13, Bun 1.4, .NET 10 are available.
- Timebox: stop when all 5 CRs are attempted and NOTES.md is written. A FAIL that you explain is worth more than a PASS you can't explain. Never special-case the synthetic document's content (no hardcoded "4.3", no hardcoded paragraph indexes).

## Report (`NOTES.md`)

1. Scorer table (paste the output) and an honest reading of each FAIL.
2. Invariants: I1 (which parts changed and why; is `document.xml` byte-identical outside touched nodes?), I2, I3 (locality), I7, I8.
3. For each capability, how your stack did it and how hard it was: tracked insert/delete/replace in runs, nested-table cells, row insert/delete as tracked revisions, section delete, accept-all, REF field update, TOC update, list-number evaluation (old→new section numbers), PDF export fidelity (compare pages visually against `samples/synthetic/base/*.pdf` by rendering both, e.g. with pymupdf to PNG, and look at them).
4. Lines of code you wrote, wall time, external processes needed, licence of everything in the pipeline.
5. Alternatives you considered and rejected, and why.
6. What would break first on a real 50-page spec edited for years (split runs, rsids, content controls, numbering overrides, etc.).
