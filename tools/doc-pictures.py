#!/usr/bin/env python3
"""Draw the pictures of the documents as SVG files in docs/images.

Run it after a change of a text or a number below: python3 tools/doc-pictures.py
Every number here stands in the documents too. Standard library only."""
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs/images"
INK, MUTED, LINE, PAPER, WASH = "#1b2330", "#566072", "#d5dbe3", "#ffffff", "#f4f6f9"
BLUE, GREEN, AMBER, RED = "#1f5fbf", "#1a7f45", "#a35a00", "#b3261e"
PALE = {BLUE: "#e6eefb", GREEN: "#e4f4ea", AMBER: "#fdf0dc", RED: "#fbe9e7", MUTED: "#eef1f5"}
FONT = "Inter, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif"


def text(x, y, words, size=18, color=INK, weight=400, anchor="start"):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(words)}</text>'


def lines(x, y, rows, size=16, color=MUTED, anchor="start", step=None, weight=400):
    return "".join(text(x, y + n * (step or round(size * 1.4)), row, size, color, weight, anchor) for n, row in enumerate(rows))


def box(x, y, w, h, fill=PAPER, line=LINE, r=10, width=1.5):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{line}" stroke-width="{width}"/>'


def arrow(points, color=MUTED, dash=False, width=2.5):
    path = "M" + " L".join(f"{x} {y}" for x, y in points)
    return f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"{" stroke-dasharray=\"6 6\"" if dash else ""} marker-end="url(#a{color[1:]})"/>'


def tick(x, y, color=GREEN, r=13):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/><path d="M{x-6} {y} l4 5 l8 -9" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'


def save(name, w, h, title, body, back=PAPER):
    marks = "".join(f'<marker id="a{c[1:]}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>' for c in (MUTED, BLUE, GREEN, AMBER, RED))
    (OUT / name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title)}" font-family="{FONT}"><title>{escape(title)}</title><defs>{marks}</defs>'
                            f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="14" fill="{back}" stroke="{LINE if back != INK else INK}" stroke-width="1.5"/>{body}</svg>\n')


def banner():
    b = text(64, 118, "Software Factory Kit", 58, "#fff", 700)
    b += text(64, 172, "A software team made of AI agents.", 27, "#c9d3e2")
    b += text(64, 208, "They build it and prove it. You decide what ships.", 27, "#c9d3e2")
    y = 290
    b += f'<path d="M84 {y} H1116" stroke="#4a5669" stroke-width="3"/>'
    for n, step in enumerate(("Assign", "Pick up", "Report", "Settle", "Verify", "Merge", "Document", "Done")):
        x = 84 + n * 147.4
        b += tick(x, y, "#2e9e5b", 15) + text(x, y + 42, step, 18, "#e8edf5", 500, "middle")
    save("banner.svg", 1200, 372, "Software Factory Kit: a software team made of AI agents. They build it and prove it. You decide what ships.", b, INK)


def team():
    b = box(40, 150, 190, 130, PALE[AMBER], AMBER) + text(135, 205, "You", 26, INK, 700, "middle") + text(135, 237, "goal, plan, yes", 17, MUTED, anchor="middle")
    b += box(330, 150, 220, 130, PALE[BLUE], BLUE) + text(440, 205, "Coordinator", 23, INK, 700, "middle") + text(440, 237, "gives out the work", 17, MUTED, anchor="middle")
    b += arrow([(232, 200), (326, 200)], AMBER) + arrow([(328, 232), (236, 232)], BLUE)
    agents = (("Product manager", "says what done means", 0), ("Builders", "build and test", 0), ("Reviewer", "tries to break it", 0), ("Release and docs", "keeps documents true", 0),
              ("Merger", "joins approved work", 1), ("Quality", "tests it as a user", 1), ("Infrastructure", "servers and cost", 1), ("Investigator", "finds the cause", 1))
    b += arrow([(552, 215), (632, 215)], BLUE)
    b += text(650, 62, "The team", 18, MUTED, 600)
    for n, (name, does, extra) in enumerate(agents):
        x, y = 650 + (n // 4) * 258, 80 + (n % 4) * 74
        b += f'<rect x="{x}" y="{y}" width="246" height="62" rx="9" fill="{PAPER}" stroke="{MUTED if extra else BLUE}" stroke-width="1.5"{" stroke-dasharray=\"5 4\"" if extra else ""}/>'
        b += text(x + 16, y + 27, name, 18, INK, 600) + text(x + 16, y + 49, does, 15, MUTED)
    b += box(40, 424, 1114, 76, WASH, LINE) + text(64, 456, "Shared record", 19, INK, 700) + text(64, 482, "Plans, messages, verdicts and decisions, on a branch of your own repository. A tool checks every entry.", 16.5, MUTED)
    b += arrow([(440, 284), (440, 420)], MUTED) + arrow([(1100, 372), (1100, 420)], MUTED)
    b += text(650, 398, "Solid: start with these.   Dashed: add when needed.", 15, MUTED)
    save("team.svg", 1200, 530, "You talk to the coordinator. It gives work to the product manager, builders, reviewer and the other agents. All write to one shared record.", b)


def journey():
    steps = (("1", "Assign", "Coordinator", BLUE), ("2", "Confirm pickup", "Builder", BLUE), ("3", "Report", "Builder", BLUE), ("4", "Settle", "Product mgr.", BLUE),
             ("5", "Independently verify", "Reviewer", AMBER), ("6", "Close", "Merger", GREEN), ("7", "Refresh dashboard", "Documents", GREEN), ("8", "Select next work", "The tool", GREEN))
    proof = (("list checked,", "final and read"), ("the builder's", "own record"), ("commit, tests,", "caught faults"), ("a decision for", "each question"), ("a verdict for", "each point"), ("the merge of", "that commit"), ("each document", "checked"), ("the task", "is Done"))
    b = text(40, 52, "One task, eight steps", 25, INK, 700) + text(40, 80, "No step is skipped. Each one leaves a proof that the tool checks before the task moves on.", 17, MUTED)
    for n, (num, name, who, color) in enumerate(steps):
        x = 40 + n * 141
        b += box(x, 118, 129, 176, PALE[color], color)
        b += f'<circle cx="{x+24}" cy="144" r="14" fill="{color}"/>' + text(x + 24, 149.5, num, 15, "#fff", 700, "middle")
        words = name.split(" ", 1) if len(name) > 11 else [name]
        b += lines(x + 12, 184, words, 15.5, INK, weight=700, step=19) + text(x + 12, 226, who, 13.5, color, 600) + lines(x + 12, 252, proof[n], 13.5, MUTED, step=18)
    b += arrow([(668, 298), (668, 340), (386, 340), (386, 300)], RED) + text(527, 364, "NOT PASS: back to the builder, with numbered defects", 16, RED, 600, "middle")
    b += arrow([(1091, 298), (1091, 340)], GREEN) + text(1150, 364, "Your main branch, when you say yes", 16, GREEN, 600, "end")
    save("task-journey.svg", 1200, 392, "A task passes eight steps: assign, confirm pickup, report, settle, independently verify, close, refresh dashboard, select next work. A NOT PASS sends it back to the builder.", b)


def rule():
    parts = (("The model thinks", BLUE, ("Reads, reasons, writes code,", "says how sure it is")), ("Code remembers and decides", INK, ("Keeps every record, moves each", "task, refuses a step without proof")), ("A person approves", AMBER, ("The goal, the plan, money", "and the main branch")))
    b = ""
    for n, (name, color, rows) in enumerate(parts):
        x = 40 + n * 380
        b += box(x, 40, 340, 150, PAPER, color, width=2) + f'<rect x="{x}" y="40" width="340" height="8" rx="4" fill="{color}"/>' + text(x + 24, 96, name, 19.5, INK, 700) + lines(x + 24, 128, rows, 17)
        if n < 2:
            b += arrow([(x + 343, 115), (x + 376, 115)], MUTED)
    save("rule.svg", 1200, 230, "The model thinks. Code remembers and decides. A person approves.", b)


def speed():
    b = text(40, 52, "Large projects stay quick", 25, INK, 700) + text(40, 80, "Seconds in a test project with 2,100 tasks, before and since version 3.3. Shorter is better.", 17, MUTED)
    rows = (("Coordinator's overview", 100, "more than 100 s", 2, "2 s"), ("One save", 65, "65 s", 7, "7 s"))
    for n, (name, old, old_s, new, new_s) in enumerate(rows):
        y = 118 + n * 112
        b += text(40, y + 38, name, 18, INK, 600)
        b += text(330, y + 19, "before", 15, MUTED, anchor="end") + f'<rect x="345" y="{y}" width="{old*6.6:.0f}" height="27" rx="4" fill="#b9c2cf"/>' + text(357 + old * 6.6, y + 20, old_s, 17, MUTED, 600)
        b += text(330, y + 56, "now", 15, INK, 600, "end") + f'<rect x="345" y="{y+37}" width="{new*6.6:.0f}" height="27" rx="4" fill="{GREEN}"/>' + text(357 + new * 6.6, y + 57, new_s, 17, GREEN, 700)
    save("speed.svg", 1200, 330, "In a test project with 2,100 tasks the overview went from more than 100 seconds to 2 and a save from 65 to 7.", b)


def tested():
    rows = (("Attempts to break the rules", 2236), ("The tool itself", 670), ("The hooks and the guard", 431), ("Installs, upgrades and the way back", 327), ("Commands, speed, audit of the agents", 249))
    total = sum(n for _, n in rows)
    b = text(40, 52, f"{total:,} test cases for version 3.5.1, 0 failed", 25, INK, 700) + text(40, 80, "Run on Linux on 1 January 2027. A script played the agents.", 17, MUTED)
    for n, (name, count) in enumerate(rows):
        y = 112 + n * 46
        b += text(400, y + 20, name, 17, INK, anchor="end") + f'<rect x="416" y="{y}" width="{count*.29:.0f}" height="28" rx="4" fill="{BLUE}"/>' + text(428 + count * .29, y + 20, f"{count:,}", 17, INK, 600)
    b += text(40, 374, "Not run with 3.5.1: a Mac, Windows, a team of real chats, a real project.", 17, AMBER, 600)
    save("tested.svg", 1200, 402, f"{total:,} test cases for version 3.5.1 on Linux, 0 failed. Not run: a Mac, Windows, a team of real chats, a real project.", b)


def parts():
    names = (("Identity", "who it is, what it never does"), ("Loop", "sense, plan, act, check, learn"), ("Reasoning", "from facts to an answer"), ("State", "where everything stands"),
             ("Persistence", "work goes on after a crash"), ("Memory", "what it knows for this turn"), ("Workspace", "its own folder, and a guard"), ("Tools", "the only ways to act"),
             ("Communication", "typed records, no chatter"), ("Metacognition", "how sure, and what it missed"), ("Reflection", "expected against happened"), ("Learning", "better by proof, and an exam"))
    b = text(40, 52, "The twelve parts of every agent", 25, INK, 700) + text(40, 80, "In a new project, an agent that lacks one starts no work.", 17, MUTED)
    for n, (name, says) in enumerate(names):
        x, y = 40 + (n % 4) * 282, 108 + (n // 4) * 92
        b += box(x, y, 270, 80, WASH) + text(x + 18, y + 50, str(n + 1), 25, BLUE, 700) + text(x + 56, y + 34, name, 18, INK, 600) + text(x + 56, y + 58, says, 14, MUTED)
    save("twelve-parts.svg", 1200, 404, "The twelve parts of every agent: " + ", ".join(n.lower() for n, _ in names) + ".", b)


def start():
    steps = (("Install", "one file, one command", "checks itself first"), ("Save and upload", "two branches", "main is not touched"), ("Meet the coordinator", "it says the goal back", "waits for your yes"), ("Open the team", "one chat for each role", "start with five"), ("Watch and decide", "one page, one chat", "answer what is yours"))
    b = ""
    for n, (name, what, note) in enumerate(steps):
        x = 40 + n * 227
        b += box(x, 40, 211, 170, PAPER, BLUE) + f'<circle cx="{x+32}" cy="76" r="17" fill="{BLUE}"/>' + text(x + 32, 82.5, str(n + 1), 18, "#fff", 700, "middle")
        b += text(x + 16, 126, name, 17.5, INK, 700) + text(x + 16, 156, what, 15.5, INK) + text(x + 16, 184, note, 13, MUTED)
    save("start.svg", 1200, 250, "Five steps to a working team: install, save and upload, meet the coordinator, open the team, watch and decide.", b)


def walls():
    rows = (("1", "The guard", "Stops a forbidden command, edit or push before it runs", "slips and shortcuts", BLUE), ("2", "The tool", "Refuses a step, a verdict or a merge record without its proof", "skipped steps", BLUE),
            ("3", "Another agent", "Runs the work again and tries to break it", "work that only looks finished", BLUE), ("4", "Your code host", "Protected branches and a second account. You set this up", "anyone who goes around the kit", AMBER), ("5", "You", "Goal, plan, money and the main branch wait for your word", "a wrong direction", AMBER))
    b = text(40, 52, "Five walls around your main branch", 25, INK, 700) + text(1160, 52, "stops", 17, MUTED, 600, "end")
    for n, (num, name, does, stops, color) in enumerate(rows):
        y = 78 + n * 66
        b += box(40, y, 1120, 56, PALE[color], color) + text(64, y + 35, num, 20, color, 700) + text(98, y + 35, name, 18, INK, 700) + text(270, y + 35, does, 16.5, INK) + text(1140, y + 35, stops, 16, MUTED, anchor="end")
    b += text(40, 442, "Walls 1 to 3 come with the kit. They stop mistakes, not a program that means to get around them. Wall 4 does that, so set it up.", 16, MUTED)
    save("walls.svg", 1200, 470, "Five walls around your main branch: the guard, the tool, another agent, your code host, and you.", b)


def decide():
    cols = (("Always waits for you", AMBER, ("The goal and the plan", "What goes to the main branch", "Money and permissions", "Real data, public release")), ("Default, unless you object", BLUE, ("Small choices, with advice", "On a day that the team names", "You can answer earlier", "Kept as a default, not as your word")), ("The team settles it", GREEN, ("Who builds what, and when", "Defects and repairs", "Order of the work", "What you decided once before")))
    b = ""
    for n, (name, color, rows) in enumerate(cols):
        x = 40 + n * 380
        b += box(x, 36, 360, 222, PALE[color], color) + text(x + 22, 74, name, 18.5, INK, 700)
        for k, row in enumerate(rows):
            b += f'<circle cx="{x+30}" cy="{107+k*36}" r="4.5" fill="{color}"/>' + text(x + 46, 113 + k * 36, row, 16.5, INK)
    save("decide.svg", 1200, 294, "What always waits for you, what goes by a default unless you object, and what the team settles itself.", b)


if __name__ == "__main__":
    for draw in (banner, team, journey, rule, speed, tested, parts, start, walls, decide):
        draw()
