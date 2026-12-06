"""Test-fixture builder for the CAPABILITY PROBE only (not part of the engine, not scored).

Aspose.Words in evaluation mode truncates any document to ~200 paragraphs on load and on save. The synthetic
spec has 291 w:p, so the engine cannot see chapters 6, 7 and the appendices. To still exercise each capability,
this script (plain lxml, no Aspose) writes a smaller copy of the base that keeps the front matter, the top-level
chapters/appendices a ChangeSet's selectors name, and always the Glossary (literal xrefs live there). Other
chapters keep only their heading paragraphs (with their bookmarks), so numbering, the TOC and REF targets are
unchanged.

Usage: python make_probe_fixture.py <base.docx> <CR-0N.json> <out.docx>
"""
import json
import sys
import zipfile

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
q = lambda t: f"{{{W}}}{t}"
TOP_STYLES = {"Heading1", "AppendixHeading"}


def style(p):
    s = p.find(f"{q('pPr')}/{q('pStyle')}")
    return s.get(q("val")) if s is not None else ""


def text(p):
    return "".join(t.text or "" for t in p.iter(q("t")))


def main(base, cs_path, out):
    cs = json.load(open(cs_path, encoding="utf-8"))
    keep = {op["selector"]["heading_path"][0] for op in cs["ops"]} | {"Glossary"}
    zin = zipfile.ZipFile(base)
    root = etree.fromstring(zin.read("word/document.xml"))
    body = root.find(q("body"))
    current, dropped_marks, doomed = None, set(), []
    for child in list(body):
        if child.tag == q("p") and style(child) in TOP_STYLES:
            current = text(child).strip()
        is_heading = child.tag == q("p") and (style(child).startswith("Heading") or style(child) in TOP_STYLES)
        if current is not None and current not in keep and child.tag != q("sectPr") and not is_heading:
            doomed.append(child)
            dropped_marks |= {b.get(q("name")) for b in child.iter(q("bookmarkStart"))}
    for child in doomed:
        body.remove(child)
    first_toc = True
    for p in list(body.iter(q("p"))):
        if not style(p).startswith("TOC"):
            continue
        if first_toc:
            first_toc = False
            continue
        anchors = {h.get(q("anchor")) for h in p.iter(q("hyperlink"))}
        if anchors & dropped_marks:
            p.getparent().remove(p)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for item in zin.infolist():
            data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True) \
                if item.filename == "word/document.xml" else zin.read(item)
            zo.writestr(item, data)
    print(f"{out}: kept {sorted(keep)}; {len(list(root.iter(q('p'))))} w:p")


if __name__ == "__main__":
    main(*sys.argv[1:4])
