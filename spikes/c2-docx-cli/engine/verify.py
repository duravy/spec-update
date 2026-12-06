"""verify(base, tracked candidate, resolved ops) -> report. Uses docx-cli accept/reject on temp copies, and the
engine's own index for comparison (so docx-cli's reject is checked by an independent reader)."""
from __future__ import annotations

import difflib
import tempfile
from pathlib import Path

from . import dcli
from .ooxml import DocIndex, Para, Table


def block_texts(idx: DocIndex) -> list[str]:
    out = []
    for b in idx.blocks:
        if isinstance(b, Para):
            if b.text.strip():
                out.append(b.text.strip())
        else:
            out.append("TBL:" + _tbl(b))
    return out


def _tbl(t: Table) -> str:
    return " // ".join(" | ".join(c.text + ("[" + ";".join(_tbl(x) for x in c.tables) + "]" if c.tables else "")
                                  for c in row) for row in t.rows)


def dangling_refs(idx: DocIndex) -> list[str]:
    """Invariant 7, checked BEFORE finalize on the accepted view: a visible REF/PAGEREF outside the TOC whose bookmark
    is missing or whose bookmarked content is entirely deleted. (A name-only check misses the second case: docx-cli's
    accept keeps the bookmark, collapsed into an empty paragraph.)"""
    probs = []
    for f in idx.acc.fields:
        if f.kind in ("REF", "PAGEREF") and f.visible and not f.in_toc:
            name = f.target
            if name not in idx.acc.bookmarks:
                probs.append(f"{f.kind} {name}: bookmark missing")
            elif not idx.acc.bookmarks[name].strip():
                probs.append(f"{f.kind} {name}: bookmarked content is deleted (was in a deleted section)")
    return probs


def verify(base: Path, tracked: Path, ops) -> dict:
    rep = {}
    base_idx = DocIndex(base)
    with tempfile.TemporaryDirectory() as td:
        rej, acc = Path(td, "rej.docx"), Path(td, "acc.docx")
        dcli.run("track-changes", "reject", tracked, "--all", "-o", rej)
        dcli.run("track-changes", "accept", tracked, "--all", "-o", acc)
        bt, rt, at = block_texts(base_idx), block_texts(DocIndex(rej)), block_texts(DocIndex(acc))
    # I2
    d = [l for l in difflib.unified_diff(bt, rt, n=0, lineterm="") if not l.startswith(("---", "+++", "@@"))]
    rep["I2_reject_all_equals_base"] = {"pass": not d, "diff": d[:10]}
    # I3 locality: every base block that changed after accept-all must be touched by some op
    touched = set().union(*[r.touched for r in ops]) if ops else set()
    base_nonempty = [i for i, b in enumerate(base_idx.blocks) if not (isinstance(b, Para) and not b.text.strip())]
    viol = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, bt, at, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        for k in range(i1, i2):
            if base_nonempty[k] not in touched:
                viol.append(f"untouched block {base_idx.blocks[base_nonempty[k]].loc} changed: {bt[k][:60]!r}")
        if op == "insert":
            lo = base_nonempty[i1 - 1] if i1 else -1
            hi = base_nonempty[i1] if i1 < len(base_nonempty) else len(base_idx.blocks)
            if not any(lo <= t <= hi for t in touched):
                viol.append(f"unexpected insert between blocks {lo} and {hi}: {at[j1:j2]}")
    rep["I3_locality"] = {"pass": not viol, "violations": viol[:10]}
    cand = DocIndex(tracked)
    rep["I7_dangling_field_xrefs"] = {"pass": True, "problems": dangling_refs(cand)}
    rep["I7_dangling_field_xrefs"]["pass"] = not rep["I7_dangling_field_xrefs"]["problems"]
    rep["pass"] = all(v["pass"] for v in rep.values() if isinstance(v, dict))
    return rep
