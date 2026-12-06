"""ingest: build a DocIndex (accepted view) over a Package's document.xml. Read-only.

Accepted view = what the document says if every tracked revision were accepted. Index nodes keep references
to the live lxml elements so `apply` can act on resolved targets without re-searching.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .numbering import Numbering, Styles
from .ooxml import W14, Package, TextMap, local, q, text_map

CAPTION_PREFIX = re.compile(r"^\s*(Table|Figure)\s+[\w.\-]+\s*[:.\-–]\s*")
FIELD_REF = re.compile(r"^\s*(REF|PAGEREF)\s+(\S+)(.*)$", re.S)


@dataclass(eq=False)
class Node:
    id: str
    kind: str                       # HEADING | PARAGRAPH | CAPTION | TOC
    el: object
    heading_path: tuple[str, ...]
    tmap: TextMap
    level: int | None = None        # heading level (1-based)
    label: str | None = None        # list label as displayed ("4.3", "Appendix A")
    cell: "Cell | None" = None

    @property
    def text(self) -> str:
        return self.tmap.text


@dataclass(eq=False)
class Cell:
    el: object
    row: "Row"
    col_header: str
    paras: list[Node] = field(default_factory=list)
    tables: list["Table"] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.paras)


@dataclass(eq=False)
class Row:
    el: object
    table: "Table"
    key: str = ""
    cells: list[Cell] = field(default_factory=list)


@dataclass(eq=False)
class Table:
    el: object
    caption: str | None
    heading_path: tuple[str, ...]
    parent_cell: Cell | None
    header: list[str] = field(default_factory=list)
    rows: list[Row] = field(default_factory=list)       # data rows (header excluded)


@dataclass(eq=False)
class FieldRef:
    node: Node
    kind: str            # REF | PAGEREF
    target: str
    switches: str
    field: object        # ooxml.Field or fldSimple element


@dataclass
class DocIndex:
    nodes: list[Node]
    tables: list[Table]
    bookmarks: dict[str, Node]
    refs: list[FieldRef]
    styles: Styles
    numbering: Numbering
    by_el: dict = field(default_factory=dict)

    @property
    def headings(self) -> list[Node]:
        return [n for n in self.nodes if n.kind == "HEADING"]


def row_deleted(tr) -> bool:
    return tr.find(f"{q('trPr')}/{q('del')}") is not None


def mark_deleted(p) -> bool:
    return p.find(f"{q('pPr')}/{q('rPr')}/{q('del')}") is not None


def visible(p) -> bool:
    """False if p disappears on accept-all (deleted mark + no surviving text, or inside a deleted row)."""
    a = p.getparent()
    while a is not None:
        if local(a) == "tr" and row_deleted(a):
            return False
        a = a.getparent()
    return not (mark_deleted(p) and text_map(p).text == "")


def node_id(el) -> str:
    pid = el.get(f"{{{W14}}}paraId")
    return pid if pid else el.getroottree().getpath(el)


def index(pkg: Package) -> DocIndex:
    styles = Styles(pkg.xml("word/styles.xml"))
    numbering = Numbering(pkg.xml("word/numbering.xml"), styles) if "word/numbering.xml" in pkg.raw else None
    body = pkg.doc.find(q("body"))
    labels = numbering.labels(body.iter(q("p")), visible) if numbering else {}
    nodes, tables, bookmarks, refs = [], [], {}, []
    path: list[tuple[int, str]] = []

    def kind_of(p, in_table: bool) -> tuple[str, int | None]:
        sid = styles.para_style(p) or ""
        name = (styles.by_id.get(sid).find(q("name")).get(q("val")) if sid in styles.by_id else "").lower()
        if name.startswith("toc "):
            return "TOC", None
        if name == "caption":
            return "CAPTION", None
        ol = None if in_table else styles.outline_level(p)
        return ("HEADING", ol + 1) if ol is not None else ("PARAGRAPH", None)

    def add_para(p, in_table: bool, cell: Cell | None) -> Node | None:
        if not visible(p):
            return None
        kind, level = kind_of(p, in_table)
        tm = text_map(p)
        if kind == "HEADING":
            while path and path[-1][0] >= level:
                path.pop()
            path.append((level, tm.text.strip()))
        n = Node(node_id(p), kind, p, tuple(t for _, t in path), tm, level, labels.get(p), cell)
        nodes.append(n)
        for b in p.iter(q("bookmarkStart")):
            bookmarks.setdefault(b.get(q("name")), n)
        for f in tm.fields:
            m = FIELD_REF.match(f.instr)
            if m:
                refs.append(FieldRef(n, m.group(1), m.group(2), m.group(3), f))
        for fs in p.iter(q("fldSimple")):
            m = FIELD_REF.match(fs.get(q("instr")) or "")
            if m:
                refs.append(FieldRef(n, m.group(1), m.group(2), m.group(3), fs))
        return n

    def add_table(tbl, caption: str | None, parent_cell: Cell | None) -> Table:
        t = Table(tbl, caption, tuple(x for _, x in path), parent_cell)
        trs = [tr for tr in tbl.findall(q("tr")) if not row_deleted(tr)]
        for i, tr in enumerate(trs):
            row = Row(tr, t)
            for ci, tc in enumerate(tr.findall(q("tc"))):
                cell = Cell(tc, row, t.header[ci] if i and ci < len(t.header) else "")
                for child in tc:
                    if local(child) == "p":
                        n = add_para(child, True, cell)
                        if n is not None:
                            cell.paras.append(n)
                    elif local(child) == "tbl":
                        cell.tables.append(add_table(child, None, cell))
                row.cells.append(cell)
            if i == 0:
                t.header = [c.text.strip() for c in row.cells]
            else:
                row.key = row.cells[0].text.strip() if row.cells else ""
                t.rows.append(row)
        return t

    def walk(container):
        # A caption belongs to the table it touches: directly above (Word's default) or directly below.
        # One that touches two tables can't be attributed, so neither gets it and the resolver says NotFound.
        prev_table, prev_was_caption, last_caption, claimed = None, False, None, {}
        for child in container:
            tag = local(child)
            if tag == "p":
                n = add_para(child, False, None)
                if n is not None and n.text.strip():
                    is_cap = n.kind == "CAPTION"
                    last_caption = CAPTION_PREFIX.sub("", n.text).strip() if is_cap else None
                    if is_cap and prev_table is not None and prev_table.caption is None:
                        claimed[id(prev_table)] = prev_table.caption = last_caption   # caption below
                    prev_table = None
            elif tag == "tbl":
                above = last_caption
                if above is not None and above in claimed.values():
                    t_prev = next(t for t in tables if claimed.get(id(t)) == above)
                    t_prev.caption = above = None      # touches two tables: ambiguous
                t = add_table(child, above, None)
                tables.append(t)
                prev_table, last_caption = t, None
            elif tag == "sdt":
                content = child.find(q("sdtContent"))
                if content is not None:
                    walk(content)

    walk(body)
    idx = DocIndex(nodes, tables, bookmarks, refs, styles, numbering)
    idx.by_el = {n.el: n for n in nodes}
    return idx


def all_tables(idx: DocIndex):
    stack = list(idx.tables)
    while stack:
        t = stack.pop(0)
        yield t
        for r in t.rows:
            for c in r.cells:
                stack.extend(c.tables)
