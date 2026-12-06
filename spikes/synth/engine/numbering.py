"""Evaluate list numbering (numbering.xml + style-linked numPr) to the label Word would display.

Scope (stated, not hidden): numPr from paragraph or style chain (basedOn), numId 0 = off, abstractNum via
w:num (+ numStyleLink one hop), startOverride, lvlRestart, isLgl, the common numFmts. Counters are kept per
abstractNum (Word continues a list across w:num instances that share one abstractNum unless overridden).
Not handled: legacy numbering, w:lvlOverride/w:lvl full redefinition, numbering in headers/footers.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable

from .ooxml import local, q, wval


class Styles:
    def __init__(self, styles_root):
        self.by_id = {s.get(q("styleId")): s for s in styles_root.findall(q("style"))}
        self.by_name = {}
        self.default_para = None
        for sid, s in self.by_id.items():
            name = wval(s.find(q("name")))
            if name:
                self.by_name[name.lower()] = sid
            if s.get(q("type")) == "paragraph" and s.get(q("default")) == "1":
                self.default_para = sid

    def para_style(self, p) -> str | None:
        return wval(p.find(f"{q('pPr')}/{q('pStyle')}")) or self.default_para

    def chain(self, sid: str | None):
        seen = set()
        while sid and sid in self.by_id and sid not in seen:
            seen.add(sid)
            s = self.by_id[sid]
            yield s
            sid = wval(s.find(q("basedOn")))

    def ppr_value(self, p, path: str):
        """First match of pPr/<path> on the paragraph, then up its style chain."""
        el = p.find(f"{q('pPr')}/{path}")
        if el is not None:
            return el
        for s in self.chain(self.para_style(p)):
            el = s.find(f"{q('pPr')}/{path}")
            if el is not None:
                return el
        return None

    def outline_level(self, p) -> int | None:
        v = wval(self.ppr_value(p, q("outlineLvl")))
        return None if v is None or int(v) > 8 else int(v)


def _fmt(n: int, fmt: str) -> str:
    if fmt in ("upperLetter", "lowerLetter"):
        s, k = "", n
        while k > 0:
            k, r = divmod(k - 1, 26)
            s = chr(65 + r) + s
        return s if fmt == "upperLetter" else s.lower()
    if fmt in ("upperRoman", "lowerRoman"):
        vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
                (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
        s, k = "", n
        for v, sym in vals:
            while k >= v:
                s, k = s + sym, k - v
        return s if fmt == "upperRoman" else s.lower()
    if fmt == "decimalZero":
        return f"{n:02d}"
    if fmt == "none":
        return ""
    return str(n)


class Numbering:
    def __init__(self, numbering_root, styles: Styles):
        self.styles = styles
        self.abstract = {a.get(q("abstractNumId")): a for a in numbering_root.findall(q("abstractNum"))}
        self.nums = {n.get(q("numId")): n for n in numbering_root.findall(q("num"))}

    def _abstract_for(self, num_id: str):
        num = self.nums.get(num_id)
        if num is None:
            return None, None
        a = self.abstract.get(wval(num.find(q("abstractNumId"))))
        link = wval(a.find(q("numStyleLink"))) if a is not None else None
        if link:   # one hop through a numbering style
            st = self.styles.by_id.get(link)
            nid = wval(st.find(f"{q('pPr')}/{q('numPr')}/{q('numId')}")) if st is not None else None
            if nid and nid != num_id:
                return self._abstract_for(nid)[0], num
        return a, num

    def num_pr(self, p) -> tuple[str, int] | None:
        """(numId, ilvl) in effect for p, or None."""
        num_id = wval(self.styles.ppr_value(p, f"{q('numPr')}/{q('numId')}"))
        if num_id in (None, "0"):
            return None
        ilvl = wval(self.styles.ppr_value(p, f"{q('numPr')}/{q('ilvl')}"))
        if ilvl is None:   # style linked from a level via lvl/pStyle
            a, _ = self._abstract_for(num_id)
            sid = self.styles.para_style(p)
            ilvl = "0"
            if a is not None:
                for lvl in a.findall(q("lvl")):
                    if wval(lvl.find(q("pStyle"))) == sid:
                        ilvl = lvl.get(q("ilvl"))
        return num_id, int(ilvl)

    def labels(self, paragraphs: Iterable, visible: Callable = lambda p: True) -> dict:
        """Map paragraph element -> displayed number label (e.g. '4.3', 'Appendix A')."""
        counters: dict[str, dict[int, int]] = {}
        started: set[str] = set()
        out = {}
        for p in paragraphs:
            if not visible(p):
                continue
            np_ = self.num_pr(p)
            if np_ is None:
                continue
            num_id, ilvl = np_
            a, num = self._abstract_for(num_id)
            if a is None:
                continue
            lvls = {int(l.get(q("ilvl"))): l for l in a.findall(q("lvl"))}
            if ilvl not in lvls:
                continue
            key = a.get(q("abstractNumId"))
            ctr = counters.setdefault(key, {})
            starts = {k: int(wval(l.find(q("start"))) or 1) for k, l in lvls.items()}
            if num_id not in started and num is not None:
                started.add(num_id)
                for ov in num.findall(q("lvlOverride")):
                    so = wval(ov.find(q("startOverride")))
                    if so is not None:
                        k = int(ov.get(q("ilvl")))
                        starts[k] = int(so)
                        ctr[k] = int(so) - 1
            ctr[ilvl] = ctr.get(ilvl, starts[ilvl] - 1) + 1
            for k, l in lvls.items():
                if k <= ilvl:
                    continue
                rv = wval(l.find(q("lvlRestart")))
                restart_after = k if rv is None else int(rv)
                if ilvl < restart_after:
                    ctr.pop(k, None)
            lvl = lvls[ilvl]
            text = wval(lvl.find(q("lvlText"))) or ""
            legal = lvl.find(q("isLgl")) is not None
            for k in range(9):
                token = f"%{k + 1}"
                if token in text and k in lvls:
                    n = ctr.get(k, starts[k])
                    fmt = "decimal" if legal else (wval(lvls[k].find(q("numFmt"))) or "decimal")
                    text = text.replace(token, _fmt(n, fmt))
            out[p] = text
        return out
