"""finalize(approved tracked docx) -> clean docx (+pdf): docx-cli accept-all, then the field work docx-cli lacks:
REF results from our numbering evaluator, SEQ renumbering, TOC rebuild; LibreOffice only for PDF (and TOC pages)."""
from __future__ import annotations

import copy
import hashlib
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

from lxml import etree

from . import dcli
from .ooxml import NS, DocIndex, list_labels, ln, q
from .verify import dangling_refs

SOFFICE = Path(r"C:\Program Files\LibreOffice\program\soffice.exe")


class FinalizeBlocked(Exception):
    pass


def _set_result(f, text: str):
    ts = [t for r in f.result_runs for t in r if ln(t) == "t"]
    if not ts:
        return False
    if (ts[0].text or "") == text and all(not (t.text or "") for t in ts[1:]):
        return False
    ts[0].text = text
    for t in ts[1:]:
        t.text = ""
    return True


def update_fields(idx: DocIndex) -> list[str]:
    log = []
    labels = list_labels(idx.root, idx.styles, "accepted")
    seq: dict[str, int] = {}
    for f in idx.acc.fields:
        if f.in_toc or f.separate_run is None:
            continue
        parts = f.instr.split()
        if f.kind == "REF":
            name = parts[1]
            p = idx.acc.bookmark_para.get(name)
            if "\\w" in parts or "\\r" in parts or "\\n" in parts:
                new = labels.get(p)
                if new is None:
                    raise FinalizeBlocked(f"REF {name}: bookmarked paragraph has no number")
                if "\\n" in parts or "\\r" in parts:
                    new = re.split(r"[.\s]", new)[-1] if "\\n" in parts else new
            else:
                new = idx.acc.bookmarks.get(name, "")
            if _set_result(f, new):
                log.append(f"REF {name} -> {new}")
        elif f.kind == "SEQ":
            ident = parts[1]
            if "\\r" in parts:
                seq[ident] = int(parts[parts.index("\\r") + 1])
            elif "\\c" not in parts:
                seq[ident] = seq.get(ident, 0) + 1
            if _set_result(f, str(seq.get(ident, 0))):
                log.append(f"SEQ {ident} -> {seq[ident]}")
    return log


def _toc_levels(instr: str, idx: DocIndex):
    m = re.search(r'\\o\s+"(\d)-(\d)"', instr)
    lo, hi = (int(m.group(1)), int(m.group(2))) if m else (1, 3)
    by_style = {}
    m = re.search(r'\\t\s+"([^"]*)"', instr)
    if m:
        bits = [x.strip() for x in m.group(1).split(",")]
        for name, lvl in zip(bits[::2], bits[1::2]):
            sid = idx.styles.name_to_id.get(name)
            if sid:
                by_style[sid] = int(lvl)

    def level(p):
        if p.style in by_style:
            return by_style[p.style]
        ol = idx.styles.outline_level(p.el)
        return ol + 1 if ol is not None and lo <= ol + 1 <= hi else None
    return level


def rebuild_toc(idx: DocIndex, pages: dict[str, str] | None = None) -> list[str]:
    toc = next((f for f in idx.acc.fields if f.kind == "TOC"), None)
    if toc is None:
        return ["no TOC field"]
    body = idx.root.find("w:body", NS)
    first = toc.para
    last = toc.end_run.getparent()
    while ln(last) != "p":
        last = last.getparent()
    kids = list(body)
    entries = kids[kids.index(first):kids.index(last) + 1]
    end_only = not "".join(t.text or "" for t in last.iter(q("t")))
    old_entries = entries[:-1] if end_only else entries
    by_anchor, by_style = {}, {}
    for e in old_entries:
        h = e.find("w:hyperlink", NS)
        if h is not None:
            by_anchor[h.get(q("anchor"))] = e
            by_style.setdefault(e.find("w:pPr/w:pStyle", NS).get(q("val")), e)
    prefix = [r for r in first if ln(r) == "r" and any(ln(x) in ("fldChar", "instrText") for x in r)
              and r.getparent() is first]
    level_of = _toc_levels(toc.instr, idx)
    labels = list_labels(idx.root, idx.styles, "accepted")
    next_bm = max([int(b.get(q("id"))) for b in idx.root.iter(q("bookmarkStart"))] + [0]) + 1
    new_entries, log, last_page = [], [], "1"
    for b in idx.blocks:
        if not hasattr(b, "style") or b.el is first or not b.text.strip():
            continue
        lvl = level_of(b)
        if lvl is None:
            continue
        anchor = next((bs.get(q("name")) for bs in b.el.findall("w:bookmarkStart", NS)
                       if bs.get(q("name")).startswith("_Toc")), None)
        if anchor is None:     # new heading: give it a _Toc bookmark like Word would
            anchor = "_Toc" + str(int(hashlib.sha1(b.text.encode()).hexdigest(), 16) % 10**9).zfill(9)
            bs = etree.Element(q("bookmarkStart"), {q("id"): str(next_bm), q("name"): anchor})
            be = etree.Element(q("bookmarkEnd"), {q("id"): str(next_bm)})
            next_bm += 1
            runs = [r for r in b.el if ln(r) == "r"]
            runs[0].addprevious(bs)
            runs[-1].addnext(be)
            log.append(f"TOC: new bookmark {anchor} for {b.text!r}")
        tmpl = next(t for t in (by_anchor.get(anchor), by_style.get(f"TOC{lvl}"), old_entries[0]) if t is not None)
        e = copy.deepcopy(tmpl)
        for r in list(e):
            if ln(r) == "r" and any(ln(x) in ("fldChar", "instrText") for x in r) and r.getparent() is e:
                e.remove(r)     # the TOC field's own begin/instr/separate runs are re-added to the first entry
        h = e.find("w:hyperlink", NS)
        h.set(q("anchor"), anchor)
        plain = [t for t in h.iter(q("t")) if not _in_field_result(t)]
        label = labels.get(b.el)
        if len(plain) >= 2:
            plain[0].text, plain[1].text = (label or ""), b.text.strip()
        elif plain:
            plain[0].text = b.text.strip()
        for it in h.iter(q("instrText")):
            it.text = re.sub(r"PAGEREF\s+\S+", f"PAGEREF {anchor}", it.text or "")
        page = (pages or {}).get(anchor) or (_page_of(tmpl) if anchor in by_anchor else last_page)
        for t in h.iter(q("t")):
            if _in_field_result(t):
                t.text = page
        last_page = page
        new_entries.append(e)
    # field begin/instr/separate go at the start of the first entry; the end stays where it was
    ppr = new_entries[0].find("w:pPr", NS)
    at = 1 if ppr is not None else 0
    for r in prefix:
        new_entries[0].insert(at, copy.deepcopy(r))
        at += 1
    anchor_el = entries[0].getprevious()
    for e in old_entries:
        body.remove(e)
    for e in reversed(new_entries):
        anchor_el.addnext(e)
    if not end_only:
        raise FinalizeBlocked("TOC end fldChar shares a paragraph with an entry; not handled in spike")
    log.append(f"TOC rebuilt: {len(old_entries)} -> {len(new_entries)} entries")
    return log


def _in_field_result(t) -> bool:
    """True if this w:t lies between a fldChar separate and end in the same hyperlink/paragraph."""
    state = None
    for el in t.getparent().getparent().iter():
        if ln(el) == "fldChar":
            k = el.get(q("fldCharType"))
            state = "res" if k == "separate" else (None if k == "end" else "code")
        if el is t:
            return state == "res"
    return False


def _page_of(entry) -> str:
    ts = [t.text for t in entry.iter(q("t")) if _in_field_result(t)]
    return ts[-1] if ts else "1"


def write_doc(src: Path, root, dst: Path):
    data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    tmp = dst.with_suffix(".tmp")
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(tmp, "w") as zo:
        for info in zi.infolist():
            zo.writestr(info, data if info.filename == "word/document.xml" else zi.read(info))
    tmp.replace(dst)


def to_pdf(docx: Path, pdf: Path) -> None:
    if not SOFFICE.exists():
        raise FileNotFoundError("LibreOffice not installed")
    with tempfile.TemporaryDirectory() as td:
        prof = Path(td, "profile").as_uri()
        subprocess.run([str(SOFFICE), f"-env:UserInstallation={prof}", "--headless", "--convert-to", "pdf",
                        "--outdir", td, str(docx)], check=True, capture_output=True, timeout=300)
        shutil.move(str(Path(td, docx.stem + ".pdf")), pdf)


def heading_pages(pdf: Path, idx: DocIndex) -> dict[str, str]:
    """Page number of each TOC-bookmarked heading in the rendered PDF (searched in order, after the TOC pages)."""
    import pymupdf
    doc = pymupdf.open(pdf)
    pages = [[" ".join(l.split()) for l in pg.get_text("text").splitlines()] for pg in doc]
    labels = list_labels(idx.root, idx.styles, "accepted")
    out, cur = {}, 2
    for b in idx.blocks:
        if not hasattr(b, "style"):
            continue
        anchor = next((bs.get(q("name")) for bs in b.el.findall("w:bookmarkStart", NS)
                       if bs.get(q("name")).startswith("_Toc")), None)
        if anchor is None or not b.text.strip() or (b.style or "").startswith("TOC"):
            continue
        title = b.text.strip()
        for k in range(cur, len(pages)):
            if title in pages[k] or f"{labels.get(b.el, '')} {title}".strip() in pages[k]:
                out[anchor], cur = str(k + 1), k
                break
    return out


def finalize(tracked: Path, clean_docx: Path, clean_pdf: Path | None) -> dict:
    rep = {}
    probs = dangling_refs(DocIndex(tracked))
    if probs:
        raise FinalizeBlocked("invariant 7: " + "; ".join(probs))
    dcli.run("track-changes", "accept", tracked, "--all", "-o", clean_docx)
    idx = DocIndex(clean_docx)
    left = [ln(e) for e in idx.root.iter() if ln(e) in ("ins", "del", "moveFrom", "moveTo")]
    if left:
        raise FinalizeBlocked(f"accept-all left {len(left)} revision elements")
    rep["fields"] = update_fields(idx)
    rep["toc"] = rebuild_toc(idx)
    write_doc(clean_docx, idx.root, clean_docx)
    if clean_pdf is not None:
        try:
            to_pdf(clean_docx, clean_pdf)
            pages = heading_pages(clean_pdf, DocIndex(clean_docx))
            idx = DocIndex(clean_docx)
            rebuild_toc(idx, pages)
            write_doc(clean_docx, idx.root, clean_docx)
            to_pdf(clean_docx, clean_pdf)
            rep["pdf"] = f"LibreOffice; TOC page numbers from pass-1 render ({len(pages)} headings located)"
        except FileNotFoundError as e:
            rep["pdf"] = f"SKIPPED: {e}"
    probs = dangling_refs(DocIndex(clean_docx))
    if probs:
        raise FinalizeBlocked("invariant 7 after finalize: " + "; ".join(probs))
    return rep
