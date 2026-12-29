#!/usr/bin/env python3
"""The one look of every page the kit writes for people: one style sheet (CSS), and the few building blocks a page is
made of: a section, a table, a tile with a number, a status badge, an empty state. A page uses these classes and
nothing else, so every page reads the same in light and dark, on a phone and on paper."""
import html
from team_core import read_time
import re
from datetime import datetime, timezone

# One type scale (--f*), one spacing scale (--s*), one small palette; dark values replace the light ones below.
CSS = """:root{--bg:#f6f7f9;--panel:#fff;--ink:#1b2430;--muted:#5b6675;--line:#d9dee5;--accent:#1f5fbf;--good:#17703a;--warn:#8a5a00;
--bad:#b3261e;--good-bg:#e3f4e8;--warn-bg:#fdf0d5;--bad-bg:#fbe4e2;--info-bg:#e2ecfb;--mute-bg:#eceff3;
--f0:.8125rem;--f1:.9375rem;--f2:1.125rem;--f3:1.5rem;--s1:4px;--s2:8px;--s3:16px;--s4:24px}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--panel:#1b212a;--ink:#e6eaf0;--muted:#a3adba;--line:#323b47;--accent:#8ab4f8;
--good:#7bd39a;--warn:#f0c36a;--bad:#f2928c;--good-bg:#173524;--warn-bg:#3d2f10;--bad-bg:#44201d;--info-bg:#1c2f4d;--mute-bg:#28303b}}
*{box-sizing:border-box}html{scroll-padding-top:56px}
body{margin:0;background:var(--bg);color:var(--ink);font:var(--f1)/1.5 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.page{max-width:76rem;margin:0 auto;padding:0 var(--s3) var(--s4)}
h1{font-size:var(--f3);line-height:1.25;margin:var(--s4) 0 var(--s2)}h2{font-size:var(--f2);margin:0 0 var(--s3)}
h3{font-size:var(--f1);margin:var(--s3) 0 var(--s2)}p{margin:0 0 var(--s2)}a{color:var(--accent)}
.lead{font-size:var(--f1)}.note,.empty{color:var(--muted);font-size:var(--f0)}.empty{font-style:italic}
.nav{position:sticky;top:0;z-index:2;display:flex;gap:var(--s3);overflow-x:auto;white-space:nowrap;background:var(--panel);
border-bottom:1px solid var(--line);padding:var(--s2) var(--s3);font-size:var(--f0)}.nav a{text-decoration:none}
.sec{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:var(--s3);margin:var(--s3) 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(11rem,1fr));gap:var(--s2)}
.tile{border:1px solid var(--line);border-radius:8px;padding:var(--s2) var(--s3);background:var(--bg)}
.tile .num{font-size:var(--f3);font-weight:600;line-height:1.25}.tile .lab{font-size:var(--f0);font-weight:600}
.tile .sub{font-size:var(--f0);color:var(--muted)}
.bar{background:var(--mute-bg);border-radius:4px;height:8px;margin-top:var(--s1);overflow:hidden;min-width:4rem}
.bar div{background:var(--good);height:8px}
.box{overflow-x:auto;max-width:100%}
table{border-collapse:collapse;width:100%;font-size:var(--f0)}
th,td{border-bottom:1px solid var(--line);padding:var(--s1) var(--s2);text-align:left;vertical-align:top;overflow-wrap:break-word;min-width:4rem}
th{color:var(--muted);font-weight:600;white-space:nowrap}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
td.w{min-width:14rem;overflow-wrap:anywhere}tr:target{background:var(--info-bg)}
.badge{display:inline-block;border-radius:10px;padding:0 var(--s2);font-size:var(--f0);font-weight:600;white-space:nowrap;border:1px solid currentColor}
.b-good{color:var(--good);background:var(--good-bg)}.b-warn{color:var(--warn);background:var(--warn-bg)}
.b-bad{color:var(--bad);background:var(--bad-bg)}.b-info{color:var(--accent);background:var(--info-bg)}
.b-mute{color:var(--muted);background:var(--mute-bg)}
details{margin:var(--s2) 0}summary{cursor:pointer;font-weight:600;padding:var(--s1) 0}summary h2{display:inline}
.find{font:inherit;font-size:var(--f0);padding:var(--s1) var(--s2);border:1px solid var(--line);border-radius:4px;background:var(--bg);
color:var(--ink);width:100%;max-width:24rem;margin-bottom:var(--s2)}
svg{display:block;max-width:none}svg text{font-size:12px;fill:var(--ink)}svg .lbl{fill:var(--muted);font-weight:600}
svg rect{fill:var(--bg);stroke:var(--line)}svg .now rect{fill:var(--info-bg);stroke:var(--accent)}svg path{fill:none;stroke:var(--muted)}
.foot{color:var(--muted);font-size:var(--f0);margin-top:var(--s4)}
@media print{.nav,.find{display:none}body{background:#fff;color:#000}.sec{border:0;padding:0;break-inside:auto}.box{overflow:visible}
tr{break-inside:avoid}a{color:inherit;text-decoration:none}}"""

EMPTY = "None."
MISSING = "not recorded"
A, Z = "\x02", "\x03"   # around a part that changes with the clock or with an agent's line: it never counts as a change of the page


def esc(value):
    return html.escape(str(value)).replace(A, "").replace(Z, "")


def vol(text):
    """Mark a part of the page that changes without the project changing: an age, the build time, an agent's line."""
    return A + str(text).replace(A, "").replace(Z, "") + Z


def settle(page):
    """The page as written, and the page without its marked parts: the second says if the project changed."""
    return page.replace(A, "").replace(Z, ""), re.sub(A + ".*?" + Z, "", page, flags=re.S)


parse = read_time   # a time that cannot be read is None, shown as "not recorded"


def when(text):
    """A recorded time in the one format of the page (the page names UTC once, at the top)."""
    at = parse(text)
    return at.strftime("%Y-%m-%d %H:%M") if at else MISSING


def span(seconds):
    """A length of time in plain words: 40 min, 5 h, 3 d."""
    minutes = int(max(seconds, 0) // 60)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h" if minutes < 48 * 60 else f"{minutes // 1440} d"


def age(text, at=None):
    """How long ago a recorded time was. It changes with the clock, so it is marked."""
    then = parse(text)
    return vol(span(((at or datetime.now(timezone.utc)) - then).total_seconds())) if then else MISSING


def badge(text, kind="mute"):
    """A status in words, with a colour that only repeats what the words say."""
    return f'<span class="badge b-{kind}">{esc(text)}</span>'


def empty(text=EMPTY):
    return f'<p class="empty">{esc(text)}</p>'


def bar(part, whole):
    return f'<div class="bar"><div style="width:{round(100 * part / whole) if whole else 0}%"></div></div>'


def tile(number, label, sub="", part=None, whole=None):
    """One number with its name; with part and whole, a bar under it."""
    return (f'<div class="tile"><div class="num">{number}</div><div class="lab">{esc(label)}</div>'
            + (f'<div class="sub">{sub}</div>' if sub else "") + (bar(part, whole) if whole is not None else "") + "</div>")


def table(heads, rows, numbers=(), wide=(), none=EMPTY, moving=()):
    """A table inside its own box, which scrolls sideways on a small screen. Cells are HTML already (escape with esc).
    `numbers` names the columns set to the right; `wide` the columns of long text, which wrap; `moving` the rows
    (by position) that come from an agent's own line and so are marked as a whole."""
    if not rows:
        return empty(none)
    kind = lambda i: ' class="n"' if i in numbers else ' class="w"' if i in wide else ""
    head = "".join(f"<th{kind(i)}>{esc(h)}" for i, h in enumerate(heads))
    body = "".join((vol if k in moving else str)("<tr>" + "".join(f"<td{kind(i)}>{cell}" for i, cell in enumerate(row)) + "\n") for k, row in enumerate(rows))
    return f'<div class="box"><table><thead><tr>{head}</thead><tbody>\n{body}</tbody></table></div>'


def section(ident, title, body, fold=False):
    if fold:
        return f'<details class="sec" id="{ident}"><summary><h2>{esc(title)}</h2></summary>\n{body}\n</details>\n'
    return f'<section class="sec" id="{ident}"><h2>{esc(title)}</h2>\n{body}\n</section>\n'


def page(title, head, sections, foot, script="", reload=0, folded=()):
    """A whole page: the title, a short bar of contents that stays in view, the sections, the foot.
    `sections` is a list of (id, title, body); those named in `folded` are closed until somebody opens them."""
    nav = "".join(f'<a href="#{i}">{esc(t)}</a>' for i, t, _ in sections)
    return (f'<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            + (f'<meta http-equiv="refresh" content="{int(reload)}">' if reload else "") + "\n"
            f"<title>{esc(title)}</title>\n<style>{CSS}</style></head>\n<body><nav class=\"nav\">{nav}</nav>\n<div class=\"page\">\n"
            f"<header>{head}</header>\n" + "".join(section(i, t, b, i in folded) for i, t, b in sections)
            + f'<footer class="foot">{foot}</footer>\n</div>{script}</body></html>')
