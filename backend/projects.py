"""Local project explorer. Only text sources, no user-supplied commands."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .db import get, put, transaction, update
from .experiments import CASES, catalog, run_case

router = APIRouter(prefix="/api/projects")
TEST_LOCK = threading.Lock()

BLOCKED = {
    "node_modules", "target", "out", "dist", "build", "coverage", "venv",
    "env", "__pycache__", "vendor", "bin", "obj", "releases", "database",
    "logs", "log", "tmp", "temp", "dump", "dumps", "deliverables", "credentials",
    "system volume information", "windows", "program files", "program files (x86)",
    "programdata", "appdata", "system32", "uploads", "private", "test-results",
}
SECRET_NAMES = re.compile(
    r"backup|deliverables|备份|交付物|导出数据|(?:^|[-_\.])(?:token|credentials?|secrets?|passw(?:or)?d|keys?|auth[-_]?key|id_rsa|keystore|config\.local|certificates?)(?:[-_\.]|$)",
    re.I,
)
FILE_TYPES = {
    ".java", ".kt", ".kts", ".scala", ".js", ".jsx", ".ts", ".tsx", ".vue", ".json", ".go", ".rs", ".sh",
    ".xml", ".gradle", ".md", ".txt", ".py", ".css", ".html", ".scss", ".less", ".sql", ".toml", ".properties",
    ".yml", ".yaml", ".c", ".h", ".cpp", ".cs", ".rb", ".php", ".wxml", ".wxss", ".mjs", ".cjs", ".conf",
}
SENSITIVE_LINES = re.compile(
    r"(?im)^.*(?:password|passphrase|passwd|pwd\b|secret|api[-_]?key|private[-_]?key|access[-_]?key|access[-_]?token|"
    r"refresh[-_]?token|client[-_]?key|authorization\s*[:=]|bearer\s+|cookie\s*[:=]|token['\x22]?\s*[:=]|"
    r"密码|密钥|口令|://[^\s/@]+:[^\s/]+@|sk-[\w-]{12,}|gh[pousr]_[A-Za-z0-9]{15,}|"
    r"eyJ[\w-]+\.[\w-]+\.[\w-]+|-----BEGIN [^-]*PRIVATE KEY-----).*$"
)


def redact(text: str):
    text = re.sub(r"(?is)-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|\Z)", "[私钥已隐藏]", text)
    text = SENSITIVE_LINES.sub("[敏感行已隐藏]", text)
    text = re.sub(r"(?<![\w.+-])[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b", "[邮箱已隐藏]", text)
    text = re.sub(r"(?<!\d)\d{17}[\dxX](?!\d)", "[证件号码已隐藏]", text)
    return re.sub(r"(?<!\d)1[3-9]\d{9}(?!\d)", "[电话已隐藏]", text)


def visible(name: str):
    low = name.lower()
    return bool(name and not name.startswith((".", "$")) and name == name.strip().rstrip(".")
                and low not in BLOCKED and not SECRET_NAMES.search(name)
                and not any(v in name for v in (":", "\\", "/", "\0", "\n", "\r")))


def source(name: str):
    return (Path(name).suffix.lower() in FILE_TYPES or name.lower() in {"dockerfile", "makefile"}) and visible(name)


def linked(path: Path):
    info = path.lstat()
    return bool(stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1))


def project_root(value: str):
    raw = value.strip().strip('"').strip("'").strip()
    path = Path(raw)
    if not path.is_absolute() or raw.startswith(("\\", "//")) or ".." in path.parts or len(path.parts) < 2:
        if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", raw):
            raise HTTPException(400, "公网版无法直接读取本机磁盘，请在项目设置中填写公开的 GitHub 仓库地址并同步")
        raise HTTPException(400, "请输入本机工程的绝对路径，不能使用磁盘根目录或网络路径")
    try:
        if any(not visible(v) for v in path.parts[1:]) or any(linked(p) for p in [*reversed(path.parents), path]):
            raise HTTPException(400, "请使用普通本机工程目录，不能选择链接、隐藏目录或受限目录")
        resolved = path.resolve(strict=True)
        app = Path(__file__).resolve().parents[1]
        if (not resolved.is_dir() or resolved == Path.home() or app.is_relative_to(resolved)
                or resolved.is_relative_to(app) or resolved in Path.home().parents
                or (os.name != "nt" and resolved.parts[1] in {"etc", "proc", "dev", "sys", "boot", "usr", "var"})):
            raise HTTPException(400, "请选择独立的工程目录")
        return resolved
    except (ValueError, IndexError, OSError):
        raise HTTPException(400, "目录不可用，请检查路径和读取权限")


def resolve_project(project_id: str):
    project = next((p for p in get("projects") if p["id"] == project_id), None)
    if not project or not project.get("path"):
        raise HTTPException(404, "请先在项目中心关联本地工程")
    return project_root(project["path"])


def contained(root: Path, path: str, directory=False):
    current = root
    try:
        for name in (path.replace("\\", "/").split("/") if path else []):
            if not visible(name):
                raise ValueError()
            current = current / name
            if linked(current):
                raise ValueError()
        if not current.resolve(strict=True).is_relative_to(root):
            raise ValueError()
        if directory:
            if current.is_dir():
                return current
        elif source(current.name) and current.is_file() and current.stat().st_size <= 2_000_000:
            return current
    except (ValueError, OSError):
        pass
    raise HTTPException(400, "只可读取工程内的普通源码或文档，单文件上限 2 MB")


def entries(folder: Path):
    result = []
    try:
        for pos, item in enumerate(folder.iterdir()):
            if pos >= 10000:
                break
            try:
                if not visible(item.name) or linked(item):
                    continue
                if item.is_dir():
                    result.append({"name": item.name, "folder": True})
                elif source(item.name) and item.is_file() and item.stat().st_size <= 2_000_000:
                    result.append({"name": item.name, "folder": False})
            except OSError:
                continue
    except OSError:
        raise HTTPException(400, "无法列出此目录，请检查读取权限")
    return sorted(result, key=lambda d: (not d["folder"], d["name"].lower()))


class Folder(BaseModel):
    path: str = Field(max_length=1000)


@router.post("/check")
def check_folder(data: Folder):
    root = project_root(data.path)
    entries(root)
    return {"path": str(root)}


def tree_info(root: Path, path: str = ""):
    folder = contained(root, path, True)
    return {"items": entries(folder), "commands": commands(folder), "git": (root / ".git").is_dir()}


def read_source(root: Path, path: str, part: int = 0):
    file = contained(root, path)
    try:
        raw = file.read_bytes()
        if b"\x00" in raw:
            raise ValueError()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gb18030")
    except (OSError, ValueError):
        raise HTTPException(400, "仅支持 UTF-8 或 GB18030 文本")
    sanitized = redact(text)
    length = 80000
    total = max(1, (len(sanitized) + length - 1) // length)
    if not 0 <= part < total:
        raise HTTPException(400, "请求的文本分段不存在")
    return {"text": sanitized[part * length:(part+1) * length], "parts": total, "redacted": sanitized != text}


@router.get("/{pid}/tree")
def tree(pid: str, path: str = ""):
    return tree_info(resolve_project(pid), path)


@router.get("/{pid}/file")
def read_file(pid: str, path: str, part: int = 0):
    return read_source(resolve_project(pid), path, part)


def restricted_env(extra=None):
    keys = {"PATH", "JAVA_HOME", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "USERPROFILE",
            "HOME", "APPDATA", "LOCALAPPDATA", "COMSPEC", "PATHEXT", "M2_HOME", "MAVEN_HOME", "PROGRAMFILES",
            "NPM_CONFIG_CACHE", "NPM_CONFIG_REGISTRY", "NPM_CONFIG_FETCH_RETRIES", "NPM_CONFIG_FETCH_TIMEOUT",
            "NPM_CONFIG_MAXSOCKETS", "NPM_CONFIG_UPDATE_NOTIFIER", "NPM_CONFIG_FUND", "NPM_CONFIG_AUDIT",
            "CA_CERTIFICATES", "SSL_CERT_FILE", "NODE_EXTRA_CA_CERTS"}
    env = {key: val for key, val in os.environ.items() if key.upper() in keys}
    env.update({"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0",
                "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1", "GIT_LITERAL_PATHSPECS": "1",
                "GIT_ALLOW_PROTOCOL": "", "CI": "1", "NO_COLOR": "1", "PYTHONUTF8": "1",
                "npm_config_update_notifier": "false", "npm_config_fund": "false", "npm_config_audit": "false",
                "npm_config_progress": "false"})
    if extra:
        env.update({key: str(val) for key, val in extra.items()})
    return env


def exec_bounded(args: list[str], root: Path, timeout: int, limit=60000, env=None):
    """Drain output continuously to keep long tests within the capture budget."""
    try:
        proc = subprocess.Popen(
            args, cwd=root, env=env if env is not None else restricted_env(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), start_new_session=os.name != "nt",
        )
    except OSError:
        raise HTTPException(400, "无法启动命令，请检查本机工具链")
    tail = bytearray()

    def drain():
        with proc.stdout as pipe:
            while block := pipe.read1(8192):
                tail.extend(block)
                if len(tail) > limit:
                    del tail[:-limit]

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "nt":
            subprocess.run([str(Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"), "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=subprocess.CREATE_NO_WINDOW, timeout=8)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
        proc.kill()
        proc.wait()
        reader.join(1)
        return -1, "执行超时，已请求终止进程树。"
    reader.join(2)
    if reader.is_alive():
        return -1, "存在仍未结束的后台进程，本次不计为通过。"
    if len(tail) >= limit:
        return -1, "输出超出读取上限，已省略。"
    text = tail.decode("utf-8", "replace")
    return proc.returncode, re.sub(r"\x1b\[[\d;]*m", "", text)


def git_executable():
    candidates = [os.getenv("DEVFORGE_GIT", "").strip(), shutil.which("git") or ""]
    if os.name == "nt":
        candidates += [
            r"D:\Git\cmd\git.exe",
            r"C:\Program Files\Git\cmd\git.exe",
            r"C:\Program Files (x86)\Git\cmd\git.exe",
            str(Path(os.getenv("LOCALAPPDATA", "")) / "Programs" / "Git" / "cmd" / "git.exe"),
        ]
    return next((item for item in candidates if item and Path(item).is_file()), "")


def git_command(root: Path, *args):
    executable = git_executable()
    git = root / ".git"
    if not executable or not git.is_dir() or linked(git):
        raise HTTPException(400, "未找到 Git 或该目录不是普通 Git 仓库根目录")
    try:
        config = git / "config"
        if linked(config) or config.stat().st_size > 100000:
            raise ValueError()
        # Refuse executable filter drivers and includes. Keep Git from running
        # a configured monitor, external diff tool, textconv or pager.
        raw = config.read_text("utf-8-sig", errors="replace")
        if re.search(r"(?im)^\s*\[\s*(?:include|filter|submodule)|^\s*(?:fsmonitor|worktree|alternaterefscommand)\s*=|\\\r?\n", raw):
            raise ValueError()
        if (git / "commondir").exists() or (git / "config.worktree").exists():
            raise ValueError()
    except (ValueError, OSError):
        raise HTTPException(400, "该仓库使用了扩展配置，暂不支持安全预览")
    return exec_bounded([executable, "--no-pager", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull,
                         "-c", "core.quotePath=false", "-c", "log.showSignature=false", *args], root, 8, 110000)


def git_info(root: Path):
    code, status = git_command(root, "status", "--porcelain=v1", "--branch", "--no-renames", "--ignore-submodules=all")
    if code:
        raise HTTPException(400, "Git 状态不可用，检查仓库权限、所有者或输出大小")
    lines = status.splitlines()
    files, changes = [], []
    for line in lines[1:]:
        try:
            path = line[3:]
            file = contained(root, path)
            changes.append(line)
            if line[:2] != "??":
                files.append(file.relative_to(root).as_posix())
        except HTTPException:
            continue
    code, logs = git_command(root, "log", "-10", "--format=%h  %as  %s")
    if code:
        logs = "没有可读取的提交记录"
    diff = ""
    if files:
        code, diff = git_command(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--ignore-submodules=all", "HEAD", "--", *files[:20])
        if code:
            diff = "无法显示差异，可能尚无初始提交或输出过大。"
    return {"status": redact("\n".join([*lines[:1], *changes[:100]])), "log": redact(logs), "diff": redact(diff)}


@router.get("/{pid}/git")
def git_preview(pid: str):
    return git_info(resolve_project(pid))


def commands(folder: Path):
    items = {entry["name"] for entry in entries(folder)}
    found = {}
    if "pom.xml" in items:
        found["maven"] = "mvn -B test"
    if "package.json" in items:
        try:
            package = json.loads((folder / "package.json").read_text("utf-8-sig"))
            if isinstance(package, dict) and isinstance(package.get("scripts"), dict) and package["scripts"].get("test"):
                found["npm"] = "npm test"
        except (OSError, ValueError):
            pass
    if any(x in items for x in ("tests", "pyproject.toml", "requirements.txt")) or any(x.startswith("test_") and x.endswith(".py") for x in items):
        found["python"] = "python -m unittest discover -s tests" if (folder / "tests").is_dir() else "python -m unittest discover"
    if any(x.endswith((".test.js", ".test.mjs", ".test.cjs")) for x in items):
        found["node"] = "node --test"
    return found


def make_snapshot(folder: Path, dest: Path):
    pending = [(folder, dest)]
    size = count = 0
    fingerprint = hashlib.sha256()
    while pending:
        parent, target = pending.pop()
        for entry in entries(parent):
            name = entry["name"]
            current = contained(folder, (parent / name).relative_to(folder).as_posix(), entry["folder"])
            out = target / name
            count += 1
            if count > 10000:
                raise HTTPException(400, "测试快照超出 1 万个文件或 100 MB，请选择更小的模块")
            if entry["folder"]:
                out.mkdir()
                pending.append((current, out))
            else:
                contents = current.read_bytes()
                size += len(contents)
                if size > 100_000_000:
                    raise HTTPException(400, "测试快照超出 100 MB，请选择更小的模块")
                fingerprint.update(current.relative_to(folder).as_posix().encode("utf-8") + b"\x00")
                fingerprint.update(hashlib.sha256(contents).digest())
                out.write_bytes(contents)
    return fingerprint.hexdigest()


def copy_modules(folder: Path, dest: Path):
    """Avoid cloning linked trees or unexpectedly large dependency directories."""
    start = time.monotonic()
    count = size = 0
    pending = [(folder, dest)]
    while pending:
        current, target = pending.pop()
        target.mkdir()
        for entry in current.iterdir():
            if linked(entry):
                continue
            count += 1
            if count > 65000 or size > 500_000_000 or time.monotonic() - start > 45:
                raise HTTPException(400, "依赖目录过大，请使用 IDE 执行测试并手动提交结果")
            out = target / entry.name
            if entry.is_dir():
                pending.append((entry, out))
            elif entry.is_file():
                size += entry.stat().st_size
                if size > 500_000_000:
                    raise HTTPException(400, "依赖目录超过 500 MB，请改用手动提交结果")
                shutil.copyfile(entry, out)


class RunRequest(BaseModel):
    key: str
    path: str = Field("", max_length=500)
    trust: bool = False


def test_outcome(key: str, code: int, output: str):
    if code != 0:
        return False
    if key == "python":
        count = re.search(r"Ran ([1-9]\d*) tests? in ", output)
        skipped = re.search(r"skipped=(\d+)", output)
        return bool(count and (not skipped or int(count[1]) > int(skipped[1])))
    if key == "maven":
        counts = re.findall(r"Tests run: (\d+), Failures: 0, Errors: 0, Skipped: (\d+)", output)
        return "BUILD SUCCESS" in output and any(int(total) > int(skipped) for total, skipped in counts)
    if key == "node":
        return bool(re.search(r"pass [1-9]", output))
    return bool(re.search(r"[1-9]\d* (?:pass(?:ed|ing)|tests? (?:passed|successful))|pass [1-9]", output, re.I))


NPM_INSTALL_TIMEOUT = int(os.getenv("DEVFORGE_NPM_INSTALL_TIMEOUT", "240"))
NPM_TEST_TIMEOUT = int(os.getenv("DEVFORGE_NPM_TEST_TIMEOUT", "180"))


def execute_tests(root: Path, data: "RunRequest", project_id: str = ""):
    folder = contained(root, data.path, True)
    label = commands(folder).get(data.key)
    if not label:
        raise HTTPException(400, "此模块没有该测试入口")
    args = label.split()
    executable = sys.executable if data.key == "python" else shutil.which(args[0])
    if not executable:
        raise HTTPException(400, "未安装对应的运行环境")
    start = time.monotonic()
    with TemporaryDirectory(prefix="devforge-test-", ignore_cleanup_errors=True) as temp:
        snapshot = Path(temp)
        sha = make_snapshot(folder, snapshot)
        local_modules = False
        if data.key in ("npm", "node") and (folder / "node_modules").is_dir() and not linked(folder / "node_modules"):
            # Resolve local packages without running npm install or writing into the original module.
            copy_modules(folder / "node_modules", snapshot / "node_modules")
            local_modules = True
        install_note = ""
        if data.key == "npm" and not local_modules:
            # Cloud checkouts have no node_modules: install into the temporary snapshot only.
            install_args = ["ci" if (snapshot / "package-lock.json").is_file() else "install", "--no-audit", "--no-fund"]
            install_started = time.monotonic()
            install_code, install_output = exec_bounded([executable, *install_args], snapshot, NPM_INSTALL_TIMEOUT, 1_000_000)
            install_seconds = time.monotonic() - install_started
            if install_code:
                output = redact(f"$ npm {' '.join(install_args)}\n{install_output}\n依赖安装失败（退出码 {install_code}），未执行项目测试。")
                return {
                    "id": uuid4().hex, "project": project_id, "created": datetime.now().isoformat(timespec="seconds"),
                    "ok": False, "command": label, "path": data.path, "code": install_code, "sha": sha,
                    "durationMs": round(1000 * (time.monotonic() - start)), "output": output[-18000:],
                }
            install_note = f"> 依赖安装：npm {' '.join(install_args)}（退出码 0，耗时 {install_seconds:.1f}s）\n"
        timeout = NPM_TEST_TIMEOUT if data.key == "npm" else 120
        code, output = exec_bounded([executable, *args[1:]], snapshot, timeout, 1_000_000)
    ok = test_outcome(data.key, code, output)
    if not code and not ok:
        output += "\n进程正常退出，但未找到有效的通过计数，不作为通过凭据。"
    return {
        "id": uuid4().hex, "project": project_id, "created": datetime.now().isoformat(timespec="seconds"),
        "ok": ok, "command": label, "path": data.path, "code": code, "sha": sha,
        "durationMs": round(1000 * (time.monotonic() - start)), "output": redact(install_note + output)[-18000:],
    }


@router.post("/{pid}/run")
def run_project(pid: str, data: RunRequest):
    if not data.trust:
        raise HTTPException(400, "仅能对本人信任的工程手动执行测试")
    root = resolve_project(pid)
    if not TEST_LOCK.acquire(blocking=False):
        raise HTTPException(409, "已有任务在执行，请稍后再试")
    try:
        run = execute_tests(root, data, pid)
        update("runs", lambda runs: [run, *runs][:100])
        return run
    except OSError:
        raise HTTPException(400, "无法准备测试快照，请检查权限、文件锁定和剩余空间")
    finally:
        TEST_LOCK.release()


class RunRecord(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    created: str = Field(max_length=40)
    ok: bool
    command: str = Field(max_length=200)
    path: str = Field("", max_length=500)
    code: int = Field(ge=-1000, le=1000)
    sha: str = Field("", max_length=64)
    durationMs: int = Field(ge=0, le=10_000_000)
    output: str = Field("", max_length=40000)


@router.post("/{pid}/runs")
def record_run(pid: str, data: RunRecord):
    """Persist a test run executed by the local bridge on cloud deployments."""
    if not any(p.get("id") == pid for p in get("projects")):
        raise HTTPException(404, "项目不存在")
    run = {**data.model_dump(), "project": pid, "output": redact(data.output)[-18000:]}
    update("runs", lambda runs: [run, *[r for r in runs if r.get("id") != run["id"]]][:100])
    return run


class LabRequest(BaseModel):
    choice: int = Field(ge=0, le=3)


class LabReport(LabRequest):
    reasoning: str = Field(max_length=3000)
    cause: str = Field(max_length=3000)
    summary: str = Field(max_length=3000)


@router.get("/labs")
def labs():
    return catalog()


def get_case(n):
    if n < 1 or n > len(CASES):
        raise HTTPException(404, "实验不存在")
    return CASES[n - 1]


@router.post("/labs/{n}/run")
def run_lab(n: int, data: LabRequest):
    case = get_case(n)
    checks = run_case(n, data.choice)
    ok = all(row["ok"] for row in checks)
    return {"checks": checks, "ok": ok, "explanation": case.explanation if ok else ""}


@router.post("/labs/{n}/report")
def report(n: int, data: LabReport):
    case = get_case(n)
    original = run_case(n, 0)
    checks = run_case(n, data.choice)
    if not data.choice or not all(row["ok"] for row in checks) or all(row["ok"] for row in original):
        raise HTTPException(400, "回归验证未通过，请重新选择修复方案")
    parts = [data.reasoning.strip(), data.cause.strip(), data.summary.strip()]
    if min(map(len, parts)) < 8 or len(set(parts)) < 3:
        raise HTTPException(400, "请分别记录排查思路、根因、复盘总结，每项至少 8 个字符，不可重复")
    key = f"BUG-{n:03}"
    created = datetime.now().isoformat(timespec="seconds")
    # Text checks are transparent prompts for revision rather than semantic grading.
    terms = [
        ("冲突", "占用", "端口"), ("编码", "解析", "json", "requestbody", "表单"),
        ("映射", "端口", "3307"), ("秒", "过期", "单位"),
        ("上限", "限制", "网关"), ("异常", "回滚", "提交"), ("聚合", "分组", "一对多", "连接"),
        ("竞态", "唯一", "幂等", "并发"), ("缓存", "回填", "时序"), ("n+1", "循环", "逐条", "批量"),
        ("映射", "容器", "监听"), ("去重", "副本", "重复", "幂等"),
        ("内存", "批次", "驻留", "流式", "分批"), ("超时", "重试", "降级"), ("耗尽", "释放", "泄漏", "归还"),
    ][n-1]
    followed = len(parts[0]) >= 18 and bool(re.search("检查|观察|对比|比较|验证|确认|排除|定位|复现|查看|分析", parts[0]))
    explained = len(parts[1]) >= 15 and any(term in parts[1].lower() for term in terms)
    dimensions = [
        ["问题复现", 15, 15, "原始配置触发失败断言"],
        ["排查思路", 20 if followed else 10, 20, "记录具体检查动作和观察结果，至少 18 字"],
        ["根因定位", 25 if explained else 10, 25, "包含相关术语并说明触发机制，至少 15 字"],
        ["解决方案", 20, 20, case.options[data.choice-1]],
        ["回归验证", 15, 15, f"{len(checks)} 项本地断言均通过"],
        ["技术表达", 5 if len(set(parts[2])) >= 15 else 2, 5, "用自己的话概括改进措施与局限，至少 15 个不同字符"],
    ]
    score = sum(row[1] for row in dimensions)
    detail = "\n".join([case.title, "排查 · " + parts[0], "根因 · " + parts[1],
                        "修复 · " + case.options[data.choice-1], "总结 · " + parts[2],
                        "本地模型回归 · " + " / ".join(f"{r['label']} = {r['actual']}" for r in checks)])
    evidence = dict(id=uuid4().hex, taskId=key, skill="Debug 与故障排查", created=created, status="已练习",
                    score=score, detail=detail + "\n得分仅反映本地模型、文字长度和关键词检查。", dimensions=dimensions)
    with transaction() as con:
        put("evidence", [evidence, *get("evidence", con=con)], con=con)
        drafts = get("labs", con=con)
        drafts.pop(key, None)
        put("labs", drafts, con=con)
    return {"id": evidence["id"], "score": score}
