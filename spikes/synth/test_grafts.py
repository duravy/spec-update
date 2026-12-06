"""Each graft proven on a mutated copy of the base. Run: python spikes/synth/test_grafts.py"""
import copy
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from engine.ingest import index                       # noqa: E402
from engine.ooxml import Package                      # noqa: E402
from engine.pipeline import amend, load_changeset     # noqa: E402
from engine.resolve import Blocked, resolve_all       # noqa: E402

BASE = HERE.parents[1] / "samples" / "synthetic" / "base" / "HPB-OPS-SPEC-014_v3.2.docx"
CS = HERE.parent / "shared" / "changesets"
TMP = Path(tempfile.mkdtemp(prefix="synth-grafts-"))
results = []


def check(name, cond, detail=""):
    results.append(cond)
    print(f"{'PASS' if cond else 'FAIL'}  {name}  {detail}")


def mutant(name, edit) -> Path:
    """Copy of the base whose document.xml is transformed by edit(str) -> str."""
    xml = zipfile.ZipFile(BASE).read("word/document.xml").decode("utf-8")
    new = edit(xml)
    assert new != xml, f"mutation {name} changed nothing"
    out = TMP / f"{name}.docx"
    with zipfile.ZipFile(BASE) as zi, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zo:
        for it in zi.infolist():
            zo.writestr(it, new.encode("utf-8") if it.filename == "word/document.xml" else zi.read(it))
    return out


# G1: malformed LLM selector blocks instead of crashing
cs = load_changeset(CS / "CR-01.json")
bad = copy.deepcopy(cs)
bad["ops"][0]["selector"]["table"] = None
try:
    r = resolve_all(bad, index(Package.open(BASE)))
    check("G1 malformed selector -> Blocked", isinstance(r, Blocked), getattr(r, "reasons", ""))
except Exception as e:  # noqa: BLE001
    check("G1 malformed selector -> Blocked", False, f"raised {type(e).__name__}: {e}")

# G2: another author's pending insertion inside the section CR-05 deletes -> BLOCKED, not silently kept
ins = ('<w:ins w:id="90001" w:author="Other Reviewer" w:date="2026-11-01T00:00:00Z"><w:r><w:t xml:space="preserve">'
       ' PENDING-INSERT</w:t></w:r></w:ins>')
p = mutant("g2", lambda x: x.replace("then securely destroyed.</w:t></w:r>", "then securely destroyed.</w:t></w:r>" + ins, 1))
res = amend(p, load_changeset(CS / "CR-05.json"))
check("G2 delete over pending w:ins -> BLOCKED", res.status == "BLOCKED" and "pending tracked insertion" in res.log[-1],
      res.log[-1])

# G3: a REF that was ALREADY dangling in the base must not block an unrelated CR
broken = ('<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> REF _Ref_gone \\h '
          '</w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>9.9</w:t></w:r>'
          '<w:r><w:fldChar w:fldCharType="end"/></w:r>')
p = mutant("g3", lambda x: x.replace("under dual control.</w:t></w:r>", "under dual control.</w:t></w:r>" + broken, 1))
res = amend(p, load_changeset(CS / "CR-01.json"))
check("G3 pre-existing dangling REF does not block CR-01", res.status == "OK", res.log[-1] if res.status != "OK" else "")
res = amend(p, load_changeset(CS / "CR-05.json", drop=("cr05-3",)))
check("G3 newly dangling REF still blocks (CR-05 w/o cr05-3)", res.status == "BLOCKED")


# G4: caption placed BELOW its table still anchors; a caption touching two tables is ambiguous -> NotFound
def move_caption_below(x: str, caption: str) -> str:
    cap = re.search(r'<w:p [^>]*>(?:(?!</w:p>).)*?' + re.escape(caption) + r'(?:(?!</w:p>).)*?</w:p>', x, re.S)
    cap_xml = cap.group(0)
    start = cap_xml.rfind("<w:p ")                       # innermost paragraph holding the caption
    cap_xml = cap_xml[start:]
    i = x.index(cap_xml)
    x = x[:i] + x[i + len(cap_xml):]
    tbl_end = x.index("</w:tbl>", i) + len("</w:tbl>")
    return x[:tbl_end] + cap_xml + x[tbl_end:]


p = mutant("g4", lambda x: move_caption_below(x, ": Fee schedule"))
idx = index(Package.open(p))
fee = [t for t in idx.tables if t.caption == "Fee schedule"]
check("G4 caption below table is attributed", len(fee) == 1 and fee[0].rows[0].key == "Domestic wire fee")
res = amend(p, load_changeset(CS / "CR-03.json"))
check("G4 CR-03 applies with the fee caption below its table", res.status == "OK")

print(f"\n{sum(results)}/{len(results)} graft checks pass   (mutants in {TMP})")
sys.exit(0 if all(results) else 1)
