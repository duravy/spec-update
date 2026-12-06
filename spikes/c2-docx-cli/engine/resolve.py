"""Semantic selector -> docx-cli locator, from the same version's index (D2: the LLM never gives positions).

resolve(op, idx) returns one of Exact / Ambiguous / NotFound. Fuzz is 0 (D4): text must match exactly
(whitespace-normalised for headings, captions and row keys only).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .ooxml import DocIndex, Para, Table


def norm(s: str | None) -> str:
    return " ".join((s or "").split())


@dataclass
class Exact:
    op: dict
    action: dict               # what apply needs: verb + locators (positional ids valid for THIS version only)
    order: tuple               # document position, for bottom-up application
    touched: set = field(default_factory=set)   # top-level block indexes this op changes


@dataclass
class Ambiguous:
    op: dict
    why: str
    candidates: list


@dataclass
class NotFound:
    op: dict
    why: str


class Blocked(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def _sections(idx: DocIndex, path: list[str]):
    want = tuple(norm(x) for x in path)
    hp = [(i, tuple(norm(x) for x in p), e) for i, p, e in idx.heading_paths()]
    exact = [h for h in hp if h[1] == want]
    if exact:
        return exact
    return [h for h in hp if h[1][-len(want):] == want]   # LLM may omit ancestors; still exact titles


def _scope(op, idx):
    path = op["selector"].get("heading_path") or []
    if not path:
        return [(-1, (), 0, len(idx.blocks))], None
    secs = _sections(idx, path)
    if not secs:
        return None, NotFound(op, f"no heading path {path}")
    if len(secs) > 1:
        return None, Ambiguous(op, f"heading path {path} matches {len(secs)} sections", [idx.blocks[s[0]].loc for s in secs])
    i, p, end = secs[0]
    return [(i, p, i + 1, end)], None


def _tables(idx, lo, hi, caption):
    return [(i, b) for i, b in enumerate(idx.blocks[lo:hi], lo)
            if isinstance(b, Table) and norm(idx.caption_of(i)) == norm(caption)]


def _row(t: Table, key, accepted_only=True):
    hits = [r for r, cells in enumerate(t.rows) if cells and norm(cells[0].text) == norm(key)
            and t.row_els[r].find("w:trPr/w:del", {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}) is None]
    return hits


def _col(t: Table, header):
    return [c for c, cell in enumerate(t.rows[0]) if norm(cell.text) == norm(header)] if t.rows else []


def _quote_hits(paras: list[Para], quote, prefix, suffix):
    hits = []
    for p in paras:
        s = p.text
        if quote == "":
            hits.append((p, 0, len(s)))
            continue
        start = 0
        while True:
            k = s.find(quote, start)
            if k < 0:
                break
            if s[:k].endswith(prefix or "") and s[k + len(quote):].startswith(suffix or ""):
                hits.append((p, k, k + len(quote)))
            start = k + 1
    return hits


def _cell_target(op, idx, lo, hi):
    """Table selector -> the cell (descending into one nested table if asked). Returns (cell, top, order) or a failure."""
    sel = op["selector"]
    ts = sel["table"]
    tabs = _tables(idx, lo, hi, ts["caption"])
    if len(tabs) != 1:
        return (NotFound(op, f"table caption {ts['caption']!r} not found in scope") if not tabs else
                Ambiguous(op, f"{len(tabs)} tables captioned {ts['caption']!r}", [t.loc for _, t in tabs]))
    ti, t = tabs[0]
    rows = _row(t, ts["row_key"])
    if len(rows) != 1:
        return (NotFound(op, f"row key {ts['row_key']!r} not in {t.loc}") if not rows else
                Ambiguous(op, f"row key {ts['row_key']!r} matches {len(rows)} rows", rows))
    return ti, t, rows[0]


def resolve(op: dict, idx: DocIndex):
    sel = op["selector"]
    oper = op["operation"]
    typ = oper["type"]
    scopes, fail = _scope(op, idx)
    if fail:
        return fail
    hi_idx, path, lo, hi = scopes[0]

    if typ in ("InsertRow", "DeleteRow"):
        r = _cell_target(op, idx, lo, hi)
        if not isinstance(r, tuple):
            return r
        ti, t, row = r
        if sel["table"].get("nested"):
            return NotFound(op, "row ops on nested tables are not supported by this spike (docx-cli tables verbs take tN only)")
        if typ == "DeleteRow":
            return Exact(op, {"verb": "delete-row", "table": t.loc, "row": row}, (ti, row), {ti})
        pos = row + 1 if oper["position"] == "after" else row
        cells = list(oper["cells"])
        if len(cells) > len(t.rows[0]):
            return NotFound(op, f"{len(cells)} cells for a {len(t.rows[0])}-column table")
        return Exact(op, {"verb": "insert-row", "table": t.loc, "position": pos, "cells": cells}, (ti, pos - 0.5), {ti})

    if typ == "ReplaceText":
        if sel.get("table"):
            r = _cell_target(op, idx, lo, hi)
            if not isinstance(r, tuple):
                return r
            ti, t, row = r
            ts = sel["table"]
            cols = _col(t, ts["col_header"]) if ts.get("col_header") else []
            if len(cols) != 1:
                return NotFound(op, f"column {ts.get('col_header')!r} not unique in {t.loc}")
            cell = t.rows[row][cols[0]]
            if ts.get("nested"):
                nt = ts["nested"]
                cands = []
                for inner in cell.tables:
                    for rr in _row(inner, nt["row_key"]):
                        for cc in _col(inner, nt["col_header"]):
                            cands.append(inner.rows[rr][cc])
                if len(cands) != 1:
                    return (NotFound(op, f"nested row/col {nt} not found in {cell.loc}") if not cands else
                            Ambiguous(op, f"nested row/col {nt} matches {len(cands)} cells", [c.loc for c in cands]))
                cell = cands[0]
            paras = cell.paras
            top = ti
        else:
            paras = [b for b in idx.blocks[lo:hi] if isinstance(b, Para) and not idx.is_heading(b)]
            if sel.get("kind") == "HEADING":
                paras = [idx.blocks[hi_idx]]
            top = None
        hits = _quote_hits(paras, sel.get("quote", ""), sel.get("prefix", ""), sel.get("suffix", ""))
        if len(hits) != 1:
            return (NotFound(op, f"quote {sel.get('quote')!r} with prefix/suffix not found in scope") if not hits else
                    Ambiguous(op, f"quote matches {len(hits)} places", [f"{p.loc}:{s}-{e}" for p, s, e in hits]))
        p, s, e = hits[0]
        return Exact(op, {"verb": "replace", "at": f"{p.loc}:{s}-{e}", "new": oper["new_text"],
                          "old": p.text[s:e], "para": p.loc},
                     (p.top, p.loc, s), {p.top})

    if typ == "InsertNode":
        position = oper["position"]
        if position == "after_section":
            if hi_idx < 0:
                return NotFound(op, "after_section needs a heading_path")
            anchor_i = hi - 1
        elif position in ("after", "before"):
            anchor_i = hi_idx if hi_idx >= 0 else None
            if anchor_i is None:
                return NotFound(op, "insert anchor needs a heading_path")
        else:
            return NotFound(op, f"InsertNode position {position!r} not supported")
        anchor = idx.blocks[anchor_i]
        return Exact(op, {"verb": "insert", "side": "before" if position == "before" else "after",
                          "anchor": anchor.loc, "content": oper["content"]},
                     (anchor_i + (0.25 if position != "before" else -0.25),), {anchor_i})

    if typ == "DeleteNode":
        if oper.get("scope", "section") != "section" or hi_idx < 0:
            return NotFound(op, "only DeleteNode(scope=section) with a heading_path is supported")
        blocks = idx.blocks[hi_idx:hi]
        return Exact(op, {"verb": "delete-section", "blocks": [b.loc for b in blocks],
                          "heading": idx.blocks[hi_idx].text},
                     (hi_idx,), set(range(hi_idx, hi)))

    return NotFound(op, f"operation {typ} not supported")


def resolve_all(changeset: dict, idx: DocIndex) -> list[Exact]:
    """All-or-nothing (D8). Raises Blocked with every problem if any op fails or two ops overlap."""
    res = [resolve(op, idx) for op in changeset["ops"]]
    problems = [f"{r.op['op_id']}: {type(r).__name__}: {r.why}" + (f" {r.candidates}" if isinstance(r, Ambiguous) else "")
                for r in res if not isinstance(r, Exact)]
    ex = [r for r in res if isinstance(r, Exact)]
    # overlap: two ops on the same top-level block are allowed only if both are row ops on different rows,
    # or text spans in different paragraphs / disjoint ranges.
    for a_i, a in enumerate(ex):
        for b in ex[a_i + 1:]:
            common = a.touched & b.touched
            if not common:
                continue
            va, vb = a.action["verb"], b.action["verb"]
            if va in ("insert-row", "delete-row") and vb in ("insert-row", "delete-row"):
                if not (va == vb == "delete-row" and a.action["row"] == b.action["row"]):
                    continue
            if va == vb == "replace" and (a.action["para"] != b.action["para"] or _disjoint(a.action["at"], b.action["at"])):
                continue
            if "insert" in (va, vb) and "delete-section" not in (va, vb):
                continue
            problems.append(f"overlap: {a.op['op_id']} and {b.op['op_id']} both touch block(s) {sorted(common)}")
    if problems:
        raise Blocked(problems)
    return ex


def _disjoint(x: str, y: str) -> bool:
    sx, ex_ = map(int, x.rsplit(":", 1)[1].split("-"))
    sy, ey = map(int, y.rsplit(":", 1)[1].split("-"))
    return ex_ <= sy or ey <= sx
