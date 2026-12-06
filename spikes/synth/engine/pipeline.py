"""pipeline: run the stages in order. amend() -> tracked candidate; deliver() -> clean docx + pdf."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .apply import ApplyError, apply
from .finalize import Blocked as FinalizeBlocked, finalize
from .impact import derive_xref_ops
from .ingest import index
from .ooxml import Package
from .resolve import Blocked, resolve_all
from .verify import VerifyReport, verify

AUTHOR = "Spec Engine"
DATE = "2026-12-06T00:00:00Z"     # fixed: same inputs -> same bytes (I6)


@dataclass
class AmendResult:
    request_id: str
    status: str                                   # OK | BLOCKED
    log: list[str] = field(default_factory=list)
    tracked: Package | None = None
    clean: Package | None = None
    report: VerifyReport | None = None


def _describe(rcs) -> list[str]:
    out = []
    for ro in rcs.ops:
        tgt = ro.row.key if ro.row else (ro.node.id if ro.node else "?")
        span = f" span={ro.span} {ro.node.text[ro.span[0]:ro.span[1]]!r}" if ro.span else ""
        sec = f" section={len(ro.section)} elements" if ro.section and ro.op["operation"]["type"] == "DeleteNode" else ""
        out.append(f"  {ro.op['op_id']}: Exact -> {ro.op['selector']['kind']} {tgt}{span}{sec}")
    return out


def amend(base_path: Path, changeset: dict, auto_approve_derived: bool = True) -> AmendResult:
    res = AmendResult(changeset["request_id"], "OK")
    base = Package.open(base_path)
    cand = Package.open(base_path)
    base_idx = index(base)
    idx = index(cand)
    rcs = resolve_all(changeset, idx)
    if isinstance(rcs, Blocked):
        res.status = "BLOCKED"
        res.log += ["resolve: BLOCKED"] + [f"  {r}" for r in rcs.reasons]
        return res
    res.log += ["resolve: all ops Exact"] + _describe(rcs)
    try:
        touched = apply(rcs, idx, cand, AUTHOR, DATE)
    except ApplyError as e:                # a resolved op the document can't take safely: block the whole set (D8)
        res.status = "BLOCKED"
        res.log.append(f"apply: BLOCKED {e}")
        return res

    cand_idx = index(cand)
    derived, warnings = derive_xref_ops(base_idx, cand_idx, changeset["request_id"])
    res.log += [f"impact: {len(derived['ops'])} derived literal-xref op(s)"]
    res.log += [f"  {o['op_id']}: {o['selector']['quote']!r} -> {o['operation']['new_text']!r} "
                f"(prefix {o['selector']['prefix']!r})" for o in derived["ops"]]
    res.log += [f"  WARNING {w}" for w in warnings]
    if derived["ops"]:
        if not auto_approve_derived:
            res.log.append("  derived ops await SME approval (not applied)")
        else:
            rcs2 = resolve_all(derived, cand_idx)
            if isinstance(rcs2, Blocked):
                res.status = "BLOCKED"
                res.log += ["resolve(derived): BLOCKED"] + [f"  {r}" for r in rcs2.reasons]
                return res
            res.log.append("  derived ops auto-approved for the spike (production: SME approves)")
            try:
                touched |= apply(rcs2, cand_idx, cand, AUTHOR, DATE)
            except ApplyError as e:
                res.status = "BLOCKED"
                res.log.append(f"apply(derived): BLOCKED {e}")
                return res

    rep = verify(base, cand, touched)
    res.report, res.tracked = rep, cand
    res.log += [
        "verify:",
        f"  I1 other parts changed: {rep.i1_other_parts_changed or 'none'}",
        f"  I1 paragraphs/rows (by paraId): {rep.i1_touched_body_children} touched, {rep.i1_untouched_body_children_changed} untouched-but-changed",
        f"  I2 reject-all == base (normalised XML): {rep.i2_reject_all_matches_base}",
        f"  I3 unexpected changes: {rep.i3_unexpected_changes or 'none'}",
        f"  I7 dangling refs (accepted view): {rep.i7_dangling_refs or 'none'}",
        f"  impacted field xrefs: {rep.impacted_field_xrefs or 'none'}",
    ]
    if rep.blocking:
        res.status = "BLOCKED"
        res.log += ["verify: BLOCKED"] + [f"  {b}" for b in rep.blocking]
        return res
    try:
        from .verify import dangling_targets
        res.clean, flog = finalize(cand, preexisting=dangling_targets(base_idx))
    except FinalizeBlocked as e:
        res.status = "BLOCKED"
        res.log.append(f"finalize: BLOCKED {e}")
        return res
    res.log += ["finalize:"] + [f"  {l}" for l in flog]
    return res


def load_changeset(path: Path, drop: tuple[str, ...] = ()) -> dict:
    cs = json.loads(path.read_text(encoding="utf-8"))
    cs["ops"] = [o for o in cs["ops"] if o["op_id"] not in drop]
    return cs
