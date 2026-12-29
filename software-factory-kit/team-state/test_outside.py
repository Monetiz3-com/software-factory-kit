"""No test of the kit reaches a real service. Every suite puts these stand-ins first on its PATH, before it runs anything:
  in a shell script:  PATH="$(python3 "$HERE/test_outside.py" "$TMP" $$):$PATH"; export PATH
  in Python:          import test_outside; test_outside.block()
A stand-in says who was called, and ends the suite with an error. A test that expects such a program puts one of its own before them."""
import atexit
import os
import shutil
import sys
import tempfile

NAMES = ("claude", "codex", "gemini", "cursor-agent", "aider", "gh", "glab", "hub", "aws", "gcloud", "az", "doctl", "curl", "wget")
TEXT = """#!/bin/sh
echo "FAIL  a test called the real program '%s' with: $*. The suite ends here. Give this test a stand-in of its own, first on PATH" >&2
echo "%s $*" >> '%s'
kill -TERM %d 2>/dev/null
exit 97
"""


def make(folder, suite):
    """Write the stand-ins into a new folder inside `folder`; the suite is the process that ends when one is called."""
    place = os.path.join(os.path.abspath(folder), "no-outside")
    os.makedirs(place, exist_ok=True)
    for name in NAMES:
        path = os.path.join(place, name)
        with open(path, "w") as file:
            file.write(TEXT % (name, name, os.path.join(place, ".called"), suite))
        os.chmod(path, 0o755)
    return place


def block():
    """For a suite in Python: the stand-ins are in force for it and for everything it starts, and go with it."""
    folder = tempfile.mkdtemp(prefix="tmp.")
    mine = os.getpid()
    atexit.register(lambda: os.getpid() == mine and shutil.rmtree(folder, ignore_errors=True))   # made two lines above by this very run
    os.environ["PATH"] = make(folder, mine) + os.pathsep + os.environ.get("PATH", "")


if __name__ == "__main__":
    if len(sys.argv) != 3 or not os.path.isdir(sys.argv[1]) or not sys.argv[2].isdigit():
        sys.exit("Usage: test_outside.py <temporary folder of the suite> <process id of the suite>")
    print(make(sys.argv[1], int(sys.argv[2])))
