"""What the users of a file see of it: names, parameters, types, fields and tables, without what the functions do inside. Two versions of a file with the same face
can take each other's place for the code that is built on it. Python is read by its own parser; in a language with braces the inside of each function is left out;
every other file (a table, a schema, a list of messages) is its own face as a whole. Where the tool is not sure it says "changed": a look too much, never one too few."""
import ast
import hashlib
import re

BRACES = (".c", ".cc", ".cpp", ".cs", ".dart", ".go", ".h", ".hpp", ".java", ".js", ".jsx", ".kt", ".mjs", ".php", ".rs", ".scala", ".swift", ".ts", ".tsx")
TYPE = re.compile(r"\b(class|interface|struct|enum|trait|impl|type|object|namespace|record|module|union|extension|protocol)\b")
# a text, or a comment: a brace inside one is no brace
QUIET = re.compile(r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`|//[^\n]*|/\*.*?\*/", re.S)


def of_python(text):
    """The declarations of a module and of its classes, one line each."""
    out = []

    def one(node, where, inside):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append([where, type(node).__name__, node.name, ast.dump(node.args), ast.dump(node.returns) if node.returns else "", [ast.dump(d) for d in node.decorator_list]])
        elif isinstance(node, ast.ClassDef):
            out.append([where, "class", node.name, [ast.dump(b) for b in node.bases + [k.value for k in node.keywords]], [ast.dump(d) for d in node.decorator_list]])
            for part in node.body:
                one(part, f"{where}{node.name}.", True)
        elif isinstance(node, ast.AnnAssign):
            out.append([where, ast.dump(node.target), ast.dump(node.annotation), bool(node.value)])
        elif isinstance(node, ast.Assign):   # inside a class a value is a field or a member; at the top a plain value or a type counts, not the call that makes it
            keep = inside or not any(isinstance(n, ast.Call) for n in ast.walk(node.value))
            out.append([where, [ast.dump(t) for t in node.targets], ast.dump(node.value) if keep else ""])
        elif isinstance(node, (ast.If, ast.Try)):
            for part in ast.iter_child_nodes(node):
                one(part, where, inside)
    for node in ast.parse(text).body:
        one(node, "", False)
    return repr(out)


def of_braces(text):
    """The text without comments and without what stands between the braces of a function."""
    plain = QUIET.sub(lambda m: "" if m[0].startswith(("//", "/*")) else re.sub(r"[{}();]", "_", m[0]), text)
    out, head, skip = [], "", 0
    for sign in plain:
        if skip:
            skip += (sign == "{") - (sign == "}")
            continue
        if sign == "{" and (")" in head or "=>" in head) and not TYPE.search(head.split(")")[0].split("(")[0]):
            skip, head = 1, ""
            out.append("{}")
            continue
        out.append(sign)
        head = "" if sign in "{};" else head + sign
    return " ".join("".join(out).split())


def face(path, text):
    """The face of a file as a short mark; None for a file that is not there."""
    if text is None:
        return None
    try:
        seen = of_python(text) if path.endswith((".py", ".pyi")) else of_braces(text) if path.endswith(BRACES) else " ".join(text.split())
    except (SyntaxError, ValueError, RecursionError):   # a file that no parser reads is compared as a whole
        seen = " ".join(text.split())
    return hashlib.sha256(seen.encode("utf-8", "surrogateescape")).hexdigest()[:16]
