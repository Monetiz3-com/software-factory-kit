#!/usr/bin/env python3
"""An invented online shop, run by the real tool, for the pictures of the dashboard in docs/. No project, person or company of the world is in it.
Usage: python3 tools/demo-shop.py <new folder>     It leaves <new folder>/shop/state/DASHBOARD.html, with some tasks done and some in work.
Each role does what its own list says, as in the generated projects of states.py; the token logs are invented too, in the form that Claude Code writes."""
import json
import os
import random
import shutil
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent / "software-factory-kit/team-state"
sys.path.insert(0, str(KIT))
sys.dont_write_bytecode = True
CARDS = [("01", "Product page", "a visitor sees a product with its price", "", "1", "product", "shows the price of a product"),
         ("02", "Order list", "the owner sees every order", "", "2", "orders", "shows each order once"),
         ("03", "Basket", "a visitor puts products into a basket", "01", "1", "product", "keeps two products after a reload"),
         ("04", "Message about a new order", "the owner hears of each new order", "02", "2", "orders", "sends one message for one order"),
         ("05", "Gift voucher", "a visitor pays with a voucher", "03", "1", "product", "takes the voucher off the sum"),
         ("06", "Monthly report", "the owner sees the sales of a month", "02", "2", "orders", "adds up the sales of a month")]
SUMS = {"coordinator": ("model-large", 1200, 90000, 2100000, 21000), "builder-1": ("model-medium", 900, 160000, 3900000, 52000), "builder-2": ("model-medium", 700, 120000, 2800000, 39000),
        "reviewer-1": ("model-large", 800, 110000, 2500000, 24000), "product-manager": ("model-large", 500, 60000, 900000, 15000)}


def main(folder):
    folder.mkdir()
    code, state, home = folder / "shop/code", folder / "shop/state", folder / "home"
    (code / ".claude").mkdir(parents=True), state.mkdir(), home.mkdir()
    for path in [*KIT.glob("team*.py"), *(KIT / n for n in (".gitattributes", ".gitignore", "checks.sh", "gate.sh", "limits.sh"))]:
        shutil.copy(path, state)
    os.environ.update(STATES_AT=str(state), HOME=str(home), KIT_GATE_DIR=str(folder / "gate"), KIT_GATE_FREE_MB="999999")
    import states
    import test_outside
    test_outside.block()
    os.chdir(code)
    (code / "shared").write_text("a\n"), (code / ".claude/keep").write_text("\n")
    states.git("init", "-q", "-b", "dev"), states.git("config", "user.email", "t@example.com"), states.git("config", "user.name", "t")
    states.git("add", "-A"), states.git("commit", "-qm", "base")
    sys.path.insert(0, str(state))
    for path in KIT.glob("team_*.py"):
        __import__(path.stem)

    class Shop(states.Project):
        def make(self):
            do = self.do
            self.builders, self.reviewers, self.proving, self.new, self.asleep, self.events = ["builder-1", "builder-2"], ["reviewer-1", "reviewer-2"], False, random.Random(1), set(), 0
            self.roles = ["coordinator", "product-manager", *self.builders, *self.reviewers, "merger"]
            for key, value in {"host": "local", "depth.standard.faults": "no", "depth.deep.faults": "no", "readiness.hold": "yes", "prices.currency": "USD",
                               "prices.model-large": '{"input": 5, "cache_write": 6, "cached": 0.5, "output": 25}', "prices.model-medium": '{"input": 3, "cache_write": 4, "cached": 0.3, "output": 15}'}.items():
                do("setting", "coordinator", "--key", key, "--value", value)
            for name in ("README.md", "docs/GUIDE.md", "CHANGELOG.md", "docs/TASKS.md"):
                do("setting", "coordinator", "--key", "required_docs." + name, "--value", "none")
            for role in self.roles[1:]:
                do("role", "coordinator", "--name", role, "--model", "model-medium", *(["--lane", role[-1]] if role in self.builders else []))
            (folder / "shop/about.md").write_text("A small shop that sells gifts.\n")
            do("project", "coordinator", "--name", "Gift shop", "--goal", "Visitors order gifts, and the owner sees each order", "--done-when", "an order arrives and is listed", "--details", str(folder / "shop/about.md"), "--host", "local")
            do("project", "coordinator", "--understanding", "A small shop: products, basket, orders. Not in it: stock and delivery.", "--agreed", "yes, that is it")
            do("vision", "product-manager", "--text", "Anyone finds a gift and orders it in two minutes.")
            do("requirement", "product-manager", "--id", "R1", "--text", "A visitor orders a gift")
            for name, purpose in (("product", "Products, basket and payment"), ("orders", "Orders, messages and reports")):
                do("component", "product-manager", "--name", name, "--purpose", purpose, "--paths", f"src/{name}")
            for n, (task, title, goal, needs, lane, part, check) in enumerate(CARDS):
                do("card", "coordinator", task, "--title", title, "--goal", goal, "--reviewer", self.reviewers[n % 2], "--holds", f"src/{part}/t{task}", "--uses", "none", "--lane", lane, "--components", part, "--requirements", "R1", *(["--needs", needs] if needs else []))
                do("criterion", "coordinator", task, "--id", "A1", "--text", f"the page {check}", "--check", "open the page", "--expect", f"it {check}")
            do("setting", "coordinator", "--key", "schedule", "--value", "auto")
            for role in self.roles:
                do("status", role, "--doing", "ready", "--next", "wait")
            for kind, text in {"first-use": "The first orders can be taken in one week", "full-release": "Everything is ready in three weeks", "estimate": "About 300 USD for the agents", "operating-cost": "About 20 USD a month for the server",
                               "risk": "The payment provider may need a week to open the account"}.items():
                do("note", "product-manager", "--kind", kind, "--text", text)

        def left(self):   # the picture is taken in the middle of the work
            done = [t for t, c in self.cards().items() if c["status"] == "Done"]
            return [] if len(done) >= 3 and any(c["step"][:1] in "35" and c["status"] != "Done" for c in self.cards().values()) else super().left()

        def prepare(self, role, line):
            if "--topic architecture" in line and role == "product-manager":
                return self.do("ready", role, "--topic", "architecture", "--field", "option=One small server | 20 USD a month | in your own country", "--field", "option=A shop service | 60 USD a month | at the provider", "--field", "advice=One small server")
            if "--topic requirements" in line:
                return self.do("ready", role, "--topic", "requirements", "--field", "read=about.md", "--field", "conflict=the text says no account is needed | the example page asks for one", "--field", "settled=1: no account, the owner's word")
            return super().prepare(role, line)

        def turn(self, role):
            """The log of one more turn, as Claude Code keeps it."""
            (home / role).mkdir(exist_ok=True)
            os.environ["HOME"] = str(home / role)   # one folder of records serves all the roles here, so each role keeps its logs, and the mark of what is counted, apart
            mark, own = state / ".meter", home / role / "mark"
            if getattr(self, "last", role) != role and mark.exists():
                shutil.move(str(mark), home / self.last / "mark")
            if own.exists():
                shutil.move(str(own), mark)
            self.last = role
            if role in SUMS:
                self.at = getattr(self, "at", 0) + 1
                model, *sums = SUMS[role]
                import re
                log = home / role / ".claude/projects" / re.sub("[^A-Za-z0-9]", "-", os.path.realpath(code)) / f"{role}.jsonl"
                log.parent.mkdir(parents=True, exist_ok=True)
                with open(log, "a") as out:
                    out.write(json.dumps({"type": "assistant", "cwd": str(code), "message": {"id": f"m{self.at}", "model": model, "usage": dict(zip(("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"), sums))}}) + "\n")

        def act(self, role, line):
            self.turn(role)
            return super().act(role, line)

    shop = Shop(3, folder / "shop")
    try:
        print(f"{shop.run()} turns")
    except states.Fault as why:
        sys.exit(f"{why}\n" + "\n".join(shop.log[-12:]))
    shop.do("owner", "coordinator", "--ask", "Shall new orders reach you by e-mail or by text message?", "--task", "04", "--recommend", "e-mail, it costs nothing extra", "--default", "work on the message waits", "--holds", "task")
    shop.do("board")
    print(state / "DASHBOARD.html")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
