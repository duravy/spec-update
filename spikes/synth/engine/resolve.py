"""resolve: anchor ChangeSet ops (LLM output, untrusted data) to index nodes. Pure; no I/O, no fuzz.

Every op resolves to Exact or the whole set is Blocked (D8). Ambiguous/NotFound are reported, never guessed.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .ingest import Cell, DocIndex, Node, Row, Table, all_tables, visible
from .ooxml import local

OP_KINDS = {
    "ReplaceText": {"PARAGRAPH", "CELL", "HEADING"},
    "InsertNode": {"HEADING", "PARAGRAPH"},
    "DeleteNode": {"HEADING", "PARAGRAPH"},
    "InsertRow": {"ROW"},
    "DeleteRow": {"ROW"},
}


def _norm(s: str | None) -> str:
    return " ".join((s or "").split())


@dataclass(frozen=True)
class Blocked:
    reasons: tuple[str, ...]


@dataclass(eq=False)
class ResolvedOp:
    op: dict
    node: Node | None = None              # paragraph target (text ops, InsertNode anchor)
    span: tuple[int, int] | None = None
    row: Row | None = None
    section: tuple = ()                   # body elements removed by a section delete
    elements: frozenset = field(default_factory=frozenset)   # everything this op may touch (overlap check)


@dataclass(frozen=True)
class ResolvedChangeSet:
    request_id: str
    ops: tuple[ResolvedOp, ...]


class Unresolved(Exception):
    pass


def _one(cands: list, what: str):
    if not cands:
        raise Unresolved(f"NotFound: {what}")
    if len(cands) > 1:
        raise Unresolved(f"Ambiguous: {what} ({len(cands)} candidates)")
    return cands[0]


def _in_scope(path: tuple, sel_path: list) -> bool:
    return [_norm(x) for x in path[:len(sel_path)]] == [_norm(x) for x in sel_path]


def _spans(text: str, quote: str, prefix: str, suffix: str) -> list[tuple[int, int]]:
    if quote == "":
        return [(0, len(text))] if not prefix and not suffix else []
    out, i = [], text.find(quote)
    while i >= 0:
        if text[:i].endswith(prefix) and text[i + len(quote):].startswith(suffix):
            out.append((i, i + len(quote)))
        i = text.find(quote, i + 1)
    return out


def _table(idx: DocIndex, sel: dict) -> Table:
    tsel = sel["table"]
    cands = [t for t in all_tables(idx) if t.parent_cell is None and _norm(t.caption) == _norm(tsel["caption"])
             and _in_scope(t.heading_path, sel["heading_path"])]
    return _one(cands, f"table captioned {tsel['caption']!r} under {sel['heading_path']}")


def _row(t: Table, key: str) -> Row:
    return _one([r for r in t.rows if _norm(r.key) == _norm(key)], f"row {key!r} in table {t.caption or '(nested)'}")


def _cell(row: Row, col_header: str) -> Cell:
    return _one([c for c in row.cells if _norm(c.col_header) == _norm(col_header)],
                f"column {col_header!r} in row {row.key!r}")


def _target_cell(idx: DocIndex, sel: dict) -> Cell:
    tsel = sel["table"]
    cell = _cell(_row(_table(idx, sel), tsel["row_key"]), tsel["col_header"])
    nested = tsel.get("nested")
    if nested:
        inner = _one(cell.tables, f"nested table in cell {tsel['row_key']!r}/{tsel['col_header']!r}")
        cell = _cell(_row(inner, nested["row_key"]), nested["col_header"])
    return cell


def _text_target(idx: DocIndex, sel: dict) -> tuple[Node, tuple[int, int]]:
    if sel["kind"] == "CELL":
        paras = _target_cell(idx, sel).paras
    elif sel["kind"] == "HEADING":
        paras = [n for n in idx.headings if _in_scope(n.heading_path, sel["heading_path"])
                 and len(n.heading_path) == len(sel["heading_path"])]
    else:
        paras = [n for n in idx.nodes if n.kind == "PARAGRAPH" and n.cell is None
                 and _in_scope(n.heading_path, sel["heading_path"])]
    hits = [(n, s) for n in paras for s in _spans(n.text, sel["quote"], sel["prefix"], sel["suffix"])]
    return _one(hits, f"quote {sel['quote']!r} (prefix {sel['prefix']!r}, suffix {sel['suffix']!r}) "
                      f"in {sel['kind']} under {sel['heading_path']}")


def _heading(idx: DocIndex, sel: dict) -> Node:
    return _one([n for n in idx.headings if [_norm(x) for x in n.heading_path] == [_norm(x) for x in sel["heading_path"]]],
                f"heading {sel['heading_path']}")


def section_elements(heading: Node, styles) -> list:
    """The heading paragraph plus following body siblings up to the next heading of the same or higher level."""
    out, el = [heading.el], heading.el.getnext()
    while el is not None and local(el) != "sectPr":
        if local(el) == "p" and visible(el):
            ol = styles.outline_level(el)
            if ol is not None and ol + 1 <= heading.level:
                break
        out.append(el)
        el = el.getnext()
    return out


def _descendants(els) -> frozenset:
    return frozenset(x for e in els for x in e.iter())


TABLE_KINDS = {"CELL", "ROW"}


def _validate(op: dict) -> None:
    """The ChangeSet is untrusted LLM output: check its shape before any lookup touches it."""
    sel, opn = op.get("selector"), op.get("operation")
    if not isinstance(sel, dict) or not isinstance(opn, dict) or "type" not in opn:
        raise Unresolved("invalid op: needs selector and operation.type")
    if sel.get("kind") in TABLE_KINDS:
        t = sel.get("table")
        if not isinstance(t, dict) or not t.get("caption") or not t.get("row_key"):
            raise Unresolved(f"invalid selector: kind {sel.get('kind')} needs table.caption and table.row_key")
        n = t.get("nested")
        if n is not None and (not isinstance(n, dict) or not n.get("row_key") or not n.get("col_header")):
            raise Unresolved("invalid selector: table.nested needs row_key and col_header")
    for k in ("quote", "prefix", "suffix"):
        if not isinstance(sel.get(k, ""), str):
            raise Unresolved(f"invalid selector: {k} must be a string")


def resolve(op: dict, idx: DocIndex) -> ResolvedOp:
    _validate(op)
    sel, kind, typ = op["selector"], op["selector"]["kind"], op["operation"]["type"]
    if kind not in OP_KINDS.get(typ, set()):
        raise Unresolved(f"op type {typ} not valid for selector kind {kind}")
    if typ == "ReplaceText":
        node, span = _text_target(idx, sel)
        return ResolvedOp(op, node=node, span=span, elements=frozenset([node.el]))
    if typ in ("InsertRow", "DeleteRow"):
        tsel = sel["table"]
        row = _row(_table(idx, sel), tsel["row_key"])
        if typ == "InsertRow" and len(op["operation"]["cells"]) != len(row.cells):
            raise Unresolved(f"InsertRow has {len(op['operation']['cells'])} cells, table has {len(row.cells)}")
        return ResolvedOp(op, row=row, elements=_descendants([row.el]) if typ == "DeleteRow" else frozenset([row.el]))
    if kind == "HEADING":
        h = _heading(idx, sel)
        sec = tuple(section_elements(h, idx.styles))
        if typ == "DeleteNode":
            if op["operation"].get("scope", "section") != "section":
                raise Unresolved("DeleteNode on a HEADING needs scope 'section'")
            return ResolvedOp(op, node=h, section=sec, elements=_descendants(sec))
        return ResolvedOp(op, node=h, section=sec, elements=frozenset([sec[-1]]))
    node, span = _text_target(idx, sel)       # PARAGRAPH InsertNode/DeleteNode
    if typ == "DeleteNode" and span != (0, len(node.text)):
        raise Unresolved("DeleteNode on a PARAGRAPH must select the whole paragraph (quote '')")
    return ResolvedOp(op, node=node, section=(node.el,), elements=frozenset([node.el]))


def _overlaps(a: ResolvedOp, b: ResolvedOp) -> bool:
    if a.span and b.span and a.node is b.node:
        return a.span[0] < b.span[1] and b.span[0] < a.span[1]
    if a.span and b.span:
        return False
    return bool(a.elements & b.elements)


def resolve_all(changeset: dict, idx: DocIndex) -> ResolvedChangeSet | Blocked:
    resolved, reasons = [], []
    for op in changeset["ops"]:
        try:
            resolved.append(resolve(op, idx))
        except Unresolved as e:
            reasons.append(f"{op['op_id']}: {e}")
    for i, a in enumerate(resolved):
        for b in resolved[i + 1:]:
            if _overlaps(a, b):
                reasons.append(f"{a.op['op_id']} overlaps {b.op['op_id']}")
    if reasons:
        return Blocked(tuple(reasons))
    return ResolvedChangeSet(changeset["request_id"], tuple(resolved))
