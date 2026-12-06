"""Render each converted DOCX to PDF with LibreOffice headless, then PNG pages with pymupdf, and build
side-by-side sheets: original PDF page | converted page, for visual comparison.

Usage: python render_compare.py ORIGINAL.pdf NAME=file.docx [...]
Outputs: render/<NAME>.pdf, render/sheets/<NAME>_p<N>.png, render/pages.json (page counts)
"""
import json, os, subprocess, sys
from pathlib import Path
import pymupdf

SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"
HERE = Path(__file__).resolve().parent
OUT = HERE / "render"
PROFILE = (HERE / "lo_profile").as_uri()


def to_pdf(name, docx):
    tmp = OUT / "tmp" / name
    tmp.mkdir(parents=True, exist_ok=True)
    subprocess.run([SOFFICE, f"-env:UserInstallation={PROFILE}", "--headless", "--convert-to", "pdf",
                    "--outdir", str(tmp), str(docx)], check=True, capture_output=True, timeout=180)
    pdf = tmp / (Path(docx).stem + ".pdf")
    dst = OUT / f"{name}.pdf"
    os.replace(pdf, dst)
    return dst


def sheet(orig, conv, name, pno):
    """Original page left, converted page right (blank if the conversion has fewer pages)."""
    zoom = pymupdf.Matrix(0.9, 0.9)
    a = orig[pno].get_pixmap(matrix=zoom)
    b = conv[pno].get_pixmap(matrix=zoom) if pno < len(conv) else None
    w = a.width + (b.width if b else a.width) + 20
    h = max(a.height, b.height if b else 0)
    doc = pymupdf.open()
    page = doc.new_page(width=w, height=h)
    page.insert_image(pymupdf.Rect(0, 0, a.width, a.height), pixmap=a)
    if b:
        page.insert_image(pymupdf.Rect(a.width + 20, 0, a.width + 20 + b.width, b.height), pixmap=b)
    page.draw_line((a.width + 10, 0), (a.width + 10, h), color=(1, 0, 0), width=2)
    page.get_pixmap().save(OUT / "sheets" / f"{name}_p{pno + 1}.png")


def main():
    orig_path, specs = sys.argv[1], sys.argv[2:]
    (OUT / "sheets").mkdir(parents=True, exist_ok=True)
    orig = pymupdf.open(orig_path)
    pages = {"original_pdf": len(orig)}
    for spec in specs:
        name, docx = spec.split("=", 1)
        try:
            conv = pymupdf.open(to_pdf(name, docx))
        except Exception as e:
            pages[name] = f"render failed: {e!r}"
            continue
        pages[name] = len(conv)
        for pno in range(len(orig)):
            sheet(orig, conv, name, pno)
    (OUT / "pages.json").write_text(json.dumps(pages, indent=1))
    print(json.dumps(pages, indent=1))


if __name__ == "__main__":
    main()
