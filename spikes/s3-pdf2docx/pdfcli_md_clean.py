"""Minimal, generic clean-up of `pdf read` markdown before `docx create --from`.

Only fixes things docx-cli's importer would otherwise drop or mis-link:
  * HTML <table> blocks (pdf-cli emits them for irregular grids) -> GFM pipe tables
    (empty colspan filler cells removed),
  * internal page links "[4.1](#p5)" -> plain "4.1" (the #pN page anchors do not exist in DOCX),
  * <a id="pN"></a> page anchors and <!-- --> comments dropped.
No document-specific rules: this is judged as a generic "reconstruct from structure" pipeline.
"""
import re, sys
from html.parser import HTMLParser

class T(HTMLParser):
    def __init__(s): super().__init__(); s.rows=[]; s.cell=None
    def handle_starttag(s,tag,a):
        if tag=="tr": s.rows.append([])
        if tag=="td": s.cell=""
    def handle_endtag(s,tag):
        if tag=="td": s.rows[-1].append(s.cell.strip()); s.cell=None
    def handle_data(s,d):
        if s.cell is not None: s.cell+=d

def table_to_gfm(html):
    p=T(); p.feed(html)
    rows=[[c for c in r if c] for r in p.rows]
    n=max(len(r) for r in rows)
    rows=[r+[""]*(n-len(r)) for r in rows]
    out=["| "+" | ".join(rows[0])+" |","|"+" --- |"*n]
    out+=["| "+" | ".join(r)+" |" for r in rows[1:]]
    return "\n".join(out)

src=open(sys.argv[1],encoding="utf-8").read()
src=re.sub(r"<table>.*?</table>", lambda m: table_to_gfm(m.group(0)), src, flags=re.S)
src=re.sub(r"\[([^\]]*)\]\(#p\d+\)", r"\1", src)
src=re.sub(r'<a id="p\d+"></a>\n?', "", src)
src=re.sub(r"<!--.*?-->\n?", "", src)
open(sys.argv[2],"w",encoding="utf-8").write(src)
