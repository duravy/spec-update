"""apply: write a ResolvedChangeSet into document.xml as tracked revisions (w:ins / w:del). Decides nothing
about *where*; every target comes from resolve. Mutates only the elements it was handed, so the rest of the
part re-serialises byte-identically.
"""
from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field

from lxml import etree

from .ingest import DocIndex, Node, Row
from .ooxml import W14, Package, local, make_run, paragraph_mark_rpr, q, set_text, text_map
from .resolve import ResolvedChangeSet, ResolvedOp

PARA_ID = f"{{{W14}}}paraId"
TEXT_ID = f"{{{W14}}}textId"


class ApplyError(Exception):
    pass


@dataclass
class Rev:
    author: str
    date: str
    next_id: int
    seed: str
    used_para_ids: set = field(default_factory=set)
    touched: set = field(default_factory=set)      # paraIds of paragraphs touched/inserted/deleted

    def mark(self, tag: str):
        el = etree.Element(q(tag))
        el.set(q("id"), str(self.next_id))
        el.set(q("author"), self.author)
        el.set(q("date"), self.date)
        self.next_id += 1
        return el

    def para_id(self) -> str:
        n = 0
        while True:
            h = hashlib.sha256(f"{self.seed}/{len(self.used_para_ids)}/{n}".encode()).hexdigest()
            pid = f"{int(h[:8], 16) & 0x7FFFFFFF:08X}"
            if pid not in self.used_para_ids:
                self.used_para_ids.add(pid)
                return pid
            n += 1


def _new_rev(pkg: Package, author: str, date: str, seed: str) -> Rev:
    ids = [int(v) for el in pkg.doc.iter() if (v := el.get(q("id"))) is not None and v.lstrip("-").isdigit()]
    used = {el.get(PARA_ID) for el in pkg.doc.iter() if el.get(PARA_ID)}
    return Rev(author, date, max(ids, default=0) + 1, seed, used)


# ------------------------------------------------------------------ run-level helpers

def _split_at(p, off: int) -> None:
    """Make `off` (visible-text offset) a run boundary in paragraph p."""
    tm = text_map(p)
    for s in tm.segs:
        if s.start < off < s.end:
            t, k = s.t, off - s.start
            r = t.getparent()
            r2 = etree.Element(r.tag, dict(r.attrib))
            if r.find(q("rPr")) is not None:
                r2.append(copy.deepcopy(r.find(q("rPr"))))
            t2 = etree.SubElement(r2, q("t"))
            set_text(t2, t.text[k:])
            set_text(t, t.text[:k])
            for sib in list(t.itersiblings()):
                r2.append(sib)
            r.addnext(r2)
            return


def _to_deleted(el) -> None:
    for t in el.iter(q("t")):
        t.tag = q("delText")
    for t in el.iter(q("instrText")):
        t.tag = q("delInstrText")


def _wrap(runs: list, wrapper) -> None:
    runs[0].addprevious(wrapper)
    for r in runs:
        wrapper.append(r)


def _groups(runs: list) -> list[list]:
    """Split runs (document order) into groups of adjacent siblings."""
    groups = []
    for r in runs:
        if groups and groups[-1][-1].getnext() is r:
            groups[-1].append(r)
        else:
            groups.append([r])
    return groups


def _del_runs(runs: list, rev: Rev) -> list:
    dels = []
    for g in _groups(runs):
        d = rev.mark("del")
        _wrap(g, d)
        _to_deleted(d)
        dels.append(d)
    return dels


def _live_runs(el) -> list:
    return [r for r in el.iter(q("r")) if not any(local(a) in ("del", "ins") for a in r.iterancestors())]


# ------------------------------------------------------------------ operations

def replace_text(node: Node, span: tuple[int, int], new_text: str, rev: Rev) -> None:
    p, (s, e) = node.el, span
    _split_at(p, e)
    _split_at(p, s)
    tm = text_map(p)
    for f in tm.fields:                        # a quote that touches a field result must swallow the field
        if f.result_start < e and s < f.result_end:
            if not (s <= f.result_start and f.result_end <= e):
                raise ApplyError(f"quote [{s},{e}) cuts field '{f.instr.strip()}' result [{f.result_start},{f.result_end})")
            if f.end is None or f.end.getparent() is not f.begin.getparent():
                raise ApplyError(f"field '{f.instr.strip()}' spans paragraphs or containers")
    runs, seen = [], set()
    for seg in tm.segs:
        if s <= seg.start and seg.end <= e:
            if seg.inserted:
                raise ApplyError("quote overlaps text that is already a tracked insertion")
            if seg.field is not None:
                f = seg.field
                sib = f.begin
                while True:
                    if id(sib) not in seen:
                        seen.add(id(sib)); runs.append(sib)
                    if sib is f.end:
                        break
                    sib = sib.getnext()
            else:
                r = seg.t.getparent()
                if id(r) not in seen:
                    seen.add(id(r)); runs.append(r)
    order = {el: i for i, el in enumerate(p.iter())}
    runs.sort(key=order.__getitem__)
    rpr_src = next((seg.t.getparent().find(q("rPr")) for seg in tm.segs if s <= seg.start < e and seg.field is None), None)
    anchor = None
    if runs:
        anchor = _del_runs(runs, rev)[-1]
    if new_text:
        if rpr_src is None:   # pure insertion: borrow formatting from the neighbouring run
            nb = next((seg for seg in tm.segs if seg.end == s or seg.start == s), None)
            rpr_src = nb.t.getparent().find(q("rPr")) if nb is not None else None
        ins = rev.mark("ins")
        ins.append(make_run(new_text, rpr_src))
        if anchor is not None:
            anchor.addnext(ins)
        else:
            after = next((seg.t.getparent() for seg in tm.segs if seg.end == s), None)
            if after is not None:
                after.addnext(ins)
            else:
                first = next((seg.t.getparent() for seg in tm.segs if seg.start == s), None)
                (first.addprevious if first is not None else p.append)(ins)
    rev.touched.add(node.id)


def _clean_ppr(ppr):
    ppr = copy.deepcopy(ppr)
    for x in ppr.findall(q("sectPr")) + ppr.findall(q("pPrChange")):
        ppr.remove(x)
    rpr = ppr.find(q("rPr"))
    if rpr is not None:
        for x in rpr.findall(q("ins")) + rpr.findall(q("del")):
            rpr.remove(x)
    return ppr


def _new_paragraph(text: str, ppr, rpr, rev: Rev):
    p = etree.Element(q("p"))
    pid = rev.para_id()
    p.set(PARA_ID, pid)
    p.set(TEXT_ID, "77777777")
    if ppr is not None:
        p.append(_clean_ppr(ppr))
    paragraph_mark_rpr(p).insert(0, rev.mark("ins"))  # CT_ParaRPr: ins/del first
    if text:
        ins = rev.mark("ins")
        ins.append(make_run(text, rpr))
        p.append(ins)
    rev.touched.add(pid)
    return p


def _template(idx: DocIndex, block: dict, anchor: Node, section: tuple):
    """Formatting source for a new block: a sibling of the same kind near the anchor."""
    if block["kind"] == "HEADING":
        cands = [n for n in idx.headings if n.level == block["level"]]
        cands.sort(key=lambda n: n is not anchor)
    else:
        in_sec = [idx.by_el[e] for e in section if e in idx.by_el]
        cands = [n for n in in_sec + idx.nodes if n.kind == "PARAGRAPH" and n.cell is None and n.text.strip()]
    if not cands:
        raise ApplyError(f"no template paragraph for {block}")
    t = cands[0].el
    return t.find(q("pPr")), next((r.find(q("rPr")) for r in t.iter(q("r")) if r.find(q("rPr")) is not None), None)


def insert_blocks(ro: ResolvedOp, idx: DocIndex, rev: Rev) -> None:
    pos = ro.op["operation"]["position"]
    if pos == "after_section":
        ref, where = ro.section[-1], "after"
    elif pos in ("before", "after"):
        ref, where = ro.node.el, pos
    else:
        raise ApplyError(f"InsertNode position {pos!r} not supported")
    new = []
    for b in ro.op["operation"]["content"]:
        if b["kind"] not in ("HEADING", "PARAGRAPH"):
            raise ApplyError(f"InsertNode block kind {b['kind']} not supported")
        ppr, rpr = _template(idx, b, ro.node, ro.section)
        new.append(_new_paragraph(b["text"], ppr, rpr, rev))
    for p in new:
        if where == "after":
            ref.addnext(p); ref = p
        else:
            ref.addprevious(p)


def _refuse_pending_insertions(el) -> None:
    """A delete over another author's pending w:ins would leave that text alive after accept-all. Block instead:
    the SME must resolve existing revisions first (D4: a missed edit costs less than a wrong one)."""
    if any(local(a) == "ins" and local(a.getparent()) not in ("rPr", "trPr") for a in el.iter(q("ins"))):
        raise ApplyError("target contains a pending tracked insertion; resolve existing revisions first")


def delete_paragraph(p, rev: Rev) -> None:
    _refuse_pending_insertions(p)
    runs = _live_runs(p)
    if runs:
        _del_runs(runs, rev)
    paragraph_mark_rpr(p).insert(0, rev.mark("del"))  # CT_ParaRPr: ins/del first
    if p.get(PARA_ID):
        rev.touched.add(p.get(PARA_ID))


def _tr_pr(tr):
    trpr = tr.find(q("trPr"))
    if trpr is None:
        trpr = etree.Element(q("trPr"))
        idx = 1 if len(tr) and local(tr[0]) == "tblPrEx" else 0
        tr.insert(idx, trpr)
    return trpr


def delete_row(tr, rev: Rev) -> None:
    _refuse_pending_insertions(tr)
    _tr_pr(tr).append(rev.mark("del"))
    runs = _live_runs(tr)
    if runs:
        _del_runs(runs, rev)
    rev.touched.update(p.get(PARA_ID) for p in tr.iter(q("p")) if p.get(PARA_ID))


def delete_section(elements: tuple, rev: Rev) -> None:
    for el in elements:
        if local(el) == "p":
            delete_paragraph(el, rev)
        elif local(el) == "tbl":
            for tr in el.findall(q("tr")):
                delete_row(tr, rev)
        elif local(el) in ("bookmarkStart", "bookmarkEnd"):
            continue
        else:
            raise ApplyError(f"cannot delete body element <{local(el)}> as tracked change")


def insert_row(row: Row, position: str, cells: list[str], rev: Rev) -> None:
    tr = copy.deepcopy(row.el)
    if tr.get(PARA_ID):
        tr.set(PARA_ID, rev.para_id())
    trpr = _tr_pr(tr)
    for x in trpr.findall(q("tblHeader")) + trpr.findall(q("del")) + trpr.findall(q("ins")):
        trpr.remove(x)
    trpr.append(rev.mark("ins"))
    for tc, text in zip(tr.findall(q("tc")), cells):
        paras = tc.findall(q("p"))
        if not paras or tc.find(q("tbl")) is not None:
            raise ApplyError("InsertRow template row has nested tables or empty cells")
        first = paras[0]
        rpr = next((r.find(q("rPr")) for r in first.iter(q("r")) if r.find(q("rPr")) is not None), None)
        for extra in paras[1:]:
            tc.remove(extra)
        new_p = _new_paragraph(text, first.find(q("pPr")), rpr, rev)
        for k, v in first.attrib.items():
            if k not in (PARA_ID, TEXT_ID):
                new_p.set(k, v)
        tc.replace(first, new_p)
    (row.el.addnext if position == "after" else row.el.addprevious)(tr)


def apply(rcs: ResolvedChangeSet, idx: DocIndex, pkg: Package, author: str, date: str) -> set[str]:
    """Mutates pkg.doc in place. Returns the paraIds touched (for the locality check)."""
    rev = _new_rev(pkg, author, date, seed=rcs.request_id)
    text_ops = sorted((o for o in rcs.ops if o.op["operation"]["type"] == "ReplaceText"),
                      key=lambda o: -o.span[0])
    for ro in text_ops:
        replace_text(ro.node, ro.span, ro.op["operation"]["new_text"], rev)
    for ro in rcs.ops:
        typ = ro.op["operation"]["type"]
        if typ == "InsertNode":
            insert_blocks(ro, idx, rev)
        elif typ == "DeleteNode":
            delete_section(ro.section, rev)
        elif typ == "InsertRow":
            insert_row(ro.row, ro.op["operation"]["position"], ro.op["operation"]["cells"], rev)
        elif typ == "DeleteRow":
            delete_row(ro.row.el, rev)
    return rev.touched
