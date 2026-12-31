"""Exercise the developer commands without touching the contributor's branches or downloads."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dev  # noqa: E402


@pytest.mark.parametrize(
    ("paths", "data", "wanted"),
    [
        ({"README.md", "docs/map.png"}, False, ""),
        ({"DATA-LICENCES.md"}, False, "test_offline_licences"),
        ({"site/js/pages/sources.js"}, False, "test_limits_open_by_topic"),
        ({"site/js/pages/home.js"}, False, "test_tapping_the_map_on_a_phone"),
        ({"site/js/app.js"}, False, "test_back_returns_to_the_same_place"),
        ({"site/style.css"}, False, "smoke"),
        ({"site/js/search.js", "site/js/map.js"}, False, "test_street_search"),
        ({"pipeline/pages.py"}, False, "test_pages"),
        ({"pipeline/periods.json"}, True, "smoke"),
        ({"site/data/core.js"}, True, "smoke"),
        ({"tests/test_food.py"}, False, "test_food"),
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
    assert "main · 1 files" not in capsys.readouterr().out
    assert dev.status(show_all=True) == 1
    assert "main · 1 files" in capsys.readouterr().out
    Path("shared.js").touch()
    assert dev.status() == 1
    assert "overlap (1): shared.js" in capsys.readouterr().out
    dev.git("add", "shared.js")
    assert dev.changed() == {"shared.js"}
    dev.git("commit", "-qm", "change")
    assert dev.changed() == {"shared.js"}
    Path("requirements.txt").write_text("two")
    with pytest.raises(SystemExit, match="environment"):
        dev.setup()
    result = subprocess.run([sys.executable, dev.__file__, "prepush"], capture_output=True, text=True)
    assert result.returncode and "Main has moved" in result.stderr
