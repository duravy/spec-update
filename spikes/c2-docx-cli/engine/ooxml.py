"""Read side of the engine: one lxml pass over a .docx gives the DocIndex the resolver, impact and verify need.

docx-cli's own read model (`read --ast`) is used for locators and as a cross-check, but it hides fields, bookmarks
and list labels, so those come from here. Views:
  accepted  - what the doc says after accept-all (skip w:del / w:moveFrom, paragraphs whose mark is deleted merge away)
  baseline  - what it said before (skip w:ins / w:moveTo, rows/paragraph marks that were inserted)
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W14 = "http://schemas.microsoft.com/office/word/2010/wordml"
NS = {"w": W}


def q(t: str) -> str:
    return f"{{{W}}}{t}"


def ln(el) -> str:
    return etree.QName(el).localname if isinstance(el.tag, str) else ""


HIDDEN = {"accepted": {"del", "moveFrom"}, "baseline": {"ins", "moveTo"}}
MARK_GONE = {"accepted": "del", "baseline": "ins"}


def mark_gone(p, view: str) -> bool:
    return p.find(f"w:pPr/w:rPr/w:{MARK_GONE[view]}", NS) is not None


def row_gone(tr, view: str) -> bool:
    return tr.find(f"w:trPr/w:{MARK_GONE[view]}", NS) is not None


# ----------------------------------------------------------------------------------------------- styles & numbering

class Styles:
    def __init__(self, styles_root, numbering_root):
        self.by_id: dict[str, etree._Element] = {}
        self.name_to_id: dict[str, str] = {}
        if styles_root is not None:
            for s in styles_root.findall("w:style", NS):
                sid = s.get(q("styleId"))
                self.by_id[sid] = s
                nm = s.find("w:name", NS)
                if nm is not None:
                    self.name_to_id[nm.get(q("val"))] = sid
        self.abstract: dict[str, etree._Element] = {}
        self.num_to_abs: dict[str, str] = {}
        self.overrides: dict[str, dict[int, int]] = {}
        if numbering_root is not None:
            for a in numbering_root.findall("w:abstractNum", NS):
                self.abstract[a.get(q("abstractNumId"))] = a
            for n in numbering_root.findall("w:num", NS):
                nid = n.get(q("numId"))
                self.num_to_abs[nid] = n.find("w:abstractNumId", NS).get(q("val"))
                ov = {}
                for lo in n.findall("w:lvlOverride", NS):
                    so = lo.find("w:startOverride", NS)
                    if so is not None:
                        ov[int(lo.get(q("ilvl")))] = int(so.get(q("val")))
                self.overrides[nid] = ov

    def _chain(self, sid):
        seen = set()
        while sid and sid in self.by_id and sid not in seen:
            seen.add(sid)
            yield self.by_id[sid]
            b = self.by_id[sid].find("w:basedOn", NS)
            sid = b.get(q("val")) if b is not None else None

    def outline_level(self, p) -> int | None:
        ol = p.find("w:pPr/w:outlineLvl", NS)
        if ol is not None:
            v = int(ol.get(q("val")))
            return None if v >= 9 else v
        for s in self._chain(pstyle(p)):
            ol = s.find("w:pPr/w:outlineLvl", NS)
            if ol is not None:
                v = int(ol.get(q("val")))
                return None if v >= 9 else v
        return None

    def num_pr(self, p) -> tuple[str, int] | None:
        """(numId, ilvl) from direct pPr, else from the style chain (style numPr may omit ilvl)."""
        npr = p.find("w:pPr/w:numPr", NS)
        num_id = ilvl = None
        if npr is not None:
            n = npr.find("w:numId", NS)
            i = npr.find("w:ilvl", NS)
            num_id = n.get(q("val")) if n is not None else None
            ilvl = int(i.get(q("val"))) if i is not None else None
        if num_id is None:
            for s in self._chain(pstyle(p)):
                snpr = s.find("w:pPr/w:numPr", NS)
                if snpr is not None:
                    n = snpr.find("w:numId", NS)
                    i = snpr.find("w:ilvl", NS)
                    if n is not None and num_id is None:
                        num_id = n.get(q("val"))
                    if i is not None and ilvl is None:
                        ilvl = int(i.get(q("val")))
                    if num_id is not None:
                        break
        if num_id is None or num_id == "0" or num_id not in self.num_to_abs:
            return None
        return num_id, ilvl or 0


def pstyle(p) -> str | None:
    s = p.find("w:pPr/w:pStyle", NS)
    return s.get(q("val")) if s is not None else None


ROMAN = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
         (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]


def fmt_num(n: int, f: str) -> str:
    if f in ("upperLetter", "lowerLetter"):
        s = chr(ord("A") + (n - 1) % 26) * ((n - 1) // 26 + 1)
        return s if f == "upperLetter" else s.lower()
    if f in ("upperRoman", "lowerRoman"):
        out, k = "", n
        for v, r in ROMAN:
            while k >= v:
                out += r
                k -= v
        return out.upper() if f == "upperRoman" else out
    if f == "decimalZero":
        return f"{n:02d}"
    return str(n)


def list_labels(root, st: Styles, view: str) -> dict:
    """Evaluate numbering.xml for every numbered paragraph in body order: {w:p element: rendered label}."""
    counters: dict[str, list[int | None]] = {}
    out = {}
    body = root.find("w:body", NS)
    for p in body.iter(q("p")):
        if mark_gone(p, view):
            continue
        tr = next((a for a in p.iterancestors(q("tr"))), None)
        if tr is not None and row_gone(tr, view):
            continue
        np_ = st.num_pr(p)
        if np_ is None:
            continue
        num_id, ilvl = np_
        abs_id = st.num_to_abs[num_id]
        a = st.abstract.get(abs_id)
        if a is None:
            continue
        lvls = {int(l.get(q("ilvl"))): l for l in a.findall("w:lvl", NS)}

        def start(k):
            if k in st.overrides.get(num_id, {}):
                return st.overrides[num_id][k]
            s = lvls.get(k).find("w:start", NS) if k in lvls else None
            return int(s.get(q("val"))) if s is not None else 0

        c = counters.setdefault(abs_id, [None] * 9)
        c[ilvl] = start(ilvl) if c[ilvl] is None else c[ilvl] + 1
        for k in range(ilvl + 1, 9):
            c[k] = None
        lvl = lvls.get(ilvl)
        if lvl is None:
            continue
        txt = lvl.find("w:lvlText", NS)
        text = txt.get(q("val")) if txt is not None else ""

        def sub(m):
            k = int(m.group(1)) - 1
            lk = lvls.get(k)
            f = lk.find("w:numFmt", NS).get(q("val")) if lk is not None and lk.find("w:numFmt", NS) is not None else "decimal"
            v = c[k] if c[k] is not None else start(k)
            return fmt_num(v, f)

        out[p] = re.sub(r"%(\d)", sub, text)
    return out


# ----------------------------------------------------------------------------------------------- text & fields

@dataclass
class Field:
    instr: str
    para: etree._Element
    begin_run: etree._Element
    visible: bool
    in_toc: bool
    result_runs: list = field(default_factory=list)
    separate_run: etree._Element | None = None
    end_run: etree._Element | None = None

    @property
    def kind(self) -> str:
        return (self.instr.split() or [""])[0].upper()

    @property
    def target(self) -> str | None:
        parts = self.instr.split()
        return parts[1] if len(parts) > 1 and self.kind in ("REF", "PAGEREF") else None


class Scan:
    """One ordered walk of the body in a view: paragraph texts, fields, bookmark contents."""

    def __init__(self, root, view: str):
        self.view = view
        self.para_text: dict = {}
        self.fields: list[Field] = []
        self.bookmarks: dict[str, str] = {}          # name -> visible text inside it
        self.bookmark_para: dict[str, etree._Element] = {}
        self._open: dict[str, str] = {}              # bookmark id -> name
        self._stack: list[Field] = []                # open fields; Field.result phase tracked via separate_run
        self._walk(root.find("w:body", NS), hidden=False, para=None)

    def _emit(self, para, s: str):
        self.para_text[para] = self.para_text.get(para, "") + s
        for bid, name in self._open.items():
            self.bookmarks[name] = self.bookmarks.get(name, "") + s

    def _in_code(self) -> bool:
        return any(f.separate_run is None for f in self._stack)

    def _walk(self, el, hidden: bool, para):
        for ch in el:
            t = ln(ch)
            if t == "p":
                if hidden:
                    continue
                self.para_text.setdefault(ch, "")
                self._walk(ch, hidden, ch)
            elif t in ("tbl", "tc", "sdt", "sdtContent", "hyperlink", "smartTag", "customXml", "fldSimple"):
                if t == "fldSimple":
                    f = Field(ch.get(q("instr")) or "", para, ch, not hidden,
                              any(x.kind == "TOC" for x in self._stack))
                    self.fields.append(f)
                self._walk(ch, hidden, para)
            elif t == "tr":
                self._walk(ch, hidden or row_gone(ch, self.view), para)
            elif t in ("ins", "del", "moveFrom", "moveTo"):
                self._walk(ch, hidden or t in HIDDEN[self.view], para)
            elif t == "bookmarkStart":
                name = ch.get(q("name"))
                self._open[ch.get(q("id"))] = name
                self.bookmarks.setdefault(name, "")
                self.bookmark_para[name] = para
            elif t == "bookmarkEnd":
                self._open.pop(ch.get(q("id")), None)
            elif t == "r":
                self._run(ch, hidden, para)

    def _run(self, r, hidden, para):
        for ch in r:
            t = ln(ch)
            if t == "fldChar":
                kind = ch.get(q("fldCharType"))
                if kind == "begin":
                    f = Field("", para, r, not hidden, any(x.kind == "TOC" for x in self._stack))
                    self._stack.append(f)
                    self.fields.append(f)
                elif kind == "separate" and self._stack:
                    self._stack[-1].separate_run = r
                elif kind == "end" and self._stack:
                    self._stack.pop().end_run = r
            elif t == "instrText":
                if self._stack:
                    self._stack[-1].instr += ch.text or ""
            elif t in ("t", "delText"):
                if self._stack and self._stack[-1].separate_run is not None:
                    self._stack[-1].result_runs.append(r)
                if not hidden and not self._in_code():
                    self._emit(para, ch.text or "")
            elif t == "tab" and not hidden and not self._in_code():
                self._emit(para, "\t")


# ----------------------------------------------------------------------------------------------- block index

@dataclass
class Para:
    el: etree._Element
    loc: str                    # docx-cli locator (pN or tN:rRcC:pK...)
    text: str                   # accepted-view text (offsets are docx-cli span offsets)
    style: str | None
    level: int | None           # outline level if heading
    top: int                    # index of the top-level block that contains it


@dataclass
class Cell:
    el: etree._Element
    loc: str
    paras: list[Para]
    tables: list["Table"]

    @property
    def text(self) -> str:
        return " ".join(p.text.strip() for p in self.paras if p.text.strip())


@dataclass
class Table:
    el: etree._Element
    loc: str
    rows: list[list[Cell]]      # every w:tr (docx-cli row indexes count every row)
    top: int
    row_els: list = field(default_factory=list)


class DocIndex:
    def __init__(self, path: Path):
        self.path = Path(path)
        z = zipfile.ZipFile(self.path)
        self.root = etree.fromstring(z.read("word/document.xml"))
        names = set(z.namelist())
        sr = etree.fromstring(z.read("word/styles.xml")) if "word/styles.xml" in names else None
        nr = etree.fromstring(z.read("word/numbering.xml")) if "word/numbering.xml" in names else None
        self.styles = Styles(sr, nr)
        self.acc = Scan(self.root, "accepted")
        self.blocks: list[Para | Table] = []
        self.by_loc: dict[str, Para] = {}
        pi = ti = 0
        for ch in self.root.find("w:body", NS):
            if ln(ch) == "p":
                self.blocks.append(self._para(ch, f"p{pi}", len(self.blocks)))
                pi += 1
            elif ln(ch) == "tbl":
                self.blocks.append(self._table(ch, f"t{ti}", len(self.blocks)))
                ti += 1

    def _para(self, el, loc, top) -> Para:
        lvl = self.styles.outline_level(el)
        p = Para(el, loc, self.acc.para_text.get(el, ""), pstyle(el), lvl, top)
        self.by_loc[loc] = p
        return p

    def _table(self, el, loc, top) -> Table:
        t = Table(el, loc, [], top)
        for r, tr in enumerate(el.findall("w:tr", NS)):
            t.row_els.append(tr)
            cells = []
            for c, tc in enumerate(tr.findall("w:tc", NS)):
                cl = f"{loc}:r{r}c{c}"
                paras, tables = [], []
                for ch in tc:
                    if ln(ch) == "p":
                        paras.append(self._para(ch, f"{cl}:p{len(paras)}", top))
                    elif ln(ch) == "tbl":
                        tables.append(self._table(ch, f"{cl}:t{len(tables)}", top))
                cells.append(Cell(tc, cl, paras, tables))
            t.rows.append(cells)
        return t

    # ---- helpers used by resolve / impact
    def is_heading(self, b) -> bool:
        return isinstance(b, Para) and b.level is not None and b.text.strip() != "" and not mark_gone(b.el, "accepted")

    def caption_of(self, i: int) -> str | None:
        """Caption paragraph directly before (or after) table block i, label stripped ('Table 4: X' -> 'X')."""
        for j in (i - 1, i + 1):
            if 0 <= j < len(self.blocks) and isinstance(self.blocks[j], Para) and self.blocks[j].style == "Caption":
                return re.sub(r"^\s*\S+\s+[\dA-Z.\-]+\s*[:.\-–]\s*", "", self.blocks[j].text).strip()
        return None

    def heading_paths(self) -> list[tuple[int, tuple[str, ...], int]]:
        """[(block index, full heading path, section end exclusive)]"""
        heads = [(i, b) for i, b in enumerate(self.blocks) if self.is_heading(b)]
        out, stack = [], []
        for k, (i, b) in enumerate(heads):
            while stack and stack[-1][1] >= b.level:
                stack.pop()
            stack.append((b.text.strip(), b.level))
            end = next((j for j, h in heads[k + 1:] if h.level <= b.level), len(self.blocks))
            out.append((i, tuple(s for s, _ in stack), end))
        return out

    def to_baseline_indexes(self) -> dict[int, int]:
        """Block index in this (tracked) version -> block index in the version it was edited from.
        Tracked deletions keep their blocks, so only blocks whose paragraph mark / every row is inserted are new."""
        out, k = {}, 0
        for i, b in enumerate(self.blocks):
            new = mark_gone(b.el, "baseline") if isinstance(b, Para) else all(row_gone(r, "baseline") for r in b.row_els)
            out[i] = k if not new else max(k - 1, 0)
            k += 0 if new else 1
        return out

    def block_path(self, i: int) -> tuple[str, ...]:
        best = ()
        for hi, path, end in self.heading_paths():
            if hi <= i < end and len(path) > len(best):
                best = path
        return best


def ast_text(block: dict) -> str:
    out = []
    for r in block.get("runs", []):
        tc = (r.get("trackedChange") or {}).get("kind")
        if tc in ("del", "moveFrom"):
            continue
        if r.get("type") == "text":
            out.append(r.get("text", ""))
        elif r.get("type") == "tab":
            out.append("\t")
    return "".join(out)


def iter_ast_paras(blocks, row_deleted=False):
    for b in blocks:
        if b.get("type") == "paragraph":
            yield b, row_deleted
        elif b.get("type") == "table":
            for row in b["rows"]:
                gone = row_deleted or (row.get("trackedChange") or {}).get("kind") == "rowDel"
                for cell in row["cells"]:
                    yield from iter_ast_paras(cell.get("blocks", []), gone)


def check_against_ast(idx: DocIndex, ast: dict) -> list[str]:
    """The translation layer's safety net: every locator we computed must name the same text in docx-cli's model."""
    probs = []
    seen = set()
    for b, row_deleted in iter_ast_paras(ast["blocks"]):
        mine = idx.by_loc.get(b["id"])
        seen.add(b["id"])
        if mine is None:
            probs.append(f"{b['id']}: docx-cli has it, index does not")
        elif mine.text != ("" if row_deleted else ast_text(b)):   # docx-cli keeps a deleted row's runs unmarked
            probs.append(f"{b['id']}: text mismatch {mine.text[:40]!r} vs {ast_text(b)[:40]!r}")
    for loc in idx.by_loc:
        if loc not in seen:
            probs.append(f"{loc}: index has it, docx-cli does not")
    return probs
