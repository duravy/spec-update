"""Aspose eval mode converts only 4 pages: re-score its text against the reference cut at the end of page 4
(end of section 3.5), so the comparison is about quality, not the page cap."""
import difflib, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from score_conversion import Docx

ref = Docx(Path(sys.argv[1])).words()
cut = max(i for i, w in enumerate(ref) if w.startswith("HPB-REC-POL-004")) + 1
ref = [w.lower() for w in ref[:cut]]
for p in sys.argv[2:]:
    c = [w.lower() for w in Docx(Path(p)).words()]
    c = [w for w in c if w not in {"evaluation", "only.", "created", "with", "aspose.pdf.", "copyright", "2002-2026", "aspose", "pty", "ltd."}]
    sm = difflib.SequenceMatcher(None, ref, c, autojunk=False)
    m = sum(b.size for b in sm.get_matching_blocks())
    print(f"{Path(p).name}: recall {m/len(ref):.3f} precision {m/len(c):.3f} (ref words p1-4: {len(ref)})")
