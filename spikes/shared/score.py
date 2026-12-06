"""Neutral scorer for the spec-amendment spikes. Candidates never import this; it reads their output files.

Usage:
  python spikes/shared/score.py <candidate_out_dir> [--json]

A candidate output dir holds, per CR:
  CR-0N_tracked.docx   tracked-changes version (for SME review)
  CR-0N_clean.docx     finalize() output (revisions accepted, fields updated)
  CR-0N_clean.pdf      PDF exported from the clean docx
Missing files are scored as failures, not skipped.

Checks per CR:
  docx_text   clean.docx block text == expected.docx block text (TOC page numbers ignored)
  pdf_text    clean.pdf text == expected.pdf text (page numbers/page flow ignored) -> catches numbering, REF, TOC
  I2          reject-all(tracked.docx) block text == base block text (own reject implementation, below)
  I7          clean.docx has no w:ins/w:del/w:moveFrom/w:moveTo, and no REF field to a missing bookmark
  I1-parts    zip parts of tracked.docx whose bytes differ from base (expected: document.xml, maybe settings/core)
  I8          clean.pdf text == clean.docx text (order-insensitive line multiset, numbering excluded)
"""
from __future__ import annotations

import copy
import difflib
import json
import re
import sys
import zipfile
from pathlib import Path

import pymupdf as fitz
from lxml import etree

ROOT = Path(__file__).resolve().parents[2]
SYN = ROOT / "samples" / "synthetic"
BASE_DOCX = SYN / "base" / "HPB-OPS-SPEC-014_v3.2.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
q = lambda t: f"{{{W}}}{t}"
CRS = ["CR-01", "CR-02", "CR-03", "CR-04", "CR-05"]


# ------------------------------------------------------------------ docx -> block text

def _doc_root(path: Path):
    return etree.fromstring(zipfile.ZipFile(path).read("word/document.xml"))


def _para_text(p) -> str:
    """Visible text of a paragraph: w:t and field *results*; skip instrText, delText, field codes."""
    out, depth_code = [], []          # stack: True while inside a field's code part
    for el in p.iter():
        tag = etree.QName(el).localname if isinstance(el.tag, str) else ""
        if tag == "fldChar":
            kind = el.get(q("fldCharType"))
            if kind == "begin":
                depth_code.append(True)
            elif kind == "separate" and depth_code:
                depth_code[-1] = False
            elif kind == "end" and depth_code:
                depth_code.pop()
        elif tag == "t" and not any(depth_code):
            if not _inside(el, "del"):
                out.append(el.text or "")
        elif tag == "tab" and not any(depth_code) and etree.QName(el.getparent()).localname == "r":
            out.append("\t")
    return "".join(out)


def _inside(el, local):
    a = el.getparent()
    while a is not None:
        if etree.QName(a).localname == local:
            return True
        a = a.getparent()
    return False


def _tbl_lines(tbl, depth=0) -> list[str]:
    lines = []
    for tr in tbl.findall("w:tr", NS):
        cells = []
        for tc in tr.findall("w:tc", NS):
            parts = []
            for child in tc:
                ln = etree.QName(child).localname
                if ln == "p":
                    t = _para_text(child).strip()
                    if t:
                        parts.append(t)
                elif ln == "tbl":
                    parts.append("[" + " / ".join(_tbl_lines(child, depth + 1)) + "]")
            cells.append(" ".join(parts))
        lines.append(" | ".join(cells))
    return lines


TOC_PAGE = re.compile(r"\t\d+$")


def docx_blocks(path: Path) -> list[str]:
    body = _doc_root(path).find("w:body", NS)
    out = []
    for child in body:
        ln = etree.QName(child).localname
        if ln == "p":
            t = _para_text(child)
            t = TOC_PAGE.sub("", t).strip()
            if t:
                out.append(t)
        elif ln == "tbl":
            out.extend("TBL: " + l for l in _tbl_lines(child))
        elif ln == "sdt":   # TOC may be wrapped in a content control
            for p in child.iter(q("p")):
                t = TOC_PAGE.sub("", _para_text(p)).strip()
                if t:
                    out.append(t)
    return out


# ------------------------------------------------------------------ reject-all (independent implementation)

def reject_all(path: Path) -> list[str]:
    root = _doc_root(path)
    # 1. inserted runs/content vanish
    for ins in list(root.iter(q("ins"))):
        par = ins.getparent()
        if etree.QName(par).localname == "rPr":        # paragraph-mark insertion marker, handled in 3
            continue
        if etree.QName(par).localname == "trPr":        # inserted row -> drop the whole row
            tr = par.getparent()
            tr.getparent().remove(tr)
            continue
        par.remove(ins)
    for mv in list(root.iter(q("moveTo"))):
        mv.getparent().remove(mv)
    # 2. deleted runs come back: unwrap w:del, delText -> t
    for d in list(root.iter(q("del"))):
        par = d.getparent()
        if etree.QName(par).localname in ("rPr", "trPr"):
            par.remove(d)
            continue
        idx = par.index(d)
        for k in list(d):
            par.insert(idx, k)
            idx += 1
        par.remove(d)
    for mv in list(root.iter(q("moveFrom"))):
        par = mv.getparent()
        idx = par.index(mv)
        for k in list(mv):
            par.insert(idx, k); idx += 1
        par.remove(mv)
    for dt in root.iter(q("delText")):
        dt.tag = q("t")
    # 3. paragraphs whose mark was inserted: merge into next paragraph (drop if now empty)
    for p in list(root.iter(q("p"))):
        mark = p.find("w:pPr/w:rPr/w:ins", NS)
        if mark is None:
            continue
        nxt = p.getnext()
        runs = [c for c in p if etree.QName(c).localname != "pPr"]
        if nxt is not None and etree.QName(nxt).localname == "p":
            ppr = nxt.find("w:pPr", NS)
            at = 1 if ppr is not None else 0
            for r in runs:
                nxt.insert(at, r); at += 1
        p.getparent().remove(p)
    tmp = Path(path).with_suffix(".rejected.tmp.docx")
    _write_doc(path, root, tmp)
    try:
        return docx_blocks(tmp)
    finally:
        tmp.unlink(missing_ok=True)


def _write_doc(src: Path, root, dst: Path):
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
        for item in zi.infolist():
            data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True) \
                if item.filename == "word/document.xml" else zi.read(item)
            zo.writestr(item, data)


# ------------------------------------------------------------------ invariant 7

def i7_problems(path: Path) -> list[str]:
    root = _doc_root(path)
    probs = []
    for t in ("ins", "del", "moveFrom", "moveTo"):
        n = len(root.findall(f".//w:{t}", NS))
        if n:
            probs.append(f"{n} w:{t} left in clean docx")
    # a bookmark counts only if its paragraph still has visible text (accept-all can leave it on an emptied paragraph)
    marks = set()
    for b in root.iter(q("bookmarkStart")):
        p = b.getparent()
        while p is not None and etree.QName(p).localname != "p":
            p = p.getparent()
        if p is None or _para_text(p).strip():
            marks.add(b.get(q("name")))
    instr = "".join(x.text or "" for x in root.iter(q("instrText")))
    instr += " ".join(f.get(q("instr")) or "" for f in root.iter(q("fldSimple")))
    for m in re.finditer(r"\b(?:REF|PAGEREF)\s+(\S+)", instr):
        if m.group(1) not in marks:
            probs.append(f"dangling {m.group(0)}")
    return probs


# ------------------------------------------------------------------ pdf text

HDR = "Harbor Point Bank | HPB-OPS-SPEC-014 | Payments Operations and Controls Specification | v3.2"


def pdf_lines(path: Path) -> list[str]:
    """Word tokens of the rendered PDF, page flow ignored: header/footer/page numbers and TOC dot-leader page
    numbers removed. Heading numbers, REF results and TOC entries stay in, so they are compared."""
    doc = fitz.open(path)
    text = []
    for page in doc:
        for ln in page.get_text("text").splitlines():
            s = " ".join(ln.split())
            if not s or s == HDR or s.startswith("CONFIDENTIAL - Internal use only"):
                continue
            s = re.sub(r"\s?\.{4,}\s*\d*$", "", s)      # TOC leader + page number
            if re.fullmatch(r"\.{4,}\s*\d*", s):
                continue
            text.append(s)
    toks = " ".join(text).split()
    # a TOC page number can sit on its own line after the leader line
    return toks


def _toc_normalise(toks: list[str]) -> list[str]:
    return toks


def diff(a: list[str], b: list[str], n=0) -> list[str]:
    return [l for l in difflib.unified_diff(a, b, "expected", "candidate", n=n, lineterm="")
            if not l.startswith(("---", "+++", "@@"))]


def token_diff(a: list[str], b: list[str], ctx=4) -> list[str]:
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        pre = " ".join(a[max(0, i1 - ctx):i1])
        out.append(f"...{pre} [-{' '.join(a[i1:i2])}-] [+{' '.join(b[j1:j2])}+]")
    return out


# ------------------------------------------------------------------ main

def score_cr(out: Path, cr: str) -> dict:
    exp_docx = SYN / "expected" / f"{cr}_expected.docx"
    exp_pdf = SYN / "expected" / f"{cr}_expected.pdf"
    tracked, clean, cpdf = (out / f"{cr}_tracked.docx", out / f"{cr}_clean.docx", out / f"{cr}_clean.pdf")
    r = {"cr": cr}
    base_blocks = docx_blocks(BASE_DOCX)
    if clean.exists():
        d = diff(docx_blocks(exp_docx), docx_blocks(clean))
        r["docx_text"] = {"pass": not d, "diff": d[:40]}
        p7 = i7_problems(clean)
        r["I7"] = {"pass": not p7, "problems": p7}
    else:
        r["docx_text"] = r["I7"] = {"pass": False, "diff": ["MISSING clean.docx"]}
    if cpdf.exists():
        d = token_diff(pdf_lines(exp_pdf), pdf_lines(cpdf))
        r["pdf_text"] = {"pass": not d, "diff": d[:40]}
    else:
        r["pdf_text"] = {"pass": False, "diff": ["MISSING clean.pdf"]}
    if tracked.exists():
        d = diff(base_blocks, reject_all(tracked))
        r["I2"] = {"pass": not d, "diff": d[:20]}
        with zipfile.ZipFile(BASE_DOCX) as zb, zipfile.ZipFile(tracked) as zt:
            bn, tn = set(zb.namelist()), set(zt.namelist())
            changed = sorted(n for n in bn & tn if zb.read(n) != zt.read(n))
            r["I1_parts"] = {"changed": changed, "added": sorted(tn - bn), "removed": sorted(bn - tn)}
            bad = [x for x in _doc_root(tracked).iter(q("instrText")) if _inside(x, "del")]
            r["tracked_wellformed"] = {"pass": not bad, "problems": [f"{len(bad)} w:instrText inside w:del (Word reports the file as corrupt; must be w:delInstrText)"] if bad else []}
            r["revisions_in_tracked"] = sum(len(_doc_root(tracked).findall(f".//w:{t}", NS)) for t in ("ins", "del"))
    else:
        r["I2"] = r["tracked_wellformed"] = {"pass": False, "diff": ["MISSING tracked.docx"]}
    return r


def main():
    out = Path(sys.argv[1]).resolve()
    res = [score_cr(out, cr) for cr in CRS]
    if "--json" in sys.argv:
        print(json.dumps(res, indent=1)); return
    keys = ["docx_text", "pdf_text", "I2", "I7", "tracked_wellformed"]
    print(f"{'CR':6} " + " ".join(f"{k:9}" for k in keys) + "  parts changed in tracked.docx")
    for r in res:
        cells = " ".join(f"{('PASS' if r[k]['pass'] else 'FAIL'):9}" for k in keys)
        parts = r.get("I1_parts", {})
        print(f"{r['cr']:6} {cells}  {parts.get('changed', '-')} +{parts.get('added', [])} -{parts.get('removed', [])}")
    for r in res:
        for k in keys:
            if not r[k]["pass"]:
                print(f"\n--- {r['cr']} {k}")
                for l in (r[k].get("diff") or r[k].get("problems") or [])[:25]:
                    print("   ", l)


if __name__ == "__main__":
    main()
