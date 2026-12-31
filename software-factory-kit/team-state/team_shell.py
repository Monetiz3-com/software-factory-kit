"""Reads a shell command as the shell does, for the guard: the simple commands in it, the words of each, what a word stands for
(patterns, variables set in the same command, the folder after cd), and which words of the usual commands name a place they
read. Nothing is run. What a script or a program does when it runs cannot be seen here."""
import glob
import itertools
import os
import re

SHELLS = ("bash", "sh", "zsh", "dash", "ksh")
# Per command: how many words before the places are no place (a pattern, a script), the options that take a value, and the ones that give that pattern.
TOOLS = {"grep": (1, "efmABCdD", "ef"), "egrep": (1, "efmABCdD", "ef"), "fgrep": (1, "efmABCdD", "ef"), "rg": (1, "efmABCdgtTMjEr", "ef"), "ag": (1, "ABCmGp", ""), "ack": (1, "ABCm", ""),
         "fd": (1, "eEdtxXSjco", ""), "find": (0, "", ""), "tree": (0, "LPIo", ""), "du": (0, "dtB", ""), "sed": (1, "ef", "ef"), "awk": (1, "Fvf", "f"), "jq": (1, "Lf", "f"),
         "head": (0, "nc", ""), "tail": (0, "ncs", ""), "sort": (0, "ktoST", ""), "od": (0, "AjNtw", ""), "xxd": (0, "clsog", ""), "nl": (0, "bdfhilnpsvw", ""), "strings": (0, "ntTes", ""),
         "cat": (0, "", ""), "ln": (0, "St", ""), "rsync": (0, "ef", ""), "less": (0, "", ""), "more": (0, "", ""), "wc": (0, "", ""), "diff": (0, "xXUCW", ""), "cp": (0, "tS", ""), "bat": (0, "lHr", ""), "ls": (0, "IwT", ""), "for": (0, "", "")}
LONG = ("--regexp", "--file", "--max-count", "--after-context", "--before-context", "--context", "--include", "--exclude", "--exclude-dir", "--exclude-from", "--type", "--type-not", "--glob", "--iglob",
        "--max-depth", "--extension", "--threads", "--lines", "--bytes", "--expression", "--field-separator", "--key", "--from-file")   # their value may be a word of its own
SEARCHES = ("find", "tree", "du", "rg", "ag", "ack", "fd", "rsync")   # they go through a folder without being asked to
MARKED = "*?[{,}~$"   # a character of these that stood in quotes means itself


class Word(str):
    """One word as the command receives it; raw is the same with the quoted characters of MARKED marked."""


class Command(list):
    """The words of one simple command; level: how many ( or $( it stands in; reads: the files sent into it with <; writes: the files that > makes."""


def whole(text):
    w = Word(text); w.raw = text
    return w


def marked(text):
    return "".join(chr(0xE000 + MARKED.index(c)) if c in MARKED else c for c in text)


OPERATOR = re.compile(r"&>>|&>|<<<|<<-|<<|<>|<&|<|>>|>&|>\||>")


def parse(text, i=0, level=0, until=""):
    """Reads the text as the shell does. Returns ([every command in it, also inside $( ) and backticks], where it stopped).
    A quoted text is one word, whatever stands in it, and the body of a here-document is data, unless a shell receives it."""
    found, line, docs = [], [], []   # the commands, the ones of this line, the here-documents that begin after this line
    state = {"word": "", "raw": "", "on": False, "quoted": False, "after": ""}
    def fresh():
        c = Command(); c.level, c.reads, c.given, c.writes = level, [], [], []
        return c
    now = [fresh()]
    def put(char, quoted=False):
        state["word"] += char; state["raw"] += marked(char) if quoted else char; state["on"] = True
    def end_word():
        if state["on"]:
            w, after = Word(state["word"]), state["after"]
            w.raw = state["raw"]
            if after == "<":
                now[0].reads.append(w)
            elif after in ("<<", "<<-"):
                docs.append((str(w), state["quoted"], after))
            elif after == "<<<":
                now[0].given.append(str(w))
            elif after and (after != ">&" or not re.fullmatch(r"\d+|-", w)):
                now[0].writes.append(w)
            elif not after:
                now[0].append(w)
            state["after"] = ""
        state.update(word="", raw="", on=False, quoted=False)
    def end_command():
        end_word()
        found.append(now[0]); line.append(now[0])
        if any(os.path.basename(w) in SHELLS for w in now[0]):
            for inner in now[0].given:
                found.extend(parse(inner, 0, level + 1)[0])
        now[0] = fresh()
    def inside_out(i, quoted):
        """A $( ) or a backtick at i: its commands are read, its text stays in the word. Returns where it ends, or 0 when there is none at i."""
        if text.startswith("$((", i) and "))" in text[i:]:
            end = text.index("))", i) + 2
        elif text.startswith("$(", i):
            inner, end = parse(text, i + 2, level + 1, ")")
            found.extend(inner)
        elif text[i] == "`":
            end = i + 1
            while text[end:end + 1] != "`":
                end += 2 if text[end:end + 1] == "\\" else 1
                if end >= len(text):
                    raise ValueError("an open backtick")
            found.extend(parse(text[i + 1:end], 0, level + 1)[0])
            end += 1
        else:
            return 0
        for c in text[i:end]:
            put(c, quoted)
        return end
    while i < len(text):
        c = text[i]
        if c == "\\":
            if text[i + 1:i + 2] != "\n":
                put(text[i + 1:i + 2], True)
            i += 2
        elif c == "'" or text.startswith("$'", i):
            i += 1 + (c == "$")
            while text[i:i + 1] != "'":
                if i >= len(text):
                    raise ValueError("an open quote")
                i += c == "$" and text[i] == "\\"
                put(text[i:i + 1], True); i += 1
            state.update(on=True, quoted=True); i += 1
        elif c == '"':
            i += 1
            while text[i:i + 1] != '"':
                if i >= len(text):
                    raise ValueError("an open quote")
                if text[i] == "\\" and text[i + 1:i + 2] in ("$", "`", '"', "\\", "\n"):
                    put(text[i + 1].replace("\n", ""), True); i += 2
                    continue
                end = inside_out(i, True)
                if not end:
                    put(text[i], text[i] != "$")
                i = end or i + 1
            state.update(on=True, quoted=True); i += 1
        elif c in "$`" and inside_out_at(text, i):
            i = inside_out(i, False)
        elif c == "\n":
            end_command(); i += 1
            for word, quoted, how in docs:
                body = re.match(r"(?s)(.*?)^" + ("\t*" if how == "<<-" else "") + re.escape(word) + r"$\n?", text[i:], re.M)
                if not body:
                    continue   # it has no end: read on as commands
                i += body.end()
                if any(os.path.basename(w) in SHELLS for one in line for w in one):
                    found.extend(parse(body.group(1), 0, level + 1)[0])
                elif not quoted:   # the shell runs what stands in $( ) and backticks there
                    found.extend(parse('"' + body.group(1).replace('"', " ") + '"', 0, level)[0][:-1])   # the last one is the text itself
            line, docs = [], []
        elif c in " \t\r":
            end_word(); i += 1
        elif c == "#" and not state["on"]:
            i = text.index("\n", i) if "\n" in text[i:] else len(text)
        elif c in "<>" and text[i + 1:i + 2] == "(":
            end_word()
            inner, i = parse(text, i + 2, level + 1, ")")
            found.extend(inner)
        elif OPERATOR.match(text, i):
            if state["word"].isdigit():   # the number of the stream: 2>
                state.update(word="", raw="", on=False)
            end_word()
            state["after"] = OPERATOR.match(text, i).group(0)
            i += len(state["after"])
        elif c == "(":
            end_word()
            if text.startswith("((", i) and "))" in text[i:]:
                i = text.index("))", i) + 2
                continue
            inner, i = parse(text, i + 1, level + 1, ")")
            found.extend(inner)
        elif c in ";&|)":
            end_command(); i += 1
            if c == until:
                return found, i
        else:
            put(c); i += 1
    if until:
        raise ValueError("an open bracket")
    end_command()
    return found, i


def inside_out_at(text, i):
    return text[i] == "`" or text.startswith("$(", i)


def commands(text):
    """Every simple command in the text. A text that is not whole (an open quote) is read line by line without its quotes."""
    try:
        return parse(text)[0]
    except (ValueError, RecursionError):
        out = []
        for line in text.replace("`", "\n").split("\n"):
            for part in re.split(r"[();&|]+", re.sub(r"[<>]+&?\s*[^\s;&|()]+", " ", line.replace('"', " ").replace("'", " "))):
                c = Command(whole(w) for w in part.split()); c.level, c.reads, c.given, c.writes = 0, [], [], []
                out.append(c)
        return out
BEFORE = ("if", "then", "elif", "else", "do", "while", "until", "!", "{", "time")   # words of the shell before a command
WRAPS = ("command", "builtin", "exec", "env", "nohup", "nice", "sudo", "timeout", "stdbuf")   # commands that start another one
TELLS = ("team.py", "sync.sh", "echo", "printf", "ln", "rsync", "tee")   # besides the TOOLS that read files: whatever stands behind them, they run nothing
STARTS = SHELLS + ("eval", "ssh", "xargs", "watch", "su", "script", "parallel", "docker", "podman")   # a word of theirs may be a whole command
TEXTS = ("-m", "-b", "-t", "--message", "--title", "--body", "--subject", "--need", "--text", "--doing", "--next", "--reason", "--owner-said")


def runs(body):
    """The words of a command that can run something: the program and its options, and never the text of an argument. A program
    that only reads or prints runs nothing but itself; find runs what stands after -exec."""
    names = [os.path.basename(w) for w in body]
    if names[:1] == ["find"]:
        return body[:1] + next((body[i + 1:] for i, w in enumerate(body) if w in ("-exec", "-execdir", "-ok", "-okdir")), [])
    if any(n in TELLS or n in TOOLS and n != "for" for n in names[:1]) or any(n in ("team.py", "sync.sh") for n in names[:2]):
        return body[:1]
    return list(body)


def program(body):
    """What the never list is held against: the program by its name, and its words without those that are a text."""
    words = runs(body)
    texts = bool(words) and os.path.basename(words[0]) not in STARTS
    if words and re.match(r"python[0-9.]*$", os.path.basename(words[0])):   # python -m <module>: the module is the program, no text
        at = 1
        while at < len(words) and re.match(r"-[^mc]", words[at]):
            at += 2 if words[at] in ("-W", "-X") else 1
        if at < len(words) and words[at].startswith("-m"):
            words = ([words[at][2:]] if words[at][2:] else []) + words[at + 1:]
    return " ".join([os.path.basename(words[0])] + [w for i, w in enumerate(words) if i and not (texts and (re.search(r"\s", w) or words[i - 1] in TEXTS))]) if words else ""


def bare(words):
    """The command itself: without NAME=value, the words of the shell and the commands that only start it."""
    body, wrapped = Command(words), False
    body.reads, body.writes = words.reads, words.writes
    while body:
        name = os.path.basename(body[0])
        if name in BEFORE or re.match(r"[A-Za-z_][A-Za-z0-9_]*=", body[0]) or wrapped and (body[0].startswith("-") or re.match(r"[0-9.]+[smhd]?$", body[0])):
            del body[0]
        elif name in WRAPS and len(body) > 1:
            wrapped = True
            del body[0]
        else:
            break
    return body


def braces(text):
    """a{b,c}d as the shell writes it out."""
    m = re.search(r"\{([^{}]*,[^{}]*)\}", text)
    return [text] if not m else [x for part in m.group(1).split(",") for x in braces(text[:m.start()] + part + text[m.end():])]


def spelled(raw, known):
    """The word with its variables and ~ written out; what stood in quotes stays marked."""
    raw = re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: known.get(m.group(1) or m.group(2), os.environ.get(m.group(1) or m.group(2), m.group(0))), raw)
    return os.path.expanduser(raw) if raw.startswith("~") else raw


def plain_text(raw):
    return "".join(MARKED[ord(c) - 0xE000] if 0xE000 <= ord(c) < 0xE000 + len(MARKED) else c for c in raw)


def places(word, where, known):
    """[(path, the folder a pattern starts from, "" for a plain word, None for that folder itself)] of one word as the shell expands it."""
    out = []
    for one in braces(spelled(word.raw, known)):
        wild = re.search(r"[*?\[]", one)
        if not wild:
            out.append((os.path.join(where, plain_text(one)), ""))
            continue
        top = os.path.join(where, plain_text(one[:wild.start()].rpartition("/")[0]) or ("/" if one.startswith("/") else "."))
        pattern = "".join("[%s]" % plain_text(c) if plain_text(c) in "*?[" and plain_text(c) != c else plain_text(c) for c in one)
        out.append((top, None))   # the folder itself: it is named, not gone through
        out += [(p, top) for p in itertools.islice(glob.iglob(os.path.join(glob.escape(where), pattern)), 5000)]
    return out


def read_places(words):
    """Which words of a command name what it reads: ([(word, True when it is a place and not a file that an option names)], True when it goes through whole folders).
    A file sent into any command with < counts."""
    asked_for, deep = [(w, False) for w in words.reads], False
    name = os.path.basename(words[0]) if words else ""
    if name == "checks.sh" and "--" in words:
        words = words[words.index("--") + 1:]
        name = os.path.basename(words[0]) if words else ""
    if name in TOOLS:
        before, valued, giving = TOOLS[name]
        plain, given, i, rest = [], False, 1, False
        deep = name in SEARCHES
        while i < len(words):
            w = words[i]; i += 1
            if name == "find" and not rest and w not in ("-H", "-L", "-P") and w.startswith(("-", "(", ")", "!")):
                break   # its folders stand before the first test
            if rest or not w.startswith("-") or w == "-":
                plain.append(w)
            elif w == "--":
                rest = True
            elif w.startswith("--"):
                deep = deep or w.startswith(("--recursive", "--dereference-recursive")) or name == "cp" and w == "--archive"
                given = given or name == "rg" and w in ("--files", "--type-list")
                option, eq, _ = w.partition("=")
                given = given or bool(giving) and option in ("--regexp", "--file", "--expression", "--from-file")
                if option in LONG and not eq and i < len(words):
                    plain_file = option in ("--file", "--from-file"); i += 1
                    asked_for += [(words[i - 1], False)] if plain_file else []
            else:
                for at, c in enumerate(w[1:], 2):
                    deep = deep or c in "rR" and name in ("grep", "egrep", "fgrep") or c == "R" and name == "ls" or c in "rRa" and name == "cp"
                    given = given or c in giving
                    if c in valued:
                        if at == len(w) and i < len(words):
                            asked_for += [(words[i], False)] if c == "f" and giving else []
                            i += 1
                        break
        if name == "for":
            plain = plain[2:] if plain[1:2] == ["in"] else []
        plain = plain[0 if given else before:]
        into = len(plain) - 1 if name in ("cp", "ln", "rsync") and len(plain) > 1 else -1   # where it writes: named, not gone through
        asked_for += [(w, i != into) for i, w in enumerate(plain)] or ([(whole("."), True)] if deep else [])
    return asked_for, deep
