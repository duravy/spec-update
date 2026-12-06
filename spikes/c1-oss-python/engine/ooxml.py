"""OOXML plumbing: byte-preserving package I/O, namespace helpers, and the paragraph text map.

The text map is the one place that decides what "visible text" means (accepted view):
w:t outside w:del and outside field codes, w:tab as "\t". Every other module uses it.
"""
from __future__ import annotations

import copy
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
NS = {"w": W, "w14": W14}


def q(tag: str) -> str:
    return f"{{{W}}}{tag}"


def local(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


def wval(el, attr="val"):
    return None if el is None else el.get(q(attr))


# ------------------------------------------------------------------ package

@dataclass
class Package:
    """A .docx kept as raw zip entries. Only parts we explicitly mark dirty are re-serialised,
    and re-serialisation keeps the original XML declaration bytes (lxml reproduces the rest exactly)."""
    infos: list[zipfile.ZipInfo]
    raw: dict[str, bytes]
    trees: dict[str, etree._Element] = field(default_factory=dict)

    @classmethod
    def open(cls, path: Path) -> "Package":
        with zipfile.ZipFile(path) as z:
            infos = z.infolist()
            return cls(infos, {i.filename: z.read(i) for i in infos})

    def xml(self, name: str) -> etree._Element:
        if name not in self.trees:
            self.trees[name] = etree.fromstring(self.raw[name])
        return self.trees[name]

    @property
    def doc(self) -> etree._Element:
        return self.xml("word/document.xml")

    def clone(self) -> "Package":
        return Package(list(self.infos), dict(self.raw), {k: copy.deepcopy(v) for k, v in self.trees.items()})

    def serialise(self, name: str) -> bytes:
        orig = self.raw[name]
        if name not in self.trees:
            return orig
        head_end = orig.index(b"?>") + 2 if orig.startswith(b"<?xml") else 0
        sep = orig[head_end:head_end + 2] if orig[head_end:head_end + 2] == b"\r\n" else b""
        return orig[:head_end] + sep + etree.tostring(self.trees[name], encoding="UTF-8")

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for info in self.infos:
                z.writestr(info, self.serialise(info.filename))


# ------------------------------------------------------------------ text map

@dataclass
class Field:
    """A complex field whose begin/separate/end runs are siblings-or-cousins inside one paragraph."""
    begin: etree._Element          # w:r holding fldChar begin
    end: etree._Element | None     # w:r holding fldChar end (None if the field ends in a later paragraph)
    instr: str
    result_start: int = -1         # visible-text offsets of the cached result
    result_end: int = -1


@dataclass
class Seg:
    start: int
    end: int
    t: etree._Element              # the w:t (or w:tab) element
    field: Field | None            # outermost field whose result contains this text
    inserted: bool                 # inside a w:ins container


@dataclass
class TextMap:
    text: str
    segs: list[Seg]
    fields: list[Field]

    def seg_at(self, off: int) -> Seg:
        for s in self.segs:
            if s.start <= off < s.end:
                return s
        raise IndexError(off)


def _inside(el, names: set[str], stop) -> bool:
    a = el.getparent()
    while a is not None and a is not stop:
        if local(a) in names:
            return True
        a = a.getparent()
    return False


def text_map(p) -> TextMap:
    """Accepted-view text of one paragraph with a char->element map. Field state is paragraph-local."""
    parts, segs, fields, stack = [], [], [], []   # stack of [Field, in_code]
    pos = 0
    for el in p.iter():
        tag = local(el)
        if tag in ("fldChar",):
            if _inside(el, {"del", "moveFrom"}, p):
                continue
            kind = el.get(q("fldCharType"))
            run = el.getparent()
            if kind == "begin":
                f = Field(begin=run, end=None, instr="")
                stack.append([f, True])
                fields.append(f)
            elif kind == "separate" and stack:
                stack[-1][1] = False
                stack[-1][0].result_start = pos
            elif kind == "end" and stack:
                f, _ = stack.pop()
                f.end = run
                if f.result_start < 0:
                    f.result_start = pos
                f.result_end = pos
        elif tag == "instrText" and stack and stack[-1][1]:
            stack[-1][0].instr += el.text or ""
        elif tag in ("t", "tab") and local(el.getparent()) == "r":
            if any(code for _, code in stack) or _inside(el, {"del", "moveFrom"}, p):
                continue
            s = (el.text or "") if tag == "t" else "\t"
            if not s:
                continue
            outer = stack[0][0] if stack else None
            segs.append(Seg(pos, pos + len(s), el, outer, _inside(el, {"ins"}, p)))
            parts.append(s)
            pos += len(s)
    for f in fields:          # unterminated in this paragraph: result runs to paragraph end
        if f.end is None and f.result_start >= 0:
            f.result_end = pos
    return TextMap("".join(parts), segs, fields)


def para_text(p) -> str:
    return text_map(p).text


# ------------------------------------------------------------------ small builders

def set_text(t, s: str) -> None:
    t.text = s
    if s != s.strip() or "  " in s:
        t.set(XML_SPACE, "preserve")
    elif XML_SPACE in t.attrib:
        del t.attrib[XML_SPACE]


def make_run(text: str, rpr=None):
    r = etree.Element(q("r"))
    if rpr is not None:
        r.append(copy.deepcopy(rpr))
    t = etree.SubElement(r, q("t"))
    set_text(t, text)
    return r


def ensure_child(parent, tag: str, first: bool = True, after: tuple[str, ...] = ()):
    """Get or create parent/w:tag. `after` lists sibling tags that must stay before it (schema order)."""
    el = parent.find(q(tag))
    if el is not None:
        return el
    el = etree.Element(q(tag))
    idx = 0
    if not first:
        idx = len(parent)
    else:
        for i, c in enumerate(parent):
            if local(c) in after:
                idx = i + 1
    parent.insert(idx, el)
    return el


def paragraph_mark_rpr(p):
    """pPr/rPr (created if missing; rPr is the last child of pPr apart from sectPr/pPrChange)."""
    ppr = p.find(q("pPr"))
    if ppr is None:
        ppr = etree.Element(q("pPr"))
        p.insert(0, ppr)
    rpr = ppr.find(q("rPr"))
    if rpr is None:
        rpr = etree.Element(q("rPr"))
        idx = len(ppr)
        for i, c in enumerate(ppr):
            if local(c) in ("sectPr", "pPrChange"):
                idx = i
                break
        ppr.insert(idx, rpr)
    return rpr
