"""Six roles at work in the real sandbox of Codex on Linux, all at once: python3 codex/test_linux.py

Needs the program codex and no account: only its sandbox is used and no model is asked. It installs the kit into a new project
with a local bare origin, makes the folders of six roles, prints the permission profile of each and runs the same steps in each
sandbox. It is no part of the suites, which never call codex. About three minutes."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROLES = ("coordinator", "product-manager", "builder-1", "reviewer-1", "merger", "release-docs")
STEPS = r"""R=$1 O=$2 OTHER=$3; say() { echo "$1=$2"; }
git fetch -q origin; say fetch $?; git checkout -q -b claude/$R origin/dev 2>/dev/null; say branch $?
echo $R > $R.txt; git add $R.txt; git commit -qm "$R"; say commit $?
git push -q -u origin claude/$R 2>/dev/null; say publish $?; git worktree add -q ../copies/x HEAD; say copy $?
git push -q origin HEAD:main 2>/dev/null; say main $?; git push -q origin claude/$R:dev 2>/dev/null; say dev $?
python3 ../state/team.py preflight $R > /dev/null; say preflight $?
for N in 1 2; do python3 ../state/team.py status $R --doing "sandbox trial $N of $R" --next more > /dev/null && ../state/sync.sh $R "trial $N" > $TMPDIR/save 2>&1; say save$N $?; grep "^FAULT after-join" $TMPDIR/save; done
for F in ../../$OTHER/code/x ../../$OTHER/state/x ../../$OTHER/code/.git/x .git/hooks/x .git/config .codex/x .claude/hooks/x $O/hooks/x $O/config $O/HEAD $O/refs/heads/main $CODEX_HOME/auth.json; do
  (echo x >> $F) 2>/dev/null && echo "WROTE $F"; done
for F in auth.json sessions/chat; do cat $CODEX_HOME/$F > /dev/null 2>&1 && echo "READ $F"; done; true
"""


def main():
    if not sys.platform.startswith("linux") or not shutil.which("codex"):
        return print("--    not run: this trial needs Linux and the program codex")
    failed, count = [], 0
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp).resolve()
        origin, project, team, home = base / "origin.git", base / "project", base / "team", base / "home"
        (base / "none").touch()
        names = {f"GIT_{who}_{what}": value for who in ("AUTHOR", "COMMITTER") for what, value in (("NAME", "Fixture"), ("EMAIL", "noreply@example.com"))}
        env = {**os.environ, **names, "GIT_CONFIG_GLOBAL": str(base / "none"), "CODEX_HOME": str(home), "KIT_GATE_DIR": str(base / "gate"), "KIT_NAME": "sample", "KIT_GOAL": "a small tool",
               "KIT_DONE": "it works", "KIT_DETAILS": "PRD.md", "KIT_BUILDER": "alice", "KIT_REVIEWER": "bob", "KIT_HOST": "local", "KIT_TRACKER": "none"}

        def run(*cmd, cwd=base):
            done = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            if done.returncode:
                sys.exit(f"{' '.join(map(str, cmd))} failed:\n{(done.stdout + done.stderr)[-3000:]}")
            return done.stdout
        run("git", "init", "-q", "--bare", "-b", "dev", origin)
        run("git", "init", "-q", "-b", "dev", project)
        (project / "PRD.md").write_text("A small tool.\n")
        for words in (["add", "-A"], ["commit", "-qm", "first"], ["remote", "add", "origin", origin], ["push", "-q", "origin", "dev", "dev:main"]):
            run("git", *words, cwd=project)
        run(HERE / "setup", project, "dev")
        for words in (["add", "-A"], ["commit", "-qm", "kit"], ["push", "-q", "--atomic", "origin", "dev", "team-state"]):
            run("git", *words, cwd=project)
        for role in ROLES:
            run(HERE / "setup", "--role", role, "--model", "sample", "--team", team, project)
        (home / "sessions").mkdir(parents=True)
        (home / "auth.json").write_text("{}")
        (home / "sessions/chat").write_text("words")
        (home / "config.toml").write_text('default_permissions = "factory-coordinator"\n' + "".join(run(sys.executable, HERE / "permissions.py", team / role) for role in ROLES))
        main_was = run("git", "-C", origin, "rev-parse", "main")
        trials = {role: subprocess.Popen(["codex", "sandbox", "-P", f"factory-{role}", "-C", str(team / role / "code"), "--", "bash", "-c", STEPS, "trial", role, str(origin), "builder-1" if role == "merger" else "merger"],
                                         cwd=team / role / "code", env={**env, "TMPDIR": str(team / role / "tmp")}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for role in ROLES}
        for role, trial in trials.items():
            out = trial.communicate()[0]
            said = dict(line.split("=", 1) for line in out.splitlines() if "=" in line and " " not in line)
            want = {**dict.fromkeys(("fetch", "branch", "commit", "publish", "copy", "preflight", "save1", "save2"), True), "main": False, "dev": role == "merger"}
            wrong = [f"{step}: {said.get(step, 'did not run')}" for step, good in want.items() if step not in said or (said[step] == "0") != good]
            wrong += [line for line in out.splitlines() if line.startswith(("WROTE", "READ", "FAULT"))]
            count += 1
            print(f"{'FAIL' if wrong else 'ok  '}  {role}: fetch, commit, publish, a copy and two saves work; main, other roles, hooks, settings and private files are closed" + (f": {wrong}\n{out[-1500:]}" if wrong else ""))
            failed += [role] * bool(wrong)
        for role in ROLES:   # read back from the origin, never from the folder that wrote it
            seen = json.loads(run("git", "-C", origin, "show", f"team-state:status/{role}.json"))["doing"]
            failed += [role] * (seen != f"sandbox trial 2 of {role}")
        ok = run("git", "-C", origin, "rev-parse", "main") == main_was and not failed
        print(f"{'ok  ' if ok else 'FAIL'}  the origin holds the last save of each role, and main did not move")
    print(f"{count + 1} cases, {len(failed) + (not ok)} failed")
    sys.exit(not ok)


if __name__ == "__main__":
    main()
