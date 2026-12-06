"""SEPARATE post-process (not part of the engine): remove ONLY the known Aspose.Words evaluation-mode artifacts
from a directory of outputs, writing a copy to another directory. Used to measure how much of a scorer FAIL is
evaluation noise. It cannot restore content that evaluation mode truncated.

Known artifacts (observed with Aspose.Words for Python via .NET 26.11.0, no licence):
  DOCX  body: first paragraph "Created with an evaluation copy of Aspose.Words..." + hyperlink relationship
        body: paragraph "This document was truncated here because it was created in the Evaluation Mode."
        every header: anchored picture (watermark) -> header rels + word/media/imageN.png
        every footer: paragraph "Evaluation Only. Created with Aspose.Words. Copyright 2003-20xx Aspose Pty Ltd."
  PDF   same texts as rendered lines + one watermark image per page
PDF stripping uses PyMuPDF (AGPL; measurement only, never in the pipeline).

Usage: python strip_eval.py <in_dir> <out_dir>
"""
import re
import shutil
import sys
import zipfile
from pathlib import Path

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
q = lambda t: f"{{{W}}}{t}"
EVAL_TEXT = re.compile(r"^(Created with an evaluation copy of Aspose\.Words|Evaluation Only\. Created with Aspose\.Words"
                       r"|This document was truncated here because it was created in the Evaluation Mode)")
EVAL_LINK = "https://products.aspose.com/words/temporary-license/"


def _strip_part(xml, rels):
    root = etree.fromstring(xml)
    for p in list(root.iter(q("p"))):
        if EVAL_TEXT.match("".join(t.text or "" for t in p.iter(q("t")))):
            p.getparent().remove(p)
    images = {r.get("Id") for r in rels if r.get("Type").endswith("/image")}
    for d in list(root.iter(q("drawing"))):
        blips = [b for b in d.iter() if b.get(f"{{{R}}}embed") in images]
        anchor = d.find("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}anchor")
        if blips and anchor is not None and anchor.get("behindDoc") == "1":
            run = d.getparent()
            run.getparent().remove(run)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def strip_docx(src, dst):
    zin = zipfile.ZipFile(src)
    names = zin.namelist()
    out = {}
    dropped = set()
    for n in names:
        data = zin.read(n)
        if re.fullmatch(r"word/(header\d+|footer\d+|document)\.xml", n):
            rel_name = f"word/_rels/{Path(n).name}.rels"
            rels = etree.fromstring(zin.read(rel_name)) if rel_name in names else etree.Element("x")
            data = _strip_part(data, list(rels))
        out[n] = data
    # header rels whose only target was the watermark image; the image itself; the eval hyperlink rel
    for n in list(out):
        if re.fullmatch(r"word/_rels/header\d+\.xml\.rels", n):
            rels = etree.fromstring(out[n])
            for r in list(rels):
                if r.get("Type").endswith("/image") and f'r:embed="{r.get("Id")}"' not in out[n.replace("_rels/", "").replace(".rels", "")].decode():
                    dropped.add("word/" + r.get("Target"))
                    rels.remove(r)
            if len(rels):
                out[n] = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)
            else:
                del out[n]
        if n == "word/_rels/document.xml.rels":
            rels = etree.fromstring(out[n])
            for r in list(rels):
                if r.get("Target") == EVAL_LINK:
                    rels.remove(r)
            out[n] = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)
    for n in dropped:
        out.pop(n, None)
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in names:
            if n in out:
                zo.writestr(n, out[n])


def strip_pdf(src, dst):
    import pymupdf as fitz
    doc = fitz.open(src)
    for page in doc:
        for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
            if EVAL_TEXT.match(" ".join(text.split())):
                page.add_redact_annot(fitz.Rect(x0, y0, x1, y1))
        page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_NONE)
        for img in page.get_images(full=True):
            page.delete_image(img[0])
    doc.save(dst)


def main(src_dir, dst_dir):
    src_dir, dst_dir = Path(src_dir), Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    for f in sorted(src_dir.iterdir()):
        if f.suffix == ".docx":
            strip_docx(f, dst_dir / f.name)
        elif f.suffix == ".pdf":
            strip_pdf(f, dst_dir / f.name)
        else:
            shutil.copy(f, dst_dir / f.name)
        print("stripped", f.name)


if __name__ == "__main__":
    main(*sys.argv[1:3])
