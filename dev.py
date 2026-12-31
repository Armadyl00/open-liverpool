"""Local workflow helpers. CI always runs the complete suite."""

import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

BASE = "origin/main"


def git(*args, cwd="."):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).rstrip("\n")


def worktrees():
    return [Path(line[9:]) for line in git("worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]


def changed(root=Path(".")):
    base = git("merge-base", BASE, "HEAD", cwd=root)
    tracked = git("diff", "--no-renames", "--name-only", "-z", base, cwd=root)
    new = git("ls-files", "--others", "--exclude-standard", "-z", cwd=root)
    return set((tracked + new).split("\0")) - {""}


def report(branch, files, other):
    overlap = sorted(files & other)
    detail = ", ".join(overlap[:6]) or "none"
    print(f"{branch} · {len(other)} files · overlap ({len(overlap)}): {detail}")


def status(show_all=False):
    git("fetch", "-q", "origin")
    files = changed()
    behind = int(git("rev-list", "--count", f"HEAD..{BASE}"))
    print(f"{git('branch', '--show-current') or 'detached'} · {behind} behind main · {len(files)} changed files")
    local = {git("branch", "--show-current"), "main", "HEAD"}
    others = {}
    for root in worktrees():
        if root == Path.cwd() or not root.is_dir():
            continue
        branch = git("branch", "--show-current", cwd=root) or root.name
        local.add(branch)
        other = changed(root)
        if other or branch != "main":
            others[branch] = other
    for line in git("ls-remote", "--heads", "origin").splitlines():
        sha, ref = line.split()
        branch = ref.removeprefix("refs/heads/")
        if branch not in local:
            if subprocess.call(["git", "cat-file", "-e", sha], stderr=subprocess.DEVNULL):
                print(f"{branch} · remote tip changed, refresh status")
                continue
            other = set(git("diff", "--name-only", f"{BASE}...{sha}").splitlines())
            if other:
                others[f"origin/{branch}"] = other
    matches = {branch: other for branch, other in others.items() if files & other}
    print(f"{len(matches)} of {len(others)} other branches overlap. Use ./check status --all for the full list.")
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
        if f.startswith("tests/test_") and Path(f).is_file():
            focus.add(name)
        elif name in FOCUS:
            focus.add(FOCUS[name])
    return data, " or ".join(sorted(focus))


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def affected():
    data, expression = plan(changed())
    if not expression:
        print("Documentation only. No local browser tests.")
        return
    if data:
        setup(data=True)
    if any(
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
    options = ["-m", "pytest", "-q", "-rs", "--tb=short"]
    if data:
        run(*options, "--suite", "static")
        options.extend(["--suite", "browser"])
    print(f"Testing: {expression}", flush=True)
    run(*options, "-k", expression)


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
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
