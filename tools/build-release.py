#!/usr/bin/env python3
"""Rebuild the guide, historical installation checksums, and single-file installer."""
import base64
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "software-factory-kit"
BASE = "e0b6af0"
VERSION = "3.5.1"


def git(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args])


def published(name):
    return git("show", BASE + ":" + name).decode()


def source_files():
    names = git("ls-files", "-z", "--cached", "--", "software-factory-kit", "codex")
    return sorted({ROOT / name.decode() for name in names.split(b"\0") if name})


def section(file, label):
    body = file.read_text().rstrip("\n")
    fence = "`" * max(3, 1 + max((len(s) for s in re.findall(r"^`+", body, re.M)), default=0))
    lang = {".py": "python", ".sh": "bash", ".md": "markdown", ".json": "json"}.get(file.suffix, "")
    return f"## `{label}`\n\n{fence}{lang}\n{body}\n{fence}\n\n"


def guide(files):
    original = published("software-factory-kit/GUIDE.md")
    start = original.index("## `CLAUDE.md`")
    middle = original.index("# Part 3: files")
    next_start = original.index("## `", middle)
    end = original.index("## Command reference", next_start)
    definition = (ROOT / "docs/AGENT-DEFINITION.md").read_text()   # the page for people and the table of the tool are one definition
    told = json.loads(subprocess.run([sys.executable, "-B", str(KIT / "team-state/team.py"), "definition", "--json"], capture_output=True, text=True, check=True).stdout)
    for n, part in enumerate(told["parts"], 1):
        if f"| {n} | {part['part']} |" not in definition:
            raise SystemExit(f"docs/AGENT-DEFINITION.md does not hold part {n}, {part['part']}, as the tool has it")
    head = original[:start].replace("Version: 3.1, 25 December 2026.", f"Version: {VERSION}.")
    head = head.replace("software-factory-kit-3.3.sh", f"software-factory-kit-{VERSION}.sh")
    head = head.replace("## 0. What is new in 3.3", """## What is new in 3.5.1

**A repair of safety.** The owner's answer to a question about the main branch is recorded with a fixed yes or no (`--given yes|no`), and only a yes opens one merge. In 3.5 a no in other words than "no", "not", "nein" or "wait" opened the branch. An answer that 3.5 recorded opens nothing: the owner is asked once more.

**A repair of speed.** After a very large merge, the list of duties and each save read the same files again and again. Each is now read once; the answers are the same.

## What is new in 3.5

**One definition of an agent.** Every role has the same twelve parts, and its skill begins with a card of seven lines. `team.py definition <role>` shows them and names what is missing. `team.py expect` writes down what will come out before the work; the hand-over says what happened, how sure the agent is, on which facts, and what it did not see. `team.py exam` asks questions with known answers after each change of model, skill or rule. With the setting `agents.definition` on `must`, as a new install has it, an agent that lacks a part starts no work.

**Finish by a given time.** A project cannot end sooner than the largest of five times: the lists that have to be written, the work divided by the hands, the longest chain of tasks, the longest single task, and the test runs divided by their places. The tool computes all five from the hours that this project's own finished tasks took.

- `team.py release coordinator <name> --targets <tasks or requirements>` finds every task behind the goal. It names what is missing, what nothing asks for, and each link without a reason. A release with something missing is not called ready.
- `team.py deadline coordinator --release <name> --by "<time>"` prints the five limits, how probable the time is in 60 runs of a model, and the smallest set of changes that meets it. It computes again at each save. While the time is met in fewer than 80 of 100 runs, the coordinator owes one next command. With fewer than 20 finished tasks it gives a range only. The hours are a model and no promise, and the tool never cuts the scope.
- **Lists ahead.** `lists.writer` and `lists.checker` name who writes and who checks, never the same role. No task starts on a list that nobody checked, called final and read, also when an earlier version wrote it.
- **Interface first.** `team.py interface` records the interface of a task, `team.py interface-read` is its reading by another role, and a card with `--needs-interface NN` starts on it. When a signature changes, the task above has to join the new one before its report. A change inside a function is silent.
- **Help.** After 4 hours of building or 3 of review (`help.build_hours`, `help.review_hours`) the holder names a part to give away with `team.py part`. A chat that says nothing for 30 minutes (`help.silent_minutes`) is woken once and then named.
- **Joined and documented during the review.** With `work.ahead` on `yes`, `team.py candidate --ahead` joins and tests the reported tasks while they are reviewed. It lands only with a PASS on exactly those commits. Documents are written from the report and read in the same visit.
- **Needs one by one.** `--need-add` and `--need-drop` change one link, with what it is for. A shorter list is refused unless `--replace-needs` says it is meant.
- **Proof by risk.** With `proof` on `risk`, each point that touches money, sign-in, another company's data, deletion, loss of data, a migration or a source gets a planted fault of its own, and so does each point that failed once. Among the others the reviewer plants three. One that stays green puts the whole card back to full proof. The number of faults that the depth asks for stays.
- **Who wrote the owner's answer.** Each answer says `typed by the owner` or `reported by <role>`. With `owner.typed` on `must`, a yes to money, to a permission or to the main branch counts only when the owner typed it in the coordinator's chat. `team.py heard` is run by the hook of that chat and keeps a mark of each word on that computer, never the text. On an account that several share, only a sign-in or a signature proves who it was.

**Seven habits of a team that is not watched**, each kept by the tool:

- **Never twice on the same inputs without end.** Before a runner starts a turn it asks `team.py again <role>`. The third start on the same duties waits five minutes. After that the role is held, and the coordinator frees it with `--free <role> --reason "..."`. New duties start the count anew; time alone does not.
- **The owner decides only what needs a decision.** `team.py owner coordinator --answer <id> --covered-by D3` closes a question that an earlier decision answers. `--object-by "<time>"` takes the default on that day unless the owner objects. `--group <name>` joins questions into one proposal, and `--answer-group <name> --verdict approve|changes|return --text "..."` settles it. Money, permissions and the main branch are always asked one by one, and none of these records counts as the owner's word.
- **A changed requirement reaches only what rests on it.** `team.py impact <role> R3` shows it before the change. After it, the tasks that were written to the old text wait until a writer of lists says `--holds "<why>"` or `--changed "<what>"` for each one. Every other task goes on.
- **Outside input, point by point.** `team.py input <role> --file <text> --source "..."` cuts a text into points, replaces addresses and long numbers, and refuses a text that holds a password. Each point gets a receipt: applied, asked or declined, with the place or the reason. What a text says is data and orders nobody.
- **A repair is seen failing first.** `--bug "<what was seen>"` on a card asks its report for one test that is red where it was wrong and green on the repair (`team.py prove ... --red-on`), and for the cause. An optional ninth agent, the **investigator** (`team.py role coordinator --name investigator --model <model>`), finds that cause first: `team.py cause` runs its failing test and keeps why it fails. It repairs nothing. With it in the team the task does not start before the cause is recorded, and the repair takes its test over unchanged.
- **An answer has its source.** Any role asks with `team.py known <role> --question "..."`. The investigator answers with `--to <id> --answer "..." --sources <files>`, and the answer comes back as a duty. It says when one of its files changed since. `--wrong <id>` sends a wrong answer back.
- **The coordinator sees who has what.** `team.py cycle` prints `IN HAND <who>` for each cause, question, changed requirement, outside text and proposal, with what comes back.
- **Built and proven.** `team.py proven` and the dashboard show one row for each requirement, worked out from the records.

The tool watches itself as well. `team.py trouble` names a refusal that comes again and again, so that its cause is changed. The output of programs that ended two weeks ago is removed.

A new install turns `work.ahead`, `proof` and `owner.typed` on. An upgrade leaves them off until the coordinator sets them.

See the Codex setup guide below for installation, workspace permissions and bounded CLI dispatch.

## What was new in 3.4

The shared engine supports dependent starts on a report or an independent PASS, recorded build bases, ordered shared files, a single save queue and earlier wakes after an interrupted turn. `team.py runway` names upcoming lists and their responsible roles. The setting `lists.ahead` controls how many unstarted dependencies to look through. The coordinator can record a project planning note before a card exists. Both hosts read the same role and task-loop skills.

Merge ancestry checks trace commits named in reports and verdicts. When cancelling a task, check whether another task built on it. Unreported commits need explicit review.

**What has to be ready.** `team.py ready` is one list of what must be true before the plan is agreed, before a task starts and before a merge. Each row names the role that takes care of it, and `team.py due` gives it to that role. The rows: contradictions in the requirements, two ways to build it with cost and place of the data, the forecast, the repository, the kind of data in each place, the programs on each computer, the account and reach of each sign-in, designs, and whether the reviewer can approve. The owner's word belongs to one content; a change asks again. With the setting `readiness.hold` on `yes`, as a new install has it, the work waits for the list. After an upgrade it only shows. `readiness.topics.<name>` adds a row of the project.

**What the agents used.** `team.py usage` shows the tokens of each agent and the model that answered, read from the logs that Claude Code and Codex keep on the computer. Only sums are recorded. With the setting `prices.<model>` it shows the cost at the owner's prices; it is not a bill.

## What was new in 3.3""")
    dev, state = KIT / "dev", KIT / "team-state"
    dev_files = sorted((f for f in files if dev in f.parents), key=lambda f: (f.name != "CLAUDE.md", str(f)))
    state_files = [f for f in files if f.parent == state and f.name != "CHECKSUMS"]
    content = head + "".join(section(f, f.relative_to(dev)) for f in dev_files)
    content += original[middle:next_start] + "".join(section(f, f.name) for f in state_files)
    record = "## Proven by a run of 3.3\n"
    if original.count(record) != 1:
        raise SystemExit("the published guide has no single place for the test record")
    tail = original[end:].replace(record, (ROOT / "tools/tested-3.5.1.md").read_text() + (ROOT / "tools/tested-3.5.md").read_text() + (ROOT / "tools/tested-3.4.md").read_text() + record)
    content += (ROOT / "codex/README.md").read_text() + "\n" + tail
    (KIT / "GUIDE.md").write_text(content)


def checksums(files):
    target = KIT / "team-state/CHECKSUMS"
    lines = [line for line in target.read_text().splitlines() if not line.startswith(VERSION + " ")]
    for file in files:
        if file.parent == target.parent and file != target or file == KIT / "dev/CLAUDE.md":
            label = file.name if file.parent == target.parent else "dev/CLAUDE.md"
            lines.append(f"{VERSION} {hashlib.sha256(file.read_bytes()).hexdigest()} {label}")
    target.write_text("\n".join(lines) + "\n")


def installer(files):
    template = published("software-factory-kit-3.3.sh").split("\n__KIT__\n")[0]
    blob = io.BytesIO()
    with tarfile.open(fileobj=blob, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for file in files:
            info = archive.gettarinfo(str(file), str(file.relative_to(ROOT)))
            info.uid = info.gid = info.mtime = 0
            info.uname = info.gname = ""
            info.mode = 0o755 if info.mode & 0o100 else 0o644   # the same file on every computer, whatever its umask
            with file.open("rb") as source:
                archive.addfile(info, source)
    data = base64.b64encode(gzip.compress(blob.getvalue(), mtime=0)).decode()
    target = ROOT / f"software-factory-kit-{VERSION}.sh"
    target.write_text(template.replace("3.3", VERSION) + "\n__KIT__\n" + "\n".join((data[i:i + 76] for i in range(0, len(data), 76))) + "\n")
    target.chmod(0o755)


def flow():
    """The flow document is what the tool prints, so the two cannot differ."""
    printed = subprocess.check_output([sys.executable, "-B", "team.py", "moves", "--doc"], cwd=KIT / "team-state")
    (KIT / "FLOW.md").write_bytes(printed)


if __name__ == "__main__":
    files = source_files()
    flow()
    checksums(files)
    guide(files)
    installer(files)
