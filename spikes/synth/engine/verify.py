"""verify: prove the tracked candidate is what the ResolvedChangeSet said, and nothing else. Never edits.

I1  document.xml bytes outside touched body children are identical; every other part is byte-identical.
I2  reject-all(candidate) == base (normalised XML of the whole body, not just text).
I3  accept-all(candidate) differs from base only in touched paragraphs.
I7  no REF/PAGEREF in the accepted view points at a bookmark that the accepted view no longer has (BLOCKS).
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass, field

from lxml import etree

from .apply import PARA_ID
from .ingest import DocIndex, index
from .ooxml import Package, local, q
from .revisions import reject_all


@dataclass
class VerifyReport:
    i1_other_parts_changed: list[str]
    i1_untouched_body_children_changed: int
    i1_touched_body_children: int
    i2_reject_all_matches_base: bool
    i2_diff: list[str]
    i3_unexpected_changes: list[str]
    i7_dangling_refs: list[str]
    impacted_field_xrefs: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return (not self.i1_other_parts_changed and not self.i1_untouched_body_children_changed
                and self.i2_reject_all_matches_base and not self.i3_unexpected_changes and not self.i7_dangling_refs)

    @property
    def blocking(self) -> list[str]:
        out = list(self.i7_dangling_refs)
        if not self.i2_reject_all_matches_base:
            out.append("I2: reject-all does not reproduce the base")
        out += self.i3_unexpected_changes
        if self.i1_untouched_body_children_changed or self.i1_other_parts_changed:
            out.append("I1: bytes changed outside touched nodes")
        return out


def _normalise(body):
    """Merge adjacent plain-text runs with identical attributes+rPr, drop empty pPr/rPr/trPr and xml:space."""
    body = etree.fromstring(etree.tostring(body))
    for el in body.iter():
        el.attrib.pop("{http://www.w3.org/XML/1998/namespace}space", None)
    for tag in ("rPr", "pPr", "trPr"):
        for el in list(body.iter(q(tag))):
            if len(el) == 0 and not el.attrib:
                el.getparent().remove(el)
    for parent in list(body.iter()):
        prev = None
        for r in list(parent):
            plain = local(r) == "r" and all(local(c) in ("rPr", "t") for c in r) and r.find(q("t")) is not None
            if plain and prev is not None and dict(prev.attrib) == dict(r.attrib) and \
                    etree.tostring(prev.find(q("rPr")) if prev.find(q("rPr")) is not None else etree.Element("x")) == \
                    etree.tostring(r.find(q("rPr")) if r.find(q("rPr")) is not None else etree.Element("x")):
                prev.find(q("t")).text = (prev.find(q("t")).text or "") + (r.find(q("t")).text or "")
                parent.remove(r)
                continue
            prev = r if plain else None
    return body


def _lines(body) -> list[str]:
    return etree.tostring(body, pretty_print=True, encoding="unicode").splitlines()


def check_reject_all(base: Package, cand: Package) -> tuple[bool, list[str]]:
    rej = cand.clone()
    reject_all(rej.doc)
    a, b = _lines(_normalise(base.doc.find(q("body")))), _lines(_normalise(rej.doc.find(q("body"))))
    d = [l for l in difflib.unified_diff(a, b, n=0, lineterm="") if not l.startswith(("---", "+++", "@@"))]
    return not d, d[:20]


def check_bytes(base: Package, cand: Package, touched: set[str]) -> tuple[list[str], int, int]:
    """Other parts: byte compare. document.xml: every paragraph and table row (by w14:paraId) that holds no
    touched paragraph must serialise to identical bytes, and so must the part outside w:body."""
    others = [n for n in base.raw if n != "word/document.xml" and base.serialise(n) != cand.serialise(n)]
    cand_by_id = {el.get(PARA_ID): el for el in cand.doc.iter(q("p"), q("tr")) if el.get(PARA_ID)}
    untouched, touched_n = 0, 0
    for el in base.doc.iter(q("p"), q("tr")):
        pid = el.get(PARA_ID)
        if not pid:
            continue
        ids = {pid} | {p.get(PARA_ID) for p in el.iter(q("p")) if p.get(PARA_ID)}
        if ids & touched:
            touched_n += 1
        elif pid not in cand_by_id or etree.tostring(el) != etree.tostring(cand_by_id[pid]):
            untouched += 1
    split = lambda pkg: pkg.serialise("word/document.xml").split(b"<w:body>")[0]
    if split(base) != split(cand):
        others.append("word/document.xml (outside w:body)")
    return others, untouched, touched_n


def check_locality(base_idx: DocIndex, cand_idx: DocIndex, touched: set[str]) -> list[str]:
    a = {n.id: n.text for n in base_idx.nodes}
    b = {n.id: n.text for n in cand_idx.nodes}
    out = []
    for nid in sorted(set(a) | set(b)):
        if a.get(nid) != b.get(nid) and nid not in touched:
            out.append(f"I3: untouched node {nid} changed: {a.get(nid)!r} -> {b.get(nid)!r}")
    return out


def dangling_refs(idx: DocIndex, include_toc: bool = False, preexisting: frozenset = frozenset()) -> list[str]:
    """TOC PAGEREFs are excluded by default: finalize regenerates the TOC from the headings.
    `preexisting`: targets already dangling in the base. They are reported by ingest, not blocked here."""
    return [f"I7: {r.kind} {r.target} in {r.node.id} ({r.node.text[:60]!r}) points at a deleted bookmark"
            for r in idx.refs if r.target not in idx.bookmarks and r.target not in preexisting
            and (include_toc or r.node.kind != "TOC")]


def dangling_targets(idx: DocIndex) -> frozenset:
    return frozenset(r.target for r in idx.refs if r.target not in idx.bookmarks)


def impacted_field_xrefs(base_idx: DocIndex, cand_idx: DocIndex) -> list[str]:
    out = []
    for r in cand_idx.refs:
        if r.kind != "REF":
            continue
        old, new = base_idx.bookmarks.get(r.target), cand_idx.bookmarks.get(r.target)
        if old is not None and new is not None and old.label != new.label:
            out.append(f"REF {r.target}: {old.label} -> {new.label} (updated by finalize)")
    return out


def verify(base: Package, cand: Package, touched: set[str]) -> VerifyReport:
    base_idx, cand_idx = index(base), index(cand)
    others, untouched, touched_n = check_bytes(base, cand, touched)
    ok2, d2 = check_reject_all(base, cand)
    return VerifyReport(others, untouched, touched_n, ok2, d2,
                        check_locality(base_idx, cand_idx, touched), dangling_refs(cand_idx, preexisting=dangling_targets(base_idx)),
                        impacted_field_xrefs(base_idx, cand_idx))
