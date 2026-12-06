"""LibreOffice headless, used read-only: DOCX -> PDF. LibreOffice never writes the delivered DOCX.

TOC page numbers: export once, read the heading pages from the PDF outline LibreOffice writes, put them into
the PAGEREF results with lxml, export again. Repeat until stable (a TOC line can push pages).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader

from .finalize import set_pagerefs
from .ingest import index
from .ooxml import Package, q

SOFFICE = os.environ.get("SOFFICE", r"C:\Program Files\LibreOffice\program\soffice.exe")
PROFILE = Path(tempfile.gettempdir()) / "c1-oss-python-lo-profile"


def to_pdf(docx: Path, pdf: Path) -> None:
    with tempfile.TemporaryDirectory() as td:
        cmd = [SOFFICE, f"-env:UserInstallation={PROFILE.as_uri()}", "--headless", "--norestore",
               "--convert-to", "pdf:writer_pdf_Export", "--outdir", td, str(docx)]
        subprocess.run(cmd, check=True, capture_output=True, timeout=180)
        shutil.move(Path(td) / (docx.stem + ".pdf"), pdf)


def _norm(s: str) -> str:
    return " ".join(s.split()).lower()


def heading_pages(pkg: Package, pdf: Path) -> dict[str, int]:
    """_Toc bookmark name -> page, from the PDF outline (matched in document order by heading text)."""
    reader = PdfReader(pdf)

    def flat(items):
        for it in items:
            if isinstance(it, list):
                yield from flat(it)
            else:
                yield _norm(it.title), reader.get_destination_page_number(it) + 1

    outline = list(flat(reader.outline))
    idx = index(pkg)
    out, k = {}, 0
    for h in idx.headings:
        name = next((b.get(q("name")) for b in h.el.iter(q("bookmarkStart"))
                     if b.get(q("name"), "").startswith("_Toc")), None)
        want = _norm(h.text)
        while k < len(outline) and not outline[k][0].endswith(want):
            k += 1
        if k == len(outline):
            raise RuntimeError(f"heading {h.text!r} not in PDF outline")
        if name:
            out[name] = outline[k][1]
        k += 1
    return out


def paginate_and_export(clean: Package, clean_path: Path, rounds: int = 3) -> list[str]:
    pdf = clean_path.with_suffix(".pdf")
    log = []
    for i in range(rounds):
        to_pdf(clean_path, pdf)
        changed = set_pagerefs(clean, heading_pages(clean, pdf))
        log.append(f"round {i + 1}: {len(changed)} TOC page number(s) changed" + (f" {changed}" if changed else ""))
        if not changed:
            return log
        clean.save(clean_path)
    to_pdf(clean_path, pdf)
    return log
