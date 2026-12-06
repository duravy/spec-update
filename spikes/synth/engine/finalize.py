"""finalize (D6): accept-all, refresh REF / SEQ field results and the TOC entries, in lxml.

TOC page numbers need layout; `set_pagerefs` writes numbers measured elsewhere (see lo.py).
Blocks (raises Blocked) if any REF/PAGEREF points at a missing bookmark (I7).
"""
from __future__ import annotations

import copy
import hashlib
import re

from lxml import etree

from .ingest import DocIndex, FieldRef, index
from .ooxml import Field, Package, local, make_run, q, set_text, text_map
from .revisions import accept_all, count_revisions
from .verify import dangling_refs


class Blocked(Exception):
    pass


# ------------------------------------------------------------------ field results

def _result_runs(f) -> list:
    """w:r elements carrying the cached result of a complex field (between separate and end) or fldSimple."""
    if not isinstance(f, Field):   # fldSimple element
        return list(f.iter(q("r")))
    runs, sib, after_sep = [], f.begin.getnext(), False
    while sib is not None and sib is not f.end:
        if local(sib) == "r":
            fc = sib.find(q("fldChar"))
            if fc is not None and fc.get(q("fldCharType")) == "separate":
                after_sep = True
            elif after_sep:
                runs.append(sib)
        sib = sib.getnext()
    return runs


def set_field_result(f, value: str) -> bool:
    """Write value into the field's cached result. Returns True if the bytes changed."""
    runs = _result_runs(f)
    ts = [t for r in runs for t in r.iter(q("t"))]
    if not ts:
        return False
    if "".join(t.text or "" for t in ts) == value:
        return False
    set_text(ts[0], value)
    for t in ts[1:]:
        t.getparent().remove(t)
    return True


def _bookmark_text(idx: DocIndex, name: str) -> str:
    return idx.bookmarks[name].text


def update_refs(idx: DocIndex) -> list[str]:
    log = []
    for r in idx.refs:
        if r.kind != "REF":
            continue
        tgt = idx.bookmarks.get(r.target)
        if tgt is None:                    # already dangling in the base (verify allowed it): leave the cached result
            log.append(f"REF {r.target} left as is: bookmark missing in the base too")
            continue
        sw = r.switches
        if "\\w" in sw or "\\r" in sw or "\\n" in sw:
            value = tgt.label or ""
            if "\\n" in sw and value:
                value = re.split(r"[.\s]", value)[-1]
        else:
            value = _bookmark_text(idx, r.target)
        if set_field_result(r.field, value):
            log.append(f"REF {r.target} -> {value!r}")
    return log


def update_seq(root) -> list[str]:
    counters, log = {}, []
    fields = []
    for p in root.iter(q("p")):
        for fs in p.iter(q("fldSimple")):
            fields.append((fs, fs.get(q("instr")) or ""))
        for f in text_map(p).fields:
            fields.append((f, f.instr))
    for f, instr in fields:
        m = re.match(r"\s*SEQ\s+(\S+)(.*)", instr)
        if not m:
            continue
        ident, sw = m.group(1), m.group(2)
        if "\\c" not in sw:
            r = re.search(r"\\r\s*(\d+)", sw)
            counters[ident] = int(r.group(1)) if r else counters.get(ident, 0) + 1
        if "\\h" not in sw and set_field_result(f, str(counters.get(ident, 0))):
            log.append(f"SEQ {ident} -> {counters[ident]}")
    return log


# ------------------------------------------------------------------ TOC

def _toc_field(root):
    for p in root.iter(q("p")):
        for f in text_map(p).fields:
            if f.instr.strip().startswith("TOC"):
                return p, f
    return None, None


def _toc_levels(instr: str, idx: DocIndex) -> dict[str, int]:
    """style id -> TOC level, from \\o "a-b" (heading N styles) and \\t "Style,level,...". """
    out = {}
    m = re.search(r'\\o\s+"(\d+)-(\d+)"', instr)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        for name, sid in idx.styles.by_name.items():
            hm = re.fullmatch(r"heading (\d)", name)
            if hm and lo <= int(hm.group(1)) <= hi:
                out[sid] = int(hm.group(1))
    m = re.search(r'\\t\s+"([^"]*)"', instr)
    if m:
        parts = [x.strip() for x in m.group(1).split(",")]
        for name, lvl in zip(parts[::2], parts[1::2]):
            sid = idx.styles.by_name.get(name.lower())
            if sid:
                out[sid] = int(lvl)
    return out


def _ensure_toc_bookmark(node, root, salt: int) -> str:
    for b in node.el.iter(q("bookmarkStart")):
        if b.get(q("name"), "").startswith("_Toc"):
            return b.get(q("name"))
    ids = [int(b.get(q("id"))) for b in root.iter(q("bookmarkStart"))]
    names = {b.get(q("name")) for b in root.iter(q("bookmarkStart"))}
    n = int(hashlib.sha256(f"{node.id}/{salt}".encode()).hexdigest()[:8], 16) % 900_000_000 + 100_000_000
    while f"_Toc{n}" in names:
        n += 1
    name, bid = f"_Toc{n}", str(max(ids, default=0) + 1)
    start = etree.Element(q("bookmarkStart")); start.set(q("id"), bid); start.set(q("name"), name)
    end = etree.Element(q("bookmarkEnd")); end.set(q("id"), bid)
    ppr = node.el.find(q("pPr"))
    (ppr.addnext if ppr is not None else lambda e: node.el.insert(0, e))(start)
    node.el.append(end)
    return name


def _entry_parts(entry_p):
    """(hyperlink, number_t, title_t, pageref Field) of one TOC entry paragraph."""
    hl = entry_p.find(q("hyperlink"))
    if hl is None:
        return None
    texts, tabs_seen, num_t, title_t = [], 0, None, None
    for r in hl.findall(q("r")):
        if r.find(q("fldChar")) is not None or r.find(q("instrText")) is not None:
            break
        if r.find(q("tab")) is not None:
            tabs_seen += 1
        t = r.find(q("t"))
        if t is not None:
            texts.append((tabs_seen, t))
    if any(k == 1 for k, _ in texts):
        num_t = next((t for k, t in texts if k == 0), None)
        title_t = next(t for k, t in texts if k == 1)
    elif texts:
        title_t = texts[0][1]
    pageref = next((f for f in text_map(entry_p).fields if f.instr.strip().startswith("PAGEREF")), None)
    return hl, num_t, title_t, pageref


def _set_pageref_target(f: Field, name: str) -> None:
    sib = f.begin
    while sib is not None:
        for it in sib.iter(q("instrText")):
            it.text = re.sub(r"PAGEREF\s+\S+", f"PAGEREF {name}", it.text or "")
        if sib is f.end:
            break
        sib = sib.getnext()


def update_toc(pkg: Package, idx: DocIndex) -> list[str]:
    root = pkg.doc
    p0, toc = _toc_field(root)
    if toc is None:
        return []
    levels = _toc_levels(toc.instr, idx)
    # entry paragraphs: from p0 to the paragraph holding the TOC's end fldChar
    entries, p = [], p0
    while p is not None:
        if local(p) == "p" and p.find(q("hyperlink")) is not None:
            entries.append(p)
        ends = [fc for fc in p.iter(q("fldChar")) if fc.get(q("fldCharType")) == "end"]
        if p is not p0 and ends and p.find(q("hyperlink")) is None:
            p_end = p
            break
        p = p.getnext()
    else:
        raise Blocked("TOC field end not found")
    by_anchor = {e.find(q("hyperlink")).get(q("anchor")): e for e in entries}
    style_of = lambda e: idx.styles.para_style(e)
    templates = {}
    for e in entries:
        templates.setdefault(style_of(e), e)
    first_link = p0.index(p0.find(q("hyperlink")))
    prefix = [c for c in p0[:first_link] if local(c) != "pPr"]
    new_entries, log = [], []
    for k, h in enumerate(n for n in idx.nodes if n.cell is None and idx.styles.para_style(n.el) in levels):
        lvl = levels[idx.styles.para_style(h.el)]
        name = _ensure_toc_bookmark(h, root, k)
        e = by_anchor.get(name)
        if e is None:
            tmpl = templates.get(f"TOC{lvl}", next(iter(templates.values())))
            e = etree.Element(q("p"))
            e.append(copy.deepcopy(tmpl.find(q("pPr"))))
            e.find(q("pPr")).find(q("pStyle")).set(q("val"), f"TOC{lvl}")
            e.append(copy.deepcopy(tmpl.find(q("hyperlink"))))
            e.find(q("hyperlink")).set(q("anchor"), name)
            _set_pageref_target(_entry_parts(e)[3], name)
            log.append(f"TOC + {h.label} {h.text}")
        hl, num_t, title_t, _ = _entry_parts(e)
        if num_t is not None and (num_t.text or "") != (h.label or ""):
            log.append(f"TOC {num_t.text} -> {h.label} ({h.text})")
            set_text(num_t, h.label or "")
        if title_t is not None and title_t.text != h.text.strip():
            set_text(title_t, h.text.strip())
        new_entries.append(e)
    kept = set(map(id, new_entries))
    for e in entries:
        if id(e) not in kept:
            log.append(f"TOC - {_entry_parts(e)[2].text}")
        e.getparent().remove(e)
    for e in new_entries:
        p_end.addprevious(e)
    first = new_entries[0]
    if first is not p0:      # move the field's begin/instr/separate runs into the new first entry
        at = 1 if first.find(q("pPr")) is not None else 0
        for c in prefix:
            first.insert(at, c); at += 1
    return log


def set_pagerefs(pkg: Package, pages: dict[str, int]) -> list[str]:
    """Write measured page numbers into PAGEREF results. pages: bookmark name -> page."""
    log = []
    for p in pkg.doc.iter(q("p")):
        for f in text_map(p).fields:
            m = re.match(r"\s*PAGEREF\s+(\S+)", f.instr)
            if m and m.group(1) in pages and set_field_result(f, str(pages[m.group(1)])):
                log.append(f"PAGEREF {m.group(1)} -> {pages[m.group(1)]}")
    return log


def finalize(tracked: Package, preexisting: frozenset = frozenset()) -> tuple[Package, list[str]]:
    clean = tracked.clone()
    accept_all(clean.doc)
    assert count_revisions(clean.doc) == 0
    idx = index(clean)
    dangling = dangling_refs(idx, preexisting=preexisting)
    if dangling:
        raise Blocked("; ".join(dangling))
    log = update_refs(idx) + update_seq(clean.doc)
    log += update_toc(clean, index(clean))
    dangling = dangling_refs(index(clean), include_toc=True, preexisting=preexisting)
    if dangling:
        raise Blocked("; ".join(dangling))
    return clean, log
