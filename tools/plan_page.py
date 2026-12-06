"""Render docs/implementation-plan.md as one self-contained HTML page with a dependency-graph SVG.

Run: python tools/plan_page.py   (needs: pip install markdown==3.7)
"""
import html
import re
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "implementation-plan.md"
OUT = ROOT / "docs" / "implementation-plan.html"

# ---- dependency graph -------------------------------------------------------
LANES = [("Shared", 0), ("Track A", 1), ("Track B", 2), ("Track C", 3), ("Integration", 4)]
LANE_TOP, LANE_H, X0, COL_W, NODE_W, NODE_H = 14, 84, 118, 104, 88, 30
# id: (lane, column, sub-row, gated)
NODES = {
    "PR-0": (0, 0, 0, True),
    "F2": (1, 2, 0, False), "A1": (1, 3, 0, False), "A4": (1, 3, 1, False), "A2": (1, 4, 0, False),
    "A3": (1, 5, 0, False), "A5": (1, 4, 1, True), "A6": (1, 5, 1, False),
    "F1": (2, 1, 0, False), "B1": (2, 3, 0, True), "B2": (2, 4, 0, True), "B3": (2, 4, 1, True), "B4": (2, 5, 0, False),
    "F3": (3, 1, 0, False), "C1": (3, 3, 0, False), "C2": (3, 3, 1, False), "C3": (3, 4, 0, True),
    "C4": (3, 5, 0, False), "C5": (3, 2, 1, True),
    "INT-1": (4, 6, 0, True), "INT-2": (4, 7, 0, False), "INT-3": (4, 8, 0, True),
}
EDGES = [("PR-0", "F1"), ("PR-0", "F3"), ("F1", "F2"), ("F2", "A1"), ("F2", "A4"), ("F2", "B1"), ("F2", "C1"),
         ("F2", "C2"), ("F2", "C3"), ("A1", "A2"), ("A1", "A3"), ("A4", "A5"), ("A5", "A6"), ("A1", "A6"),
         ("B1", "B2"), ("B1", "B3"), ("B2", "B4"), ("B3", "B4"), ("F3", "C5"), ("C3", "C4"),
         ("A1", "INT-1"), ("B3", "INT-1"), ("C1", "INT-1"), ("C2", "INT-1"), ("C3", "INT-1"), ("C4", "INT-1"),
         ("INT-1", "INT-2"), ("INT-1", "INT-3")]


def _box(n):
    lane, col, sub, _ = NODES[n]
    x = X0 + col * COL_W
    y = LANE_TOP + lane * LANE_H + 8 + sub * 38
    return x, y


def graph_svg() -> str:
    w = X0 + 9 * COL_W + 8
    h = LANE_TOP + len(LANES) * LANE_H + 6
    out = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="PR dependency graph: PR-0 contracts, then '
           'foundation PRs F1 to F3, then tracks A, B and C in parallel, joining at INT-1.">',
           '<defs><marker id="ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" '
           'orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 z" fill="currentColor"/></marker></defs>']
    for i, (name, lane) in enumerate(LANES):
        y = LANE_TOP + lane * LANE_H
        out.append(f'<rect class="lane{i % 2}" x="0" y="{y}" width="{w}" height="{LANE_H - 4}"/>')
        out.append(f'<text class="lanelabel" x="12" y="{y + LANE_H / 2}">{name}</text>')
    for a, b in EDGES:
        ax, ay = _box(a)
        bx, by = _box(b)
        x1, y1, x2, y2 = ax + NODE_W, ay + NODE_H / 2, bx - 3, by + NODE_H / 2
        mx = (x1 + x2) / 2
        out.append(f'<path class="edge" d="M{x1},{y1} C{mx},{y1} {mx},{y2} {x2},{y2}" marker-end="url(#ah)"/>')
    for n, (_, _, _, gated) in NODES.items():
        x, y = _box(n)
        out.append(f'<rect class="node{" gated" if gated else ""}" x="{x}" y="{y}" width="{NODE_W}" '
                   f'height="{NODE_H}" rx="3"/>')
        out.append(f'<text class="nodelabel" x="{x + NODE_W / 2}" y="{y + NODE_H / 2 + 4}">{n}</text>')
    out.append("</svg>")
    return "".join(out)


# ---- markdown body ----------------------------------------------------------
def body_html(md: str) -> tuple[str, list[tuple[str, str]]]:
    md = re.sub(r"```\nPR-0 ─┬─.*?```\n", "The figure at the top of this page draws this graph.\n", md, flags=re.S)
    md = md.split("\n", 1)[1]                       # drop the H1; the header band carries the title
    h = markdown.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
    h = h.replace("<li>[ ] ", '<li class="task"><span class="box" aria-hidden="true"></span>')
    h = h.replace("<table>", '<div class="scroll"><table class="stack">').replace("</table>", "</table></div>")
    h = h.replace("<pre>", '<div class="code"><button class="copy" type="button">Copy</button><pre>')
    h = h.replace("</pre>", "</pre></div>")
    nav = []

    def anchor(m):
        title = re.sub(r"<[^>]+>", "", m.group(1))
        slug = re.sub(r"[^a-z0-9]+", "-", html.unescape(title).lower()).strip("-")
        nav.append((slug, title.split(":")[0]))
        return f'<h2 id="{slug}">{m.group(1)}</h2>'

    h = re.sub(r"<h2>(.*?)</h2>", anchor, h)
    return h, nav


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Spec engine build plan</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;700&family=JetBrains+Mono:wght@400&display=swap" rel="stylesheet">
<style>
/* VOICE: an engineering build plan, calm and exact, every decision and owner kept.
   IDEA: an architect's monograph sheet: the dependency drawing is the plate, the text is the specification.
   PICTURE: the PR dependency graph in five lanes; review-gated PRs in safety yellow.
   COLOUR and TYPE: white, black, concrete planes, safety yellow on gated nodes only; Hanken Grotesk.
   LAYOUT: modest title top-left, the plate full width, then one text column with a row of section links. */
:root{color-scheme:light dark;--bg:light-dark(#ffffff,#1a1a19);--ink:light-dark(#111111,#ecebe6);--mute:light-dark(#55554f,#a9a8a0);
--plane:light-dark(#d8d8d4,#2b2b29);--plane2:light-dark(#ececea,#232322);--rule:light-dark(#c4c4bf,#3a3a37);--yel:#ffe600;--code:light-dark(#f4f4f2,#222221)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.6 "Hanken Grotesk",system-ui,sans-serif;overflow-x:clip}
.band{padding:clamp(28px,4vw,64px) max(5vw,16px)}
header.band{padding-bottom:20px}
h1{font-size:clamp(32px,4.6vw,50px);line-height:1.05;margin:0 0 14px;font-weight:700;text-wrap:balance;max-width:20ch}
.lede{max-width:66ch;margin:0;color:var(--ink);font-size:18px}
.meta{color:var(--mute);font-size:14px;margin-top:10px}
.facts{display:flex;flex-wrap:wrap;gap:10px 34px;margin:26px 0 0;padding:0;list-style:none}
.facts b{display:block;font-size:30px;line-height:1.1}.facts span{color:var(--mute);font-size:14px}
.plate{background:var(--plane2);padding:22px max(5vw,16px) 18px}
.plate figure{margin:0 auto;max-width:1240px}
.plate .scroll{overflow-x:auto}
.plate svg{display:block;width:100%;min-width:760px;height:auto;color:var(--ink);font-family:"Hanken Grotesk",sans-serif}
.lane0{fill:var(--plane2)}.lane1{fill:var(--plane)}
.lanelabel{font-size:13px;font-weight:700;fill:currentColor;dominant-baseline:middle}
.edge{fill:none;stroke:currentColor;stroke-width:1.1;opacity:.55}
.node{fill:var(--bg);stroke:currentColor;stroke-width:1.2}.node.gated{fill:var(--yel);stroke:#111}
.nodelabel{font-size:13px;font-weight:700;text-anchor:middle;fill:currentColor}
.gated+.nodelabel{fill:#111}
figcaption{font-size:14px;color:var(--mute);margin-top:10px;max-width:90ch}
.key{display:inline-block;width:14px;height:11px;background:var(--yel);border:1px solid #111;vertical-align:-1px;margin-right:6px}
nav.scroll{display:flex;gap:6px;overflow-x:auto;padding:10px max(5vw,16px);border-bottom:1px solid var(--rule);background:var(--bg)}
nav a{flex:none;color:var(--ink);text-decoration:none;font-size:14px;padding:8px 12px;border:1px solid var(--rule);border-radius:3px;min-height:40px;display:flex;align-items:center}
nav a:hover,nav a:focus-visible{background:var(--plane);outline:none}
@media(min-width:900px){nav.scroll{position:sticky;top:0;z-index:2}}
main{padding:8px max(5vw,16px) 80px}
article{max-width:880px}
h2{font-size:28px;line-height:1.15;margin:56px 0 12px;padding-top:14px;border-top:2px solid var(--ink)}
h3{font-size:19px;margin:34px 0 8px}
p,li{max-width:72ch}
a{color:inherit}
hr{border:0;border-top:1px solid var(--rule);margin:48px 0}
code{font-family:"JetBrains Mono",ui-monospace,monospace;font-size:.86em;background:var(--code);padding:1px 4px;border-radius:2px;overflow-wrap:anywhere}
.code{position:relative;margin:16px 0}
pre{overflow-x:auto;background:var(--code);padding:16px;border-left:3px solid var(--ink);font-size:13.5px;line-height:1.5;margin:0}
pre code{background:none;padding:0;overflow-wrap:normal}
.copy{position:absolute;top:8px;right:8px;font:500 13px "Hanken Grotesk",sans-serif;min-height:32px;padding:4px 12px;background:var(--bg);color:var(--ink);border:1px solid var(--rule);border-radius:3px;cursor:pointer}
.copy:focus-visible{outline:2px solid var(--ink)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:15px;margin:14px 0}
th{text-align:left;font-weight:700;border-bottom:2px solid var(--ink);padding:8px 10px 6px 0;vertical-align:bottom}
td{border-bottom:1px solid var(--rule);padding:8px 10px 8px 0;vertical-align:top}
li.task{list-style:none;margin-left:-22px;padding-left:26px;text-indent:-26px}
.box{display:inline-block;width:14px;height:14px;border:1.5px solid var(--ink);border-radius:2px;margin-right:12px;vertical-align:-2px}
strong{font-weight:700}
@media(max-width:600px){table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px}.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em;text-align:start}.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;white-space:normal;color:var(--mute)}.stack td:empty{display:none}}
</style><script>new MutationObserver(()=>{for(const c of document.querySelectorAll('.stack td:not([data-l])')){let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}).observe(document,{childList:true,subtree:true})</script></head><body>
<header class="band">
<h1>Spec engine build plan: one contract PR, then three tracks in parallel</h1>
<p class="lede">The open-source engine chosen by the arena (Python and lxml, 25/25 on the neutral scorer) becomes the product. PR-0 fixes every type that crosses a track boundary and checks in golden fixtures, so tracks A, B and C each build against files, never against each other's code.</p>
<p class="meta">Plan v1, 2026-12-06. Source of truth: <code>docs/implementation-plan.md</code> in the repo (commit <code>cd683b8</code> is the base). Nothing is implemented yet.</p>
<ul class="facts"><li><b>22</b><span>PRs, landing order below</span></li><li><b>3</b><span>independent tracks after week 1</span></li><li><b>25/25</b><span>scorer gate at integration</span></li><li><b>0.8&nbsp;s</b><span>perf ceiling per CR (baseline 0.40&nbsp;s)</span></li></ul>
</header>
<section class="plate"><figure><div class="scroll">__SVG__</div>
<figcaption><span class="key"></span>Yellow PRs wait for a human gate: an SME opening the tracked file in Word, an SME certifying a migration, or the operator reviewing the LLM prompt. Arrows point from a dependency to the PR that needs it. C1 and C3 also need F3.</figcaption></figure></section>
<nav class="scroll" aria-label="Sections">__NAV__</nav>
<main><article>__BODY__</article></main>
<script>{for(const b of document.querySelectorAll('.copy')){b.addEventListener('click',async()=>{const t=b.parentElement.querySelector('pre').innerText;try{await navigator.clipboard.writeText(t);b.textContent='Copied'}catch(e){b.textContent='Select and copy'}setTimeout(()=>{b.textContent='Copy'},1600)})}}</script>
</body></html>
"""


def main():
    body, nav = body_html(SRC.read_text(encoding="utf-8"))
    nav_html = "".join(f'<a href="#{s}">{html.escape(html.unescape(t))}</a>' for s, t in nav)
    OUT.write_text(PAGE.replace("__SVG__", graph_svg()).replace("__NAV__", nav_html).replace("__BODY__", body),
                   encoding="utf-8")
    print(f"wrote {OUT} ({OUT.stat().st_size:,} bytes, {len(nav)} sections)")


if __name__ == "__main__":
    main()
