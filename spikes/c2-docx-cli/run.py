"""amend() for the spike: ChangeSet -> resolve -> apply (docx-cli, tracked) -> impact -> verify -> finalize.

usage: python run.py [CR-01 ...]      (default: all five + the CR-05 no-cr05-3 negative run)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from engine import dcli
from engine.apply import apply
from engine.finalize import FinalizeBlocked, finalize
from engine.impact import derive_xref_ops
from engine.ooxml import DocIndex, check_against_ast
from engine.resolve import Blocked, resolve_all
from engine.verify import verify

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "samples" / "synthetic" / "base" / "HPB-OPS-SPEC-014_v3.2.docx"
CS = ROOT / "spikes" / "shared" / "changesets"
OUT = HERE / "out"
WORK = HERE / "work"


def indexed(path: Path) -> DocIndex:
    """Index + the translation-layer check: our locators must name the same text in docx-cli's own model."""
    idx = DocIndex(path)
    probs = check_against_ast(idx, dcli.ast(path))
    if probs:
        raise Blocked([f"locator translation mismatch: {p}" for p in probs[:5]])
    return idx


def amend(cs: dict, name: str, tracked: Path, clean: Path, pdf: Path | None) -> dict:
    rep = {"request": cs["request_id"], "run": name}
    t0 = time.perf_counter()
    # phase 1: the ChangeSet, resolved against the base version
    ops = resolve_all(cs, indexed(BASE))
    rep["resolved"] = [{"op": r.op["op_id"], **{k: v for k, v in r.action.items() if k != "content"}} for r in ops]
    stage1 = WORK / f"{name}_stage1.docx"
    rep["apply"] = apply(ops, BASE, stage1, base_for_bytes=BASE)
    # phase 2: impact -> derived literal-xref ChangeSet, through the SAME resolve/apply path (D7)
    derived, notes = derive_xref_ops(DocIndex(stage1), cs["request_id"])
    (OUT / f"{name}_derived_xref_ops.json").write_text(json.dumps(derived, indent=1))
    rep["impact"] = {"renumbering": derived.get("renumbering", {}), "derived_ops": len(derived["ops"]), "notes": notes}
    sidx = indexed(stage1)
    dops = resolve_all(derived, sidx) if derived["ops"] else []
    back = sidx.to_baseline_indexes()
    for r in dops:   # locality is judged against the base: map stage-1 block indexes back
        r.touched = {back[i] for i in r.touched}
    rep["apply"] += apply(dops, stage1, tracked, base_for_bytes=BASE)
    # verify
    rep["verify"] = verify(BASE, tracked, ops + dops)
    if not rep["verify"]["I2_reject_all_equals_base"]["pass"] or not rep["verify"]["I3_locality"]["pass"]:
        rep["status"] = f"BLOCKED at verify: {rep['verify']}"
        return rep
    try:
        rep["finalize"] = finalize(tracked, clean, pdf)
        rep["status"] = "OK"
    except FinalizeBlocked as e:
        rep["status"] = f"BLOCKED at finalize: {e}"
    rep["seconds"] = round(time.perf_counter() - t0, 1)
    return rep


def main():
    OUT.mkdir(exist_ok=True)
    WORK.mkdir(exist_ok=True)
    want = sys.argv[1:] or ["CR-01", "CR-02", "CR-03", "CR-04", "CR-05", "CR-05_noref-fix"]
    reports = {}
    for name in want:
        cr = name.split("_")[0]
        cs = json.loads((CS / f"{cr}.json").read_text())
        if name.endswith("noref-fix"):
            cs = dict(cs, ops=[o for o in cs["ops"] if o["op_id"] != "cr05-3"])
            files = (WORK / f"{name}_tracked.docx", WORK / f"{name}_clean.docx", None)
        else:
            files = (OUT / f"{cr}_tracked.docx", OUT / f"{cr}_clean.docx", OUT / f"{cr}_clean.pdf")
        try:
            rep = amend(cs, name, *files)
        except Blocked as e:
            rep = {"request": cr, "run": name, "status": "BLOCKED at resolve", "problems": e.problems}
        reports[name] = rep
        print(f"{name}: {rep['status']}  ({rep.get('seconds', '-')}s)")
        if name.endswith("noref-fix"):
            (OUT / "CR-05_noref-fix.result.txt").write_text(
                "CR-05 run WITHOUT op cr05-3 (the REF to the deleted section is left in place)\n\n"
                f"engine status: {rep['status']}\n\n"
                f"verify I7: {json.dumps(rep.get('verify', {}).get('I7_dangling_field_xrefs'), indent=1)}\n\n"
                f"full report:\n{json.dumps(rep, indent=1, default=str)}\n")
    reports["_docx_cli"] = dict(dcli.STATS)
    (OUT / "run_report.json").write_text(json.dumps(reports, indent=1, default=str))
    print(json.dumps(dcli.STATS))


if __name__ == "__main__":
    main()
