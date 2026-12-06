"""Run CR-01..CR-05 through the engine.

  python run.py out                 real run on the full base docx (scored by spikes/shared/score.py)
  python run.py probe/out --probe   capability probe on per-CR trimmed fixtures (see make_probe_fixture.py)
"""
import json
import shutil
import sys
import time
from pathlib import Path

import engine

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "samples" / "synthetic" / "base" / "HPB-OPS-SPEC-014_v3.2.docx"
CS = ROOT / "spikes" / "shared" / "changesets"


def run_one(cr, base, out, drop=(), tag=""):
    lines = []
    log = lambda m: (lines.append(m), print(f"[{cr}{tag}] {m}"))
    cs = json.loads((CS / f"{cr}.json").read_text(encoding="utf-8"))
    t0 = time.time()
    try:
        engine.amend(str(base), cs, str(out / f"{cr}{tag}_tracked.docx"), str(out / f"{cr}{tag}_clean.docx"),
                     str(out / f"{cr}{tag}_clean.pdf"), log, drop_ops=drop)
        status = "OK"
    except engine.Blocked as b:
        status = f"BLOCKED: {b}"
        log(status)
    log(f"wall {time.time() - t0:.1f}s")
    return status, lines


def main():
    out = (HERE / sys.argv[1]).resolve()
    probe = "--probe" in sys.argv
    out.mkdir(parents=True, exist_ok=True)
    for n in range(1, 6):
        cr = f"CR-0{n}"
        base = HERE / "probe" / "fixtures" / f"{cr}_base.docx" if probe else BASE
        status, lines = run_one(cr, base, out)
        (out / f"{cr}.log.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    base = HERE / "probe" / "fixtures" / "CR-05_base.docx" if probe else BASE
    status, lines = run_one("CR-05", base, out, drop=("cr05-3",), tag="_noref")
    (out / "CR-05_noref-fix.result.txt").write_text(
        f"CR-05 run without op cr05-3 (base: {base.name})\nresult: {status}\n\nlog:\n" + "\n".join(lines) + "\n",
        encoding="utf-8")
    for f in out.glob("CR-05_noref_clean.*"):        # must never exist; remove if a bug produced it
        print("WARNING: noref run produced", f)


if __name__ == "__main__":
    main()
