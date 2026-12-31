#!/usr/bin/env python3
"""The upper part of the owner's health page: one number first, then who does what. top(facts) makes it from a plain dict
and reads no record. Everything in `facts` is somebody's text: it is escaped (team_page.esc) and cut to a length, a time is
read or named as not recorded, a number is a number or "not known". No text of `facts` ever stands inside the script.
Without script the part is a complete list with times in UTC; the script turns the times into the reader's zone, counts the
ages, and shows the filters. What changes without the project changing (ages, the lines of the roles) is marked with vol.

facts: done, total, percent, in_work, not_started, on_main: whole numbers; records_time: "2026-01-31 09:30 UTC", as every
time here; sentence: a text; done_dates: a time for each finished task; questions: texts;
team: [{role, doing, state: "blocked", "resting" or anything else, updated, until}];
tasks: [{id, title, step, group: a key of GROUPS, role, updated}]; latest: [{role, text, updated}], the newest first."""
import re
from datetime import datetime, timedelta, timezone

from team_page import CSS, MISSING, esc, parse, vol

GROUPS = (("build", "Being built"), ("review", "In review"), ("accept", "Acceptance"), ("docs", "Documents"))
OTHER = ("other", "Other")   # a task with a group that is not in the table is still shown and counted
LATEST = 20                  # lines of the latest activity
WIDE, HIGH = 1000, 200       # the drawing's own units; the browser stretches it to the width of the page
UNKNOWN = "not known"

STYLE = """:root{color-scheme:light dark}:root[data-theme=light]{color-scheme:light;%s}:root[data-theme=dark]{color-scheme:dark;%s}
.top{padding-top:var(--s3);margin-bottom:var(--s4)}.top *{min-width:0}.top [hidden]{display:none!important}
.top h1{font-size:clamp(2rem,6vw,3.25rem);line-height:1.05;letter-spacing:-.02em;margin:var(--s3) 0 10px;text-wrap:balance}
.top h2{font-size:1.375rem;line-height:1.2;margin:40px 0 12px}.top p{margin:0;overflow-wrap:anywhere}
.top .soft,.top small{color:var(--muted);font-size:.875rem}.top .say{font-size:1.125rem;max-width:68ch;margin-top:12px}
.top ul{list-style:none;margin:0;padding:0}.top .box1,.top .rows,.top .team li{background:var(--panel);border:1px solid var(--line);border-radius:6px}
.top .box1{padding:16px 20px;margin:0}.top section.box1{margin:20px 0}.top .box1 h2{margin:0 0 8px}.top section.box1 a{display:inline-block;margin-top:8px}.top .box1 li+li{margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}.top .box1 li{overflow-wrap:anywhere}
.top .chart{margin-top:var(--s4)}.top .plot{position:relative;height:180px;margin:34px 6px 6px 0;border-top:1px dashed var(--muted);border-bottom:1px solid var(--line);touch-action:pan-y}
.top .plot svg{width:100%%;height:100%%;overflow:visible}.top .plot path{fill:none;stroke:var(--accent);stroke-width:2.5;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.top .plot .area{fill:var(--accent);fill-opacity:.12;stroke:none}.top .all,.top .count,.top .end,.top .line,.top .tip{position:absolute}
.top .all{left:0;top:-26px}.top .count{right:-6px;transform:translateY(-34px);font-weight:700}
.top .end{width:11px;height:11px;margin:-6px;border-radius:50%%;background:var(--accent);border:2px solid var(--panel);box-sizing:content-box}
.top .line{top:0;bottom:0;width:1px;background:var(--ink)}.top .tip{bottom:8px;background:var(--ink);color:var(--panel);padding:4px 9px;border-radius:4px;font-size:.875rem;white-space:nowrap;pointer-events:none}
.top .axis{display:flex;justify-content:space-between;gap:var(--s3)}
.top dl{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:8px 0 0}
.top dl div{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:14px 20px;display:flex;flex-direction:column-reverse;justify-content:flex-end}
.top dt{color:var(--muted)}.top dd{margin:0;font-size:2rem;font-weight:700;line-height:1.1}.top dd.no{font-size:1.125rem;line-height:1.95}
.top .team{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%%,330px),1fr));gap:8px}.top .team li{padding:14px 18px}
.top .team b{display:flex;align-items:center;gap:8px;overflow-wrap:anywhere}.top .dot{width:10px;height:10px;border-radius:50%%;flex:none;border:2px solid var(--muted)}
.top .live{background:var(--good);border-color:var(--good)}.top .stop{background:var(--bad);border-color:var(--bad);border-radius:2px}.top .rest{background:var(--warn);border-color:var(--warn);height:4px;border-radius:2px}
.top .stop-text{color:var(--bad);font-weight:600}.top .rest-text{color:var(--warn);font-weight:600}.top .over{color:var(--muted)}.top time{white-space:nowrap}.top .axis time{white-space:normal}.top .axis time+time{text-align:end}
.top .tools{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}
.top button,.top input{font:inherit;min-height:44px;padding:0 14px;border:1px solid var(--muted);border-radius:4px;background:var(--panel);color:var(--ink)}
.top button{cursor:pointer}.top button[aria-pressed=true]{background:var(--ink);color:var(--panel);border-color:var(--ink)}.top input{flex:1 1 220px}.top input::placeholder{color:var(--muted);opacity:1}
.top :focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.top .rows li{display:grid;grid-template-columns:84px minmax(0,1fr) 170px 140px 160px;gap:4px 16px;padding:12px 20px;border-top:1px solid var(--line);align-items:baseline}
.top .rows li:first-child{border-top:0}.top .rows span,.top .rows b{overflow-wrap:anywhere}.top .rows .meta{display:contents}.top .work small{text-align:end}
.top .rows.news li{grid-template-columns:160px 150px minmax(0,1fr)}.top .none{padding:12px 20px}
.top .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%%);white-space:nowrap}
@media(max-width:760px){.top dl{grid-template-columns:repeat(2,minmax(0,1fr))}.top dl div,.top .box1{padding:14px 16px}
.top .rows li{grid-template-columns:auto minmax(0,1fr);padding:12px 16px}.top .rows .work-id{max-width:30vw}.top .rows .meta{display:flex;flex-wrap:wrap;gap:2px 14px;grid-column:1/-1;font-size:.875rem}
.top .rows.news li{grid-template-columns:minmax(0,1fr) auto}.top .news small{order:1;text-align:end}.top .news p{order:2;grid-column:1/-1}}
@media print{.top .tools{display:none}}"""

SCRIPT = """<script>(function(){'use strict';
const top=document.querySelector('.top'),all=(q,g)=>[...top.querySelectorAll(q)].forEach(g),one=q=>top.querySelector(q),MIN=6e4;
const at=n=>Date.parse(n.getAttribute('datetime'));
const day=t=>new Date(t).toLocaleString(undefined,Object.assign({month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'},new Date(t).getFullYear()===new Date().getFullYear()?{}:{year:'numeric'}));
const ago=t=>{const m=Math.floor((Date.now()-t)/MIN),h=Math.floor(m/60);return m<-5?'dated in the future':m<1?'just now':m<60?m+' min ago':h<24?h+' h '+m%60+' min ago':Math.floor(h/24)+' d '+h%24+' h ago'};
all('time.at',n=>{n.textContent=day(at(n))});all('time.age',n=>{n.title=day(at(n))+' your time'});all('.js',n=>{n.hidden=false});
const tick=()=>{const stamp=one('.soft time.at'),warning=one('.stale');
if(stamp&&warning)warning.hidden=Date.now()-at(stamp)<60*MIN;
all('time.age',n=>{const s=ago(at(n));if(n.textContent!==s)n.textContent=s});
all('.team li',li=>{const d=li.querySelector('.dot'),a=li.querySelector('time.age'),u=li.querySelector('time.until'),m=a?(Date.now()-at(a))/MIN:1/0;
const over=u&&at(u)<=Date.now(),k=li.dataset.state;if(over){const w=li.querySelector('.rest-word');w.textContent='Rested until ';w.parentElement.classList.add('over')}
d.className='dot '+(k==='blocked'?'stop':k==='resting'&&!over?'rest':m>=-5&&m<20?'live':'')})};
tick();setInterval(tick,3e4);
const plot=one('.plot');if(plot){const P=plot.dataset.points.split(' ').map(p=>p.split(',').map(Number)),a=+plot.dataset.from,b=+plot.dataset.to,line=one('.line'),tip=one('.tip');
const move=e=>{const r=plot.getBoundingClientRect(),x=Math.min(1,Math.max(0,(e.clientX-r.left)/r.width));let k=0;for(const p of P)if(p[0]<=x*1000)k=p[1];
line.hidden=tip.hidden=false;line.style.left=x*100+'%';tip.textContent=k+' done, '+day((a+x*(b-a))*MIN);
tip.style.left=Math.max(0,Math.min(x*r.width+12,r.width-tip.offsetWidth))+'px'};
plot.addEventListener('pointermove',move);plot.addEventListener('pointerdown',move);plot.addEventListener('pointerleave',()=>{line.hidden=tip.hidden=true})}
const q=one('.tools input');if(!q)return;
const rows=[...top.querySelectorAll('.work li')].map(li=>[li,li.dataset.group,[...li.querySelectorAll('.s')].map(n=>n.textContent).join(' ').toLowerCase()]);
const buttons=[...top.querySelectorAll('.tools button')],parts=buttons.concat(q),KEY='team-top '+location.pathname;let kind='all';
const show=()=>{const s=q.value.trim().toLowerCase();let k=0;for(const[li,g,t]of rows){const ok=(kind==='all'||g===kind)&&t.includes(s);li.hidden=!ok;k+=ok}
buttons.forEach(b=>b.setAttribute('aria-pressed',b.value===kind));one('.work').hidden=!k;one('.none').hidden=!!k;one('.shown').textContent=k+' of '+rows.length+' tasks in work shown'};
buttons.forEach(b=>{b.onclick=()=>{kind=b.value;show()}});q.oninput=show;
// The page loads itself again: what the reader chose and typed stays. A browser that keeps nothing starts with all tasks.
let kept=null;try{kept=JSON.parse(sessionStorage.getItem(KEY))}catch(e){console.info('The filter is not kept: '+e.message)}
if(kept){q.value=String(kept.q||'');if(buttons.some(b=>b.value===kept.kind))kind=kept.kind}show();
if(kept&&parts[kept.on])parts[kept.on].focus({preventScroll:true});
addEventListener('pagehide',()=>{try{sessionStorage.setItem(KEY,JSON.stringify({q:q.value,kind:kind,on:parts.indexOf(document.activeElement)}))}catch(e){console.info('The filter is not kept: '+e.message)}});
})()</script>"""


def words(value, most=220, none=""):
    """A value of the facts as escaped text of at most `most` signs; `none` where there is no text. Half a sign pair, which
    no file can hold, becomes a question mark."""
    if isinstance(value, bool) or not (isinstance(value, str) or isinstance(value, (int, float)) and abs(value) < 1e15):
        return esc(none)
    text = value.strip() if isinstance(value, str) else f"{value:.15g}"
    text = text.encode("utf-8", "replace").decode("utf-8")
    return esc(text if len(text) <= most else text[:most - 1].rstrip() + "…") or esc(none)


def number(value):
    """A count from the facts, or None when it is not one."""
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value < 1e9 else None


def shown(value, unit=""):
    return UNKNOWN if value is None else f"{value:,}{unit}"


def items(facts, key):
    """The entries of a list of the facts that have the right kind."""
    value = facts.get(key)
    return [x for x in value if isinstance(x, dict)] if isinstance(value, (list, tuple)) else []


def moment(value, kind="age"):
    """A time in UTC. The script writes it in the reader's zone (at, until) or as an age (age)."""
    at = parse(value)
    if not at:
        return MISSING
    iso = at.isoformat()[:16]
    return f'<time class="{kind}" datetime="{iso}Z">{iso.replace("T", " ")} UTC</time>'


def minutes(at):
    return int((at - datetime(1970, 1, 1, tzinfo=timezone.utc)).total_seconds() // 60)


def chart(facts, done, total):
    """Finished tasks over time, drawn here, so it is there without script too. A time that cannot be read, or that lies more
    than a day ahead of this computer's clock, is not drawn, and a line says how many were left out."""
    given = facts.get("done_dates") if isinstance(facts.get("done_dates"), (list, tuple)) else []
    limit = datetime.now(timezone.utc) + timedelta(days=1)
    dates = sorted(minutes(t) for t in map(parse, given) if t and t <= limit)
    head = '<figure class="box1 chart"><figcaption class="soft">Finished tasks over time</figcaption>'
    lost = max(done or 0, len(given)) - len(dates)
    left_out = f'<p class="soft">Not drawn, because no usable time is recorded: {lost:,} finished task{"" if lost == 1 else "s"}.</p>' if lost else ""
    if not dates:
        return head + f'<p>{"No task is finished yet." if done == 0 and not lost else "There is nothing to draw."}</p>{left_out}</figure>'
    read = parse(facts.get("records_time"))
    last = max(dates[-1], minutes(read) if read and read <= limit else dates[-1])
    first = dates[0] - max(60, (last - dates[0]) // 25)
    whole, points = max(total or 0, len(dates)), {}
    for k, t in enumerate(dates, 1):
        points[round(WIDE * (t - first) / (last - first))] = k   # the last task at one place of the drawing counts for it
    level = lambda k: round(HIGH - HIGH * k / whole, 2)
    path = f"M0 {HIGH}" + "".join(f"H{x}V{level(k)}" for x, k in points.items()) + f"H{WIDE}"
    text = lambda t: (datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=t)).isoformat()[:16].replace("T", " ") + " UTC"
    end = f"{level(len(dates)) * 100 / HIGH:.1f}%"
    label = f"Finished tasks over time: {len(dates):,} of {whole:,}, the first at {text(dates[0])}, the last at {text(dates[-1])}"
    return (head + f'<div class="plot" data-from="{first}" data-to="{last}" data-points="{" ".join(f"{x},{k}" for x, k in points.items())}">'
            f'<svg viewBox="0 0 {WIDE} {HIGH}" preserveAspectRatio="none" role="img" aria-label="{esc(label)}">'
            f'<path class="area" d="{path}V{HIGH}Z"/><path d="{path}"/></svg><span class="all soft" aria-hidden="true">All {whole:,}</span>'
            f'<span class="end" style="left:100%;top:{end}"></span><span class="count" style="top:{end}" aria-hidden="true">{len(dates):,} done</span>'
            '<span class="line" hidden></span><span class="tip" aria-hidden="true" hidden></span></div>'
            f'<div class="axis soft">{moment(text(first), "at")}{moment(text(last), "at")}</div>{left_out}</figure>')


def member(m):
    """One role: what it does, blocked or resting in words, and the age of its last record."""
    state = words(m.get("state")).lower()
    state = "blocked" if state.startswith("block") else "resting" if state.startswith("rest") else ""
    said = '<p class="stop-text">Blocked</p>' if state == "blocked" else ""
    if state == "resting":
        end = moment(m.get("until"), "at until")
        said = f'<p class="rest-text"><span class="rest-word">Resting until </span>{end}</p>' if end != MISSING else '<p class="rest-text">Resting, no end is recorded</p>'
    dot = {"blocked": "dot stop", "resting": "dot rest"}.get(state, "dot")
    return (f'<li data-state="{state}"><b><i class="{dot}" aria-hidden="true"></i><span>{words(m.get("role"), 60, "a role without a name")}</span></b>{said}'
            f'<p>{words(m.get("doing"), none="It has not said what it does.")}</p><small>Last record: {moment(m.get("updated"))}</small></li>')


def bare(facts, key, text):
    """What stands in place of a list with nothing in it: `text`, or that the list was not given, which is not the same."""
    return f'<div class="box1"><p>{text if isinstance(facts.get(key), (list, tuple)) else "This is not known: it could not be read from the records."}</p></div>'


def work(tasks):
    """The tasks in work: filters with counts and a search box (with script only), and a row for each task."""
    keys = {k for k, _ in GROUPS}
    group = lambda t: t["group"] if isinstance(t.get("group"), str) and t["group"] in keys else OTHER[0]
    count = {}
    for t in tasks:
        count[group(t)] = count.get(group(t), 0) + 1
    kinds = [(k, label, count.get(k, 0)) for k, label in GROUPS + ((OTHER,) if OTHER[0] in count else ())]
    buttons = "".join(f'<button type="button" value="{k}" aria-pressed="{"true" if k == "all" else "false"}">{label} {n:,}</button>' for k, label, n in [("all", "All", len(tasks))] + kinds)
    rows = "".join(f'<li data-group="{group(t)}"><b class="s work-id">{words(t.get("id"), 40, "no id")}</b><span class="s">{words(t.get("title"), none="No title is recorded.")}</span>'
                   f'<span class="meta"><span class="soft"><span class="sr">Step: </span>{words(t.get("step"), 60, MISSING)}</span>'
                   f'<span><span class="sr">With: </span><span class="s">{words(t.get("role"), 60, "nobody")}</span></span>'
                   f'<small><span class="sr">Last change: </span>{moment(t.get("updated"))}</small></span></li>\n' for t in tasks)
    find = "Search task, title or role"
    return (f'<noscript><p class="soft" style="margin-bottom:12px">{", ".join(f"{label}: {n:,}" for _, label, n in kinds)}</p></noscript>'
            f'<div class="tools js" role="group" aria-label="Show only some tasks" hidden>{buttons}<input type="search" placeholder="{find}" aria-label="{find}" autocomplete="off"></div>'
            f'<p class="sr shown" role="status"></p><ul class="rows work" role="list">\n{rows}</ul><p class="box1 none" hidden>No task matches.</p>')


def top(facts):
    """The upper part of the page, with its style and its script. It holds the marks of team_page.vol: settle takes them out."""
    facts = facts if isinstance(facts, dict) else {}
    done, total, percent, doing, waiting, main = (number(facts.get(k)) for k in ("done", "total", "percent", "in_work", "not_started", "on_main"))
    if percent is not None and None not in (done, total) and done < total:
        percent = min(percent, 99)   # 1,999 of 2,000 is not all
    head = "It is not known how many tasks are done" if None in (done, total) else f"{done:,} of {total:,} task{'' if total == 1 else 's'} {'is' if done == 1 else 'are'} done"
    read = parse(facts.get("records_time"))
    line = (f'The records are of {moment(facts.get("records_time"), "at")}<span class="js" hidden> your time, {moment(facts.get("records_time"))}</span>.'
            if read else "The time of the records is not recorded.")
    asked = facts.get("questions") if isinstance(facts.get("questions"), (list, tuple)) else [facts["questions"]] if facts.get("questions") else []
    strange = "A question is recorded in a form that this page cannot show. Ask the coordinator."   # the owner must not miss that there is one
    asked = [words(q, 2000, strange) for q in asked if q]
    light, dark = re.findall(r":root\{(.*?)\}", CSS, re.S)[:2]   # the page's own colours, for a page that names its theme
    sentence = words(facts.get("sentence"), 500)
    entries = facts.get("overview") or []
    overview = "".join(f"<p><strong>{words(k)}</strong> {words(v, 400)}</p>" for k, v in entries)
    if overview:
        overview = f'<section class="box1"><h2>Owner summary</h2>{overview}<a href="#goal">Project records</a></section>'
    tiles = "".join(f'<div><dt>{label}</dt><dd{" class=no" if n is None else ""}>{shown(n, unit)}</dd></div>' for label, n, unit in (
        ("Done", percent, " %"), ("In work now", doing, ""), ("Not started", waiting, ""), ("On the main branch", main, "")))
    team = "".join(map(member, items(facts, "team")))
    news = "".join(f'<li><small>{moment(x.get("updated"))}</small><b>{words(x.get("role"), 60, "not named")}</b><p>{words(x.get("text"), none=MISSING)}</p></li>\n' for x in items(facts, "latest")[:LATEST])
    return (f'<div class="top"><style>{STYLE % (light, dark)}</style>\n<h1>{head}</h1>\n<p class="soft">{vol(line)}</p>\n'
            + '<p class="stale" hidden>The latest shared record on this page is over an hour old. Open the current state dashboard to check for newer work.</p>' + overview + vol(f'<p class="say">{sentence}</p>' if sentence else "")
            + ('\n<p class="say">The plan has no tasks yet.</p>' if total == 0 else "") + f'\n{vol(chart(facts, done, total))}\n<dl>{tiles}</dl>\n'
            '<h2>Waiting for you</h2>\n' + ('<div class="box1"><ul role="list">' + "".join(f"<li>{q}</li>" for q in asked) + "</ul></div>" if asked else bare(facts, "questions", "Nothing. No question is open, and no step waits for you."))
            + "\n<h2>Team</h2>\n" + vol(f'<ul class="team" role="list">{team}</ul>' if team else bare(facts, "team", "No role has recorded anything yet."))
            + ('\n<p class="soft js" style="margin-top:12px" hidden>A round green dot means a record in the last 20 minutes, a red square means blocked, a short bar means resting. The ages on this page count by themselves.</p>' if team else "")
            + f'\n<h2>Tasks in work</h2>\n{work(items(facts, "tasks")) if items(facts, "tasks") else bare(facts, "tasks", "No task is in work now.")}\n<h2>Latest activity</h2>\n'
            + (f'<ul class="rows news" role="list">\n{news}</ul>' if news else bare(facts, "latest", "Nothing is recorded yet.")) + f"\n</div>\n{SCRIPT}\n")
