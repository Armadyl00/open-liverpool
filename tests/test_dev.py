"""Exercise the developer commands without touching the contributor's branches or downloads."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dev  # noqa: E402
from check_cache import pytest_run  # noqa: E402


@pytest.mark.parametrize(
    ("paths", "data", "wanted"),
    [
        ({"README.md", "docs/map.png"}, False, ""),
        ({"DATA-LICENCES.md"}, False, "test_offline_licences"),
        ({"site/js/pages/sources.js"}, False, "test_limits_open_by_topic"),
        ({"site/js/csv-metadata.js"}, False, "test_download_csv_metadata"),
        ({"site/js/pages/home.js"}, False, "test_tapping_the_map_on_a_phone"),
        ({"site/js/app.js"}, False, "test_back_returns_to_the_same_place"),
        ({"site/style.css"}, False, "smoke"),
        ({"site/js/search.js", "site/js/map.js"}, False, "test_street_search"),
        ({"pipeline/pages.py"}, False, "test_pages"),
        ({"pipeline/periods.json"}, True, "smoke"),
        ({"site/data/core.js"}, True, "smoke"),
    ],
)
def test_focus(paths, data, wanted):
    need_data, expression = dev.plan(paths)
    assert need_data == data
    assert wanted in expression if wanted else not expression
    if wanted:
        assert expression.count("smoke") == 1


def test_worktree(tmp_path, monkeypatch, capsys):
    root = tmp_path / "primary"
    branch = tmp_path / "feature"
    root.mkdir()
    monkeypatch.chdir(root)
    dev.git("init", "-q", "-b", "main")
    dev.git("config", "user.email", "test@example.org")
    dev.git("config", "user.name", "Test")
    dev.git("remote", "add", "origin", str(root))
    Path("requirements.txt").write_text("one")
    Path(".gitignore").write_text(".venv\nraw/\n")
    dev.git("add", ".")
    dev.git("commit", "-qm", "base")
    dev.git("worktree", "add", "-q", "-b", "feature", str(branch))
    Path(".venv/bin").mkdir(parents=True)
    Path(".venv/bin/python").touch()
    Path("raw").mkdir()
    Path("raw/input").write_text("original")
    dev.git("commit", "--allow-empty", "-qm", "advance main")
    Path("shared.js").touch()
    monkeypatch.chdir(branch)
    dev.setup()
    assert Path(".venv").resolve() == root / ".venv"
    dev.setup(data=True)
    Path("raw/input").write_text("edited")
    dev.setup(data=True)
    assert Path("raw/input").read_text() == "edited"
    assert (root / "raw/input").read_text() == "original"
    assert dev.status() == 1
    assert "main (primary) · 1 files" not in capsys.readouterr().out
    assert dev.status(show_all=True) == 1
    assert "main (primary) · 1 files" in capsys.readouterr().out
    Path("shared.js").touch()
    assert dev.status() == 1
    assert "overlap (1): shared.js" in capsys.readouterr().out
    dev.git("add", "shared.js")
    assert dev.changed() == {"shared.js"}
    dev.git("commit", "-qm", "change")
    assert dev.changed() == {"shared.js"}
    dev.git("branch", "published", "HEAD")
    dev.git("config", "--replace-all", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    dev.git("config", "--add", "remote.origin.fetch", "+refs/heads/published:refs/remotes/origin/feature")
    Path("later.js").touch()
    dev.git("add", "later.js")
    dev.git("commit", "-qm", "advance feature")
    dev.status(show_all=True)
    assert "origin/feature" not in capsys.readouterr().out
    Path("requirements.txt").write_text("two")
    with pytest.raises(SystemExit, match="environment"):
        dev.setup()
    result = subprocess.run([sys.executable, dev.__file__, "prepush"], capture_output=True, text=True)
    assert result.returncode and "Main has moved" in result.stderr


def test_test_targets(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    dev.git("init", "-q", "-b", "main")
    path = Path("tests/test_example.py")
    path.parent.mkdir()
    source = "import pytest\n\n\ndef test_one():\n    assert 1\n\n\ndef test_one_more():\n    assert 2\n"
    path.write_text(source)
    dev.git("add", ".")
    dev.git("-c", "user.email=test@example.org", "-c", "user.name=Test", "commit", "-qm", "base")
    path.write_text(source.replace("assert 1", "assert 10"))
    assert dev.test_targets(str(path), "HEAD") == ["tests/test_example.py::test_one"]
    path.write_text(source.replace("import pytest", "import sys"))
    assert dev.test_targets(str(path), "HEAD") == ["tests/test_example.py"]
    path.write_text(source.replace("assert 1", "# A comment\n    assert 1"))
    assert dev.test_targets(str(path), "HEAD") == []
    path.unlink()
    assert dev.test_targets(str(path), "HEAD") == []


def test_squash_merged_checkout(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    dev.git("init", "-q", "-b", "main")
    dev.git("config", "user.email", "test@example.org")
    dev.git("config", "user.name", "Test")
    dev.git("remote", "add", "origin", str(tmp_path))
    dev.git("commit", "--allow-empty", "-qm", "base")
    work = tmp_path / "work"
    dev.git("worktree", "add", "-qb", "work", str(work))
    (work / "feature.py").touch()
    dev.git("add", "feature.py", cwd=work)
    dev.git("commit", "-qm", "feature", cwd=work)
    head = dev.git("rev-parse", "work")
    dev.git("merge", "--squash", "work")
    dev.git("commit", "-qm", "squash")
    monkeypatch.setattr(dev, "merged_pull_requests", lambda: {"work": [(head, dev.git("rev-parse", "HEAD"))]})
    dev.status(show_all=True)
    assert "work (" not in capsys.readouterr().out
    (work / "new.py").touch()
    Path("new.py").touch()
    dev.status()
    assert "work (work) · 1 files · overlap (1): new.py" in capsys.readouterr().out


def test_reuse_passes_across_worktrees(tmp_path, monkeypatch, capsys):
    root = tmp_path / "main"
    root.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.delenv("CHECK_FRESH", raising=False)
    dev.git("init", "-q", "-b", "main")
    Path(".gitignore").write_text(".pytest_cache/\n__pycache__/\nraw/\n")
    source = "from pathlib import Path\n\ndef test_input():\n    assert Path('raw/input').read_text() == 'expected'\n"
    Path("test_input.py").write_text(source)
    dev.git("add", ".")
    dev.git("-c", "user.email=test@example.org", "-c", "user.name=Test", "commit", "-qm", "base")
    branch = tmp_path / "branch"
    dev.git("worktree", "add", "-q", "--detach", str(branch))
    for checkout in (root, branch):
        (checkout / "raw").mkdir()
        (checkout / "raw/input").write_text("expected")
    pytest_run("test_input.py")
    monkeypatch.chdir(branch)
    pytest_run("test_input.py")
    assert "Reused 1 passing tests" in capsys.readouterr().out
    Path("raw/input").write_text("wrong")
    for _ in range(2):
        with pytest.raises(subprocess.CalledProcessError):
            pytest_run("test_input.py")
