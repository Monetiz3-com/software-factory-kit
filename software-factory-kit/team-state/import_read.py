#!/usr/bin/env python3
"""Readers for import_plan.py: a plan as the project keeps it, turned into rows of (label, [(field name, value)]).

One file: CSV, a markdown table, JSON, YAML, or markdown with one "# ID - title" heading for each task.
A folder: one file for each task (markdown with that heading and/or front matter, YAML or JSON), read in name order.
The YAML reader knows the plain subset plans use: maps, lists, [a, b], quoted text and | or > blocks. Every value
stays text, so that an id such as 01 is not turned into a number. A line it cannot read is reported, never guessed.
"""
import csv
import io
import json
import re
from pathlib import Path

KEY = re.compile(r"""("[^"]*"|'[^']*'|[^\s:#\[{"'-][^:]*?)\s*:(?:\s+(.*)|$)""")
HEADING = re.compile(r"#\s+([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:[-–—:]\s+(.+))?$")
TASK_FILES = (".md", ".markdown", ".yaml", ".yml", ".json")


def json_pairs(pairs):
    """Keep a repeated key under another name, so that it is reported instead of lost."""
    out = {}
    for key, value in pairs:
        while key in out:
            key += " (repeated)"
        out[key] = value
    return out


def cells(line):
    line = re.sub(r"^\||(?<!\\)\|$", "", line.strip())
    return [re.sub(r"<br\s*/?>", "\n", c.replace("\\|", "|").strip()) for c in re.split(r"(?<!\\)\|", line)]


def table_row(label, header, values, miss):
    if any(values[len(header):]):
        miss(label, f"more cells than columns: {json.dumps(values[len(header):])[:160]}")
    return label, list(zip(header, values))


def read_table(text, name, miss):
    lines, rows, i = text.splitlines(), [], 0
    while i < len(lines):
        if i + 1 < len(lines) and "|" in lines[i] and all(re.match(r":?-+:?\Z", c) for c in cells(lines[i + 1])):
            header, i = cells(lines[i]), i + 2
            while i < len(lines) and "|" in lines[i]:
                rows.append(table_row(f"{name}line {i + 1}", header, cells(lines[i]), miss))
                i += 1
            continue
        if lines[i].strip():
            miss(f"{name}line {i + 1}", f"not part of a table: {lines[i].strip()[:80]}")
        i += 1
    return rows


class Yaml:
    """The plain subset of YAML. load() gives lists, text, None, and maps as lists of (key, value) pairs."""

    def __init__(self, text, name, miss, first=1):
        self.lines, self.i, self.name, self.miss, self.first = text.splitlines(), 0, name, miss, first

    def peek(self):
        while self.i < len(self.lines):
            text = self.lines[self.i].strip()
            if text and not text.startswith("#") and text not in ("---", "..."):
                return len(self.lines[self.i]) - len(self.lines[self.i].lstrip(" ")), text
            self.i += 1
        return None

    def bad(self, why):
        self.miss(f"{self.name}line {self.i + self.first}", f"{why}: {self.lines[self.i].strip()[:80]}")
        self.i += 1

    def load(self):
        out = self.node(self.peek()[0]) if self.peek() else None
        while self.peek():
            self.bad("not read")
        return out

    def node(self, indent):
        text = self.peek()[1]
        if text == "-" or text.startswith("- "):
            return self.sequence(indent)
        if KEY.match(text):
            return self.mapping(indent)
        self.i += 1
        return self.value(text)

    def sequence(self, indent):
        out = []
        while self.peek() and self.peek()[0] == indent and (self.peek()[1] == "-" or self.peek()[1].startswith("- ")):
            text = self.peek()[1]
            rest = text[1:].strip()
            if not rest:
                self.i += 1
                out.append(self.node(self.peek()[0]) if self.peek() and self.peek()[0] > indent else None)
            elif KEY.match(rest):   # "- key: value" opens a map whose keys line up with this one
                inner = indent + len(text) - len(rest)
                self.lines[self.i] = " " * inner + rest
                out.append(self.mapping(inner))
            else:
                self.i += 1
                out.append(self.value(rest))
        return out

    def mapping(self, indent):
        out = []
        while self.peek() and self.peek()[0] >= indent:
            at, text = self.peek()
            found = KEY.match(text) if at == indent else None
            if not found:
                self.bad("not a 'name: value' line")
                continue
            key, rest = found.group(1).strip().strip("\"'"), (found.group(2) or "").strip()
            self.i += 1
            if rest in ("|", ">", "|-", ">-", "|+", ">+"):
                out.append((key, self.block(indent, rest[0] == ">")))
            elif rest:
                out.append((key, self.value(rest)))
            else:
                nxt = self.peek()
                deeper = nxt and (nxt[0] > indent or nxt[0] == indent and (nxt[1] == "-" or nxt[1].startswith("- ")))
                out.append((key, self.node(nxt[0]) if deeper else None))
        return out

    def block(self, indent, fold):
        got = []
        while self.i < len(self.lines) and (not self.lines[self.i].strip() or len(self.lines[self.i]) - len(self.lines[self.i].lstrip(" ")) > indent):
            got.append(self.lines[self.i])
            self.i += 1
        margin = min((len(g) - len(g.lstrip(" ")) for g in got if g.strip()), default=0)
        return (" " if fold else "\n").join(g[margin:] for g in got).strip()

    def value(self, text):
        if text[:1] in "\"'" and text.endswith(text[0]) and len(text) > 1:
            return text[1:-1]
        text = re.sub(r"\s+#.*$", "", text)
        if text.startswith("[") and text.endswith("]"):
            return [self.value(part.strip()) for part in text[1:-1].split(",") if part.strip()]
        return None if text in ("", "~", "null") else text


def as_data(node):
    """Maps below the top of a task become plain dicts, so that they can be stored on a card."""
    if isinstance(node, list) and node and all(isinstance(x, tuple) for x in node):
        return json_pairs((k, as_data(v)) for k, v in node)
    return [as_data(x) for x in node] if isinstance(node, list) else node


def rows_of(data, name, miss):
    """Rows from loaded JSON or YAML: a list of tasks, a map that holds the list under "tasks", or one task."""
    is_map = lambda x: isinstance(x, dict) or isinstance(x, list) and bool(x) and all(isinstance(p, tuple) for p in x)
    pairs = lambda x: [(k, as_data(v)) for k, v in (x.items() if isinstance(x, dict) else x)]
    if is_map(data):
        lists = [v for k, v in (data.items() if isinstance(data, dict) else data)
                 if str(k).lower() in ("tasks", "plan", "items", "cards") and isinstance(v, list) and v and all(is_map(x) for x in v)]
        if len(lists) != 1:
            return [(name.rstrip(": ") or "item 1", pairs(data))]
        data = lists[0]
    if not isinstance(data, list):
        raise ValueError(f"{name}the plan must be a list of tasks, or one task for each file")
    for n, item in enumerate(data, 1):
        if not is_map(item):
            miss(f"{name}item {n}", f"not a task: {json.dumps(as_data(item))[:160]}")
    return [(f"{name}item {n}", pairs(item)) for n, item in enumerate(data, 1) if is_map(item)]


def read_tasks_md(text, name, miss, fallback=""):
    """Markdown tasks: a "# ID - title" heading for each task, or front matter for one task; a "## name" part is a field.
    Text under the title is kept as the field "notes"."""
    lines, tasks, cur, part, start = text.splitlines(), [], None, None, 0
    has_id = lambda pairs: any(k.lower() in ("id", "task") for k, _ in pairs)
    if lines[:1] == ["---"] and "---" in lines[1:]:
        start = lines.index("---", 1) + 1
        cur = [(k, as_data(v)) for k, v in Yaml("\n".join(lines[1:start - 1]), name, miss, 2).load() or []]
        tasks.append((name.rstrip(": ") or "the file", cur))
    single, titled = cur is not None, False

    def close():
        body = [x for x in part[1] if x.strip()] if part else []
        item = r"\s*(?:[-*•]|\d+[.)])\s+"
        if body:
            cur.append((part[0], [re.sub("^" + item, "", x) for x in body] if all(re.match(item, x) for x in body)
                        else "\n".join(x.strip() for x in body)))
    for n, line in enumerate(lines[start:], start + 1):
        top, sub = re.match(r"#\s+(.+?)\s*$", line), re.match(r"#{2,}\s+(.+?)\s*#*$", line)
        head = HEADING.match(line) if top else None
        if head and not (head.group(2) or re.search(r"\d", head.group(1))):
            head = None   # one word without a number is a title, not a task id
        if top and single and not titled:
            close()
            titled, part = True, ("notes", [])
            if head and not has_id(cur):
                cur.insert(0, ("id", head.group(1)))
            cur.append(("title", head.group(2) if head else top.group(1)))
        elif head and not single:
            close()
            cur, part = [("id", head.group(1)), ("title", head.group(2))], ("notes", [])
            tasks.append((f"{name}line {n}", cur))
        elif (sub or top) and cur is not None:
            close()
            part = ((sub or top).group(1), [])
        elif cur is None:
            if line.strip():
                miss(f"{name}line {n}", f"before the first task heading: {line.strip()[:80]}")
        else:
            part = part or ("notes", [])
            part[1].append(line)
    close()
    if fallback and len(tasks) == 1 and not has_id(tasks[0][1]):
        tasks[0][1].insert(0, ("id", fallback))
    return [(label, [(k, v) for k, v in pairs if v is not None]) for label, pairs in tasks]


def read_file(path, miss, name="", one_task=False):
    """Rows of one file. In a folder (one_task) a file without an id takes it from its name, when that holds a digit."""
    text, kind = Path(path).read_text(encoding="utf-8-sig"), Path(path).suffix.lower()
    stem = Path(path).stem if one_task and re.search(r"\d", Path(path).stem) else ""
    if kind == ".csv":
        table = list(csv.reader(io.StringIO(text, newline=""), strict=True))
        return [table_row(f"{name}row {n}", table[0], [v.strip() for v in row], miss)
                for n, row in enumerate(table[1:], 2) if any(v.strip() for v in row)]
    if kind == ".json" or text.lstrip().startswith(("[", "{")):
        rows = rows_of(json.loads(text, object_pairs_hook=json_pairs), name, miss)
    elif kind in (".yaml", ".yml"):
        rows = rows_of(Yaml(text, name, miss).load(), name, miss)
    elif text.startswith("---\n") or any(HEADING.match(x) and not x.startswith("##") for x in text.splitlines()) \
            and not re.search(r"^\s*\|?\s*:?-+:?\s*\|", text, re.M):
        return read_tasks_md(text, name, miss, stem)
    else:
        return read_table(text, name, miss)
    if stem and len(rows) == 1 and not any(k.lower() in ("id", "task") for k, _ in rows[0][1]):
        rows[0][1].insert(0, ("id", stem))
    return rows


def read_plan(path, miss):
    """Return a list of (row label, [(column name, value)]) for a plan file, or a folder with one file for each task."""
    if not Path(path).is_dir():
        return read_file(path, miss)
    rows = []
    for file in sorted(p for p in Path(path).rglob("*") if p.is_file() and p.suffix.lower() in TASK_FILES):
        name = f"{file.relative_to(path)}: "
        try:
            rows += read_file(file, miss, name, one_task=True)
        except (ValueError, csv.Error) as why:
            miss(name.rstrip(": "), f"the file cannot be read: {why}")
    return rows
