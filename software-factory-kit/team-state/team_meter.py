"""What each agent used, measured. Claude Code and Codex write a log of every chat on the computer it runs on; this module adds up the tokens of the chats
that ran in the folder of this role, by the model that really answered, and records the sums (usage/<role>.json). No text of a chat is read into a
record, and no log of another folder is opened further than its first line. Money is a sum of these tokens and the prices the owner records
(setting prices): never a bill, and without a price it is said to be unknown."""
import hashlib
import json
import os
import platform
import re
from pathlib import Path

from team_core import HUB, ROOT, Refused, dump, load, now, on, put
from team_roles import code_folder, model_gaps
from team_settings import GROUPS, config, setting

KINDS = ("input", "cache_write", "cached", "output")
MARK = ".meter"   # of this computer: how far each log was read, and its sums
MOST = 64 << 20   # so much of the logs is read in one save; the next one goes on
PLACES = {"claude": lambda home: Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude"), "codex": lambda home: Path(os.environ.get("CODEX_HOME") or home / ".codex")}


def number(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0


def logs_in(place, pattern):
    """The logs below this folder; none where it does not exist. A folder that this program may not open is an OSError: never taken for an empty one."""
    try:
        os.scandir(place).close()
    except (FileNotFoundError, NotADirectoryError):
        return []
    return sorted(place.rglob(pattern))


def claude_logs(home, here):
    """The logs of the chats of this folder: the product names their folder after it. A helper's log lies below its chat's."""
    return logs_in(PLACES["claude"](home) / "projects" / re.sub(r"[^A-Za-z0-9]", "-", here), "*.jsonl")


def claude_line(entry, log):
    """One answer is written in several lines with the same id: the last one counts."""
    message = entry.get("message") if entry.get("type") == "assistant" else None
    used = message.get("usage") if isinstance(message, dict) else None
    if not isinstance(used, dict) or not message.get("id") or str(message.get("model", "")).startswith("<"):
        return
    seen = [number(used.get(k)) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")]
    if log.get("last", [None])[0] == message["id"]:
        add(log, log["last"][1], log["last"][2], -1)
    add(log, message["model"], seen, 1)
    log["last"] = [message["id"], message["model"], seen]


def codex_logs(home, here):
    return logs_in(PLACES["codex"](home) / "sessions", "rollout-*.jsonl")


def codex_line(entry, log):
    """Codex writes the sum of the chat so far: what it grew by belongs to the model of that moment."""
    body = entry.get("payload") if isinstance(entry.get("payload"), dict) else {}
    if entry.get("type") == "turn_context" and body.get("model"):
        log["model"] = body["model"]
    info = body.get("info") if entry.get("type") == "event_msg" and body.get("type") == "token_count" else None
    total = info.get("total_token_usage") if isinstance(info, dict) else None
    if not isinstance(total, dict):
        return
    split = lambda t: [max(0, number(t.get("input_tokens")) - number(t.get("cached_input_tokens"))), 0, number(t.get("cached_input_tokens")), number(t.get("output_tokens"))]
    seen, last, one = split(total), log.get("sum"), info.get("last_token_usage")
    grown = [a - b for a, b in zip(seen, last)] if last else []
    if not grown or min(grown) < 0:   # the first count of a chat, which a helper takes over from its parent, or one that began anew: only the last answer is its own
        grown = split(one) if isinstance(one, dict) else seen
    add(log, log.get("model", "unknown"), grown, 1)
    log["sum"] = seen


def codex_here(first, here):
    body = first.get("payload") if first.get("type") == "session_meta" and isinstance(first.get("payload"), dict) else {}
    return os.path.realpath(body.get("cwd") or "/") == here


READERS = {"claude": (claude_logs, claude_line, None), "codex": (codex_logs, codex_line, codex_here)}   # another product: one more row


def add(log, model, seen, sign):
    old = log["models"].setdefault(model, [0, 0, 0, 0])
    log["models"][model] = [a + sign * b for a, b in zip(old, seen)]


def entry_of(line):
    try:
        found = json.loads(line)
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}


def read_on(path, log, reader, belongs, here, left):
    """The new whole lines of one log. Returns how many bytes were read."""
    size = os.stat(path).st_size
    if log.get("other") or size <= log["at"]:
        return 0
    with open(path, "rb") as file:
        if belongs and not log["at"]:
            if not belongs(entry_of(file.readline()), here):
                log["other"] = True
                return 0
            file.seek(0)
        file.seek(log["at"])
        text = file.read(left)
    end = text.rfind(b"\n") + 1
    if not end and len(text) == left:   # one line that is longer than all that may be read
        end = len(text)
    for line in text[:end].split(b"\n"):
        if b"usage" in line or b"turn_context" in line:
            reader(entry_of(line), log)
    log["at"] += end
    return end


def measure(role, outside=False):
    """Read what is new in the logs of this folder and record the sums of this role, when they changed. A closed place of work may not open the logs of
    the chats, and need not: its launcher, which stands outside, reads them after each turn (outside: the sums go to the mark of this computer alone,
    and no record is touched), and the next save records what stands there."""
    here, name = os.path.realpath(code_folder(None) or ROOT), f"usage/{role}.json"
    marks, place = load_mark(ROOT / MARK), hashlib.sha256(f"{platform.node()} {here}".encode()).hexdigest()[:12]
    old = load(ROOT / name) if (ROOT / name).exists() else {"role": role, "places": {}}
    before, late = json.dumps(marks, sort_keys=True), False
    if marks.get("role") != role or marks.get("folder") != here:   # what was used here before belongs to another role, or is counted in the record already
        late = bool(marks) or place in old["places"]
        marks = {"role": role, "folder": here, "logs": {}, "base": old["places"].get(place, {})}
    left, closed = MOST, []
    for logs, reader, belongs in READERS.values():
        try:
            files = logs(Path.home(), here)
        except OSError as exc:
            closed += [] if marks.get("outside") else [str(exc.filename)]
            continue
        for file in files:
            log = marks["logs"].get(str(file)) or {"at": 0, "models": {}}
            try:
                if late:   # read once to its end, for the point from which on it counts
                    read_on(file, log, reader, belongs, here, os.stat(file).st_size + 1)
                    log.update(models={}, last=[None])
                if left > 0:
                    left -= read_on(file, log, reader, belongs, here, left)
            except OSError:   # a closed place, or a log that went a moment ago: a save never stops for a count, and team.py usage says that some are missing
                closed.append(str(file))
                continue
            marks["logs"][str(file)] = log
    marks["closed"] = len(closed)
    if outside:
        marks["outside"] = True
        return put(MARK, json.dumps(marks))
    if json.dumps(marks, sort_keys=True) == before and not marks.get("outside"):
        return
    put(MARK, json.dumps(marks))
    sums = {m: list(seen) for m, seen in marks["base"].items()}
    for log in marks["logs"].values():
        for model, seen in log["models"].items():
            if any(seen):
                sums[model] = [a + b for a, b in zip(sums.get(model, [0, 0, 0, 0]), seen)]
    if sums and old["places"].get(place) != sums or bool(closed) != bool(old.get("closed")):
        dump(name, {**old, "places": {**old["places"], **({place: sums} if sums else {})}, "closed": len(closed), "time": now()})


def load_mark(path):
    try:
        return json.loads(path.read_text()) if path.exists() else {}
    except ValueError:   # cut off: what was counted stands in the record, and the count goes on from here
        return {"role": ""}


def used():
    """[(role, model, [tokens of each kind])] of the whole project, the roles by name."""
    out = {}
    for path in sorted((ROOT / "usage").glob("*.json")):
        record = load(path)
        for model, seen in [x for sums in record["places"].values() if isinstance(sums, dict) for x in sums.items()]:
            if isinstance(seen, list) and len(seen) == len(KINDS):   # a later version may write more beside them
                out[record["role"], model] = [a + b for a, b in zip(out.get((record["role"], model), [0, 0, 0, 0]), seen)]
    return [(role, model, seen) for (role, model), seen in sorted(out.items())]


def price(model):
    """The recorded price of a model: the longest name that the model's own name holds."""
    table = {k: v for k, v in setting("prices").items() if isinstance(v, dict)}
    return next((table[k] for k in sorted(table, key=len, reverse=True) if k in model), None)


def cost(model, seen):
    p = price(model)
    return None if p is None else sum(n * p[k] for n, k in zip(seen, KINDS)) / 1_000_000


def money(rows):
    """What these rows cost at the recorded prices, in words."""
    known, unit = [cost(m, s) for _, m, s in rows], setting("prices").get("currency") or "USD"
    if not rows or all(c is None for c in known):
        return "cost unknown: no price is recorded"
    lack = sorted({m for (_, m, _), c in zip(rows, known) if c is None})
    return f"{sum(c for c in known if c is not None):.2f} {unit} at the recorded prices, not a bill" + (f"; without {', '.join(lack)}, which has no price" if lack else "")


def usage_rows():
    """The table for the page: role, model that answered, tokens by kind, cost."""
    unit = setting("prices").get("currency") or "USD"
    return [[role, model, *(f"{n:,}" for n in seen), "unknown" if cost(model, seen) is None else f"{cost(model, seen):.2f} {unit}"] for role, model, seen in used()]


def cmd_usage(a):
    """The tokens each agent used in this project, by the model that answered, and what they cost at the prices the owner recorded. --read: the launcher of
    a role counts its chats from outside their closed place of work; the next save of the role records it."""
    if a.read:
        if not (ROOT / ".role").is_file() or (ROOT / ".role").read_text().strip() != a.read:
            raise Refused(f"This folder does not hold the role {a.read}: its chats are counted from its own folder")
        measure(a.read, outside=True)
        return print(f"The chats of {a.read} are counted up to now. Its next save records it")
    rows = used()
    for record in [load(p) for p in sorted((ROOT / "usage").glob("*.json"))]:
        if record.get("closed"):
            print(f"NOT COUNTED {record['role']}: {record['closed']} logs of its chats may not be read from there")
    if not rows:
        return print("Nothing is measured yet. Each save of a chat adds what it used, from the log that Claude Code or Codex keeps on its computer")
    width = max(len(r) for r, _, _ in rows)
    for role, model, seen in rows:
        c = cost(model, seen)
        print(f"{role:<{width}}  {model}: " + ", ".join(f"{k.replace('_', ' ')} {n:,}" for k, n in zip(KINDS, seen)) + (f"; {c:.2f}" if c is not None else ""))
    print(f"TOTAL {sum(sum(s) for _, _, s in rows):,} tokens; {money(rows)}")
    if any(price(m) is None for _, m, _ in rows):
        print(f"A price for a million tokens is recorded by the coordinator: team.py setting {HUB} --key prices.<model> --value '{{\"input\": 0, \"cache_write\": 0, \"cached\": 0, \"output\": 0}}'")
    for name, seen, want in model_gaps(config()):
        print(f"OTHER MODEL {name}: {want} is recorded for it, and it runs on {seen}")
    print("A chat that has not saved, or that keeps no log on its computer, is not in these sums")


def line():
    """One line for the first part of the page."""
    rows = used()
    shut = [r["role"] for r in (load(p) for p in sorted((ROOT / "usage").glob("*.json"))) if r.get("closed")]
    lack = f"; not counted in full: {', '.join(shut)}, whose logs may not be read from there" if shut else ""
    return f"{sum(sum(s) for _, _, s in rows):,} tokens by {len({r for r, _, _ in rows})} agents; {money(rows)}{lack}" if rows or lack else "Nothing is measured yet"


def prices_setting(names, value):
    """prices.currency is a word; every other key is a model, with its four prices for a million tokens."""
    if names[1:] == ["currency"] and isinstance(value, str) and value.strip():
        return
    if names[1:] == ["currency"] or not (isinstance(value, dict) and set(value) == set(KINDS) and all(isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 for v in value.values())):
        raise Refused(f"The price of a model holds {', '.join(KINDS)}, each a number for a million tokens: --key prices.<model> --value '{{\"input\": 1, \"cache_write\": 1, \"cached\": 1, \"output\": 1}}'")


GROUPS["prices"] = (prices_setting, list)
on("saving", measure)
on("usage-page", lambda: (line(), usage_rows()))
