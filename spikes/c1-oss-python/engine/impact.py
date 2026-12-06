"""impact (D7): old->new heading numbers, and a derived ChangeSet of ReplaceText ops for literal xrefs
("see Section 4.3", "Appendix B" typed as text). Field xrefs are not touched here; finalize refreshes them.

Only original text is scanned: field results and text this CR inserted are skipped (new text is written
against the new numbering already).
"""
from __future__ import annotations

import re

from .ingest import DocIndex, Node

LITERAL = re.compile(r"\b(?:Sections?|section|§)\s+(\d+(?:\.\d+)*)\b|\b(Appendix|appendix)\s+([A-Z])\b")
CTX = 30


def renumbering(base_idx: DocIndex, cand_idx: DocIndex) -> dict[str, str | None]:
    """old label -> new label (None = heading deleted). Identity of a heading = its NodeId (w14:paraId)."""
    new = {h.id: h.label for h in cand_idx.headings if h.label}
    return {h.label: new.get(h.id) for h in base_idx.headings if h.label}


def _table_selector(n: Node) -> dict | None:
    cell = n.cell
    inner = cell.row.table
    if inner.parent_cell is None:
        return {"caption": inner.caption, "row_key": cell.row.key, "col_header": cell.col_header, "nested": None} \
            if inner.caption else None
    outer_cell = inner.parent_cell
    outer = outer_cell.row.table
    if not outer.caption:
        return None
    return {"caption": outer.caption, "row_key": outer_cell.row.key, "col_header": outer_cell.col_header,
            "nested": {"row_key": cell.row.key, "col_header": cell.col_header}}


def _original(n: Node, s: int, e: int) -> bool:
    return all(seg.field is None and not seg.inserted for seg in n.tmap.segs if seg.start < e and s < seg.end)


def derive_xref_ops(base_idx: DocIndex, cand_idx: DocIndex, request_id: str) -> tuple[dict, list[str]]:
    mapping = renumbering(base_idx, cand_idx)
    ops, warnings = [], []
    for n in cand_idx.nodes:
        if n.kind not in ("PARAGRAPH", "CAPTION"):
            continue
        for m in LITERAL.finditer(n.text):
            if m.group(1):
                old, (s, e) = m.group(1), m.span(1)
            else:
                old, (s, e) = f"Appendix {m.group(3)}", m.span(3)
            if not _original(n, m.start(), m.end()) or old not in mapping:
                continue
            new = mapping[old]
            where = f"{n.id} {n.text[max(0, m.start() - 20):m.end() + 10]!r}"
            if new is None:
                warnings.append(f"literal xref to deleted heading {old!r} at {where}: SME must rewrite")
                continue
            if new == old:
                continue
            new_num = new.split()[-1] if m.group(3) else new
            table = _table_selector(n) if n.cell else None
            if n.cell and table is None:
                warnings.append(f"literal xref {old}->{new} at {where}: cell has no captioned table, cannot select")
                continue
            ops.append({
                "op_id": f"{request_id}-xref-{len(ops) + 1}",
                "source_span": f"derived: heading {old} is now {new}",
                "selector": {"heading_path": list(n.heading_path), "kind": "CELL" if n.cell else "PARAGRAPH",
                             "quote": n.text[s:e], "prefix": n.text[max(0, s - CTX):s],
                             "suffix": n.text[e:e + CTX], "table": table},
                "operation": {"type": "ReplaceText", "new_text": new_num},
            })
    return {"request_id": f"{request_id}-xref", "base": "candidate", "notes": "derived by impact", "ops": ops}, warnings
