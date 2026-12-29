"""The flow of a task as one document and one diagram, built from the table of moves (team_life.py), the depth table
(team_depth.py) and the routing of the scheduler. team.py moves --doc prints it; the packer writes it as FLOW.md and the
dashboard shows the same diagram. Nothing here is a second copy of a rule: each line is read from the table."""
from team_depth import CLASSES, DUTIES
from team_settings import DEPTHS, SETTINGS
from team_life import ASSIGN, CANCEL, CREATED, LAST, MOVES, RETURNS, STAGES, UPWARD

LAST_STEP = STAGES[-1]


def lines():
    """The diagram in text: the way forward, then each named return."""
    forward = [m for m in MOVES if m[2] not in RETURNS and m[0] != ASSIGN and not (m[0] == CREATED and m[1] == ASSIGN)]
    out = ["  " + " -> ".join(STAGES)]
    out += [f"  {m[0]} -> {m[1]}   [{m[2]}] needs: {m[3]}" for m in forward]
    out += [f"  {m[0]} => {m[1]}   [return: {m[2]}] needs: {m[3]}" for m in MOVES if m[2] in RETURNS]
    return out + [f"  {CANCEL[0]} => {CANCEL[1]}   [{CANCEL[2]}] needs: {CANCEL[3]}"]


def flow_rows():
    """One row for each step, read from the table of moves: step, who, command, evidence to leave it, scheduler, coordinator, owner.
    The row of a step is the forward move out of it; the last step has none."""
    leave = {m[0]: m for m in MOVES if m[2] not in RETURNS and not (m[0] == CREATED and m[1] == ASSIGN)}
    rows = []
    for s in STAGES:
        m = leave.get(s)
        who, command, auto = m[4:7] if m else LAST
        rows.append([s, who, command, m[3] if m else "the last step: the task is Done", auto, UPWARD[s][0], UPWARD[s][1]])
    return rows


def steps_table():
    """The eight steps as the guide and the skill of every role show them: who acts, and what the record of the step must be."""
    rows = {r[0]: r for r in flow_rows()}
    done = {ASSIGN: rows[CREATED][3], LAST_STEP: "the tool " + LAST[2]}   # the assign is judged when the card leaves Created
    cell = lambda text: (text[:1].upper() + text[1:]).replace("|", "/")
    return ["| # | Step | Who | Done when |", "|---|---|---|---|"] + [f"| {s.split(' ', 1)[0]} | {s.split(' ', 1)[1]} | {cell(rows[s][1])} | {cell(done.get(s, rows[s][3]))} |" for s in STAGES[1:]]


def flow_document():
    out = ["# How a task moves", "",
           "This file is written by the tool (`team.py moves --doc`) from its own table of moves. Do not change it by hand: change the table and build it again.", "",
           "## The steps and the moves", "", "```"] + lines() + ["```", "",
           "Any other change of step is refused for every role. The evidence of a move is a record of the role that owns the step. "
           "The only way around is the owner's word, which only the coordinator records (`--owner-said`).", "",
           "## Each move", "", "| From | To | Name | Who makes it | Command | The scheduler (`schedule = auto`) |", "|---|---|---|---|---|---|"]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in (m[0], m[1], m[2], m[4], m[5], m[6])) + " |" for m in MOVES + [CANCEL] if ASSIGN not in m[:2]]
    out += ["", "## Each step", "", "| Step | Who acts | Command | Evidence to leave the step | The scheduler (`schedule = auto`) | Goes to the coordinator | Goes to the owner |", "|---|---|---|---|---|---|---|"]
    out += ["| " + " | ".join(str(c).replace("|", "/") for c in row) + " |" for row in flow_rows()]
    out += ["", "## Two kinds of need", "",
            "`--needs`: the other task must be Done before this one STARTS. `--passes-after`: this task may start now, on an agreed interface, and cannot be CLOSED before the other is Done.", "",
            "## The two side flows", "",
            "**Follow-up card.** A finding that is no defect of a class (" + "; ".join(f"`{k}`: {v}" for k, v in CLASSES.items()) + ") does not return the task: "
            "`--follow-up \"<text>\"` on the verdict writes a card of its own, Created, linked to the task. After the first full review the defect list is closed: "
            "a new defect needs one of the classes data, safety, users.",
            "", "**Amendment.** The acceptance list freezes at the assign. After that only the product manager changes a point, with "
            "`team.py criterion product-manager NN --id <point> --text ... --amend --reason ...`; each one is counted and shown. A new point after the start is a follow-up card.", "",
            "## The depth of a task", "", "| Duty | " + " | ".join(DEPTHS) + " | Checked by the tool |", "|---|---|---|---|---|"]
    out += [f"| {row[0]} | {row[1]} | {row[2]} | {row[3]} | {'yes' if row[4] else 'no: a matter of the skills'} |" for row in DUTIES.values()]
    out += ["", "## The three clocks", "",
            "- **Wait for the coordinator**: `team.py cycle` and `team.py plan --next` print the oldest record that waits for it. Above `wait_limit_minutes` "
            "any role's next command that runs the scheduler makes the routine hop itself; what needs a decision stays and is shown as a challenge with its age.",
            "- **Wait for a builder**: `team.py plan --next` and `team.py plan --chain` print how long each free task has waited, and the command that adds a lane.",
            "- **Check minutes**: `team.py checked <role> NN --commit <id> --result pass|fail --command ... --minutes N` records a run of the full check; "
            "`team.py checked --show NN` says whether the same tree already passed, so nobody runs it twice.", "",
            "## The settings", ""]
    out += [f"- `{name}` (default `{default}`): {what}" for name, (default, _, what) in SETTINGS.items()]
    return "\n".join(out)


def diagram_html(esc, table):
    """The same diagram for the dashboard: the steps in a row, then the table of each step."""
    import re
    plain = lambda t: esc(re.sub(r"\bcard\b", "task", re.sub(r"\bcards\b", "tasks", str(t))))   # the page speaks of tasks
    row = " &rarr; ".join(f"<b>{esc(s)}</b>" for s in STAGES)
    back = "; ".join(f"{esc(m[0])} &rArr; {esc(m[1])} ({esc(m[2])})" for m in MOVES if m[2] in RETURNS)
    return (f'<p class="lead">{row}</p>\n<p class="note">Named returns: {back}. A task that is not needed is cancelled by a recorded decision, from {CANCEL[0]}. Any other change of step is refused; the only way around is the owner\'s word.</p>\n'
            + table(["Step", "Who acts", "Evidence to leave the step", "The scheduler", "Goes to the coordinator", "Goes to the owner"],
                    [[esc(r[0]), plain(r[1]), plain(r[3]), plain(r[4]), plain(r[5]), plain(r[6])] for r in flow_rows()], wide=(2, 3, 4)))


def cmd_moves(a):
    """Print the table of moves."""
    if getattr(a, "doc", False):
        return print(flow_document())
    print("A task is Created, then passes eight steps: " + " > ".join(STAGES) + ".")
    for m in MOVES:
        if m[1] != ASSIGN and m[0] != ASSIGN:
            print(f"{'RETURN' if m[2] in RETURNS else 'MOVE  '} {m[0]} -> {m[1]} ({m[2]}): {m[3]}")
    print(f"END    {CANCEL[0]} -> {CANCEL[1]} ({CANCEL[2]}): {CANCEL[3]}")
    print("Any other change of step is refused for every role. The evidence of a move is a record of the role that owns the step, never a journal line. "
          "The only way around: the owner's word, which only the coordinator records: --owner-said \"<the owner's words>\" on team.py card.")
