"""C3 spike: spec-amendment engine on Aspose.Words for Python via .NET.

resolve (semantic selectors -> Aspose nodes) -> apply (tracked revisions via Aspose's own change tracking)
-> impact (old->new list labels -> derived literal-xref ReplaceText ops) -> verify -> finalize (accept-all,
update fields + TOC, save DOCX + PDF).
"""
from __future__ import annotations

import datetime
import difflib
import re
from dataclasses import dataclass, field

import aspose.words as aw

NT = aw.NodeType
FT = aw.fields.FieldType
AUTHOR = "Spec Engine"
DATE = datetime.datetime(2026, 12, 6)
BODY_LEVEL = 9                                     # OutlineLevel.BODY_TEXT
CAPTION_RE = re.compile(r"^(?:Table|Figure)\s+\S+\s*[:.\-–]\s*", re.I)
XREF_RE = re.compile(r"\b(?:Sections?|section|sections)\s+(\d+(?:\.\d+)*)\b|\b(Appendix\s+[A-Z])\b")


class Blocked(Exception):
    pass


def norm(s: str) -> str:
    return " ".join(s.split()).casefold()


# ---------------------------------------------------------------- text model

def visible(par):
    """Visible text of a paragraph (runs + field results, no field codes) and its run segments."""
    text, segs, stack = [], [], []
    pos = 0
    for n in par.get_child_nodes(NT.ANY, False):
        t = n.node_type
        if t == NT.FIELD_START:
            stack.append("code")
        elif t == NT.FIELD_SEPARATOR and stack:
            stack[-1] = "result"
        elif t == NT.FIELD_END and stack:
            stack.pop()
        elif t == NT.RUN and "code" not in stack:
            s = n.as_run().text
            segs.append((pos, pos + len(s), n, bool(stack)))
            text.append(s)
            pos += len(s)
    return "".join(text), segs


def ptext(par) -> str:
    return visible(par)[0]


def cell_text(cell) -> str:
    return " ".join(ptext(p.as_paragraph()).strip() for p in cell.get_child_nodes(NT.PARAGRAPH, False)).strip()


# ---------------------------------------------------------------- index

@dataclass
class Heading:
    pos: int            # index into Index.body
    level: int
    text: str
    label: str
    path: tuple
    node: object


class Index:
    def __init__(self, doc):
        self.doc = doc
        doc.update_list_labels()
        self.body = []
        for sec in doc.sections:
            self.body.extend(sec.as_section().body.get_child_nodes(NT.ANY, False))
        self.headings, stack = [], []
        for i, n in enumerate(self.body):
            if n.node_type != NT.PARAGRAPH:
                continue
            p = n.as_paragraph()
            lvl = p.paragraph_format.outline_level
            if lvl == BODY_LEVEL or not ptext(p).strip():
                continue
            while stack and stack[-1].level >= lvl:
                stack.pop()
            label = p.list_label.label_string if p.is_list_item else ""
            h = Heading(i, lvl, ptext(p).strip(), label, tuple(x.text for x in stack) + (ptext(p).strip(),), p)
            stack.append(h)
            self.headings.append(h)

    def sections(self, path):
        want = tuple(norm(x) for x in path)
        return [h for h in self.headings if tuple(norm(x) for x in h.path[-len(want):]) == want]

    def scope(self, h):
        end = next((g.pos for g in self.headings if g.pos > h.pos and g.level <= h.level), len(self.body))
        return range(h.pos, end)

    def path_at(self, i):
        hs = [h for h in self.headings if h.pos <= i]
        return hs[-1].path if hs else ()

    def top_index(self, node):
        """Index in self.body of the top-level block that contains node."""
        top = node
        while top.parent_node is not None and top.parent_node.node_type != NT.BODY:
            top = top.parent_node
        cid = top.custom_node_id
        return next(i for i, n in enumerate(self.body) if n.custom_node_id == cid)


def assign_ids(doc):
    for i, n in enumerate(doc.get_child_nodes(NT.ANY, True)):
        n.custom_node_id = i + 1


# ---------------------------------------------------------------- resolution

@dataclass
class Res:
    op: dict
    status: str                      # Exact | Ambiguous | NotFound
    detail: str = ""
    kind: str = ""                   # span | after | nodes | row
    target: object = None
    extra: dict = field(default_factory=dict)


def _one(op, cands, what):
    if not cands:
        return None, Res(op, "NotFound", f"no {what}")
    if len(cands) > 1:
        return None, Res(op, "Ambiguous", f"{len(cands)} candidates for {what}")
    return cands[0], None


def _find_table(idx, h, caption):
    out = []
    for i in idx.scope(h):
        n = idx.body[i]
        if n.node_type != NT.PARAGRAPH or i + 1 >= len(idx.body):
            continue
        cap = CAPTION_RE.sub("", ptext(n.as_paragraph()).strip())
        if norm(cap) == norm(caption) and idx.body[i + 1].node_type == NT.TABLE:
            out.append(idx.body[i + 1].as_table())
    return out


def _rows(tbl, key):
    return [r.as_row() for k, r in enumerate(tbl.rows) if k > 0 and norm(cell_text(r.as_row().first_cell)) == norm(key)]


def _col(tbl, header):
    hdr = tbl.first_row
    return [k for k, c in enumerate(hdr.cells) if norm(cell_text(c.as_cell())) == norm(header)]


def _cell(op, tbl, row_key, col_header, what):
    row, err = _one(op, _rows(tbl, row_key), f"row '{row_key}' in {what}")
    if err:
        return None, err
    col, err = _one(op, _col(tbl, col_header), f"column '{col_header}' in {what}")
    if err:
        return None, err
    return row.cells[col].as_cell(), None


def _quote_spans(pars, quote, prefix, suffix):
    hits = []
    needle = prefix + quote + suffix
    for p in pars:
        t = ptext(p)
        start = t.find(needle)
        while start != -1:
            s = start + len(prefix)
            hits.append((p, s, s + len(quote)))
            start = t.find(needle, start + 1)
    return hits


def resolve(op, idx) -> Res:
    sel, oper = op["selector"], op["operation"]
    secs = idx.sections(sel["heading_path"])
    h, err = _one(op, secs, f"section {' > '.join(sel['heading_path'])}")
    if err:
        return err
    typ, tsel = oper["type"], sel.get("table")
    if typ == "InsertNode" and sel["kind"] == "HEADING":
        if oper["position"] != "after_section":
            return Res(op, "NotFound", f"unsupported position {oper['position']}")
        return Res(op, "Exact", kind="after", target=idx.scope(h)[-1], extra={"heading": h})
    if typ == "DeleteNode" and sel["kind"] == "HEADING" and oper.get("scope") == "section":
        return Res(op, "Exact", kind="nodes", target=list(idx.scope(h)))
    if tsel:
        tbl, err = _one(op, _find_table(idx, h, tsel["caption"]), f"table captioned '{tsel['caption']}'")
        if err:
            return err
        if typ in ("InsertRow", "DeleteRow"):
            row, err = _one(op, _rows(tbl, tsel["row_key"]), f"row '{tsel['row_key']}'")
            if err:
                return err
            return Res(op, "Exact", kind="row", target=row)
        cell, err = _cell(op, tbl, tsel["row_key"], tsel["col_header"], f"'{tsel['caption']}'")
        if err:
            return err
        if tsel.get("nested"):
            nest = tsel["nested"]
            cands = []
            for t in cell.get_child_nodes(NT.TABLE, False):
                c, e = _cell(op, t.as_table(), nest["row_key"], nest["col_header"], "nested table")
                if c is not None:
                    cands.append(c)
            cell, err = _one(op, cands, f"nested cell '{nest['row_key']}'/'{nest['col_header']}'")
            if err:
                return err
        pars = [p.as_paragraph() for p in cell.get_child_nodes(NT.PARAGRAPH, False)]
    else:
        pars = [idx.body[i].as_paragraph() for i in idx.scope(h) if idx.body[i].node_type == NT.PARAGRAPH]
    if typ != "ReplaceText":
        return Res(op, "NotFound", f"unsupported op {typ} on {sel['kind']}")
    hit, err = _one(op, _quote_spans(pars, sel["quote"], sel["prefix"], sel["suffix"]), f"quote {sel['quote']!r} with context")
    if err:
        return err
    return Res(op, "Exact", kind="span", target=hit)


def touched_ids(r: Res, idx) -> set:
    if r.kind == "span":
        return {r.target[0].custom_node_id}
    if r.kind == "nodes":
        out = set()
        for i in r.target:
            n = idx.body[i]
            out.add(n.custom_node_id)
            if n.is_composite:
                out |= {c.custom_node_id for c in n.as_composite_node().get_child_nodes(NT.ANY, True)}
        return out
    if r.kind == "row":
        return {r.target.custom_node_id} | {c.custom_node_id for c in r.target.get_child_nodes(NT.ANY, True)}
    return set()


def resolve_all(ops, idx):
    res = [resolve(op, idx) for op in ops]
    bad = [r for r in res if r.status != "Exact"]
    if bad:
        raise Blocked("resolve: " + "; ".join(f"{r.op['op_id']}: {r.status} ({r.detail})" for r in bad))
    seen = {}
    for r in res:                                     # overlap check (invariant 4)
        ids = touched_ids(r, idx)
        for other, oids in seen.items():
            if ids & oids:
                raise Blocked(f"resolve: {r.op['op_id']} overlaps {other}")
        seen[r.op["op_id"]] = ids
    return res


# ---------------------------------------------------------------- apply

def _split_at(par, off):
    for s, e, node, _ in visible(par)[1]:
        if s < off < e:
            run = node.as_run()
            tail = run.clone(True).as_run()
            tail.text = run.text[off - s:]
            run.text = run.text[:off - s]
            run.parent_node.insert_after(tail, run)
            return


def _walk(par):
    """Inline children of par as (node, visible_start, visible_len)."""
    out, pos, stack = [], 0, []
    for k in par.get_child_nodes(NT.ANY, False):
        t, n = k.node_type, 0
        if t == NT.FIELD_START:
            stack.append("code")
        elif t == NT.FIELD_SEPARATOR and stack:
            stack[-1] = "result"
        elif t == NT.FIELD_END and stack:
            stack.pop()
        elif t == NT.RUN and "code" not in stack:
            n = len(k.as_run().text)
        out.append((k, pos, n))
        pos += n
    return out


def _span_nodes(par, s, e):
    """Inline nodes covering visible [s,e), widened over invisible field parts so whole fields are taken;
    refuses to cut a field in half. Returns (nodes, formatting template run)."""
    w = _walk(par)
    i0 = next(i for i, (_, pos, n) in enumerate(w) if n and pos == s)
    i1 = max(i for i, (_, pos, n) in enumerate(w) if n and pos + n == e)
    fs = lambda k: 1 if k.node_type == NT.FIELD_START else -1 if k.node_type == NT.FIELD_END else 0
    depth = lambda: sum(fs(k) for k, _, _ in w[i0:i1 + 1])
    while depth() < 0 and i0 > 0 and w[i0 - 1][2] == 0:
        i0 -= 1
    while depth() > 0 and i1 + 1 < len(w) and w[i1 + 1][2] == 0:
        i1 += 1
    if depth() != 0:
        raise Blocked("apply: quote cuts through a field; refusing a partial field edit")
    keep = (NT.RUN, NT.FIELD_START, NT.FIELD_SEPARATOR, NT.FIELD_END)
    return [k for k, _, _ in w[i0:i1 + 1] if k.node_type in keep], next(k.as_run() for k, _, n in w[i0:i1 + 1] if n)


def _template_run(par):
    runs = [r.as_run() for r in par.get_child_nodes(NT.RUN, False)]
    return runs[0] if runs else None


def _new_para(doc, template, text):
    p = template.clone(False).as_paragraph()
    p.custom_node_id = 0                              # clones inherit the id; new nodes have none
    tr = _template_run(template)
    run = tr.clone(True).as_run() if tr is not None else aw.Run(doc)
    run.text = text
    p.append_child(run)
    return p


def _body_template(idx, h):
    for i in idx.scope(h):
        n = idx.body[i]
        if n.node_type == NT.PARAGRAPH:
            p = n.as_paragraph()
            if p.paragraph_format.outline_level == BODY_LEVEL and not p.is_list_item \
                    and not CAPTION_RE.match(ptext(p)) and ptext(p).strip():
                return p
    raise Blocked("apply: no body paragraph to copy formatting from")


def _heading_template(idx, level0):
    for h in idx.headings:
        if h.level == level0 and h.node.paragraph_format.style.name.lower().startswith("heading"):
            return h.node
    raise Blocked(f"apply: no heading of level {level0 + 1} to copy formatting from")


def _new_row(doc, template, cells):
    if template.cells.count != len(cells):
        raise Blocked(f"apply: row has {template.cells.count} cells, op gives {len(cells)}")
    row = template.clone(True).as_row()
    row.custom_node_id = 0
    for n in row.get_child_nodes(NT.ANY, True):
        n.custom_node_id = 0
    for cell, text in zip(row.cells, cells):
        cell = cell.as_cell()
        for t in list(cell.get_child_nodes(NT.TABLE, False)):
            t.remove()
        pars = list(cell.get_child_nodes(NT.PARAGRAPH, False))
        for p in pars[1:]:
            p.remove()
        p = pars[0].as_paragraph()
        tr = _template_run(p)
        run = tr.clone(True).as_run() if tr is not None else aw.Run(doc)
        p.remove_all_children()
        run.text = text
        p.append_child(run)
    return row


def apply(doc, idx, resolved):
    """Mutate doc (built from idx) as tracked revisions. Preparation (run splits, building new nodes)
    happens with tracking off, so that only the real edit is recorded."""
    spans = [r for r in resolved if r.kind == "span"]
    for r in spans:
        p, s, e = r.target
        _split_at(p, s)
        _split_at(p, e)
    plan = []
    for r in resolved:
        o = r.op["operation"]
        if r.kind == "span":
            p, s, e = r.target
            if e == s:
                raise Blocked(f"apply: {r.op['op_id']} empty quote (pure insertion) not supported")
            nodes, tmpl = _span_nodes(p, s, e)
            new = None
            if o["new_text"]:
                new = tmpl.clone(True).as_run()
                new.text = o["new_text"]
            plan.append(("span", nodes, new))
        elif r.kind == "after":
            h = r.extra["heading"]
            blocks = []
            for b in o["content"]:
                if b["kind"] == "HEADING":
                    blocks.append(_new_para(doc, _heading_template(idx, b["level"] - 1), b["text"]))
                else:
                    blocks.append(_new_para(doc, _body_template(idx, h), b["text"]))
            plan.append(("after", idx.body[r.target], blocks))
        elif r.kind == "nodes":
            plan.append(("delete", [idx.body[i] for i in r.target], None))
        elif r.kind == "row" and o["type"] == "DeleteRow":
            plan.append(("delete", [r.target], None))
        elif r.kind == "row":
            plan.append(("row", r.target, (_new_row(doc, r.target, o["cells"]), o["position"])))
    doc.start_track_revisions(AUTHOR, DATE)
    try:
        for kind, a, b in plan:
            if kind == "span":
                if b is not None:
                    a[-1].parent_node.insert_after(b, a[-1])
                for n in a:
                    n.remove()
            elif kind == "after":
                anchor = a
                for blk in b:
                    anchor.parent_node.insert_after(blk, anchor)
                    anchor = blk
            elif kind == "delete":
                for n in a:
                    n.remove()
            elif kind == "row":
                row, pos = b
                tbl = a.parent_table
                (tbl.insert_after if pos == "after" else tbl.insert_before)(row, a)
    finally:
        doc.stop_track_revisions()


# ---------------------------------------------------------------- impact (D7)

def label_map(doc_before, doc_after):
    """old label -> new label (None if the heading was deleted), keyed through custom_node_id."""
    before = {h.node.custom_node_id: h.label for h in Index(doc_before).headings if h.label}
    acc = doc_after.clone().as_document()
    acc.accept_all_revisions()
    after = {h.node.custom_node_id: h.label for h in Index(acc).headings if h.label and h.node.custom_node_id}
    return {old: after.get(cid) for cid, old in before.items()}


def _key(m):
    return m.group(1) or m.group(2)


def selector_for(idx, par, quote, s, e, text):
    i = idx.top_index(par)
    sel = {"heading_path": list(idx.path_at(i)), "kind": "PARAGRAPH", "quote": quote,
           "prefix": text[max(0, s - 30):s], "suffix": text[e:e + 30], "table": None}
    if par.is_in_cell:
        cell = par.parent_node.as_cell()
        tbl = cell.parent_row.parent_table
        nested = None
        if tbl.parent_node.node_type == NT.CELL:
            nested = {"row_key": cell_text(cell.parent_row.first_cell),
                      "col_header": cell_text(tbl.first_row.cells[cell.parent_row.index_of(cell)].as_cell())}
            cell = tbl.parent_node.as_cell()
            tbl = cell.parent_row.parent_table
        cap_i = idx.top_index(tbl) - 1
        caption = CAPTION_RE.sub("", ptext(idx.body[cap_i].as_paragraph()).strip()) if cap_i >= 0 and idx.body[cap_i].node_type == NT.PARAGRAPH else ""
        sel.update(kind="CELL", table={"caption": caption, "row_key": cell_text(cell.parent_row.first_cell),
                                       "col_header": cell_text(tbl.first_row.cells[cell.parent_row.index_of(cell)].as_cell()),
                                       "nested": nested})
    return sel


def derive_xref_ops(idx, labels, primary):
    """Scan literal 'Section N.N' / 'Appendix X' text (not field results) and propose ReplaceText ops."""
    skip = set()
    for r in primary:
        skip |= touched_ids(r, idx)
    ops, flags = [], []
    for p in idx.doc.get_child_nodes(NT.PARAGRAPH, True):
        p = p.as_paragraph()
        if p.custom_node_id in skip or p.get_ancestor(NT.BODY) is None:
            continue
        text, segs = visible(p)
        for m in XREF_RE.finditer(text):
            key = _key(m)
            s, e = m.span(1) if m.group(1) else m.span(2)
            if any(fr and a < e and s < b for a, b, _, fr in segs):
                continue                                  # inside a REF field result: handled by update_fields
            if key not in labels or labels[key] == key:
                continue
            if labels[key] is None:
                flags.append(f"literal xref {m.group(0)!r} in {' > '.join(idx.path_at(idx.top_index(p)))} points at a DELETED heading: SME must rewrite")
                continue
            ops.append({"op_id": f"xref-{len(ops) + 1}", "source_span": f"derived: {key} -> {labels[key]}",
                        "selector": selector_for(idx, p, key, s, e, text),
                        "operation": {"type": "ReplaceText", "new_text": labels[key]}})
    return ops, flags


# ---------------------------------------------------------------- verify / finalize

def block_texts(doc):
    out = []
    for p in doc.first_section.body.get_child_nodes(NT.PARAGRAPH, True):
        t = ptext(p.as_paragraph()).strip()
        if t and p.get_ancestor(NT.BODY) is not None:
            out.append(t)
    return out


def dangling_refs(doc):
    marks = {b.name for b in doc.range.bookmarks}
    out = []
    for f in doc.range.fields:
        if f.type in (FT.FIELD_REF, FT.FIELD_PAGE_REF):
            name = f.get_field_code().split()[1]
            if name not in marks:
                out.append(f.get_field_code().strip())
    return out


def verify(base_doc, tracked, resolved, idx):
    rep = {}
    authors = {r.author for r in tracked.revisions}
    rep["revision_authors"] = sorted(authors)
    rej = tracked.clone().as_document()
    rej.revisions.reject_all()
    d = [l for l in difflib.unified_diff(block_texts(base_doc), block_texts(rej), lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("---", "+++")]
    rep["I2_reject_all_equals_base"] = not d
    rep["I2_diff"] = d[:10]
    acc = tracked.clone().as_document()
    acc.accept_all_revisions()
    touched = set()
    for r in resolved:
        touched |= touched_ids(r, idx)
    base_p = {p.custom_node_id: ptext(p.as_paragraph()) for p in base_doc.get_child_nodes(NT.PARAGRAPH, True)}
    acc_p = {p.custom_node_id: ptext(p.as_paragraph()) for p in acc.get_child_nodes(NT.PARAGRAPH, True)}
    changed = [cid for cid, t in base_p.items() if acc_p.get(cid) != t and cid not in touched]
    rep["I3_untouched_paragraphs_changed"] = [base_p[c][:60] for c in changed]
    acc.update_fields()                               # regenerates the TOC, so its stale PAGEREFs go away
    new_dangling = sorted(set(dangling_refs(acc)) - set(dangling_refs(base_doc)))
    rep["I7_new_dangling_refs"] = new_dangling
    ok = authors <= {AUTHOR} and not d and not changed and not new_dangling
    return ok, rep


def finalize(tracked, base_doc, docx_out, pdf_out):
    clean = tracked.clone().as_document()
    clean.accept_all_revisions()
    clean.update_list_labels()
    # default False makes REF \w results start with U+200E (LRM); True gives Word's plain "4.2" (observed, 26.11)
    clean.field_options.is_bidi_text_supported_on_update = True
    clean.update_fields()
    pre = sorted(set(dangling_refs(clean)) - set(dangling_refs(base_doc)))
    if pre:
        raise Blocked(f"finalize: REF field(s) point at deleted bookmark(s): {pre}")
    clean.update_page_layout()
    clean.update_fields()                              # PAGEREF in the TOC needs the layout
    probs = []
    if clean.has_revisions:
        probs.append(f"{clean.revisions.count} revisions left")
    if "Error! Reference source not found" in clean.range.text and "Error! Reference source not found" not in base_doc.range.text:
        probs.append("REF field renders 'Error! Reference source not found.'")
    if probs:
        raise Blocked("finalize: " + "; ".join(probs))
    clean.save(docx_out)
    clean.save(pdf_out, aw.SaveFormat.PDF)
    return clean


# ---------------------------------------------------------------- pipeline

def amend(base_path, cs, tracked_out, clean_out, pdf_out, log, drop_ops=()):
    ops = [o for o in cs["ops"] if o["op_id"] not in drop_ops]
    base = aw.Document(base_path)
    assign_ids(base)
    # pass A: primary ops only, to learn the new numbering
    doc_a = base.clone().as_document()
    idx_a = Index(doc_a)
    res_a = resolve_all(ops, idx_a)
    for r in res_a:
        log(f"resolve {r.op['op_id']}: {r.status} {r.kind}")
    apply(doc_a, idx_a, res_a)
    labels = label_map(base, doc_a)
    moved = {k: v for k, v in labels.items() if k != v}
    log(f"renumbering: {moved}")
    # pass B: primary + derived, resolved together against a fresh copy of the base
    doc_b = base.clone().as_document()
    idx_b = Index(doc_b)
    derived, flags = derive_xref_ops(idx_b, labels, resolve_all(ops, idx_b))
    for d in derived:
        s = d["selector"]
        log(f"derived {d['op_id']}: {s['prefix']!r}[{s['quote']}->{d['operation']['new_text']}]{s['suffix']!r} @ {' > '.join(s['heading_path'])}")
    for f in flags:
        log("IMPACT FLAG: " + f)
    res_b = resolve_all(ops + derived, idx_b)
    apply(doc_b, idx_b, res_b)
    ok, rep = verify(base, doc_b, res_b, idx_b)
    for k, v in rep.items():
        log(f"verify {k}: {v}")
    doc_b.save(tracked_out)
    if not ok:
        raise Blocked(f"verify failed: {rep}")
    finalize(doc_b, base, clean_out, pdf_out)
    log("finalize: OK")
