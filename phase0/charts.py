"""Draw the README charts from a run's numbers, in light and dark. Usage: python -m phase0.charts RUN"""
import statistics as st
import sys

from . import repos, score
from .report import load

ROWS = [("claude_search", "Claude Opus 5.5"), ("1.7b", "CodeScout 1.7B"), ("4b", "CodeScout 4B"), ("keyword", "Keyword search")]
THEMES = {"light": dict(bg="#ffffff", ink="#191919", soft="#666666", grid="#e6e6e6", local="#257de0", other="#a3a3a3", part="#84b9f3", none="#efefef"),
          "dark": dict(bg="#191919", ink="#efefef", soft="#9c9c9c", grid="#333333", local="#338ced", other="#7a7a7a", part="#1757ac", none="#383838")}


def svg(w, h, c, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Helvetica,Arial,sans-serif"><title>{title}</title>'
            f'<rect width="{w}" height="{h}" rx="8" fill="{c["bg"]}"/>{"".join(body)}</svg>\n')


def text(x, y, s, fill, size=13, anchor="start", weight=400):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>'


def accuracy(R, c):
    X0, W, y0, step = 160, 520, 96, 46
    x = lambda v: X0 + W * v
    b = [text(24, 34, "Neither local model gets close enough to Claude", c["ink"], 17, weight=600),
         text(24, 56, "File F1 on 50 real GitHub issues. Thin lines are 95% intervals.", c["soft"])]
    end = y0 + step * len(ROWS) - 8
    for v in (0, .25, .5, .75, 1):
        b += [f'<line x1="{x(v)}" x2="{x(v)}" y1="{y0 - 8}" y2="{end}" stroke="{c["grid"]}"/>', text(x(v), end + 18, f"{v:g}", c["soft"], 12, "middle")]
    for k, (m, name) in enumerate(ROWS):
        mean, lo, hi = score.mean_ci([r["score"]["file_f1"] for r in R[m].values()])
        y, f = y0 + k * step, c["local"] if m in ("1.7b", "4b") else c["other"]
        b += [text(X0 - 12, y + 16, name, c["ink"], 13, "end"),
              f'<path d="M{X0} {y}H{x(mean) - 4:.1f}q4 0 4 4v14q0 4 -4 4H{X0}z" fill="{f}"/>',
              f'<line x1="{x(lo):.1f}" x2="{x(hi):.1f}" y1="{y + 11}" y2="{y + 11}" stroke="{c["bg"]}" stroke-width="4"/>',
              f'<line x1="{x(lo):.1f}" x2="{x(hi):.1f}" y1="{y + 11}" y2="{y + 11}" stroke="{c["ink"]}" stroke-width="1.5"/>',
              text(X0 + W + 20, y + 16, f"{mean:.2f}", c["ink"], 14, weight=600)]
    bar = .9 * st.mean(r["score"]["file_f1"] for r in R["claude_search"].values())
    b += [f'<line x1="{x(bar):.1f}" x2="{x(bar):.1f}" y1="{y0 - 12}" y2="{end}" stroke="{c["ink"]}" stroke-width="1.5" stroke-dasharray="5 4"/>',
          text(x(bar), y0 - 18, f"needed to pass: {bar:.2f}", c["ink"], 12, "middle", 600)]
    return svg(760, end + 36, c, "File F1 by searcher, with the pass line", b)


def issues(R, c):
    X0, cell, gap, y0, step = 160, 9, 2, 102, 26
    b = [text(24, 34, "The 1.7B found none of the right files on 10 of 50 issues", c["ink"], 17, weight=600),
         text(24, 56, "Each column is one issue, easiest first. Claude found at least one right file every time.", c["soft"])]
    f1 = lambda m, i: R[m][i]["score"]["file_f1"]
    x = X0
    for part, name in (("verified", "SWE-bench Verified (25)"), ("live", "SWE-bench-Live (25)")):
        ids = sorted((i for i in R["1.7b"] if R["1.7b"][i]["set"] == part), key=lambda i: (-sum(f1(m, i) for m, _ in ROWS), i))
        b.append(text(x, y0 - 12, name, c["soft"], 12))
        for i in ids:
            for k, (m, _) in enumerate(ROWS):
                f = c["local"] if f1(m, i) > .999 else c["part"] if f1(m, i) > 0 else c["none"]
                b.append(f'<rect x="{x}" y="{y0 + k * step}" width="{cell}" height="18" rx="2" fill="{f}"/>')
            x += cell + gap
        x += 18
    b += [text(X0 - 12, y0 + k * step + 14, name, c["ink"], 13, "end") for k, (_, name) in enumerate(ROWS)]
    y, x = y0 + step * len(ROWS) + 12, X0
    for f, s, w in ((c["local"], "exactly the right files", 170), (c["part"], "partly right", 110), (c["none"], "none right", 90)):
        b += [f'<rect x="{x}" y="{y}" width="12" height="12" rx="2" fill="{f}"/>', text(x + 18, y + 10.5, s, c["ink"], 12)]
        x += w
    return svg(760, y + 32, c, "Outcome for each issue and searcher", b)


if __name__ == "__main__":
    R = {m: load(sys.argv[1], m) for m, _ in ROWS}
    assert sum(r["score"]["file_f1"] == 0 for r in R["1.7b"].values()) == 10 and all(r["score"]["file_f1"] for r in R["claude_search"].values()), "chart title is out of date"
    out = repos.ROOT / "assets"
    out.mkdir(exist_ok=True)
    for theme, c in THEMES.items():
        for name, draw in (("accuracy", accuracy), ("issues", issues)):
            (out / f"{name}-{theme}.svg").write_text(draw(R, c))
            print("wrote", out / f"{name}-{theme}.svg")
