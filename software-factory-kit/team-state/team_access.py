"""Read-only role preflight for the active GitHub CLI identity and effective rulesets."""
import re
from urllib.parse import quote

from pathlib import Path

from team_host import GitHub, NoAnswer


def branch_policy(cfg):
    """Expected host policy for this installation, in project branch names."""
    merge = cfg.get("merge") or {}
    branches = {}
    for branch, approvals in ((merge.get("main") or "main", 1), (merge.get("dev") or "dev", 1), ("team-state", 0)):
        branches[branch] = {"required_approvals": max(approvals, branches.get(branch, {}).get("required_approvals", 0)),
                            "prevent_deletion": True, "prevent_force_push": True}
    version = Path(__file__).with_name("VERSION")
    return {"kit_version": version.read_text().strip() if version.is_file() else "unknown", "branches": branches}


def inspect(host, branches):
    """Report observed data separately from protections this credential cannot inspect."""
    info = host.ask("")
    perms = info.get("permissions") or {}
    print("GitHub CLI repository:", info.get("full_name", "unknown"))
    print("Repository permissions reported for this identity:",
          ", ".join(k for k, allowed in perms.items() if allowed) if perms else "unknown")
    if perms.get("admin"):
        print("CHECK: repository admin is reported. Confirm effective token scope and bypass rights with the owner.")
    for branch, approvals in branches:
        escaped = quote(branch, safe="")
        try:
            meta = host.ask(f"/branches/{escaped}")
            protected = meta.get("protected") if isinstance(meta, dict) else None
            if protected is False:
                print(f"{branch}: the host reports this branch is unprotected.")
            elif protected is True:
                print(f"{branch}: the host reports protection is active.")
                try:
                    classic = host.ask(f"/branches/{escaped}/protection")
                    review = classic.get("required_pull_request_reviews") or {}
                    enforced = (classic.get("enforce_admins") or {}).get("enabled")
                    print(f"{branch}: classic protection reports required approvals={review.get('required_approving_review_count', 0)}, "
                          f"applies to administrators={enforced}.")
                except NoAnswer:
                    print(f"{branch}: classic protection details unavailable. Inspect active rulesets and bypass rights.")
            else:
                print(f"{branch}: effective protection unknown.")
        except NoAnswer:
            print(f"{branch}: branch missing or unreadable with this credential.")
        try:
            rules = host.ask(f"/rules/branches/{escaped}?per_page=100")
            if not isinstance(rules, list):
                raise NoAnswer("response was not a list")
            types = {r.get("type") for r in rules}
            reviews = max([0] + [int((r.get("parameters") or {}).get("required_approving_review_count", 0))
                                  for r in rules if r.get("type") == "pull_request"])
            print(f"{branch}: kit expects deletion and force-push protection, {approvals} required approval(s). "
                  f"Active rulesets report deletion={'deletion' in types}, force-push={'non_fast_forward' in types}, approvals={reviews}.")
        except NoAnswer as why:
            print(f"{branch}: active rulesets unknown ({why}).")
    print("Also inspect classic branch protection, bypass principals, and human exceptions on the host. "
          "Git may use another credential. This read does not establish token write scope.")


def role_access(cfg, origin, kind=None):
    if cfg.get("host") == "local":
        print("Local origin: the state engine checks independent roles. Hosted approvals are unavailable.")
        return
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?", origin or "")
    if not match:
        print("Role host access unknown: origin is not a recognized GitHub repository URL.")
        return
    try:
        host = GitHub(match[1])
        try:
            account = host.login()
            print("GitHub CLI account:", account or "unknown")
            if kind in ("builder", "reviewer"):
                expected = (cfg.get("accounts") or {}).get(kind + "s") or []
                if not account or account.casefold() not in {name.casefold() for name in expected}:
                    print(f"CHECK: this CLI account is not confirmed as a registered {kind} account.")
        except NoAnswer as why:
            print(f"GitHub CLI account unknown ({why}).")
        policy = branch_policy(cfg)
        print("Expected branch policy for installed kit", policy["kit_version"])
        inspect(host, [(name, rule["required_approvals"]) for name, rule in policy["branches"].items()])
    except NoAnswer as why:
        print(f"Role host access unknown: {why}")


def review_matches(host, number, author, approver, commit):
    """Verify the current pull request author, head and latest decisive review by this reviewer."""
    request = host.ask(f"/pulls/{number}")
    head = (request.get("head") or {}).get("sha") or ""
    if not commit or not head.startswith(commit) or (request.get("user") or {}).get("login", "").casefold() != author.casefold():
        return False
    pages = host.ask(f"/pulls/{number}/reviews?per_page=100", "--paginate", "--slurp")
    reviews = (review for page in pages for review in page
               if (review.get("user") or {}).get("login", "").casefold() == approver.casefold()
               and review.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"))
    last = max(reviews, key=lambda review: review["id"], default={})
    return last.get("state") == "APPROVED" and last.get("commit_id") == head


def reach(host):
    """The account of this sign-in, whether it may write here, and whether it reaches more than this repository. A sign-in that names
    its scopes reaches every repository of its account; one made for chosen repositories names none."""
    try:
        account = host.login() or ""
        may = host.ask("").get("permissions") or {}
        head = host.query("user", "-i", plain=True).split("\n\n")[0].replace("\r", "")
    except NoAnswer as why:
        return {"asked": "yes", "account": "", "why": str(why)[:80]}
    scopes = next((line.partition(":")[2] for line in head.splitlines() if line.lower().startswith("x-oauth-scopes:")), "")
    return {"asked": "yes", "account": account, "write": bool(may.get("push")), "admin": bool(may.get("admin")), "wide": bool({"repo", "public_repo"} & {s.strip() for s in scopes.split(",")})}


def invited(host, names):
    """{account: approves | reads | invited | none | unknown} for the reviewing accounts, as far as this sign-in may see it."""
    out = {}
    for name in names:
        try:
            level = host.ask(f"/collaborators/{quote(name, safe='')}/permission").get("permission")
            out[name] = "approves" if level in ("admin", "maintain", "write") else "reads" if level == "read" else "none"
        except NoAnswer:
            out[name] = "unknown"
    if all(state == "approves" for state in out.values()):
        return out
    try:
        waiting = {((i.get("invitee") or {}).get("login") or "").casefold() for i in host.ask("/invitations?per_page=100")}
    except NoAnswer as why:
        print(f"The invitations of the repository cannot be read with this sign-in ({why})")
        return out
    return {n: "invited" if s != "approves" and n.casefold() in waiting else "none" if s == "unknown" else s for n, s in out.items()}
