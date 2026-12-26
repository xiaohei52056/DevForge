"""GitHub repository sync for cloud deployments.

The cloud container cannot read the user's local disk. Instead, a project can
point to a public GitHub repository; DevForge clones it into the persistent
data volume so the public page can browse files and Git history, and refreshes
it on demand ("同步最新代码").
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import db, projects

router = APIRouter(prefix="/api/repos")
SYNC_LOCK = threading.Lock()
REPO_ROOT = db.DATA / "repos"
DEPTH = 20
# 项目中心只读取文本类源码；排除图片等大二进制文件，让首次拉取从约 40MB 降到约 10MB。
SPARSE_PATTERNS = ["/*"]
for _ext in (".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".bmp", ".pdf", ".zip", ".7z", ".rar",
             ".jar", ".war", ".class", ".woff", ".woff2", ".ttf", ".eot", ".otf", ".mp3", ".mp4",
             ".mov", ".avi", ".psd", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".bin",
             ".exe", ".dll", ".so", ".dylib"):
    SPARSE_PATTERNS.append("!*" + _ext)
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
PART_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")


class SyncRequest(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    url: str = Field(min_length=1, max_length=500)
    branch: str = Field("main", max_length=100)


def canonical_repo(value: str):
    """Only accept public GitHub HTTPS URLs; returns (clone_url, owner/repo)."""
    raw = (value or "").strip().strip('"').strip("'").strip()
    if raw.startswith("github.com/"):
        raw = "https://" + raw
    parsed = urlparse(raw)
    if (parsed.scheme != "https" or parsed.hostname not in {"github.com", "www.github.com"}
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise HTTPException(400, "请填写公开的 GitHub 仓库地址，例如 https://github.com/xiaohei52056/EasyExam")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2:
        raise HTTPException(400, "请填写公开的 GitHub 仓库地址，例如 https://github.com/xiaohei52056/EasyExam")
    owner, repo = parts
    if repo.endswith(".git"):
        repo = repo[:-4]
    if any(not PART_RE.match(part) or part in {".", ".."} for part in (owner, repo)):
        raise HTTPException(400, "GitHub 仓库地址格式不正确")
    return f"https://github.com/{owner}/{repo}.git", f"{owner}/{repo}"


def clean_branch(value: str):
    branch = (value or "").strip() or "main"
    if (len(branch) > 100 or not BRANCH_RE.match(branch) or ".." in branch
            or branch.endswith("/") or branch.endswith(".lock") or "//" in branch or "\\" in branch):
        raise HTTPException(400, "分支名称不正确")
    return branch


def git_env():
    env = {key: val for key, val in os.environ.items()
           if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE"}}
    env.update({
        "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ALLOW_PROTOCOL": "https", "GIT_LFS_SKIP_SMUDGE": "1", "LC_ALL": "C", "LANG": "C", "NO_COLOR": "1",
    })
    return env


def run_git(args: list[str], cwd: Path, timeout: int = 180):
    executable = projects.git_executable()
    if not executable:
        raise HTTPException(503, "服务器未安装 Git，无法同步代码")
    try:
        proc = subprocess.run([executable, *args], cwd=str(cwd), env=git_env(), text=True,
                              capture_output=True, timeout=timeout, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        raise HTTPException(504, f"访问 GitHub 超时（{timeout} 秒），请稍后重新点「同步最新代码」")
    except OSError:
        raise HTTPException(503, "服务器无法执行 Git")
    if proc.returncode != 0:
        detail = projects.redact((proc.stderr or proc.stdout or "").strip())[-500:]
        low = detail.lower()
        if any(word in low for word in ("could not read username", "authentication failed", "repository not found", "terminal prompts disabled")):
            raise HTTPException(400, "无法读取仓库，请确认是公开仓库且地址正确")
        if "remote branch" in low and "not found" in low:
            raise HTTPException(400, "分支不存在，请检查分支名称")
        if "could not resolve host" in low or "failed to connect" in low or "timed out" in low:
            raise HTTPException(502, "服务器连接 GitHub 失败，请稍后重试")
        last = detail.splitlines()[-1] if detail else "未知错误"
        raise HTTPException(502, f"同步 GitHub 失败：{last[:160]}")
    return proc.stdout.strip()


def _incremental(dest: Path, url: str, branch: str):
    # extensions.worktreeConfig / config.worktree 会被 Git 安全审查拒绝，遇到时重新克隆
    if dest.is_symlink() or not (dest / ".git").is_dir() or (dest / ".git" / "config.worktree").exists():
        return False
    try:
        run_git(["remote", "set-url", "origin", url], dest, 20)
        run_git(["fetch", "--depth", str(DEPTH), "--filter=blob:none", "origin", branch], dest, 120)
        run_git(["checkout", "-B", branch, "FETCH_HEAD"], dest, 30)
        run_git(["reset", "--hard", "FETCH_HEAD"], dest, 30)
        run_git(["clean", "-fdx"], dest, 30)
        return True
    except HTTPException:
        return False


def _fresh_clone(parent: Path, tmp: Path, url: str, branch: str):
    run_git(["clone", "--depth", str(DEPTH), "--filter=blob:none", "--no-checkout", "--branch", branch,
             "--single-branch", url, str(tmp)], parent, 120)
    run_git(["config", "core.sparseCheckout", "true"], tmp, 10)
    run_git(["config", "core.sparseCheckoutCone", "false"], tmp, 10)
    info = tmp / ".git" / "info"
    info.mkdir(parents=True, exist_ok=True)
    (info / "sparse-checkout").write_text("\n".join(SPARSE_PATTERNS) + "\n", encoding="utf-8")
    run_git(["read-tree", "-mu", "HEAD"], tmp, 120)


def sync_repository(data: SyncRequest):
    if not ID_RE.match(data.id):
        raise HTTPException(400, "项目标识不正确")
    url, name = canonical_repo(data.url)
    branch = clean_branch(data.branch)
    if not projects.git_executable():
        raise HTTPException(503, "服务器未安装 Git，无法同步代码")
    if not SYNC_LOCK.acquire(blocking=False):
        raise HTTPException(409, "已有代码同步任务，请稍候再试")
    started = time.monotonic()
    try:
        try:
            REPO_ROOT.mkdir(parents=True, exist_ok=True)
        except OSError:
            raise HTTPException(500, "服务器仓库目录不可用")
        if REPO_ROOT.is_symlink():
            raise HTTPException(500, "服务器仓库目录不可用")
        dest = REPO_ROOT / data.id
        if dest.is_symlink():
            raise HTTPException(500, "服务器仓库目录不可用")
        if not _incremental(dest, url, branch):
            tmp = REPO_ROOT / f".sync-{data.id}-{uuid4().hex[:8]}"
            try:
                _fresh_clone(REPO_ROOT, tmp, url, branch)
                old = None
                if dest.exists():
                    old = REPO_ROOT / f".old-{data.id}-{uuid4().hex[:8]}"
                    os.replace(dest, old)
                os.replace(tmp, dest)
                if old is not None:
                    shutil.rmtree(old, ignore_errors=True)
            finally:
                if tmp.exists():
                    shutil.rmtree(tmp, ignore_errors=True)
        commit = run_git(["rev-parse", "--short=12", "HEAD"], dest, 15)
        commit_at = run_git(["log", "-1", "--format=%cI"], dest, 15)
        commit_msg = run_git(["log", "-1", "--format=%s"], dest, 15)
        result = {
            "path": str(dest), "repo_url": url, "repo_name": name, "repo_branch": branch,
            "repo_commit": commit, "repo_commit_at": commit_at, "repo_message": projects.redact(commit_msg)[:200],
            "repo_synced_at": datetime.now().isoformat(timespec="seconds"),
            "durationMs": round((time.monotonic() - started) * 1000),
        }
        db.update("projects", lambda items: [{**item, **result} if item.get("id") == data.id else item for item in items])
        return result
    finally:
        SYNC_LOCK.release()


@router.post("/sync")
def sync(data: SyncRequest):
    return sync_repository(data)