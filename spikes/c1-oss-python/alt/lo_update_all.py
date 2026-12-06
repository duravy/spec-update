"""ALTERNATIVE (measured, not used in the pipeline): let LibreOffice update all fields + indexes and save DOCX.

Run with LibreOffice's bundled Python (has `uno`):
  "C:\\Program Files\\LibreOffice\\program\\python.exe" alt/lo_update_all.py <in.docx> <out.docx> <out.pdf>
"""
import subprocess
import sys
import time
from pathlib import Path

import uno
from com.sun.star.beans import PropertyValue

SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.exe"


def prop(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def main(src, dst_docx, dst_pdf):
    profile = Path(dst_docx).resolve().parent / "_lo_alt_profile"
    proc = subprocess.Popen([SOFFICE, f"-env:UserInstallation={profile.as_uri()}", "--headless", "--norestore",
                             "--accept=socket,host=127.0.0.1,port=2083;urp;"])
    try:
        ctx = uno.getComponentContext()
        resolver = ctx.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", ctx)
        for _ in range(60):
            try:
                remote = resolver.resolve("uno:socket,host=127.0.0.1,port=2083;urp;StarOffice.ComponentContext")
                break
            except Exception:
                time.sleep(1)
        desktop = remote.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", remote)
        doc = desktop.loadComponentFromURL(Path(src).resolve().as_uri(), "_blank", 0, (prop("Hidden", True),))
        doc.getTextFields().refresh()
        idxs = doc.getDocumentIndexes()
        for i in range(idxs.getCount()):
            idxs.getByIndex(i).update()
        doc.getTextFields().refresh()
        doc.storeToURL(Path(dst_docx).resolve().as_uri(), (prop("FilterName", "MS Word 2007 XML"),))
        doc.storeToURL(Path(dst_pdf).resolve().as_uri(), (prop("FilterName", "writer_pdf_Export"),))
        doc.close(True)
    finally:
        proc.terminate()


if __name__ == "__main__":
    main(*sys.argv[1:4])
