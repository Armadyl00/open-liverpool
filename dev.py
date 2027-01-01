"""Local workflow helpers. CI always runs the complete suite."""

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = "origin/main"


def git(*args, cwd=".", stderr=None):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True, stderr=stderr).rstrip("\n")


def worktrees():
    return [
        Path(entry[9:]) for entry in git("worktree", "list", "--porcelain", "-z").split("\0") if entry.startswith("worktree ")
    ]


def changed(root=Path("."), base=None):
    if base is None:
        base = git("merge-base", BASE, "HEAD", cwd=root)
    tracked = git("diff", "--no-renames", "--name-only", "-z", base, cwd=root)
    new = git("ls-files", "--others", "--exclude-standard", "-z", cwd=root)
    return set((tracked + new).split("\0")) - {""}


def report(branch, files, other):
    overlap = sorted(files & other)
    detail = ", ".join(overlap[:6]) or "none"
    print(f"{branch} · {len(other)} files · overlap ({len(overlap)}): {detail}")


def local_checkouts():
    primary, *linked = worktrees()
    origin = git("remote", "get-url", "origin")
    for sibling in sorted(primary.parent.iterdir()):
        if not (sibling / ".git").is_dir() or sibling == primary:
            continue
        try:
            if git("remote", "get-url", "origin", cwd=sibling, stderr=subprocess.DEVNULL) == origin:
                linked.extend(
                    Path(line[9:])
                    for line in git("worktree", "list", "--porcelain", "-z", cwd=sibling).split("\0")
                    if line.startswith("worktree ")
                )
        except subprocess.CalledProcessError:
            continue
    return sorted({primary, *linked} - {Path.cwd()})


def merged_pull_requests():
    if "github.com" not in git("remote", "get-url", "origin") or not shutil.which("gh"):
        return {}
    try:
        response = subprocess.run(
            [
                "gh",
                "pr",
                "list",
                "--base",
                "main",
                "--state",
                "merged",
                "--limit",
                "1000",
                "--json",
                "headRefName,headRefOid,mergeCommit",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
    except (subprocess.SubprocessError, OSError):
        print("GitHub merge history unavailable. Status uses local Git history.")
        return {}
    merged = {}
    for pr in json.loads(response.stdout):
        merged.setdefault(pr["headRefName"], []).append((pr["headRefOid"], pr["mergeCommit"]["oid"]))
    return merged


def is_ancestor(older, newer, root=Path(".")):
    return (
        subprocess.run(["git", "merge-base", "--is-ancestor", older, newer], cwd=root, stderr=subprocess.DEVNULL).returncode == 0
    )


def pending_base(branch, tip, merged, root=Path(".")):
    if is_ancestor(tip, BASE):
        return tip
    for head, merge in merged.get(branch, []):
        if is_ancestor(merge, BASE) and (head == tip or is_ancestor(head, tip, root)):
            return head
    return None


def status(show_all=False):
    git("fetch", "-q", "--prune", "origin")
    branch = git("branch", "--show-current")
    tip = git("rev-parse", "HEAD")
    merged = merged_pull_requests()
    files = changed(base=pending_base(branch, tip, merged))
    behind = int(git("rev-list", "--count", f"HEAD..{BASE}"))
    print(f"{branch or 'detached'} · {behind} behind main · {len(files)} changed files")
    local_tips = {branch: [(tip, Path.cwd())]}
    others = {}
    for root in local_checkouts():
        if not root.is_dir():
            continue
        branch = git("branch", "--show-current", cwd=root) or root.name
        tip = git("rev-parse", "HEAD", cwd=root)
        local_tips.setdefault(branch, []).append((tip, root))
        other = changed(root, pending_base(branch, tip, merged, root))
        if other:
            others[f"{branch} ({root.name})"] = other
    for line in git("for-each-ref", "--format=%(objectname) %(refname:lstrip=3)", "refs/remotes/origin").splitlines():
        tip, branch = line.split()
        if branch in {"HEAD", "main"} or any(
            tip == local_tip or is_ancestor(tip, local_tip, root) for local_tip, root in local_tips.get(branch, [])
        ):
            continue
        base = pending_base(branch, tip, merged) or git("merge-base", BASE, tip)
        other = set(git("diff", "--no-renames", "--name-only", "-z", base, tip).split("\0")) - {""}
        if other:
            others[f"origin/{branch}"] = other
    matches = {branch: other for branch, other in others.items() if files & other}
    print(f"{len(matches)} of {len(others)} other changes overlap. Use ./check status --all for the active list.")
    if others and not show_all:
        print("Active: " + ", ".join(sorted(others)))
    if not show_all and len(matches) > 5:
        print("Shared files: " + ", ".join(sorted(files & set.union(*matches.values()))))
        return behind
    for branch, other in (others if show_all else matches).items():
        report(branch, files, other)
    return behind


def setup(data=False):
    primary = worktrees()[0]
    if data:
        source = primary / "raw"
        if Path("raw").exists():
            return
        if not source.is_dir():
            sys.exit("Missing raw downloads. See docs/data.md.")
        # Fetch and update scripts write here. Never share mutable files between branches.
        with TemporaryDirectory(dir=".") as tmp:
            copy = Path(tmp) / "raw"
            shutil.copytree(source, copy)
            copy.rename("raw")
        print("Copied source downloads into this worktree.")
        return
    if Path(".venv").is_dir() and not Path(".venv").is_symlink():
        return
    if (
        not (primary / ".venv/bin/python").exists()
        or (primary / "requirements.txt").read_bytes() != Path("requirements.txt").read_bytes()
    ):
        sys.exit("Create a local environment using CONTRIBUTING.md. No matching primary environment found.")
    if Path(".venv").is_symlink():
        return
    Path(".venv").symlink_to(primary / ".venv", target_is_directory=True)


# Keep the local loop small. Unknown changes still get the smoke suite.
FOCUS = {
    "search": "test_street_search or test_postcode_search or test_search_suggests",
    "filters": "test_filters",
    "food": "test_food",
    "trends": "test_trends",
    "map": "test_every_map_key or test_schools_on_the_map or test_tapping_the_map_on_a_phone",
    "home": "test_choosing_the_years_to_compare or test_tapping_the_map_on_a_phone",
    "sources": "test_limits_open_by_topic or test_download",
    "csv-metadata": "test_download_csv_metadata",
    "area": "test_street_areas_say_what_deprivation_is_compared_with or test_an_area_with_few_sales",
    "app": "test_back_returns_to_the_same_place",
    "charts": "test_choosing_the_years_to_compare or test_a_small_price_change",
    "measures": "test_every_map_key or test_limits_open_by_topic",
    "picture": "test_share_picture",
    "compare": "test_compare",
    "road": "test_onstreet",
    "places": "test_places",
    "DATA-LICENCES": "test_release_carries_licences or test_offline_licences",
    "pages": "test_pages",
    "bundle": "test_opens_every_way or test_offline_licences",
    "notices": "test_release_carries_licences or test_offline_licences",
}


def plan(files):
    code = {f for f in files if not f.startswith("docs/") and f not in {"README.md", "AGENTS.md", "CONTRIBUTING.md"}}
    data = any(
        f.startswith("site/data/") or (f.startswith("pipeline/") and Path(f).stem not in {"pages", "bundle", "notices"})
        for f in code
    )
    focus = {"smoke"} if code or not files else set()
    for f in code:
        name = Path(f).stem
        if name in FOCUS:
            focus.add(FOCUS[name])
    return data, " or ".join(sorted(focus))


def test_definitions(source):
    tests, shared = {}, []
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            tests[node.name] = ast.dump(node)
        else:
            shared.append(ast.dump(node))
    return tests, shared


def test_targets(path, base):
    if not Path(path).is_file():
        return []
    previous = subprocess.run(["git", "show", f"{base}:{path}"], capture_output=True)
    if previous.returncode:
        return [path]
    try:
        old_tests, old_shared = test_definitions(previous.stdout)
        tests, shared = test_definitions(Path(path).read_bytes())
    except SyntaxError:
        return [path]
    if old_shared != shared:
        return [path]
    return [f"{path}::{name}" for name in tests if tests[name] != old_tests.get(name)]


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def affected():
    from check_cache import pytest_run

    base = git("merge-base", BASE, "HEAD")
    files = changed(base=base)
    test_files = {path for path in files if path.startswith("tests/test_") and path.endswith(".py")}
    other_files = files - test_files
    data, expression = plan(other_files) if other_files or not files else (False, "")
    targets = [target for path in sorted(test_files) for target in test_targets(path, base)]
    if {"check", "dev.py", "check_cache.py"} & files and "tests/test_dev.py" not in targets:
        targets = [target for target in targets if not target.startswith("tests/test_dev.py::")]
        targets.append("tests/test_dev.py")
    if not expression and not targets:
        if test_files:
            print("No runnable test definitions changed.")
            return
        print("Documentation only. No local browser tests.")
        return
    if data:
        setup(data=True)
    if any(target.split("::", 1)[0] == "tests/test_site.py" for target in targets) or any(
        term in expression
        for term in (
            "test_back_returns_to_the_same_place",
            "test_pages",
            "test_site",
            "test_share_picture",
            "test_offline_licences",
            "test_opens_every_way",
        )
    ):
        run("pipeline/bundle.py")
    if data:
        pytest_run("--suite", "static")
    if targets:
        print("Testing: " + ", ".join(targets), flush=True)
        pytest_run(*targets)
    if expression:
        options = ["--suite", "browser"] if data else []
        print(f"Testing: {expression}", flush=True)
        pytest_run(*options, "-k", expression)


if __name__ == "__main__":
    try:
        match sys.argv[1]:
            case "setup" | "data":
                setup(sys.argv[1] == "data")
            case "status" | "prepush":
                if status("--all" in sys.argv[2:]) and sys.argv[1] == "prepush":
                    sys.exit("Main has moved. Update your branch before pushing.")
            case "changed":
                affected()
            case "pytest":
                from check_cache import pytest_run

                pytest_run(*sys.argv[2:])
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
