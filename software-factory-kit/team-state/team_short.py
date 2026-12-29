"""One way to make a text shorter. The words get fewer; a command that somebody types and a path in quotes stay whole, wherever they
stand, because half a command does harm or nothing. The hooks and the runner ask here too: team_short.py <most> shortens each line it reads."""
import re
import sys

STARTS = re.compile(r"""(?<![\w./'"-])(?:
    (?:cd|bash|sh|env|source)\s+(?=["'$~./<\w-]*[/"'$~<])                        # a folder or a script follows
  | python3?\s+(?=["'$~\w-]*[./'"-])
  | git\s+(?:-[Cc]\s|(?:add|branch|checkout|clone|commit|config|diff|fetch|init|log|ls-remote|merge|mv|pull|push|rebase|remote|reset|restore|rev-parse|revert|rm|show|stash|status|switch|tag|worktree)\b)
  | (?:[A-Z_]{3,}=\S*\s+)+(?=\S)
  | (?:"[^"\n]*/|'[^'\n]*/|[\w.~$/-]*/)?(?:team\.py|[\w-]+\.sh)["']?(?=\s+\S)
  | --[a-z][\w-]*[ =](?=["'<\w])
  | (?:npm|npx|yarn|pnpm|bun|deno|pytest|tox|uv|pip3?|poetry|cmake|ninja|cargo|mvn|gradle|bazel|docker|podman|kubectl|curl|wget|ruby|rake|php|composer|dotnet)\s+(?=[\w./:@"'$~-])
  | (?:go|swift|bundle)\s+(?=(?:build|exec|fmt|generate|get|install|mod|package|run|test|vet)\b) | node\s+(?=\S*[./-]\w) | make\s+(?=-|[\w./-]+(?:$|[;&|.,)]))   # they are words of a sentence too
  | (?:[\w./:@=-]*[\w/]\s+){1,3}(?=--?[a-z][\w-]*(?=[\s=.,;)]|$))                 # any other program: the words before its first option
)""", re.X)
PATH = re.compile(r"""`[^`\n]+`|(?<!\w)(?:'[^'\n]*/[^'\n]*'|"[^"\n]*/[^"\n]*")""")
ENDS = re.compile(r"(?<![\s.])[.,;:?!](?=\s|$)|\n|\s\((?=[a-z])")


def end_of(text, at):
    """Where the command that begins here is over: at the end of its sentence, or with the bracket that holds it. What stands in quotes ends nothing."""
    depth = 0
    while at < len(text):
        sign = text[at]
        if sign == "\\":
            at += 2
            continue
        close = text.find(sign, at + 1) if sign in "'\"" else -1
        if close > 0 and "\n" not in text[at:close]:
            at = close + 1
            continue
        if sign in "([{":
            if ENDS.match(text, at - 1) and depth == 0:
                return at - 1
            depth += 1
        elif sign in ")]}":
            if depth == 0:
                return at
            depth -= 1
        elif depth == 0 and ENDS.match(text, at):
            return at
        at += 1
    return len(text)


def pieces(text):
    """[(a piece, True when it stays whole)], in order."""
    out, at = [], 0
    while at < len(text):
        found = min((m for m in (STARTS.search(text, at), PATH.search(text, at)) if m), key=lambda m: m.start(), default=None)
        if not found:
            break
        end = max(end_of(text, found.start()), found.end()) if found.re is STARTS else found.end()
        out += [(text[at:found.start()], False)] * (found.start() > at) + [(text[found.start():end], True)]
        at = end
    return out + [(text[at:], False)] * (at < len(text))


def shorten(value, most):
    """The text in at most so many signs. Only words are left out, and "..." stands for them. Where the commands alone are longer than that, they stay
    all the same, with a third of the length for the words between them."""
    text = str(value)
    if len(text) <= most:
        return text
    parts = pieces(text)
    left, out = max(most - 3 - sum(len(p) for p, whole in parts if whole), most // 3), []
    for piece, whole in parts:
        if whole:
            out.append(piece)
        elif len(piece) <= max(left, 3):
            out.append(piece)
            left = max(left - len(piece), 0)
        else:
            cut = piece[:left]
            cut = cut[:cut.rindex(" ")] if cut.rfind(" ") * 2 > left else cut   # at the end of a word, where one ends near
            out.append(cut.rstrip() + "..." + ("" if piece is parts[-1][0] else " "))
            left = 0
    return re.sub(r"(?:\.\.\.\s*){2,}", "... ", "".join(out)).rstrip()


if __name__ == "__main__":
    sys.stdin.reconfigure(errors="surrogateescape")
    sys.stdout.reconfigure(errors="surrogateescape")
    for line in sys.stdin:
        print(shorten(line.rstrip("\n"), int(sys.argv[1])))
