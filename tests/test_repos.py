"""Checks for GitHub repository sync used by cloud deployments."""
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend import db, projects, repos


def git_exe():
    found = projects.git_executable()
    if not found:
        pytest.skip("git not installed")
    return found


def test_canonical_repo_accepts_github_only():
    assert repos.canonical_repo("https://github.com/xiaohei52056/EasyExam") == (
        "https://github.com/xiaohei52056/EasyExam.git", "xiaohei52056/EasyExam")
    assert repos.canonical_repo("github.com/xiaohei52056/EasyExam.git/")[0] == (
        "https://github.com/xiaohei52056/EasyExam.git")
    for bad in ("http://github.com/a/b", "git@github.com:a/b.git", "https://gitlab.com/a/b",
                "https://github.com/a", "https://github.com/a/b/tree/main", "https://u:p@github.com/a/b",
                "https://github.com/a/b?x=1", "D:\\vibe coding\\EasyExam", "", "https://github.com/a/.."):
        with pytest.raises(HTTPException) as error:
            repos.canonical_repo(bad)
        assert error.value.status_code == 400


def test_clean_branch_validation():
    assert repos.clean_branch("") == "main"
    assert repos.clean_branch(" feature/teacher-workbench ") == "feature/teacher-workbench"
    for bad in ("..", "a..b", "-bad", "a b", "a\\b", "x.lock", "a//b", "a/", "a\nb"):
        with pytest.raises(HTTPException):
            repos.clean_branch(bad)


def test_sync_clones_and_refreshes_github_repo(tmp_path, monkeypatch):
    git = git_exe()
    source = tmp_path / "source"
    source.mkdir()
    env = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "Test",
           "GIT_COMMITTER_EMAIL": "t@example.com", "PATH": str(Path(git).parent)}

    def run(*args):
        proc = subprocess.run([git, *args], cwd=str(source), text=True, capture_output=True, env=env)
        assert proc.returncode == 0, proc.stderr

    run("init", "-b", "main")
    (source / "README.md").write_text("first\n", encoding="utf-8")
    (source / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    run("config", "uploadpack.allowFilter", "true")
    run("add", ".")
    run("commit", "-m", "first commit")

    data = tmp_path / "data"
    monkeypatch.setattr(db, "DATA", data)
    monkeypatch.setattr(repos, "REPO_ROOT", data / "repos")
    monkeypatch.setattr(repos, "git_env", lambda: {
        "PATH": str(Path(git).parent), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(tmp_path / "none"),
        "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file", "LC_ALL": "C", "LANG": "C"})
    monkeypatch.setattr(repos, "canonical_repo", lambda value: (source.as_uri(), "owner/repo"))
    saved = []
    monkeypatch.setattr(db, "update", lambda coll, fn: saved.append((coll, fn([{"id": "exam"}]))))

    first = repos.sync_repository(repos.SyncRequest(id="exam", url="https://github.com/owner/repo", branch="main"))
    dest = data / "repos" / "exam"
    assert (dest / "README.md").read_text(encoding="utf-8") == "first\n"
    assert not (dest / "logo.png").exists()  # 大二进制文件不下载到工作区
    assert not (dest / ".git" / "config.worktree").exists()  # 避免触发 Git 安全审查的扩展配置
    assert first["repo_url"] == source.as_uri() and first["repo_name"] == "owner/repo"
    assert first["path"] == str(dest) and first["repo_commit"] and first["repo_branch"] == "main"
    assert saved[-1][0] == "projects" and saved[-1][1][0]["repo_commit"] == first["repo_commit"]

    (source / "README.md").write_text("second\n", encoding="utf-8")
    (source / "new.txt").write_text("new\n", encoding="utf-8")
    run("add", ".")
    run("commit", "-m", "second commit")
    second = repos.sync_repository(repos.SyncRequest(id="exam", url="https://github.com/owner/repo", branch="main"))
    assert second["repo_commit"] != first["repo_commit"]
    assert (dest / "README.md").read_text(encoding="utf-8") == "second\n"
    assert (dest / "new.txt").read_text(encoding="utf-8") == "new\n"
    assert second["repo_message"] == "second commit"


def test_sync_rejects_bad_id(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(repos, "REPO_ROOT", tmp_path / "repos")
    for bad in ("../x", ".hidden", "", "a/b", "a b"):
        with pytest.raises((HTTPException, ValidationError)) as error:
            repos.sync_repository(repos.SyncRequest(id=bad, url="https://github.com/a/b", branch="main"))
        assert getattr(error.value, "status_code", 422) in (400, 422)


def test_sync_missing_branch_is_friendly(tmp_path, monkeypatch):
    git = git_exe()
    source = tmp_path / "source"
    source.mkdir()
    env = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "Test",
           "GIT_COMMITTER_EMAIL": "t@example.com", "PATH": str(Path(git).parent)}
    for args in (["init", "-b", "main"], ["commit", "--allow-empty", "-m", "init"]):
        assert subprocess.run([git, *args], cwd=str(source), capture_output=True, env=env).returncode == 0
    data = tmp_path / "data"
    monkeypatch.setattr(db, "DATA", data)
    monkeypatch.setattr(repos, "REPO_ROOT", data / "repos")
    monkeypatch.setattr(repos, "git_env", lambda: {
        "PATH": str(Path(git).parent), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": str(tmp_path / "none"),
        "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "file", "LC_ALL": "C", "LANG": "C"})
    monkeypatch.setattr(repos, "canonical_repo", lambda value: (source.as_uri(), "owner/repo"))
    with pytest.raises(HTTPException) as error:
        repos.sync_repository(repos.SyncRequest(id="exam", url="https://github.com/owner/repo", branch="nope"))
    assert error.value.status_code == 400 and "分支不存在" in error.value.detail