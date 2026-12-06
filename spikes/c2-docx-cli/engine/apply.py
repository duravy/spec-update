"""apply(resolved ops) -> tracked .docx, by driving docx-cli verbs; then restore untouched bytes (I1 glue)."""
from __future__ import annotations

import difflib
import re
import shutil
import zipfile
from html import unescape
from pathlib import Path

from lxml import etree

from . import dcli
from .resolve import Exact

TRACK = ("--track", "--author", dcli.AUTHOR)


def apply(ops: list[Exact], src: Path, dst: Path, base_for_bytes: Path | None = None) -> list[str]:
    """Bottom-up so each positional locator (from ONE read of src) is still valid when its verb runs.
    Tracked edits never remove blocks, so only later-in-document ids could shift, and those are done first."""
    shutil.copyfile(src, dst)
    log = []
    for r in sorted(ops, key=lambda r: r.order, reverse=True):
        a = r.action
        v = a["verb"]
        if v == "replace":
            dcli.run("edit", dst, "--at", a["at"], "--text", a["new"], *TRACK)
        elif v == "insert-row":
            # docx-cli splits --cells on "," with no escape: commas go in a second, tracked cell edit.
            first = [c if "," not in c else "" for c in a["cells"]]
            dcli.run("tables", "insert-row", dst, "--at", a["table"], "--position", str(a["position"]),
                     "--cells", ",".join(first), *TRACK)
            fills = [{"at": f"{a['table']}:r{a['position']}c{k}:p0", "text": c}
                     for k, c in enumerate(a["cells"]) if "," in c]
            if fills:
                dcli.batch("edit", dst, fills, *TRACK)
        elif v == "delete-row":
            dcli.run("tables", "delete-row", dst, "--at", f"{a['table']}:r{a['row']}", *TRACK)
        elif v == "insert":
            lines = []
            for blk in a["content"]:
                line = {a["side"]: a["anchor"], "text": blk["text"]}
                if blk["kind"] == "HEADING":
                    line["style"] = f"Heading{blk.get('level', 1)}"
                lines.append(line)
            dcli.batch("insert", dst, lines, *TRACK)
        elif v == "delete-section":
            locs = a["blocks"]
            paras = [l for l in locs if l.startswith("p")]
            if len(paras) != len(locs):
                raise NotImplementedError("section delete spanning a table: needs per-block deletes")
            dcli.run("delete", dst, "--at", f"{paras[0]}-{paras[-1]}" if len(paras) > 1 else paras[0], *TRACK)
        log.append(f"{r.op['op_id']}: {v} {a.get('at') or a.get('table') or a.get('anchor') or a.get('blocks')}")
    if fix_deleted_field_codes(dst):
        log.append("glue: instrText inside w:del renamed to w:delInstrText (docx-cli output is otherwise rejected by Word)")
    if base_for_bytes:
        restore_untouched_bytes(base_for_bytes, dst)
    return log


_DEL_INSTR = re.compile(rb"(<w:del [^>]*[^/]>(?:(?!</w:del>).)*?)<w:instrText\b([^>]*)>(.*?)</w:instrText>", re.S)


def fix_deleted_field_codes(path: Path) -> int:
    """docx-cli wraps a deleted field's runs in w:del but keeps w:instrText; Word requires w:delInstrText there and
    reports the file as corrupt otherwise (found by opening the output in Word manually)."""
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        data = {i.filename: z.read(i) for i in infos}
    doc, n = data["word/document.xml"], 0
    while True:
        doc, k = _DEL_INSTR.subn(rb"\1<w:delInstrText\2>\3</w:delInstrText>", doc)
        n += k
        if not k:
            break
    if not n:
        return 0
    data["word/document.xml"] = doc
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(tmp, "w") as zo:
        for i in infos:
            zo.writestr(i, data[i.filename])
    tmp.replace(path)
    return n


# ------------------------------------------------------------------------------------------------ I1 glue

_TOK = re.compile(rb"<[^>]*>|[^<]+")


def _norm_tok(t: bytes) -> bytes:
    if t.startswith(b"<"):
        if t.startswith(b"<?xml"):
            return b"<?xml?>"
        # <a></a> vs <a/> handled at token level by docx-cli only in core.xml; attributes keep their quoting
        return t
    s = unescape(t.decode("utf-8"))
    return s.strip("\r\n").encode("utf-8") if s.strip() == "" else s.encode("utf-8")


def splice(old: bytes, new: bytes) -> bytes:
    """Byte-restore: wherever docx-cli's re-serialisation equals the original after entity/whitespace normalisation,
    emit the ORIGINAL bytes. Only tokens that really changed come from docx-cli."""
    a, b = _TOK.findall(old), _TOK.findall(new)
    na, nb = [_norm_tok(x) for x in a], [_norm_tok(x) for x in b]
    out = []
    sm = difflib.SequenceMatcher(None, na, nb, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        out.extend(a[i1:i2] if op == "equal" else b[j1:j2])
    res = b"".join(out)
    m = re.match(rb"<\?xml[^>]*\?>(\r?\n)", old)       # docx-cli drops the newline after the XML declaration
    if m and not re.match(rb"<\?xml[^>]*\?>\r?\n", res):
        res = re.sub(rb"^(<\?xml[^>]*\?>)", lambda k: k.group(1) + m.group(1), res, count=1)
    return res


def _c14n(data: bytes) -> bytes:
    try:
        return etree.tostring(etree.fromstring(data), method="c14n")
    except etree.XMLSyntaxError:
        return data


def restore_untouched_bytes(base: Path, path: Path) -> dict:
    """Rewrite `path` with base's zip order/compression; parts that are XML-equal to base get base's bytes,
    document.xml gets token-level splicing. Returns which parts still differ."""
    zb, zn = zipfile.ZipFile(base), zipfile.ZipFile(path)
    new_names = [i.filename for i in zn.infolist() if not i.filename.endswith("/")]
    base_names = {i.filename for i in zb.infolist()}
    parts = {}
    for n in new_names:
        nb = zn.read(n)
        if n in base_names:
            ob = zb.read(n)
            if ob == nb or _c14n(ob) == _c14n(nb):
                nb = ob
            elif n.endswith(".xml"):
                sp = splice(ob, nb)
                if _c14n(sp) == _c14n(nb):   # splicing must never change meaning
                    nb = sp
        parts[n] = nb
    zb.close()
    zn.close()
    tmp = path.with_suffix(".tmp")
    with zipfile.ZipFile(base) as zb, zipfile.ZipFile(tmp, "w") as zo:
        for info in zb.infolist():
            if info.filename in parts:
                zo.writestr(info, parts.pop(info.filename))
        for n, data in parts.items():
            zo.writestr(n, data, compress_type=zipfile.ZIP_DEFLATED)
    tmp.replace(path)
    with zipfile.ZipFile(base) as zb, zipfile.ZipFile(path) as zn:
        return {"changed": [n for n in zn.namelist() if n in zb.namelist() and zb.read(n) != zn.read(n)]}
