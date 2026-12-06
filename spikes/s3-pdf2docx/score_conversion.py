"""S3 scorer: how close is a PDF->DOCX conversion to the DOCX the PDF was exported from?

Usage:
  python score_conversion.py REF.docx NAME=candidate.docx [NAME=candidate.docx ...] [--json out.json] [--md out.md]

Everything is measured from the OOXML parts (lxml), so text boxes, frames and fields are visible.
Checks (one row per candidate):
  text      word-level recall/precision of body text (document order, difflib) + bag-of-words recall
  headings  paragraphs that resolve to outline level 0-2 (Heading 1-3 or outlineLvl), reference heading
            titles recovered as headings, numbering live (w:numPr) vs typed literally ("4.2 Transaction Limits")
  tables    w:tbl total / top-level / nested; known-cell probes (row key + column header, incl. nested tables)
  layout    text boxes (w:txbxContent), drawing anchors, frames (w:framePr), sections (w:sectPr)
  fields    TOC, REF, PAGEREF, SEQ, PAGE fields; static TOC lines (dot leaders); internal hyperlinks
  marks     bookmarks (_Ref*, _Toc*), Caption-styled paragraphs, header/footer parts with text,
            header text leaked into the body
  ingest    can the engine's selectors work: heading path (H1 "Payment Channels and Limits" >
            H2 "Transaction Limits"), and caption "Transaction limits by customer tier" adjacent to a table
"""
from __future__ import annotations

import difflib
import unicodedata
import json
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {
    "w": W,
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "v": "urn:schemas-microsoft-com:vml",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
q = lambda t: f"{{{W}}}{t}"

HEADING_PATH = ("Payment Channels and Limits", "Transaction Limits")
CAPTION = "Transaction limits by customer tier"
HEADER_SNIPPET = "HPB-OPS-SPEC-014 | Payments Operations"  # compared after whitespace normalisation
# (outer row key or None, row key, column header, expected) -- outer key means "inside the nested table of that row"
PROBES = [
    ("Tier 2 (Business)", "Wire transfer", "Daily limit", "USD 50,000"),
    ("Tier 3 (Corporate)", "ACH", "Per-transaction limit", "USD 100,000"),
    ("High", "2", "Check", "Obtain updated source-of-funds evidence"),
    (None, "ACH fee", "Amount", "USD 0.25"),
    (None, "Medium", "Review frequency", "Every 24 months"),
    (None, "ACH", "Cut-off", "17:30"),
    (None, "Recall", "Definition", "Request to return funds after settlement. See Section 5.3."),
    (None, "3.2", "Author", "Treasury"),
]

norm = lambda s: re.sub(r"\s+", " ", s.replace(" ", " ")).strip()
NUM_PREFIX = re.compile(r"^((\d+(\.\d+)*\.?)|(Appendix [A-Z])|(Table \d+:?))\s+")


class Docx:
    def __init__(self, path: Path):
        self.path = path
        self.z = zipfile.ZipFile(path)
        self.doc = etree.fromstring(self.z.read("word/document.xml"))
        self.body = self.doc.find(q("body"))
        self.styles = self._styles()

    def _styles(self):
        """styleId -> (name, outline level or None, has numPr), following basedOn."""
        if "word/styles.xml" not in self.z.namelist():
            return {}
        st = etree.fromstring(self.z.read("word/styles.xml"))
        raw = {}
        for s in st.findall("w:style", NS):
            sid = s.get(q("styleId"))
            name = s.find("w:name", NS)
            based = s.find("w:basedOn", NS)
            lvl = s.find("w:pPr/w:outlineLvl", NS)
            raw[sid] = (
                name.get(q("val")) if name is not None else sid,
                based.get(q("val")) if based is not None else None,
                int(lvl.get(q("val"))) if lvl is not None else None,
                s.find("w:pPr/w:numPr", NS) is not None,
            )
        out = {}
        for sid, (name, based, lvl, num) in raw.items():
            cur, seen = based, set()
            while (lvl is None or not num) and cur in raw and cur not in seen:
                seen.add(cur)
                _, b2, l2, n2 = raw[cur]
                lvl = lvl if lvl is not None else l2
                num = num or n2
                cur = b2
            m = re.match(r"heading (\d)", name, re.I)
            if lvl is None and m:
                lvl = int(m.group(1)) - 1
            out[sid] = (name, lvl, num)
        return out

    # ---- paragraphs -------------------------------------------------------
    @staticmethod
    def ptext(p) -> str:
        parts = []
        for el in p.iter(q("t"), q("tab"), q("br")):
            if el.tag == q("t"):
                parts.append(el.text or "")
            else:
                parts.append(" ")
        return norm("".join(parts))

    def para_info(self, p):
        ppr = p.find("w:pPr", NS)
        sid = None
        lvl = None
        num = False
        if ppr is not None:
            ps = ppr.find("w:pStyle", NS)
            sid = ps.get(q("val")) if ps is not None else None
            ol = ppr.find("w:outlineLvl", NS)
            lvl = int(ol.get(q("val"))) if ol is not None else None
            num = ppr.find("w:numPr", NS) is not None
        name, slvl, snum = self.styles.get(sid, (sid or "Normal", None, False))
        if lvl is None:
            lvl = slvl
        if lvl is not None and lvl > 8:
            lvl = None
        return name or "", lvl, num or snum

    def body_paras(self):
        """Top-level-flow paragraphs (incl. inside tables and text boxes), document order."""
        return list(self.body.iter(q("p")))

    def words(self):
        txt = " ".join(self.ptext(p) for p in self.body.iter(q("p")) if not _inside_fallback(p))
        # NFKC so a ligature glyph (U+FB01 "fi") does not count as missing text; ligatures are reported separately
        txt = unicodedata.normalize("NFKC", txt)
        return re.findall(r"[A-Za-z0-9][A-Za-z0-9.,:/()%&'\-]*", txt)

    # ---- structure --------------------------------------------------------
    def headings(self):
        out = []
        for p in self.body.iter(q("p")):
            if _inside_fallback(p):
                continue
            name, lvl, num = self.para_info(p)
            t = self.ptext(p)
            if lvl is not None and lvl <= 2 and t and not name.lower().startswith("toc"):
                out.append((lvl, t, num))
        return out

    def tables(self):
        all_t = [t for t in self.body.iter(q("tbl")) if not _inside_fallback(t)]
        nested = [t for t in all_t if any(a.tag == q("tbl") for a in t.iterancestors())]
        return all_t, nested

    def instr(self):
        out = []
        for it in self.body.iter(q("instrText")):
            out.append(it.text or "")
        joined = "".join(out)  # complex fields can be split across runs; count by keyword
        codes = Counter(re.findall(r"\b(TOC|REF|PAGEREF|SEQ|PAGE|HYPERLINK|NUMPAGES)\b", joined))
        for fs in self.body.iter(q("fldSimple")):
            m = re.match(r"\s*(\w+)", fs.get(q("instr")) or "")
            if m:
                codes[m.group(1)] += 1
        return codes

    def parts_text(self, prefix):
        hits = 0
        for n in self.z.namelist():
            if n.startswith(f"word/{prefix}") and n.endswith(".xml"):
                x = etree.fromstring(self.z.read(n))
                if norm("".join(x.itertext())):
                    hits += 1
        return hits


def _inside_fallback(el) -> bool:
    """Skip mc:Fallback copies (VML duplicates of DrawingML text boxes) to avoid double counting."""
    return any(etree.QName(a).localname == "Fallback" for a in el.iterancestors())


def cell_text(tc) -> str:
    """Text of a cell, excluding text of nested tables."""
    return norm(" ".join(Docx.ptext(p) for p in tc.findall("w:p", NS)))


def rows_of(tbl):
    return [[tc for tc in tr.findall("w:tc", NS)] for tr in tbl.findall("w:tr", NS)]


def lookup(tbl, row_key, col):
    rows = rows_of(tbl)
    if not rows:
        return None
    hdr = [cell_text(c) for c in rows[0]]
    if col not in hdr:
        return None
    ci = hdr.index(col)
    for r in rows[1:]:
        if r and cell_text(r[0]) == row_key and ci < len(r):
            return cell_text(r[ci])
    return None


def probe(d: Docx, outer, key, col, expected):
    all_t, _ = d.tables()
    for t in all_t:
        if outer is None:
            v = lookup(t, key, col)
            if v is not None:
                return v == expected, v
            continue
        for r in rows_of(t):
            if r and cell_text(r[0]) == outer:
                for tc in r[1:]:
                    for nt in tc.findall("w:tbl", NS):
                        v = lookup(nt, key, col)
                        if v is not None:
                            return v == expected, v
    return False, None


def strip_num(t):
    return NUM_PREFIX.sub("", t).strip()


def score(ref: Docx, d: Docx) -> dict:
    r = {}
    # text
    rw, cw = ref.words(), d.words()
    sm = difflib.SequenceMatcher(None, [w.lower() for w in rw], [w.lower() for w in cw], autojunk=False)
    matched = sum(b.size for b in sm.get_matching_blocks())
    r["words_ref"], r["words_cand"] = len(rw), len(cw)
    r["text_recall"] = round(matched / len(rw), 3) if rw else 0
    r["text_precision"] = round(matched / len(cw), 3) if cw else 0
    bag_r, bag_c = Counter(w.lower() for w in rw), Counter(w.lower() for w in cw)
    r["bag_recall"] = round(sum((bag_r & bag_c).values()) / len(rw), 3)

    # headings
    ref_h = [(lvl, strip_num(t)) for lvl, t, _ in ref.headings()]
    cand_h = d.headings()
    cand_titles = {(lvl, strip_num(t)) for lvl, t, _ in cand_h}
    cand_titles_anylvl = {strip_num(t) for _, t, _ in cand_h}
    r["headings_ref"] = len(ref_h)
    r["headings_cand"] = len(cand_h)
    r["heading_recall_same_level"] = round(sum((h in cand_titles) for h in ref_h) / len(ref_h), 3)
    r["heading_recall_any_level"] = round(sum((t in cand_titles_anylvl) for _, t in ref_h) / len(ref_h), 3)
    r["headings_live_numbering"] = sum(1 for _, _, num in cand_h if num)
    r["headings_literal_number"] = sum(1 for _, t, _ in cand_h if NUM_PREFIX.match(t))

    # tables
    all_t, nested = d.tables()
    r["tables_total"], r["tables_nested"] = len(all_t), len(nested)
    r["tables_top"] = len(all_t) - len(nested)
    pr = [probe(d, *p) for p in PROBES]
    r["cell_probes_ok"] = f"{sum(ok for ok, _ in pr)}/{len(PROBES)}"
    r["cell_probe_detail"] = {f"{p[0] or ''}>{p[1]}/{p[2]}": v for p, (ok, v) in zip(PROBES, pr)}

    # layout hazards
    b = d.body
    r["text_boxes"] = sum(1 for x in b.iter(q("txbxContent")) if not _inside_fallback(x))
    r["drawing_anchors"] = len(b.findall(".//wp:anchor", NS))
    r["frames"] = len(list(b.iter(q("framePr"))))
    r["sections"] = len(list(b.iter(q("sectPr"))))
    r["paras_abs_indent_or_spacing"] = None  # not measured

    # fields & marks
    codes = d.instr()
    r["fld_TOC"], r["fld_REF"], r["fld_PAGEREF"] = codes["TOC"], codes["REF"], codes["PAGEREF"]
    r["fld_SEQ"], r["fld_PAGE_body"] = codes["SEQ"], codes["PAGE"]
    paras_txt = [Docx.ptext(p) for p in b.iter(q("p"))]
    r["static_toc_lines"] = sum(1 for t in paras_txt if re.search(r"\.{8,}\s*\d+\s*$", t) or re.search(r"\.{8,}", t))
    r["internal_hyperlinks"] = sum(1 for h in b.iter(q("hyperlink")) if h.get(q("anchor")))
    bms = [x.get(q("name")) for x in b.iter(q("bookmarkStart"))]
    r["bookmarks"] = len([n for n in bms if n and n != "_GoBack"])
    r["bookmarks_ref"] = len([n for n in bms if n and n.startswith("_Ref")])
    r["bookmarks_toc"] = len([n for n in bms if n and n.startswith("_Toc")])
    r["caption_styled"] = sum(1 for p in b.iter(q("p")) if d.para_info(p)[0].lower() == "caption")
    r["header_parts_with_text"] = d.parts_text("header")
    r["footer_parts_with_text"] = d.parts_text("footer")
    r["header_text_in_body"] = sum(1 for t in paras_txt if HEADER_SNIPPET in t)
    r["ligature_chars"] = sum(len(re.findall("[\ufb00-\ufb06]", t)) for t in paras_txt)
    r["page_footer_in_body"] = sum(1 for t in paras_txt if re.search(r"Internal use only\s*Page \d+", t))
    r["literal_section_refs"] = sum(len(re.findall(r"Section \d+(\.\d+)?", t)) for t in paras_txt)

    # ingest
    path_ok, outline = False, []
    for lvl, t, _ in cand_h:
        title = strip_num(t)
        outline = outline[:lvl] + [title]
        if len(outline) == 2 and tuple(outline) == HEADING_PATH:
            path_ok = True
    r["ingest_heading_path"] = path_ok
    cap_styled = cap_text = cap_adjacent = False
    blocks = list(b)
    for i, blk in enumerate(blocks):
        if blk.tag != q("p"):
            continue
        t = strip_num(Docx.ptext(blk))
        if t == CAPTION:
            cap_text = True
            cap_styled |= d.para_info(blk)[0].lower() == "caption"
            # nearest block before and after, skipping empty paragraphs
            for step in (-1, 1):
                j = i + step
                while 0 <= j < len(blocks) and blocks[j].tag == q("p") and not Docx.ptext(blocks[j]):
                    j += step
                if 0 <= j < len(blocks) and blocks[j].tag == q("tbl"):
                    cap_adjacent = True
    r["ingest_caption_text"] = cap_text
    r["ingest_caption_styled"] = cap_styled
    r["ingest_caption_adjacent_table"] = cap_adjacent
    return r


COLS = [
    ("text_recall", "text R"), ("text_precision", "text P"), ("bag_recall", "bag R"),
    ("headings_cand", "#H1-3"), ("heading_recall_same_level", "H recall"),
    ("headings_live_numbering", "H live num"), ("headings_literal_number", "H typed num"),
    ("tables_total", "tbl"), ("tables_nested", "nested"), ("cell_probes_ok", "cells ok"),
    ("text_boxes", "txbx"), ("frames", "frames"), ("drawing_anchors", "anchors"), ("sections", "sect"),
    ("fld_TOC", "TOC fld"), ("static_toc_lines", "static TOC"), ("fld_REF", "REF"), ("internal_hyperlinks", "int links"),
    ("bookmarks", "bkmk"), ("fld_SEQ", "SEQ"), ("caption_styled", "Caption"),
    ("header_parts_with_text", "hdr"), ("footer_parts_with_text", "ftr"), ("header_text_in_body", "hdr in body"), ("page_footer_in_body", "ftr in body"), ("ligature_chars", "ligatures"),
    ("ingest_heading_path", "path ok"), ("ingest_caption_text", "cap text"),
    ("ingest_caption_styled", "cap styled"), ("ingest_caption_adjacent_table", "cap->tbl"),
]


def to_md(results: dict) -> str:
    lines = ["| converter | " + " | ".join(c[1] for c in COLS) + " |", "|---" * (len(COLS) + 1) + "|"]
    for name, r in results.items():
        lines.append(f"| {name} | " + " | ".join(str(r.get(k, "")) for k, _ in COLS) + " |")
    return "\n".join(lines)


def main(argv):
    out_json = out_md = None
    if "--json" in argv:
        i = argv.index("--json"); out_json = argv[i + 1]; del argv[i:i + 2]
    if "--md" in argv:
        i = argv.index("--md"); out_md = argv[i + 1]; del argv[i:i + 2]
    ref = Docx(Path(argv[0]))
    results = {"reference": score(ref, ref)}
    for spec in argv[1:]:
        name, path = spec.split("=", 1)
        try:
            results[name] = score(ref, Docx(Path(path)))
        except Exception as e:  # a broken output is a result, not a crash
            results[name] = {"error": repr(e)}
    md = to_md(results)
    print(md)
    for name, r in results.items():
        print(f"\n{name}: cells -> {r.get('cell_probe_detail')}")
    if out_json:
        Path(out_json).write_text(json.dumps(results, indent=1, default=str))
    if out_md:
        Path(out_md).write_text(md + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
