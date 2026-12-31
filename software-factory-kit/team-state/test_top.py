#!/usr/bin/env python3
"""The cases of the upper part of the owner's page (team_top.py). Usage: python3 test_top.py [<folder for the pictures>]
Without a folder only the cases that need no browser run. With one, the page is opened in Chromium too (node with playwright
must be there; where it is not, one line says that these cases did not run, and the exit code is 3)."""
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import team_page  # noqa: E402
import test_outside  # noqa: E402
import team_top  # noqa: E402

NOW = datetime.now(timezone.utc).replace(second=0, microsecond=0)
FAILED, RUN = [], [0]


def case(name, good, seen=""):
    RUN[0] += 1
    print(f"{'ok   ' if good else 'FAIL '} {name}" + ("" if good else f": {str(seen)[:300]}"))
    if not good:
        FAILED.append(name)


def ago(minutes):
    return (NOW - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M UTC")


def sample(done=212, total=320, work=9):
    steps = [("Build", "build"), ("Report", "build"), ("Verify", "review"), ("Close", "accept"), ("Refresh the documents", "docs")]
    titles = ["Show the open orders of a customer", "Send a receipt after each payment", "Keep the basket when the connection drops, and say so in words that a first-time customer understands",
              "Export the month as a table", "Warn before two people change one order"]
    return {"done": done, "total": total, "percent": round(100 * done / total) if total else 0, "in_work": work, "not_started": max(total - done - work, 0), "on_main": max(done - 11, 0),
            "records_time": ago(4), "sentence": "The orders part is finished. Payments come next; the longest chain is five tasks, and nothing stands still.",
            "done_dates": [ago(5 + 13 * k + (k // 40) * 400) for k in range(done)],
            "questions": ["May the shop keep a customer's address for one year?", "Which bank account receives the test payments?"] if work else [],
            "team": [{"role": "coordinator", "doing": "Gives task 214 to builder-2", "state": "working", "updated": ago(4), "until": ""},
                     {"role": "builder-1", "doing": "Builds the receipt after a payment", "state": "working", "updated": ago(11), "until": ""},
                     {"role": "builder-2", "doing": "Waits for the key of the test bank", "state": "blocked", "updated": ago(52), "until": ""},
                     {"role": "reviewer-1", "doing": "The usage limit was reached", "state": "resting", "updated": ago(190), "until": ago(-125)},
                     {"role": "reviewer-2", "doing": "Rested until the limit was reset", "state": "resting", "updated": ago(700), "until": ago(30)},
                     {"role": "release-docs", "doing": "Writes the guide for exports", "state": "", "updated": ago(1500), "until": ""}] if total else [],
            "tasks": [{"id": f"T{213 + k}", "title": titles[k % 5], "step": steps[k % 5][0], "group": steps[k % 5][1], "role": f"builder-{k % 2 + 1}" if k % 5 < 2 else "reviewer-1",
                       "updated": ago(7 + 61 * k)} for k in range(work)],
            "latest": [{"role": "reviewer-1", "text": "Task T211 passed: all 6 points hold.", "updated": ago(4)}, {"role": "builder-1", "text": "Task T213 is ready for review.", "updated": ago(33)},
                       {"role": "merger", "text": "Task T210 is on the development branch.", "updated": ago(95)}] if total else []}


BAD = '<script>window.hit=1</script>"\'><img src=x onerror="window.hit=1">\u2028\u202eabc\x02\x03\ud800 '
LONG = "Donaudampfschifffahrt" * 60


def hostile():
    f = sample(work=5)
    f.update(sentence=BAD + LONG, questions=[BAD, LONG, None, 7, {"a": BAD}, ["x"]], done_dates=[ago(900), "never", None, 5, BAD, "9999-12-31 23:59 UTC", ago(-3), {"x": 1}], done=8, records_time="9999-12-31 23:59 UTC")
    f["team"] = [{"role": BAD, "doing": LONG, "state": BAD, "updated": BAD, "until": BAD}, {"role": LONG, "doing": BAD, "state": "blocked", "updated": "9999-12-31 23:59 UTC"},
                 {"state": "resting", "until": "0001-01-01 00:00"}, {"state": "resting"}, {"role": "early", "updated": ago(-600)}, None, 5, [BAD]]
    f["tasks"] = [{"id": BAD, "title": BAD, "step": BAD, "group": BAD, "role": BAD, "updated": BAD}, {"id": LONG, "title": LONG, "step": LONG, "group": ["build"], "role": LONG, "updated": ago(-9000)},
                  {}, None, "x", {"id": 7, "title": None, "group": "review", "role": {}, "updated": 3}]
    f["latest"] = [{"role": BAD, "text": BAD, "updated": BAD}, {"role": LONG, "text": LONG, "updated": ago(-9000)}, {}, 3]
    return f


SAMPLES = {"normal": sample(), "empty": sample(0, 0, 0), "alldone": sample(40, 40, 0), "large": sample(1204, 2000, 300), "hostile": hostile(), "nothing": {}}


class Reader(HTMLParser):
    """The tags that are open at the end, those closed in the wrong order, and every tag and attribute that was met."""

    def __init__(self):
        super().__init__()
        self.open, self.wrong, self.tags, self.names = [], [], [], set()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.names |= {k for k, _ in attrs}
        if tag not in ("meta", "input", "img", "br"):
            self.open.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.names |= {k for k, _ in attrs}

    def handle_endtag(self, tag):
        if self.open and self.open[-1] == tag:
            self.open.pop()
        else:
            self.wrong.append(tag)


def text_cases():
    for name, facts in SAMPLES.items():
        html = team_page.settle(team_top.top(facts))[0]
        r = Reader()
        r.feed(html)
        case(f"{name}: every tag is closed in order, one script, no picture, no link, no handler", not r.open and not r.wrong and r.tags.count("script") == 1
             and not {"img", "a", "link", "iframe"} & set(r.tags) and not [n for n in r.names if n.startswith("on") or n in ("src", "href")], (r.open, r.wrong, r.names))
        case(f"{name}: it can be written to a file", html.encode("utf-8") and "\x02" not in html and "\x03" not in html)
        case(f"{name}: the script is the same text for every project, no fact stands in it", html.count(team_top.SCRIPT) == 1)
    page = {n: team_page.settle(team_top.top(f))[0] for n, f in SAMPLES.items()}
    body = {n: re.sub("<style>.*?</style>", "", p, flags=re.S) for n, p in page.items()}
    order = [body["normal"].find(x) for x in ("212 of 320 tasks are done", "The records are of", "The orders part", "Finished tasks over time", "On the main branch", "Waiting for you", "<h2>Team", "<h2>Tasks in work", "<h2>Latest")]
    case("the order of the parts", order == sorted(order) and min(order) >= 0, order)
    case("empty plan", "0 of 0 tasks are done" in body["empty"] and "The plan has no tasks yet" in body["empty"] and "No task is in work now" in body["empty"] and "No question is open" in body["empty"])
    case("nothing given: no number is invented, and nothing is called empty that was not read", body["nothing"].count("This is not known") == 4 and "No question is open" not in body["nothing"] and "No task is" not in body["nothing"] and "not known how many" in body["nothing"] and body["nothing"].count(">not known<") == 4 and " 0 " not in body["nothing"].split("<script>")[0])
    case("all done", "40 of 40 tasks are done" in body["alldone"] and "100 %" in body["alldone"])
    case("one task", "1 of 1 task is done" in team_top.top({"done": 1, "total": 1}))
    case("1,999 of 2,000 is 99 %, not 100", "<dd>99 %</dd>" in team_top.top({"done": 1999, "total": 2000, "percent": 100}))
    case("2,000 cards, 300 in work: a row for each, counts add up", body["large"].count("<li data-group") == 300 and "All 300" in body["large"] and "Being built 120" in body["large"])
    case("2,000 cards: the page part stays under 250 kB", len(page["large"].encode()) < 250000, len(page["large"].encode()))
    case("every time has a UTC text of its own", all(re.search(r"UTC$", t) for t in re.findall(r"<time[^>]*>(.*?)</time>", body["normal"])) and body["normal"].count("<time") > 20)
    case("a group that is not in the table is shown under Other", "Other 3" in body["hostile"] and "All 4" in body["hostile"])
    case("a question of a wrong kind is shown, not lost", body["hostile"].split("Waiting for you")[1].split("<h2>")[0].count("<li>") == 5, body["hostile"].split("Waiting for you")[1].split("<h2>")[0][:300])
    case("times that cannot be used are counted, not drawn", "is recorded: 6 finished tasks" in body["hostile"] and 'data-points="' in body["hostile"], re.findall("Not drawn[^<]*", body["hostile"]))
    many = team_top.top({**sample(), "done_dates": [ago(k) for k in range(5000)], "done": 5000, "total": 5000})
    case("the line has at most one point for each place of the drawing", len(re.findall(r"[HV]", re.search(r'<path d="(.*?)"', many).group(1))) <= 2003)
    same = team_page.settle(team_top.top(sample()))[1]
    other = sample()
    other["records_time"], other["sentence"] = ago(1), "Another line."
    other["team"][0].update(doing="something else", updated=ago(1))
    case("a line of a role and the time of the records are marked as moving", team_page.settle(team_top.top(other))[1] == same)
    other["tasks"][0]["step"] = "Report"
    case("... a task that moved is not", team_page.settle(team_top.top(other))[1] != same)
    kinds = [None, [], "x", 5, True, float("nan"), float("inf"), -3, 10 ** 6000, {"a": 1}, BAD, object()]
    broken = []
    for key in list(sample()) + ["all"]:
        for v in kinds:
            facts = v if key == "all" else {**sample(work=1), key: v}
            try:
                team_top.top(facts).encode("utf-8")
            except Exception as why:   # the case is exactly that nothing is raised, whatever it is
                broken.append((key, type(v).__name__, repr(why)[:80]))
    for part in ("team", "tasks", "latest"):
        for key in ("id", "title", "step", "group", "role", "updated", "until", "state", "doing", "text"):
            for v in kinds:
                try:
                    team_top.top({part: [{key: v}]}).encode("utf-8")
                except Exception as why:   # as above
                    broken.append((part, key, type(v).__name__, repr(why)[:80]))
    case("no wrong kind in any place raises an error", not broken, broken)


BROWSER = r"""
const {chromium}=require('playwright'),fs=require('fs'),dir=process.argv[2];
const out=(n,ok,s)=>console.log(JSON.stringify([n,!!ok,s===undefined?'':s]));
(async()=>{const b=await chromium.launch(),url=n=>'file://'+dir+'/'+n+'.html';
const open=async(name,o={},theme)=>{const c=await b.newContext({viewport:{width:1280,height:900},timezoneId:'Asia/Tokyo',locale:'en-GB',...o}),p=await c.newPage();p.bad=[];
p.on('pageerror',e=>p.bad.push(e.message));p.on('console',m=>m.type()==='error'&&p.bad.push(m.text()));p.on('request',r=>r.url().startsWith('file://'+dir+'/')||p.bad.push('asked for '+r.url()));
await p.goto(url(name));if(theme)await p.evaluate(t=>document.documentElement.dataset.theme=t,theme);p.done=()=>c.close();return p};
const phone={viewport:{width:360,height:780},hasTouch:true,isMobile:true,deviceScaleFactor:2};
for(const n of ['normal','empty','alldone','large','hostile','nothing'])for(const [w,o] of [['wide',{}],['phone',phone]])for(const js of [true,false]){
const p=await open(n,{...o,javaScriptEnabled:js,colorScheme:n==='normal'&&!js?'dark':'light'});
const over=await p.evaluate(()=>{const W=document.documentElement.clientWidth;return [document.documentElement.scrollWidth-W,window.hit||0,...[...document.querySelectorAll('.top *')].filter(e=>!e.closest('.sr,svg')&&getComputedStyle(e).display!=='contents'&&e.getBoundingClientRect().right>W+1).map(e=>e.className||e.tagName),...[...document.querySelectorAll('.top .box1,.top .rows,.top dl div,.top .team li')].filter(b=>b.getClientRects().length&&[...b.querySelectorAll('*')].some(e=>!e.closest('.sr,svg')&&getComputedStyle(e).display!=='contents'&&(e.getBoundingClientRect().right>b.getBoundingClientRect().right+1||!e.closest('.plot,button,input')&&e.clientWidth>0&&e.scrollWidth>e.clientWidth+1&&!e.querySelector('.plot,.sr')))).map(b=>'sticks out of its box: '+(b.className||b.tagName))]});
out(n+', '+w+(js?'':', without script')+': no error, nothing asked from outside, nothing wider than the page or its box, no text of a record runs',!p.bad.length&&over.length===2&&!over[0]&&!over[1],[p.bad,over.slice(0,6)]);
await p.screenshot({path:dir+'/'+n+'-'+w+(js?'':'-noscript')+'.png',fullPage:n!=='large'});await p.done()}
for(const [w,o] of [['wide',{}],['phone',phone]]){const p=await open('normal',{...o,colorScheme:'dark'});await p.screenshot({path:dir+'/normal-'+w+'-dark.png',fullPage:true});await p.done()}
{const bg=p=>p.evaluate(()=>getComputedStyle(document.body).backgroundColor);const a=await open('normal',{colorScheme:'light'}),l=await bg(a),d=await open('normal',{colorScheme:'dark'}),k=await bg(d);
const x=await open('normal',{colorScheme:'light'},'dark'),y=await open('normal',{colorScheme:'dark'},'light');out('data-theme wins over the setting of the system, both ways',l!==k&&await bg(x)===k&&await bg(y)===l,[l,k]);
for(const [n,p] of [['light',a],['dark',d]]){const low=await p.evaluate(()=>{const L=c=>{const v=c.match(/[\d.]+/g).slice(0,3).map(x=>{x/=255;return x<=.03928?x/12.92:((x+.055)/1.055)**2.4});return .2126*v[0]+.7152*v[1]+.0722*v[2]};
const back=e=>{for(;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor;if(!/, 0\)$/.test(c))return c}return 'rgb(255,255,255)'};
return [...document.querySelectorAll('.top *')].filter(e=>e.getClientRects().length&&!e.closest('svg,style,script')&&[...e.childNodes].some(c=>c.nodeType===3&&c.data.trim())).map(e=>{const a=L(getComputedStyle(e).color),b=L(back(e));return [(Math.max(a,b)+.05)/(Math.min(a,b)+.05),e.className||e.tagName]}).filter(x=>x[0]<4.5)});
out('every text stands out from its ground by 4.5 to 1, '+n,!low.length,low.slice(0,5))}
for(const p of [a,d,x,y])await p.done()}
{const p=await open('normal',phone);const small=await p.evaluate(()=>[...document.querySelectorAll('.top button,.top input')].map(e=>e.getBoundingClientRect()).filter(r=>r.height<44||r.width<44).length);out('on a phone every button and the search box are 44 px or more',small===0,small);await p.done()}
{const p=await open('normal');const T=s=>p.locator(s),vis=()=>p.locator('.work li:visible').count();
out('the time of the records is in the zone of the reader (Tokyo)',await p.evaluate(()=>{const n=document.querySelector('time.at');return n.textContent===new Date(n.getAttribute('datetime')).toLocaleString('en-GB',{timeZone:'Asia/Tokyo',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})}),await T('time.at').first().textContent());
out('the dots: two with a new record, blocked, resting, rested, nothing new',(await p.$$eval('.team .dot',a=>a.map(x=>x.className.trim()).join()))==='dot live,dot live,dot stop,dot rest,dot,dot',await p.$$eval('.team .dot',a=>a.map(x=>x.className).join()));
out('a rest that has ended says so',(await T('.rest-text').nth(1).textContent()).startsWith('Rested until')&&(await T('.rest-text').first().textContent()).startsWith('Resting until'));
await p.keyboard.press('Tab');let k=0;while(k++<40&&!(await p.evaluate(()=>document.activeElement.matches('.top button'))))await p.keyboard.press('Tab');
await p.keyboard.press('Tab');await p.keyboard.press('Tab');out('focus is seen',await p.evaluate(()=>{const s=getComputedStyle(document.activeElement);return s.outlineStyle==='solid'&&parseFloat(s.outlineWidth)>=3}));
await p.keyboard.press('Enter');out('a filter by keyboard: in review, 2 of 9 rows, the button is pressed',await vis()===2&&await p.evaluate(()=>document.activeElement.value==='review'&&document.activeElement.getAttribute('aria-pressed')==='true'),await vis());
out('... a screen reader hears the count',(await T('.shown').textContent())==='2 of 9 tasks in work shown');
for(let i=0;i<3;i++)await p.keyboard.press('Tab');await p.keyboard.type('MONTH');out('the search box by keyboard, inside the filter: no task matches, and it says so',await vis()===0&&await T('.none').isVisible());
await p.locator('.top').screenshot({path:dir+'/normal-wide-nomatch.png'});
await p.reload();out('after the page loads itself again the filter, the text and the place of the keyboard are kept',await p.evaluate(()=>{const q=document.querySelector('.tools input');return q.value==='MONTH'&&document.activeElement===q&&document.querySelector('[aria-pressed=true]').value==='review'})&&await vis()===0);
await p.keyboard.press(process.platform==='darwin'?'Meta+A':'Control+A');await p.keyboard.type('t21');for(let i=0;i<5;i++)await p.keyboard.press('Shift+Tab');await p.keyboard.press('Space');out('the search finds a task by its id',await vis()===7,await vis());
await p.hover('.plot',{position:{x:500,y:100}});out('the pointer on the drawing says how many were done then',/^\d+ done, /.test(await T('.tip').textContent())&&await T('.tip').isVisible(),await T('.tip').textContent());
out('no error in all of this',!p.bad.length,p.bad);await p.locator('.chart').screenshot({path:dir+'/chart-pointer.png'});await p.done()}
{const c=await b.newContext({timezoneId:'UTC'}),p=await c.newPage();await p.clock.install();await p.goto(url('normal'));const read=()=>p.$$eval('.team li',a=>[a[1].querySelector('time').textContent,a[1].querySelector('.dot').className].join('|')),x=await read();await p.clock.runFor(15*6e4);const y=await read();
out('15 minutes later, with no new page: the age has counted, the green dot is gone',/^1[12] min ago\|dot live$/.test(x)&&/^2[67] min ago\|dot ?$/.test(y),[x,y]);
await p.clock.runFor(125*6e4);out('... and a rest ends by itself',(await p.locator('.rest-text').first().textContent()).startsWith('Rested until'));await c.close()}
{const p=await open('hostile');out('a time in the future is named as that, and gives no green dot',(await p.locator('.team li').nth(1).locator('time').textContent())==='dated in the future'&&await p.locator('.team li').count()===5&&(await p.locator('.team li').nth(4).locator('time').textContent())==='dated in the future'&&!(await p.locator('.live').count()));await p.done()}
{const p=await open('normal',{javaScriptEnabled:false});out('without script: every row, no dead button, times in UTC, the counts as a line',await p.locator('.work li:visible').count()===9&&!(await p.locator('.tools').isVisible())&&await p.locator('text=/Being built: 4, In review: 2/').isVisible()&&/ UTC\.$/.test((await p.locator('.top>p').first().innerText()).trim()),await p.locator('.top>p').first().innerText());await p.done()}
{const p=await open('large');const t=await p.evaluate(()=>{const q=document.querySelector('.tools input'),a=performance.now();q.value='builder-1';q.oninput();document.body.offsetHeight;return performance.now()-a});out('300 rows: a search answers in under 100 ms',t<100,t);await p.done()}
await b.close()})().catch(e=>{out('the browser run reached its end',false,e.message);process.exit(1)});
"""


def browser_cases(folder):
    folder.mkdir(parents=True, exist_ok=True)
    script = '<script>(function(){var f=document.getElementById("find")})()</script>'
    old = [("goal", "Goal", "<p>Orders can be taken.</p>"), ("tasks", "Every task", team_page.table(["Task", "Title"], [["T1", "One"]]))]
    for name, facts in SAMPLES.items():
        (folder / f"{name}.html").write_text(team_page.settle(team_page.page("Project health", team_top.top(facts), old, "The eight steps.", script, reload=30))[0], encoding="utf-8")
    there = subprocess.run(["node", "-e", "require('playwright')"], capture_output=True, text=True) if any(os.access(os.path.join(p, "node"), os.X_OK) for p in os.environ.get("PATH", "").split(os.pathsep)) else None
    if not there or there.returncode:
        print("DID NOT RUN: the cases in a browser. node with playwright is not here.")
        return False
    run = subprocess.run(["node", "-", str(folder)], input=BROWSER, capture_output=True, text=True, timeout=300)
    for line in run.stdout.splitlines():
        name, good, seen = json.loads(line)
        case("browser: " + name, good, seen)
    case("browser: the run ended by itself", run.returncode == 0, run.stderr[-300:])
    return True


if __name__ == "__main__":
    test_outside.block()
    text_cases()
    ran = browser_cases(Path(sys.argv[1]).resolve()) if len(sys.argv) > 1 else True
    print(f"{RUN[0]} cases, {len(FAILED)} failed.")
    sys.exit(1 if FAILED else 0 if ran else 3)
