"""Thin subprocess wrapper around docx-cli (bun-docx 0.29.0, built from source at commit 4f61487)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ENTRY = HERE / "docx-cli" / "dist" / "index.js"
AUTHOR = "Spec Engine"
STATS = {"calls": 0, "seconds": 0.0}


def _bun() -> str:
    """bun.exe itself, not the npm .cmd shim (cmd.exe would re-parse arguments containing quotes/commas)."""
    if os.environ.get("BUN_EXE"):
        return os.environ["BUN_EXE"]
    found = shutil.which("bun.exe") or shutil.which("bun")
    if found and found.lower().endswith((".cmd", ".ps1")) or found and not found.lower().endswith(".exe"):
        exe = Path(found).parent / "node_modules" / "bun" / "bin" / "bun.exe"
        if exe.exists():
            return str(exe)
    return found or "bun"


BUN = _bun()


class DocxCliError(RuntimeError):
    pass


def run(*args: str, stdin: str | None = None, check: bool = True) -> str:
    env = dict(os.environ, DOCX_AUTHOR=AUTHOR)
    t = time.perf_counter()
    p = subprocess.run([BUN, str(ENTRY), *map(str, args)], input=stdin, capture_output=True, text=True,
                       encoding="utf-8", env=env)
    STATS["calls"] += 1
    STATS["seconds"] += time.perf_counter() - t
    if check and p.returncode != 0:
        raise DocxCliError(f"docx {' '.join(map(str, args))} -> {p.returncode}: {p.stdout.strip()} {p.stderr.strip()}")
    return p.stdout


def ast(path: Path) -> dict:
    return json.loads(run("read", path, "--ast"))


def batch(cmd: str, path: Path, lines: list[dict], *extra: str) -> str:
    return run(cmd, path, "--batch", "-", *extra, stdin="\n".join(json.dumps(l) for l in lines) + "\n")
