#!/usr/bin/env python3
"""The case of 3.5.1: the owner's yes for the main branch is a fixed field, and no wording of an answer opens the branch.
Usage: python3 test_mainword.py     The case has a team of its own in a temporary folder and uses the commands of the tool."""
import json
import re
import shutil
import subprocess
import sys

from test_finish import Finish
from test_waits import FAILED, RUN, TMP, case

NO = ("Absolutely not", "Please hold off", "Don't merge yet", "Hold on", "Never", "Stop", "I would rather not", "Nope", "Negative", "Later, after the demo", "Let us discuss first", "Do not",
      "Under no circumstances", "Nein", "No", "not now", "wait", "Maybe", "I am not sure, so no", "Yes is not my answer")


def opens(t):
    code = "import team, team_roles; print(team_roles.main_yes('main'))"
    done = subprocess.run([sys.executable, "-B", "-c", code], cwd=t.at, capture_output=True, text=True)
    return done.stdout.strip() or done.stderr[-300:]


def ask(t, *more):
    out = t.do("owner", "coordinator", "--ask", "May the finished work go into main?", "--recommend", "yes", "--default", "it waits", *more)
    return (re.search(r"Question (Q\S+) recorded", out) or [out, ""])[1]


def main():
    t = Finish("mainword")
    t.do("setting", "coordinator", "--key", "owner.typed", "--value", "may")
    case("no question, no yes", opens(t) == "False")
    q = ask(t, "--about", "main")
    out = t.do("owner", "coordinator", "--answer", q, "--text", "yes")
    case("an answer about the main branch without the fixed field is refused", "REFUSED" in out and "--given yes|no" in out, out)
    case("... and it opens nothing", opens(t) == "False")
    wrong = []
    for text in NO:
        out = t.do("owner", "coordinator", "--answer", q, "--text", text, "--given", "no")
        if "REFUSED" in out or opens(t) != "False":
            wrong.append((text, out))
        q = ask(t, "--about", "main")
    case(f"{len(NO)} ways of saying no open nothing", not wrong, str(wrong))
    (t.at / f"owner/{q}--answer.json").write_text(json.dumps({"id": q, "text": "Absolutely not", "time": "2099-01-01 00:00"}))
    case("an answer as versions before 3.5.1 wrote it, with a no in other words, opens nothing", opens(t) == "False")
    (t.at / f"owner/{q}--answer.json").write_text(json.dumps({"id": q, "text": "yes", "time": "2099-01-01 00:00"}))
    case("... and with a yes it opens nothing either: the owner is asked once more", opens(t) == "False")
    (t.at / f"owner/{q}--answer.json").unlink()
    out = t.do("owner", "coordinator", "--answer", q, "--text", "no objection, go ahead", "--given", "yes")
    case("a yes in the fixed field opens the branch, whatever the first word is", "REFUSED" not in out and opens(t) == "True", out)
    kept = json.loads((t.at / f"owner/{q}--answer.json").read_text())
    case("the owner's words are kept beside the field", kept.get("given") == "yes" and kept.get("text") == "no objection, go ahead", str(kept))
    (t.at / "landed").mkdir(exist_ok=True)
    (t.at / "landed/01--main.json").write_text(json.dumps({"task": "01", "branch": "main", "pr": None, "commit": "a" * 40, "owner_said": "", "by": "coordinator", "time": "2099-01-02 00:00 UTC"}))
    case("one yes opens one merge", opens(t) == "False", opens(t))
    other = ask(t)
    out = t.do("owner", "coordinator", "--answer", other, "--text", "blue", "--given", "yes")
    case("the fixed field does not belong to an ordinary question", "REFUSED" in out, out)
    case("... which is answered in words as before", "REFUSED" not in t.do("owner", "coordinator", "--answer", other, "--text", "blue"))


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"{RUN[0]} cases, {len(FAILED)} failed")
    sys.exit(bool(FAILED))
