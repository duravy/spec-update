"""Accept-all / reject-all over document.xml, in lxml. Deterministic and local: only revision-bearing elements
and the paragraphs/rows they mark are rewritten.
"""
from __future__ import annotations

from .ooxml import local, q

PR_CHANGES = ("pPrChange", "rPrChange", "tblPrChange", "trPrChange", "tcPrChange", "sectPrChange", "tblGridChange")
MARKER_PARENTS = ("rPr", "trPr", "tcPr")


def _unwrap(el) -> None:
    parent, i = el.getparent(), el.getparent().index(el)
    for k in list(el):
        parent.insert(i, k)
        i += 1
    parent.remove(el)


def _drop(el) -> None:
    el.getparent().remove(el)


def _merge_into_next(p) -> None:
    """Remove p's paragraph mark: its content joins the next paragraph (which keeps its own pPr).
    A paragraph with nothing left to move just disappears, together with any bookmarks inside it."""
    content = [c for c in p if local(c) != "pPr"]
    has_text = any(local(x) in ("t", "tab", "instrText", "fldChar", "drawing") for c in content for x in c.iter())
    nxt = p.getnext()
    if has_text:
        if nxt is None or local(nxt) != "p":
            return   # nowhere to merge (e.g. before a table): keep the paragraph, mark already removed
        at = 1 if nxt.find(q("pPr")) is not None else 0
        for c in content:
            nxt.insert(at, c)
            at += 1
    _drop(p)


def _rows_marked(root, tag: str):
    return [m.getparent().getparent() for m in root.iter(q(tag)) if local(m.getparent()) == "trPr"]


def _drop_rows(rows) -> None:
    for tr in rows:
        tbl = tr.getparent()
        _drop(tr)
        if tbl.find(q("tr")) is None:
            _drop(tbl)


def _drop_orphan_bookmarks(root) -> None:
    starts = {b.get(q("id")): b for b in root.iter(q("bookmarkStart"))}
    ends = {b.get(q("id")): b for b in root.iter(q("bookmarkEnd"))}
    for k in set(starts) ^ set(ends):
        _drop((starts.get(k) if k in starts else ends[k]))


def _resolve(root, keep: str, lose: str) -> None:
    """Shared skeleton. keep/lose are 'ins'/'del' for accept, 'del'/'ins' for reject."""
    _drop_rows(_rows_marked(root, lose))
    marked_paras = [m.getparent().getparent().getparent() for m in root.iter(q(lose))
                    if local(m.getparent()) == "rPr" and local(m.getparent().getparent()) == "pPr"]
    for el in list(root.iter(q(lose), q("moveFrom" if keep == "ins" else "moveTo"))):
        if local(el.getparent()) not in MARKER_PARENTS:
            _drop(el)
    for el in list(root.iter(q(keep), q("moveTo" if keep == "ins" else "moveFrom"))):
        if local(el.getparent()) in MARKER_PARENTS:
            _drop(el)
        else:
            _unwrap(el)
    if keep == "del":   # rejected deletions come back as normal text
        for t in root.iter(q("delText")):
            t.tag = q("t")
        for t in root.iter(q("delInstrText")):
            t.tag = q("instrText")
    for p in marked_paras:
        for m in p.findall(f"{q('pPr')}/{q('rPr')}/{q(lose)}"):
            _drop(m)
        _merge_into_next(p)
    for m in list(root.iter(q(lose))):     # remaining markers (tcPr etc.)
        _drop(m)
    for tag in ("moveFromRangeStart", "moveFromRangeEnd", "moveToRangeStart", "moveToRangeEnd"):
        for el in list(root.iter(q(tag))):
            _drop(el)
    for tag in PR_CHANGES:
        for ch in list(root.iter(q(tag))):
            if keep == "del":   # reject: restore the old properties
                pr = ch.getparent()
                old = ch.find(q(pr.tag.split("}")[1]))
                for c in [c for c in pr if c is not ch]:
                    pr.remove(c)
                if old is not None:
                    for c in list(old):
                        pr.append(c)
            _drop(ch)
    _drop_orphan_bookmarks(root)


def accept_all(root) -> None:
    _resolve(root, keep="ins", lose="del")


def reject_all(root) -> None:
    _resolve(root, keep="del", lose="ins")


def count_revisions(root) -> int:
    return sum(1 for t in ("ins", "del", "moveFrom", "moveTo") for _ in root.iter(q(t)))
