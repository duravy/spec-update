"""Run CR-01..CR-05 (+ CR-05 without cr05-3) and write spikes/c1-oss-python/out/."""
from __future__ import annotations

import sys
import time
from pathlib import Path

from engine.pipeline import amend, load_changeset

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / "samples/synthetic/base/HPB-OPS-SPEC-014_v3.2.docx"
CS = ROOT / "spikes/shared/changesets"
OUT = HERE / "out"


def run(cr: str, drop=(), suffix="", pdf=True) -> str:
    t0 = time.perf_counter()
    res = amend(BASE, load_changeset(CS / f"{cr}.json", drop))
    if res.tracked is not None and not suffix:
        res.tracked.save(OUT / f"{cr}_tracked.docx")
    if res.clean is not None and not suffix:
        clean_path = OUT / f"{cr}_clean.docx"
        res.clean.save(clean_path)
        if pdf:
            from engine.lo import paginate_and_export
            res.log += ["pdf:"] + [f"  {l}" for l in paginate_and_export(res.clean, clean_path)]
    res.log.append(f"status: {res.status}  ({time.perf_counter() - t0:.2f}s)")
    text = "\n".join([f"{cr}{suffix}"] + res.log) + "\n"
    (OUT / f"{cr}{suffix or ''}.log.txt").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    pdf = "--no-pdf" not in sys.argv
    for cr in ["CR-01", "CR-02", "CR-03", "CR-04", "CR-05"]:
        print(run(cr, pdf=pdf))
    txt = run("CR-05", drop=("cr05-3",), suffix="_noref-fix", pdf=False)
    (OUT / "CR-05_noref-fix.result.txt").write_text(txt, encoding="utf-8")
    (OUT / "CR-05_noref-fix.log.txt").unlink(missing_ok=True)
    print(txt)
