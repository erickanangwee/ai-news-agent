"""Integration tests for scripts/save_state.sh, using real git.

`origin` is a bare repo in a temp folder, so nothing touches GitHub. Git is not
mocked, because the risk is in what git really does: history, bytes, overwrites.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "save_state.sh"
# which(), because on Windows a bare "bash" can resolve to WSL's instead of Git's.
BASH = shutil.which("bash")


def git(cwd: Path, *args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True).stdout


def save(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([BASH, SCRIPT.as_posix(), *args], cwd=cwd, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    """An empty clone with no git identity, as on a runner."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    git(tmp_path, "init", "--quiet", "--bare", "origin.git")
    git(tmp_path, "init", "--quiet", "work")
    work = tmp_path / "work"
    git(work, "remote", "add", "origin", (tmp_path / "origin.git").as_posix())
    return work


# ── Refusals: these stop before any git command ───────────────────────────


@pytest.mark.parametrize(
    "args, message",
    [((), "usage"), (("a.db", "b.db"), "usage"), (("typo.db",), "typo.db"), (("empty.db",), "empty.db")],
    ids=["no-argument", "two-arguments", "missing-file", "zero-bytes"],
)
def test_refuses_bad_input_and_saves_nothing(repo, args, message):
    (repo / "empty.db").touch()
    result = save(repo, *args)
    assert result.returncode != 0
    assert message in result.stderr
    assert git(repo, "ls-remote", "origin") == b""


# ── Saves: these push to the temporary origin ─────────────────────────────


def test_push_saves_the_exact_bytes_as_news_db(repo):
    # CRLF, NUL and non-UTF-8 bytes: any text conversion would corrupt a DB.
    content = b"SQLite format 3\x00\r\n\n\xff\xfe\r\n"
    (repo / "copy.db").write_bytes(content)
    (repo / ".gitattributes").write_text("* text eol=lf\n")
    result = save(repo, "copy.db")
    assert result.returncode == 0, result.stderr
    origin = repo.parent / "origin.git"
    assert git(origin, "ls-tree", "--name-only", "data").split() == [b"news.db"]
    assert git(origin, "show", "data:news.db") == content


def test_push_replaces_the_branch_and_keeps_one_commit(repo):
    for content in (b"day one", b"day two"):
        (repo / "news.db").write_bytes(content)
        result = save(repo, "news.db")
        assert result.returncode == 0, result.stderr
    origin = repo.parent / "origin.git"
    assert git(origin, "rev-list", "--count", "data").strip() == b"1"
    assert git(origin, "show", "data:news.db") == b"day two"


def test_push_leaves_the_working_copy_alone(repo):
    (repo / "news.db").write_bytes(b"x")
    before = git(repo, "status", "--porcelain", "--branch")
    assert save(repo, "news.db").returncode == 0
    assert git(repo, "status", "--porcelain", "--branch") == before


def test_push_failure_is_reported(repo):
    (repo / "news.db").write_bytes(b"x")
    git(repo, "remote", "set-url", "origin", (repo.parent / "gone.git").as_posix())
    assert save(repo, "news.db").returncode != 0
