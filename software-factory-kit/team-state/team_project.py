"""The project record and what must be true of it before work starts: name, goal, details, the owner's agreement, the
agreed plan, who has read it; and the shapes of a secret that no record may hold."""
from team_core import emit, ROOT, Refused, records
import hashlib
import json
from team_settings import settings


DETAILS = "project.md"


def project():
    return settings().get("project")


def details():
    path = ROOT / DETAILS
    return path.read_text() if path.exists() else ""


def version(p):
    return hashlib.sha256((p.get("goal", "") + "\n" + p.get("done_when", "") + "\n" + details()).encode()).hexdigest()[:12]


def plan_version(cards):
    """Identify the planned scope independently of runtime ownership, verdicts and progress."""
    keys = ("task", "title", "goal", "needs", "requirements", "holds", "adds", "lane", "reach")
    scope = [{key: c.get(key) for key in keys} for c in sorted(cards, key=lambda c: c["task"])]
    return hashlib.sha256(json.dumps(scope, sort_keys=True).encode()).hexdigest()[:12]


def approved_plan(cards, lists):
    """Digest scope and acceptance contracts. Runtime evidence can change as a task passes review."""
    fields = ("task", "goal", "title", "needs", "requirements", "holds", "adds", "lane", "reach",
              "uses", "depth", "components", "provides", "size")
    scope = [{k: c.get(k) for k in fields + (("person_step",) if c.get("person_step") else ())}
             for c in sorted(cards, key=lambda c: c["task"])]
    criteria = {r["task"]: [{k: point.get(k) for k in ("id", "text", "check", "expect", "fault", "level", "moved")}
                            for point in r.get("criteria", [])] for r in lists}
    return hashlib.sha256(json.dumps([scope, criteria], sort_keys=True).encode()).hexdigest()[:12]


def compare_plan(project, cards):
    """Current scope against the recorded owner decision; older installations may have no comparable snapshot."""
    if project.get("approved_plan"):
        matches = approved_plan(cards, records("acceptance")) == project["approved_plan"]
        detail = ("The scope and acceptance requirements still match." if matches else
                  f"The scope or acceptance requirements changed. The current plan has {len(cards)} tasks.")
        return matches, f"The owner approved {project.get('approved_tasks', len(cards))} tasks. {detail}"
    if not project.get("approved_scope"):
        return None, "There is no recorded approval snapshot for comparison."
    if project["approved_scope"] == plan_version(cards):
        return True, "Current task scope matches the approved snapshot."
    return False, "Task scope changed since approval. Ask the coordinator to reconcile the plan."


def goal_problems():
    """What is still missing before the plan can be made: the goal, the owner's agreement and the code host."""
    p = project()
    if p is None:
        return []
    cfg = settings()
    out = [f"the project has no {key}" for key in ("name", "goal") if not p.get(key, "").strip()]
    if not p.get("done_when", "").strip():
        out.append("the project does not say who will see what when it is done (--done-when)")
    for key, how in (("understanding", "the coordinator has not recorded what it understood after reading everything (--understanding \"goal, scope, what is out, open risks\")"),
                     ("agreed", "the owner has not agreed the goal and the coordinator's understanding (--agreed \"<the owner's words>\")")):
        if not p.get(key, "").strip():
            out.append(how)
    if not details().strip():
        out.append("the project details are not recorded (team.py project coordinator --details <file>)")
    if "host" not in cfg:
        out.append("the code host is not recorded, so it counts as a code host and every task needs the second account's approval "
                   "(team.py project coordinator --host github|gitlab|other, or --host local when there is none)")
    return out


def account_problems():
    """What is still missing before anything is built: on a code host one account writes and another one approves.
    Planning does not wait for them, because a second person may join only after the goal is clear."""
    cfg, out = settings(), []
    if project() is None:
        return out
    if cfg.get("host", "unknown") != "local":
        acc = cfg.get("accounts", {})
        builders, reviewers = ({name.casefold() for name in acc.get(group, [])} for group in ("builders", "reviewers"))
        if not builders:
            out.append("no builder account is named")
        if not reviewers:
            out.append("no reviewer account is named")
        if builders & reviewers:
            out.append(f"{sorted(builders & reviewers)} is both builder and reviewer account; they must be two accounts")
    return out


def project_problems():
    """What is still missing before work can start. Empty when the kit was installed without a project record."""
    return goal_problems() + account_problems()


def planning_readiness(notes):
    """Planning evidence still due for the owner, independent of per-card start rules."""
    present = {n.get("kind") for n in notes if n.get("task") == "none"}
    topics = (("environment", "Coordinator: classify development data and record which role can access it."),
              ("architecture", "Product manager: compare deployment options, recurring costs and data boundaries."),
              ("first-use", "Product manager: estimate the first useful delivery with assumptions and dependencies."),
              ("full-release", "Product manager: estimate full completion and name the remaining uncertainties."),
              ("estimate", "Coordinator: record project costs, shared allowances and which costs are still unknown."))
    return [(kind, next_step) for kind, next_step in topics if kind not in present]


def intake_open():
    """True while the goal is not yet agreed with the owner: no work is handed to another role before that."""
    return bool(goal_problems())


def has_read(role):
    p = project()
    if p is None:
        return True
    mark = version(p)
    return any(e["role"] == role and e["event"] == "read" and e.get("version") == mark for e in records("journal"))


def plan_open():
    """Why the plan counts as not agreed, or an empty text. An agreement holds for the limit it was given under:
    given under a limit, it ends when the limit is lifted or widened, because findings outside it were not looked at."""
    cfg = settings()
    if not (cfg.get("project") or {}).get("plan_agreed", "").strip():
        return "the owner has not agreed the plan (team.py project coordinator --plan-agreed \"<the owner's words>\")"
    given, now_ = cfg.get("plan_agreed_for") or [], cfg.get("only") or []
    if given and (not now_ or not set(now_) <= set(given)):
        return (f"the owner agreed the plan of tasks {given} only, and the limit has changed: the owner has not agreed the plan as it is now "
                "(team.py project coordinator --plan-agreed \"<the owner's words>\")")
    return ""


def start_rules():
    """Why no task at all may start now: (the reasons, what to do). The refusal of a start and every list of ready cards ask here."""
    from team_owner import limit_reason
    if project_problems():
        return project_problems(), "The coordinator asks the owner and records it with team.py project"
    waits = [text for found in emit("ready-stops", "build") for text in found]
    if waits:
        return waits, "team.py ready shows the whole list and who takes care of each"
    if limit_reason():
        return [limit_reason()[0]], limit_reason()[1]
    if project() is not None and plan_open():
        return [plan_open()], "When team.py plan shows no blocker, show the owner the plan and record: team.py project coordinator --plan-agreed \"<the owner's words>\""
    return [], ""


def start_stops():
    """The reasons alone, empty when work may start."""
    return start_rules()[0]


SECRET = __import__("re").compile(r"AKIA[0-9A-Z]{12,}|-----BEGIN|(?:password|secret|token|key)\s*[=:]\s*\S{6,}|[A-Za-z0-9+/_-]{36,}"
                                 r"|(?i:\b(?:password|passwd|pwd|pw)\s+is\s+\S{4,})")


# Free text (a subject, a note, a status) may hold a path, a link or a commit id, so the pattern for it is narrower:
# a known key prefix, a labelled value that holds a digit, or one long word of mixed case with digits.
SECRET_TEXT = __import__("re").compile(
    r"AKIA[0-9A-Z]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY|\bgh[pousr]_[A-Za-z0-9]{20,}|\bsk-[A-Za-z0-9_-]{20,}|\bxox[abps]-[A-Za-z0-9-]{10,}"
    r"|(?i:\b(?:password|passwd|pwd|pw|secret|token|api[_ -]?key)\s*(?:[=:]|\bis\b)\s*(?=\S*\d)\S{6,})"
    r"|(?<![A-Za-z0-9+_/.-])(?!\d{8}T\d{6}Z-)(?=[A-Za-z0-9+_-]*\d)(?=[A-Za-z0-9+_-]*[a-z])(?=[A-Za-z0-9+_-]*[A-Z])[A-Za-z0-9+_-]{40,}(?![A-Za-z0-9+_/.-])")


TEXT_OPTIONS = ("needs_why", "subject", "body", "need", "tried", "person", "refused", "text", "doing", "next", "blocked", "notes", "well", "wrong", "weakest", "lesson",
                "failed", "unverified", "evidence", "question", "decision", "reason", "ask", "recommend", "default", "options",
                "owner_said", "goal", "title", "understanding", "agreed", "plan_agreed", "done_when", "ran", "not_run", "defects", "ref",
                "severe", "followup", "fixed", "survivors", "check", "open_question", "settled", "defect", "attacked", "not_attacked", "probe", "traits", "cause", "bug", "answer", "place", "not_seen")


def secret_check(args):
    """Refuse a command whose free text looks like a key or a password: a record is shared and is never taken back."""
    for name in TEXT_OPTIONS:
        value = getattr(args, name, None)
        for text in (value if isinstance(value, list) else [value]):
            if isinstance(text, str) and SECRET_TEXT.search(text):
                raise Refused(f"--{name.replace('_', '-')} looks like it holds a key or password. Nothing was written. Write where the "
                              "secret is stored and what it is called, never the value. If it is not a secret, say it in other words")
