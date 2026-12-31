#!/usr/bin/env python3
"""The owner's health dashboard, DASHBOARD.html: one page, the same for every project, that says in plain words how the
project stands. Every value comes from the records (team_facts.py) and the look from the kit's one style (team_page.py)."""
import hashlib
import html
import re

from team_core import emit, ROOT, cancelled, finished, STEPS, load, now, put, records
from team_docs import absent
from team_facts import GROUPS, HEALTHY, dev_branch, gather, group_of, main_branch, upper
from team_hist import owner_moves
from team_queue import next_up, ready_line
from team_rest import usage_line
from team_settings import config, wake_lack
from team_speed import minutes
from team_top import top
from team_page import MISSING, age, badge, bar, empty, esc, page, settle, span, table, tile, vol, when

KIND = {"Done": "good", "Cancelled": "mute", "In work": "info", "In review": "info", "Documents open": "warn", "Ready": "info", "Blocked": "bad", "Not started": "mute",
        "Working": "good", "Waiting": "info", "Paused": "warn", "Stalled": "warn", "Replaced": "info", "On track": "good", "Needs the owner": "warn", "Not woken": "warn"}
LINKS = 20          # links to other tasks in one cell of the list of every task; the rest are counted
DRAWN = (10, 8, 10)  # boxes of the diagram: tasks needed, tasks in work, tasks unblocked
SCRIPT = """<script>(function(){var d=document,f=d.getElementById('find');function all(q,g){[].forEach.call(d.querySelectorAll(q),g)}
function show(){var t=d.getElementById(location.hash.slice(1)),e=t;while(e){if(e.tagName=='DETAILS')e.open=true;e=e.parentElement}if(t)t.scrollIntoView()}
addEventListener('hashchange',show);show();addEventListener('beforeprint',function(){all('details',function(x){x.open=true})});
if(f)f.oninput=function(){var q=f.value.toLowerCase();all('#tasks tbody tr',function(r){r.hidden=!!q&&r.textContent.toLowerCase().indexOf(q)<0});
if(q)all('#tasks details',function(x){x.open=true})}})()</script>"""


def anchor(task):
    return "t-" + re.sub(r"[^A-Za-z0-9_.-]", "_", str(task))


def step_of(step):
    """'3 Report' as 'step 3 of 8: Report'."""
    return f"{step[0]} of {len(STEPS)}: {esc(step[2:])}" if step in STEPS else esc(step or MISSING)


def stage_text(card):
    """Created for a card that has not started, else its step."""
    from team_life import missing_to_start, stage_of   # the status says the stage of a card closed by an earlier version
    if card.get("status") == "Specified":   # a card can be written incomplete while Created; it starts only when nothing is missing
        lacks = [re.sub(r" \(.*?\)$", "", x) for x in missing_to_start(card)] + (["what it uses"] if card.get("uses", []) is None else [])
        return "Created" + (esc(", incomplete: missing " + ", ".join(lacks)) if lacks else "")
    if cancelled(card):
        return f"Cancelled by {esc(card['cancelled']['decision'])}, it was at {esc(card['cancelled']['was'])}" if card.get("cancelled", {}).get("decision") else "Cancelled"
    return step_of(stage_of(card) if card.get("step") in STEPS else card.get("step", ""))


def many(tasks, link):
    return ", ".join(link(t) for t in tasks[:LINKS]) + (f" and {len(tasks) - LINKS} more" if len(tasks) > LINKS else "")


def pull(card):
    """The pull request or the branch of a task, as recorded. Only a recorded web address becomes a link."""
    ref = str(card.get("pr") or "")
    if ref.startswith(("http://", "https://")):
        return f'<a href="{esc(ref)}" rel="noopener">pull request</a>'
    return f"pull request {esc(ref)}" if ref else f"branch {esc(card['branch'])}" if card.get("branch") else MISSING


def tiles(f, summary, cards):
    n, c = f["numbers"], f["numbers"]["count"]
    total, pct = n["total"], lambda part, whole: f"{round(100 * part / whole)}%" if whole else MISSING
    started = [a for a in f["agents"] if a["state"] != "not started"]
    healthy = sum(a["state"] in HEALTHY and a["blocked"] == "none" for a in started)
    owed = summary.get("closed_without_document_records", [])
    merged = len(f["merged_dev"] & set(f["state"]))
    out = [tile(f"{merged} of {total}", f"Merged into {dev_branch(f['cfg'])}", "the merge is recorded", merged, total)]
    out += [tile(c.get(word, 0), label, sub) for word, label, sub in (
        ("In review", "In review", "being verified"),
        ("Documents open", "Finished, documents open", "verified and merged"), ("Ready", "Ready, not assigned", "can start now"),
        ("Blocked", "Blocked", "something is in the way"))]
    out.append(tile(f"{n['covered']} of {n['requirements']}", "Requirements covered", "by a task that is Done", n["covered"], n["requirements"])
               if n["requirements"] else tile(MISSING, "Requirements covered", "no requirement is recorded"))
    out.append(tile(f"{n['pass']} / {n['not_pass']}", "Review verdicts", "pass / not pass"))
    out.append(tile(pct(n["first_pass"], n["judged"]), "First-review pass rate", f"{n['first_pass']} of {n['judged']} reviewed tasks passed at the first review"
                    if n["judged"] else "no review verdict is recorded", n["first_pass"] if n["judged"] else None, n["judged"] or None))
    out.append(tile(n["rounds"] if n["rounds"] is not None else MISSING, "Reviews for a done task", "average number of review rounds"))
    out.append(tile(span(n["median_seconds"]) if n["median_seconds"] is not None else "not enough data", "Hours from assign to Done",
                    f"median of {n['timed']} done tasks" if n["median_seconds"] is not None else f"{n['timed']} done tasks with both times; 3 are needed"))
    out.append(vol(tile(n["done_week"] if n["done_week"] is not None else MISSING, "Done in the last 7 days", "tasks")))
    out.append(tile(len(owner_moves()), "Moves made on the owner's word", "changes of step outside the table of moves"))
    L, known = n["lessons"], lambda v, unit="": f"{v}{unit}" if v is not None else MISSING
    out.append(vol(tile(known(n["longest_wait"], " min"), "Longest wait for the coordinator", "a record to the coordinator, until it was acknowledged")))
    out.append(tile(f"{n['coordinator_records']} of {n['all_records']}", "Records written by the coordinator", "of all messages; fewer means fewer hops through one chat",
                    n["coordinator_records"], n["all_records"]) if n["all_records"] else tile(MISSING, "Records written by the coordinator", "no message yet"))
    out.append(tile(n["amendments"], "Amendments after start", f"changes to an acceptance list of a started task, on {len(n['amended'])} tasks"))
    out.append(tile(known(n["check_runs"]), "Full check runs for a task", "average of the recorded runs"))
    out.append(tile(known(n["check_minutes"], " min"), "Check minutes for a task", "average of the recorded runs"))
    out.append(tile(f"{L['proposed']} / {L['accepted']} / {L['refused']} / {L['retired']}", "Lessons", "proposed / accepted / refused / retired; in force: " + ", ".join(f"{v} as a {k}" for k, v in L["forms"].items() if v)
                    + (f"; missed again as a sentence: {', '.join(L['missed'])}" if L["missed"] else "")))
    out.append(tile(" / ".join(str(n["duties"][d]) for d in n["duties"]), "Duties for a task at each depth", "light / standard / deep: duties of the table and rules in force; tasks at each depth: "
                    + " / ".join(str(n["depths"][d]) for d in n["depths"])))
    out.append(tile(len(owed), "Tasks with documents owed", "finished, documents not recorded"))
    out.append(vol(tile(f"{healthy} of {len(started)}", "Agents healthy", "ready, working or waiting, and not blocked", healthy, len(started))
                   if started else tile(MISSING, "Agents healthy", "no agent has recorded a status")))
    return '<div class="tiles">' + "\n".join(out) + "</div>"


def task_rows(cards, f, comps_of, link):
    """Every task in its group. A row is kept small: a plan of 2,000 tasks is one page."""
    groups, after = {g: [] for g in GROUPS}, f["links"]["after"]
    for c in cards:
        word = f["state"][c["task"]]
        groups[group_of(word)].append(
            f'<tr id="{anchor(c["task"])}"><td>{esc(c["task"])}<td class="w">{esc(c.get("title", ""))}<td>{badge(word, KIND[word])}<td>{stage_text(c)}'
            f'<td>{esc(c.get("held_by", ""))}<td>{esc(c.get("lane") or "-")}<td>{esc(", ".join(c.get("requirements") or []) or "-")}'
            f'<td>{esc(", ".join(comps_of[c["task"]]) or "-")}<td>{many(c.get("needs") or [], link) or "-"}<td>{many(after.get(c["task"], []), link) or "-"}'
            f'<td>{"yes" if c["task"] in f["on_main"] else "not known" if c["task"] in f["not_known"] else "no"}\n')
    head = "".join(f"<th>{h}" for h in ("Task", "Title", "Status", "Step", "With", "Lane", "Requirements", "Components", "Needs", "Unblocks",
                                         "On " + esc(main_branch(f["cfg"]))))
    out = ['<input class="find" id="find" type="search" placeholder="Show only tasks that hold this text" aria-label="Show only tasks that hold this text">']
    for g in GROUPS:
        body = f'<div class="box"><table><thead><tr>{head}</thead><tbody>\n{"".join(groups[g])}</tbody></table></div>' if groups[g] else empty()
        out.append(f'<details{" open" if g in ("In work", "Ready") else ""}><summary>{g}: {len(groups[g])} task{"" if len(groups[g]) == 1 else "s"}</summary>\n{body}</details>')
    return "\n".join(out)


def diagram(cards, f):
    """The tasks in work, what they need and what they unblock, as a small drawing in three columns."""
    by_id, after = {c["task"]: c for c in cards}, f["links"]["after"]
    work = [c["task"] for c in cards if f["state"][c["task"]] in ("In work", "In review")]
    mid = work[:DRAWN[1]]
    uniq = lambda items: list(dict.fromkeys(items))
    left_all = uniq(n for t in mid for n in by_id[t].get("needs", []) if n in by_id)
    right_all = uniq(n for t in mid for n in after.get(t, []))
    left, right = left_all[:DRAWN[0]], right_all[:DRAWN[2]]
    if not mid:
        return empty("No task is in work, so there is nothing to draw.")
    cols, w, h, gap, top = (left, mid, right), 210, 30, 10, 28
    place = {(i, t): (i * 250, top + k * (h + gap)) for i, col in enumerate(cols) for k, t in enumerate(col)}
    height = top + max(len(col) for col in cols) * (h + gap)
    out = [f'<div class="box"><svg width="710" height="{height}" viewBox="0 0 710 {height}" role="img" aria-label="Tasks in work, what they need and what they unblock">']
    out += [f'<text class="lbl" x="{i * 250}" y="14">{label}</text>' for i, label in enumerate(("Needs", "In work or in review", "Unblocks"))]
    edge = lambda a, b: f'<path d="M{a[0] + w} {a[1] + h // 2} C{a[0] + w + 20} {a[1] + h // 2} {b[0] - 20} {b[1] + h // 2} {b[0]} {b[1] + h // 2}"/>'
    for t in mid:
        out += [edge(place[0, n], place[1, t]) for n in by_id[t].get("needs", []) if (0, n) in place]
        out += [edge(place[1, t], place[2, n]) for n in after.get(t, []) if (2, n) in place]
    for (i, t), (x, y) in place.items():
        text = f"{t} {by_id[t].get('title', '')}"
        now_ = ' class="now"' if i == 1 else ""
        out.append(f'<a href="#{anchor(t)}"><g{now_}><title>{esc(text)}</title><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="4"/>'
                   f'<text x="{x + 8}" y="{y + 20}">{esc(text if len(text) <= 28 else text[:27] + "…")}</text></g></a>')
    out.append("</svg></div>")
    missed = (len(left_all) - len(left), len(work) - len(mid), len(right_all) - len(right))
    more = f"Not drawn: {missed[1]} tasks in work, {missed[0]} tasks needed, {missed[2]} tasks unblocked. " if any(missed) else ""
    out.append(f'<p class="note">{more}Each box leads to its task. The full title shows when the pointer rests on a box.</p>')
    return "\n".join(out)


def connected(cards, f, link):
    web = f["links"]
    chain = " → ".join(link(t) for t in web["chain"]) if web["chain"] else ""
    out = ["<h3>The longest chain of tasks not yet done</h3>",
           f"<p>{chain}</p>" + f'<p class="note">{len(web["chain"])} tasks, each needs the one before it. This chain decides the earliest end.</p>' if chain else empty(),
           "<h3>Next up: ready when the tasks now in work are done</h3>", f"<p>{many(web['next_up'], link)}</p>" if web["next_up"] else empty(),
           "<h3>What starts next in each lane, and why each waiting task waits</h3>", f'<p class="note">{esc(ready_line(cards))}.</p>',
           table(["Lane", "Starts next", "Waiting tasks and why"], [[esc(str(lane or "-")) + (f" ({esc(', '.join(who))})" if who else ""),
                 (link(first[0]["task"]) + f" for {esc(first[1])}") if first else "nothing now",
                 "; ".join(f"{link(c['task'])} ({esc(kind)}): {esc(no_command(why))}" for c, kind, why in waits[:LINKS]) + (f" and {len(waits) - LINKS} more" if len(waits) > LINKS else "") or "-"]
                for lane, who, first, waits in next_up(cards)], wide=[2]),
           "<h3>Tasks in work, what they need and what they unblock</h3>", diagram(cards, f)]
    return "\n".join(out)


def no_command(why):
    """The reason alone, for a reader of the page: a sentence that names the command of a role is left out."""
    return re.split(r"[.;] [^.;]*team\.py | ?\([^()]*team\.py |: team\.py ", why)[0].rstrip()


def architecture(cards, comps_of):
    from team_arch import components
    comps, flows = components(), ROOT / "plan/flows.json"
    if not comps:
        out = [empty("No architecture is recorded yet. The product manager records each component, and from then on this section shows them.")]
    else:
        done, total = {}, {}
        for c in [c for c in cards if not cancelled(c)]:
            for name in comps_of[c["task"]]:
                total[name] = total.get(name, 0) + 1
                done[name] = done.get(name, 0) + finished(c)
        out = [table(["Component", "What it is for", "May use", "Tasks done", "Tasks", "Progress"],
                     [[esc(name), esc(c.get("purpose", "")), esc(", ".join(c.get("uses", [])) or "nothing"), done.get(name, 0), total.get(name, 0),
                       bar(done.get(name, 0), total.get(name, 0))] for name, c in sorted(comps.items())], numbers=(3, 4), wide=(1,))]
    recorded = load(flows)["flows"] if flows.exists() else {}
    out.append("<h3>Flows</h3>")
    out.append(table(["Flow", "Steps", "What it does"], [[esc(name), " → ".join(esc(s) for s in fl.get("steps", [])), esc(fl.get("about", "") or "-")]
                                                        for name, fl in sorted(recorded.items())], wide=(1, 2), none="No flow is recorded yet."))
    return "\n".join(out)


def agents_table(f, link):
    yes = lambda flag: "yes" if flag else "no"
    count = lambda v: MISSING if v is None else v
    rows = [[esc(a["role"]), badge(a["health"], KIND.get(a["health"], "bad")), esc(a["why"]), link(a["task"]) if a["task"] != "none" else "no task", step_of(a["step"]) if a["step"] != "none" else "-",
             esc(a["doing"] or MISSING), esc(a["next"] or MISSING), esc(a["blocked"]) if a["blocked"] != "none" else "no", when(a["updated"]),
             age(a["updated"]) if a["updated"] else MISSING, count(a["turns"]), count(a["repeats"]),
             f"{a['unread']}" + (f", oldest {age(a['oldest_unread'])}" if a["unread"] else ""), yes(a["waits"]), a["written"], a["verdicts"] or "-",
             f"{a['first_pass']} of {a['judged']}" if a["judged"] else "-",
             esc(a["model"] or MISSING) + " / " + esc(a["expected"] or "not set") + (" (differs)" if a["model_differs"] else "")] for a in f["agents"]]
    heads = ["Agent", "State", "Why", "Task", "Step", "Doing now", "Will do next", "Blocked", "Last status", "Age", "Turns on this step", "Same status in a row",
             "Records not yet read", "Waits for the coordinator", "Messages written", "Verdicts given", "Tasks passed at the first review", "Model seen / model set"]
    return vol(table(heads, rows, numbers=(10, 11), wide=(2, 5, 6), none="No agent has recorded a status yet.")
               + '<p class="note">Every agent is in one of seven states: not started, ready, working, waiting, paused, stalled, replaced. '
               "Stalled: it holds a task in work and recorded nothing for 6 hours, its last status is older than 24 hours, it spent more than 12 turns on one step, "
               "or it recorded the same status several times in a row. Replaced: a new chat took the role over and has not recorded a status yet. "
               "This table shows how the agents stood when the page was built.</p>") + machine()


def machine():
    """Each computer the recorded check runs name: load, processors, longest wait and the runs that were no result in the
    last day. From the records alone: the page never reads the computer or the queue itself."""
    import datetime
    from team_checks import computers
    from team_slots import used_line
    from team_ci import ci, month_line, runs
    from team_pace import pace_line
    there = (f'\n<p class="note">{esc(pace_line())}.</p>' if pace_line() else "") + (f'\n<p class="note">{esc(month_line())}.</p>' if runs() or ci().get("repository") else "")
    day = (datetime.datetime.utcnow() - datetime.timedelta(days=1)).strftime("%Y-%m-%d %H:%M UTC")
    rows = [[esc(host), f'{r["load"]:g}' if r.get("load") is not None else "not recorded", str(r.get("processors") or "not recorded"), f"{longest} s", str(void),
             f'{esc(r["by"])}, {when(r.get("time", ""))}'] for host, r, longest, void in computers(day)]
    return ('\n<h3>The computers the checks ran on</h3>' + table(["Computer", "Load at the newest run", "Processors", "Longest wait for a place", "Runs that were NOT A RESULT, last day", "Newest run"], rows, numbers=(1, 2, 3, 4))
            + (f'<p class="note">{esc(used_line())}.</p>' if used_line() else "") + '<p class="note">From the records of the check runs. A load above the processors means the computer was overloaded: '
              'a time-out then is not a result and is run again.</p>') + there if rows else there


def flow_part():
    from team_chart import diagram_html
    return diagram_html(esc, table)


RELOAD = 30          # seconds after which an open page reads the file again
FRESH = 10           # minutes: after so long the page is written again also when only a role's own line or the newest record changed


def points(task):
    """The acceptance points that passed at the last verification, as "k of n"."""
    from team_evid import counted, moved_points
    listed, left = counted(task), moved_points(task)
    return (f"{sum(1 for p in listed if p.get('passes') is True)} of {len(listed)}" if listed else "-") + (f"; {', '.join(left)}" if left else "")


def said(e):
    """One event of a journal in words."""
    if e["event"] == "sent":
        return f"sent a{'n' * (e.get('type', '')[:1] in tuple('aeiou'))} {e.get('type', 'message')} to {e.get('to', '')}: {e.get('subject', '')}"
    if e["event"] == "card":
        return f"moved the task to {e.get('stage') or e.get('step', '')}" + (f" ({e['move']})" if e.get("move") else "") + f", now with {e.get('held_by', '')}"
    if e["event"] == "verify":
        return f"checked acceptance point {e.get('id', '')}: {'passes' if e.get('passes') else 'does not pass'}"
    words = {"doc": lambda: f"recorded the document {e.get('file', '')}: {e.get('state', '')}", "docs-check": lambda: "checked the documents of the task", "proofs-again": lambda: "repeated the planted faults on the joined commit",
             "landed": lambda: f"recorded the merge into {e.get('branch', '')}", "decision": lambda: "recorded a decision", "lesson": lambda: "recorded a lesson",
             "owner-ask": lambda: f"put question {e.get('id', '')} to the owner", "owner-answer": lambda: f"recorded the owner's answer to {e.get('id', '')}",
             "amend": lambda: f"changed acceptance point {e.get('id', '')} after the start: {e.get('reason', '')}", "point-moved": lambda: f"moved acceptance point {e.get('id', '')} to task {e.get('to', '')}: {e.get('reason', '')}", "criterion": lambda: f"wrote acceptance point {e.get('id', '')}",
             "cards": lambda: f"wrote {e.get('cards', '')} tasks from a file", "requirements": lambda: f"wrote {e.get('count', '')} requirements from a file"}
    return words.get(e["event"], lambda: e["event"].replace("-", " "))()


def build_dashboard(summary, cards, agents):
    """Write DASHBOARD.html. It is written again only when something other than the build time, the ages and the agents'
    own lines changed (a task, a verdict, a merge, a question, a decision), so a save that changes none of these commits no dashboard."""
    from team_arch import card_components, components, vision
    from team_owner import owner_questions, owner_texts, person_list
    from team_papers import docs_missing
    from team_checks import disk_lines
    messages = list(records("message"))
    f, disk = gather(summary, cards, agents, messages), disk_lines()
    cfg, known, comps = f["cfg"], {c["task"]: c for c in cards}, components()
    comps_of = {c["task"]: card_components(c, comps) for c in cards}
    link = lambda t: f'<a href="#{anchor(t)}">{esc(t)}</a>' if t in known else esc(t)
    whole = lambda t: link(t) if t not in ("none", "", None) else "The whole project"
    owner, project = owner_questions(), cfg.get("project") or {}
    blocked = [t for t, word in f["state"].items() if word == "Blocked"]
    from team_still import why as why_still
    waits = person_list(cards, messages, agents)   # the one list of what waits for a person: the words above, the health and the table below read it
    still = why_still(cards, agents, messages, asked=waits)
    kinds = {e["kind"] for e in waits}
    asleep = wake_lack(cfg) if "wake" in kinds else ""
    health = "Needs the owner" if kinds & {"answer", "limit", "goal", "plan-agreed"} else "Blocked" if blocked else "Not woken" if asleep else "On track"
    why = (f"{len(owner)} {'question waits' if len(owner) == 1 else 'questions wait'} for the owner's answer"
           + (f", and {len(blocked)} {'task is' if len(blocked) == 1 else 'tasks are'} blocked: {many(blocked, link)}" if blocked else "") + "." if owner else
           "All work waits for the owner's word: it stands under Waiting for you." if kinds & {"goal", "plan-agreed"} else
           f"{len(blocked)} {'task is' if len(blocked) == 1 else 'tasks are'} blocked: {many(blocked, link)}." if blocked else
           f"Tasks are given out, and {asleep}: a person starts every turn until one way to wake them is chosen." if asleep else
           "No task is blocked and no question waits for the owner.") + (f" Nothing moves now: {esc(still[2])}." if still else "")
    n, main = f["numbers"], main_branch(cfg)
    facts = upper(f, cards, owner_texts(waits), re.sub("<.*?>", "", why), said)
    from team_project import compare_plan
    matches, comparison = compare_plan(project, cards)
    planning = sorted((v for v in records("note") if v.get("kind") and v.get("task") == "none"),
                      key=lambda v: (v["time"], v["id"]))
    phase = ("Goal confirmation" if not project.get("agreed") else "Plan approval" if not project.get("plan_agreed")
             else "Plan changes awaiting review" if matches is False else "All recorded tasks done" if cards and n["done"] == n["total"] else "Approved work")
    measured, use = next(iter(emit("usage-page")), ("", []))
    facts["overview"] = [("Phase", phase), ("Scope", comparison), ("Measured use", measured)]
    for kind, label in (("first-use", "First useful delivery"), ("full-release", "Full release forecast"), ("milestone", "Milestone forecast"), ("subscription", "Subscription cost"), ("shared-allowance", "Shared account allowance"), ("operating-cost", "Recurring operating cost estimate"), ("estimate", "Cost or time estimate"), ("actual-cost", "Attributable project spend"), ("risk", "Latest recorded risk")):
        last = next((v for v in reversed(planning) if v["kind"] == kind), None)
        facts["overview"].append((label, f'{last["text"]} ({last["time"]})' if last else "No entry recorded"))
    head = (top({**facts, "sentence": html.unescape(facts["sentence"])}) + '<p class="note">' + f"{'Project: ' + esc(project['name']) + '. ' if project.get('name') else ''}Project health: {badge(health, KIND.get(health, 'bad'))}. Built {vol(when(now()))} from the team's records. "
            f"The times below are UTC. The page is written again when a task, a verdict, a merge, a question or a decision changes, and for a role's own line when it is older than {FRESH} minutes; an open page reads it again every {RELOAD} seconds.</p>"
            + vol("".join(f'\n<p class="lead">{esc(line)}</p>' for line in disk[1:]) + f'\n<p class="note">{esc(disk[0])} on the computer that built this page. {esc(usage_line()[:1].upper() + usage_line()[1:])}.</p>'))
    goal = (f"<p>{esc(project.get('goal') or 'No goal is recorded yet.')}</p>\n<p>Done when: {esc(project.get('done_when') or MISSING)}.</p>\n"
            f"<p>Goal agreed by the owner: {'yes' if project.get('agreed') else 'not yet'}. Plan agreed by the owner: {'yes' if project.get('plan_agreed') else 'not yet'}.</p>\n"
            f"<p>Vision: {esc(vision() or MISSING)}</p>")
    goal += f"<p>The current plan contains {len(cards)} tasks. {comparison}</p>"
    listed = [e for found in emit("ready-entries") for e in found]
    if listed:
        word = {"plan": "The plan", "build": "Building", "merge": "Merging"}
        goal += "<h3>What has to be ready</h3>" + table(["Before", "What", "State", "Who"], [[esc(word[e["stage"]]), esc(e["key"].replace("--", ": ")), badge("Open", "warn") + " " + esc("; ".join(e["lacks"])) if e["lacks"] else
                 badge("Left out", "mute") + " " + esc(e["waived"]) if e["waived"] else badge("Ready", "good"), esc("the owner" if e["owner"] else e["who"])] for e in listed], wide=(2,))
    elif project and not project.get("plan_agreed"):
        from team_project import planning_readiness
        missing = planning_readiness(planning)
        if missing:
            goal += "<h3>Planning work before approval</h3><ul>" + "".join(f"<li>{esc(action)}</li>" for _, action in missing) + "</ul>"
    goal += "<h3>What the agents used</h3>" + table(["Agent", "Model that answered", "Input", "Written to the cache", "Read from the cache", "Output", "Cost at the recorded prices"], [[esc(x) for x in r] for r in use], numbers=(2, 3, 4, 5, 6), none="Nothing is measured yet.")
    goal += "<h3>Planning notes</h3>" + table(["Planning item", "Text", "References", "Recorded by", "When"],
                  [[esc(v["kind"]), esc(v["text"]), esc(", ".join(f"{k}={value}" for k, value in sorted((v.get("refs") or {}).items())) or "-"), esc(v["role"]), when(v["time"])] for v in planning],
                  wide=(1,), none="No project planning items recorded.")
    listed = [e for e in waits if e["kind"] != "answer"]   # the questions stand above with their whole text
    asked = table(["What to do", "In the chat of", "Task", "Tasks behind it", "Age"],
                  [[esc(e["do"][:1].upper() + e["do"][1:]), esc(e["chat"]), whole(e["task"]), str(e["behind"]) ,
                    age(e["since"]) if e["since"] else "-"] for e in listed], numbers=(4,), wide=(0,), none="Nothing but the questions above." if waits else "Nothing.")
    longest = max((sum(b for _, b in per.values()) for _, per in f["rows"]), default=0)
    lines = table(["Row", "Tasks", "Not begun", "Begun and not begun, for each role"],
                  [[esc(name) + (" (the longest)" if left == longest and left else ""), str(sum(map(sum, per.values()))), str(left),
                    esc(", ".join(f"{r} {a} + {b}" for r, (a, b) in sorted(per.items()) if r) or "-")]
                   for name, per in f["rows"] for left in [sum(b for _, b in per.values())]], numbers=(1, 2), wide=(3,))
    hard = table(["What", "Task", "From", "To", "Details", "What is needed, and from whom", "Age"],
                 [[esc(c["kind"]), link(c["task"]) if c["task"] != "none" else "-", esc(c["from"] or "-"), esc(c["to"] or "-"), esc(c["what"]),
                   esc(c["need"] or "-"), age(c["since"]) if c["since"] else "-"] for c in f["challenges"]], numbers=(6,), wide=(4, 5),
                 moving=[k for k, c in enumerate(f["challenges"]) if c["moving"]])
    work = [c for c in cards if group_of(f["state"][c["task"]]) in ("In work", "Blocked")]
    moving = table(["Task", "Title", "Status", "Step", "With", "Reviewer", "Reviews", "Points passed", "Pull request or branch", "Blocked by", "Last change"],
                   [[link(c["task"]), esc(c.get("title", "")), badge(f["state"][c["task"]], KIND[f["state"][c["task"]]]), stage_text(c), esc(c.get("held_by", "")),
                     esc(c.get("reviewer") or MISSING), str(len(f["verdicts"].get(c["task"], []))), points(c["task"]), pull(c),
                     esc(c["blocked"]) if c.get("blocked", "none") != "none" else "-", when(c.get("updated", ""))]
                    for c in work], numbers=(6,), wide=(1, 9))
    decided = table(["Task", "Question", "Decision", "By", "When"],
                    [[whole(d.get("task")), esc(d.get("question", "")), esc(d.get("decision", "")), esc(d.get("decided_by", "") or MISSING), when(d.get("time", ""))]
                     for d in list(records("decision"))[-10:][::-1]], wide=(1, 2))
    learned = table(["Task", "Lesson", "Kept by this check", "When"],
                    [[whole(x.get("task")), esc(x.get("text", "")), esc(x.get("check", "") or MISSING), when(x.get("time", ""))]
                     for x in list(records("lesson"))[-10:][::-1]], wide=(1, 2))
    register = []
    for q in owner_questions(open_only=False):
        state = ("Delegated to " + q["delegate_to"] if q.get("delegate_to") else "Default applied" if q.get("stands") else
                 "Answered" if q.get("answer") is not None else "Blocking" if q.get("holds", "none") != "none" else "Deferrable")
        register.append([esc(state), whole(q.get("task")), esc(q["question"]), esc(q.get("options") or "-"),
                         esc(q.get("recommend") or "-"), esc(q.get("answer") or q.get("default") or "-"), when(q["time"])])
    if not register:
        decided = "<h3>Owner decision register</h3>" + empty("No owner questions recorded.") + decided
    else:
        decided = "<h3>Owner decision register</h3>" + table(["Status", "Task", "Owner question", "Options", "Recommendation", "Answer or default", "Asked"],
                        register, wide=(2, 3, 4, 5)) + decided
    owners = cfg.get("required_docs", {})
    owed = table(["Task", "Title", "Documents not recorded", "Recorded by"],
                 [[link(t), esc(known[t].get("title", "")), esc(", ".join(docs_missing(t))), esc(", ".join(sorted({owners.get(d, "") for d in docs_missing(t)})))]
                  for t in summary.get("closed_without_document_records", []) if t in known], wide=(1, 2))
    missing = absent(list(config()["required_docs"]))
    if missing:
        owed += f'\n<p class="note">Not written yet, on the development branch: {esc(", ".join(missing))}.</p>'
    one = n["cancelled"] == 1
    dropped = f'\n<p class="note">{n["cancelled"]} task{" was" if one else "s were"} cancelled by a decision and {"is" if one else "are"} not counted in these numbers.</p>' if n["cancelled"] else ""
    from team_proven import GOOD, WORDS, rows
    built, words = rows(), dict(WORDS)
    proven = table(["Requirement", "What it says", "State", "Points passed", "Tasks"], [[esc(i), esc(text), badge(words[word], GOOD.get(word, "mute")), f"{good} of {of}", ", ".join(map(link, tasks)) or "-"] for i, text, word, good, of, tasks in built], numbers=(3,), wide=(1,), none="No requirement is recorded.")
    proven = f'<p>{sum(r[2] == "works" for r in built)} of {len(built)} requirements work and are checked. Worked out from the records: nobody types it.</p>' * bool(built) + proven
    sections = [("waits", "Waits for a person", asked), ("goal", "Goal", goal), ("proven", "What is built and proven", proven), ("numbers", "Key numbers", tiles(f, summary, cards) + f'\n<p class="note">Done, merged and on {esc(main)} are three numbers. {esc(f["delivery"])}</p>{dropped}'
                 f'\n<p class="note">The plan: {esc(f["depth"].split(": ", 1)[1])}. The longest chain, not the count of tasks, says how far the end is: '
                 f'the plan cannot end sooner than {f["chain"]} task{"" if f["chain"] == 1 else "s"} in a row.</p>'),
                ("challenges", "Challenges and open questions", hard), ("rows", "Rows", lines), ("work", "In work or blocked, with every column", moving),
                ("tasks", "Every task", task_rows(cards, f, comps_of, link) if cards else empty("No task is recorded yet.")),
                ("flow", "How a task moves", flow_part()), ("connected", "How tasks are connected", connected(cards, f, link)), ("architecture", "Architecture", architecture(cards, comps_of)),
                ("agents", "Agents: health and model", agents_table(f, link)), ("decisions", "Recent decisions", decided), ("lessons", "Lessons", learned),
                ("documents", "Documents still owed", owed)]
    foot = "The eight steps of every task: " + ", ".join(esc(s) for s in STEPS) + "."
    text, key = settle(page("Project health", head, sections, foot, SCRIPT, reload=RELOAD, folded=[i for i, _, _ in sections if i != "waits" or not listed and not asleep]))
    short = lambda what: hashlib.sha256(what.encode()).hexdigest()[:16]
    mark, lines_now, path = f"<!-- state {short(key)} -->", short(repr((facts["team"], facts["records_time"]))), ROOT / "DASHBOARD.html"
    old = path.read_text() if path.exists() else ""
    was = re.search(r"<!-- lines (\w+) at ([^>]*) -->\s*$", old)
    if mark not in old or not was or was[1] != lines_now and minutes(was[2]) >= FRESH:
        put("DASHBOARD.html", f"{text}\n{mark}\n<!-- lines {lines_now} at {now()} -->\n")
