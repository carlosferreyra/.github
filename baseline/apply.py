"""Compare repositories with the account baseline, and optionally apply it.

    python3 baseline/apply.py [REPO ...]            # preview, changes nothing
    python3 baseline/apply.py --apply REPO [...]    # apply to the named repos

Needs an authenticated `gh`. See docs/repository-baseline.md.
"""

import argparse
import base64
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

GITHUB_ACTIONS_APP = 15368
INACTIVE_AFTER = timedelta(days=365)
ADMIN_BYPASS = {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
EXCEPTIONS = json.loads(Path(__file__).with_name("exceptions.json").read_text())
LIST_FILES = Path(__file__).parent.parent / "awesome-lists"


def gh(path, method="GET", body=None, missing_ok=False):
    cmd = ["gh", "api", "--method", method, path]
    if body is not None:
        cmd += ["--input", "-"]
    run = subprocess.run(
        cmd, input=json.dumps(body) if body is not None else None, capture_output=True, text=True
    )
    if run.returncode:
        if missing_ok and "HTTP 404" in run.stderr:
            return None
        raise RuntimeError(f"{method} {path}: {run.stderr.strip()}")
    return json.loads(run.stdout) if run.stdout.strip() else {}


def active_repos():
    repos, page = [], 1
    while batch := gh(f"user/repos?affiliation=owner&per_page=100&page={page}"):
        repos += batch
        page += 1
    return {r["name"]: r for r in repos if not r["archived"] and not r["fork"]}


def wanted_rules(spec):
    rules = {"deletion": {}, "non_fast_forward": {}}
    if spec.get("require_pr", True):
        rules["pull_request"] = {
            "allowed_merge_methods": ["merge", "squash", "rebase"],
            "dismiss_stale_reviews_on_push": False,
            "require_code_owner_review": False,
            "require_last_push_approval": False,
            "required_approving_review_count": 0,
            "required_review_thread_resolution": False,
        }
    if checks := spec.get("checks"):
        rules["required_status_checks"] = {
            "strict_required_status_checks_policy": spec.get("strict", False),
            "do_not_enforce_on_create": False,
            "required_status_checks": [
                {"context": c, "integration_id": GITHUB_ACTIONS_APP} for c in checks
            ],
        }
    return rules


def ruleset_change(base, spec):
    """Return (description, method, path, body), or None when it already matches."""
    found = [
        gh(f"{base}/rulesets/{r['id']}")
        for r in gh(f"{base}/rulesets")
        if r["target"] == "branch"
    ]
    if len(found) > 1:
        raise RuntimeError("has several branch rulesets; reconcile them by hand")
    current = found[0] if found else None
    rules = {r["type"]: r.get("parameters", {}) for r in current["rules"]} if current else {}
    # Rules and parameters the baseline doesn't mention are kept.
    merged = rules | {t: rules.get(t, {}) | p for t, p in wanted_rules(spec).items()}
    body = {
        "name": current["name"] if current else "main",
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [ADMIN_BYPASS] if spec.get("admin_bypass", True) else [],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [{"type": t, "parameters": p} if p else {"type": t} for t, p in merged.items()],
    }
    if not current:
        return f"create ruleset: {', '.join(merged)}", "POST", f"{base}/rulesets", body

    def checks(all_rules):
        entries = all_rules.get("required_status_checks", {}).get("required_status_checks", [])
        return sorted(c["context"] for c in entries)

    diff = [f"{t} rule" for t in merged if t != "required_status_checks" and merged[t] != rules.get(t)]
    if checks(merged) != checks(rules):
        diff.append(f"required checks {checks(rules)} -> {checks(merged)}")
    elif merged.get("required_status_checks") != rules.get("required_status_checks"):
        diff.append("required checks options")
    diff += [k for k in ("enforcement", "bypass_actors", "conditions") if current[k] != body[k]]
    if not diff:
        return None
    return f"update ruleset: {'; '.join(diff)}", "PUT", f"{base}/rulesets/{current['id']}", body


def changes(repo):
    name, private = repo["name"], repo["private"]
    base, spec, out = f"repos/{repo['full_name']}", EXCEPTIONS.get(name, {}), []
    live = gh(base)

    settings = {"delete_branch_on_merge": True}
    if not private:
        settings["allow_auto_merge"] = bool(spec.get("checks"))
    # The ruleset goes first: auto-merge without required checks merges at once.
    if not private and (change := ruleset_change(base, spec)):
        out.append(change)
    if patch := {k: v for k, v in settings.items() if live[k] != v}:
        out.append((f"set {patch}", "PATCH", base, patch))

    if not private:
        security = live["security_and_analysis"]
        off = [
            k
            for k in ("secret_scanning", "secret_scanning_push_protection")
            if security[k]["status"] != "enabled"
        ]
        if off:
            body = {"security_and_analysis": {k: {"status": "enabled"} for k in off}}
            out.append((f"enable {', '.join(off)}", "PATCH", base, body))
        path = f"{base}/private-vulnerability-reporting"
        if not gh(path)["enabled"]:
            out.append(("enable private vulnerability reporting", "PUT", path, None))
        path = f"{base}/code-scanning/default-setup"
        if gh(path)["state"] == "configured":
            out.append(("turn off CodeQL default setup", "PATCH", path, {"state": "not-configured"}))

    path = f"{base}/vulnerability-alerts"
    if gh(path, missing_ok=True) is None:
        out.append(("enable Dependabot alerts", "PUT", path, None))
    path = f"{base}/automated-security-fixes"
    if spec.get("checks") and not (gh(path, missing_ok=True) or {}).get("enabled"):
        out.append(("enable Dependabot security-fix PRs", "PUT", path, None))

    path = f"{base}/actions/permissions/workflow"
    token = {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}
    if gh(path) != token:
        out.append(("make the Actions token read-only and unable to approve PRs", "PUT", path, token))
    return out


def read_file(repo, path):
    found = gh(f"repos/{repo['full_name']}/contents/{path}", missing_ok=True)
    return base64.b64decode(found["content"]).decode() if found else ""


def file_problems(repo):
    tree = gh(f"repos/{repo['full_name']}/git/trees/{repo['default_branch']}?recursive=1")
    files = {f["path"] for f in tree["tree"]}
    wanted = ["README.md"]
    if not repo["private"]:
        wanted.append("LICENSE")
    if EXCEPTIONS.get(repo["name"], {}).get("checks"):
        wanted += [".github/dependabot.yml", ".github/workflows/dependabot-automerge.yml"]
    problems = [f"missing file: {f}" for f in wanted if f not in files]
    if EXCEPTIONS.get(repo["name"], {}).get("awesome_list"):
        if (LIST_FILES / "policy.md").read_text() not in read_file(repo, "CONTRIBUTING.md"):
            problems.append("CONTRIBUTING.md differs from awesome-lists/policy.md")
        for name in ("tools.schema.json", "fixture.json", "fixture.md"):
            if (LIST_FILES / name).read_text() != read_file(repo, f"tests/shared/{name}"):
                problems.append(f"tests/shared/{name} differs from awesome-lists/{name}")
    return problems


def inactive_since(repo):
    # Not `pushed_at`: it also moves when a branch is created or deleted.
    commit = gh(f"repos/{repo['full_name']}/commits?per_page=1")[0]
    last = datetime.fromisoformat(commit["commit"]["committer"]["date"].replace("Z", "+00:00"))
    return last.date() if datetime.now(timezone.utc) - last > INACTIVE_AFTER else None


def inspect(repo):
    try:
        return changes(repo), file_problems(repo), inactive_since(repo), None
    except RuntimeError as error:
        return [], [], None, error


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repos", nargs="*", metavar="REPO")
    parser.add_argument("--apply", action="store_true", help="make the changes (needs repo names)")
    args = parser.parse_args()
    if args.apply and not args.repos:
        parser.error("--apply needs at least one repository name")

    repos = active_repos()
    if unknown := set(args.repos) - set(repos):
        parser.error(f"not an active repository you own: {', '.join(sorted(unknown))}")
    selected = [repos[n] for n in args.repos or sorted(repos, key=str.lower)]

    failed = False
    with ThreadPoolExecutor(8) as pool:
        for repo, (todo, problems, inactive, error) in zip(selected, pool.map(inspect, selected)):
            print(f"\n{repo['name']}{' (private)' if repo['private'] else ''}")
            try:
                if error:
                    raise error
                for description, method, path, body in todo:
                    if args.apply:
                        gh(path, method, body)
                    print(f"  {'done' if args.apply else 'would'}: {description}")
            except RuntimeError as problem:
                failed = True
                print(f"  ERROR: {problem}")
                continue
            for found in problems:
                print(f"  {found}")
            if inactive:
                print(f"  inactive: last commit {inactive}, archive it")
            if not todo and not problems and not inactive:
                print("  matches the baseline")
    sys.exit(failed)


if __name__ == "__main__":
    main()
