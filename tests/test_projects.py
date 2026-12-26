"""Offline integration checks for project tooling and built-in exercises."""
from pathlib import Path
import subprocess
import shutil
from tempfile import TemporaryDirectory

import pytest
from fastapi import HTTPException

from backend import db, projects
from backend.experiments import CASES, run_case


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB", tmp_path / "tools.sqlite3")
    db.init()
    # Avoid selecting the app's own tree or an OS-managed AppData path as an imported project.
    with TemporaryDirectory(dir=Path(__file__).resolve().parents[2], prefix="forge-fixture-") as temp:
        root = Path(temp)
        db.put("projects", [{"id": "fixture", "path": str(root)}])
        (root / "src").mkdir()
        (root / "src" / "Hello.java").write_text("class Hello {}\n", encoding="utf-8")
        yield root


def test_source_tree(project):
    for name in ("logs", "EasyExam-backups", "EasyExam-deliverables", "database", ".git", "node_modules"):
        (project / name).mkdir()
    for name in (".env", "credentials.json", "id_rsa", "password.txt", "secret.yml"):
        (project / name).write_text("never show")
    (project / "app.properties").write_text("password=private\nname=hello")
    tree = projects.tree("fixture")
    assert [f["name"] for f in tree["items"]] == ["src", "app.properties"]
    text = projects.read_file("fixture", "app.properties")
    assert text["redacted"] and "private" not in text["text"] and "name=hello" in text["text"]
    for path in ("../secret.yml", "/tmp/read.txt", r"..\read.txt", "src/../app.properties", ".env", "logs/file.txt", "app.properties:hello.txt"):
        with pytest.raises(HTTPException):
            projects.read_file("fixture", path)


def test_git_preview(project):
    def git(*args):
        subprocess.run(["git", *args], cwd=project, env=projects.restricted_env(), check=True, capture_output=True)

    git("init")
    git("add", "src/Hello.java")
    git("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid", "commit", "-m", "fixture baseline")
    (project / "src" / "Hello.java").write_text("class Better {}\nString password = \"private\";\n")
    preview = projects.git_preview("fixture")
    assert "fixture baseline" in preview["log"]
    assert "Hello.java" in preview["status"]
    assert "Better" in preview["diff"]
    assert "private" not in preview["diff"]
    git("config", "filter.example.clean", "not-a-command")
    with pytest.raises(HTTPException):
        projects.git_preview("fixture")


def test_snapshot_execution(project):
    folder = project / 'src'
    test_file = folder / 'test_hello.py'
    test_file.write_text(
        "import unittest\nfrom pathlib import Path\n"
        "class Fixture(unittest.TestCase):\n"
        "    def test_ok(self):\n"
        "        Path('only-in-snapshot.txt').write_text('fixture')\n"
        "        self.assertEqual(2 + 2, 4)\n"
    )
    with pytest.raises(HTTPException):
        projects.run_project("fixture", projects.RunRequest(key="python", path="src"))
    with pytest.raises(HTTPException):
        projects.run_project("fixture", projects.RunRequest(key="invalid", path="src", trust=True))
    req = projects.RunRequest(key="python", path="src", trust=True)
    run = projects.run_project("fixture", req)
    assert run["ok"] and run["code"] == 0
    assert len(run["sha"]) == 64
    assert not (folder / "only-in-snapshot.txt").exists()
    assert db.get("runs")[0]["id"] == run["id"]
    test_file.write_text("import unittest\n")
    assert not projects.run_project("fixture", req)["ok"]


@pytest.mark.skipif(not shutil.which("npm") or not shutil.which("node"), reason="requires Node and npm")
def test_node_commands(project):
    (project / "package.json").write_text('{"scripts":{"test":"node --test"}}')
    (project / "math.test.cjs").write_text("require('node:test')('sample', () => require('node:assert').equal(2+2,4));")
    for key in ("node", "npm"):
        result = projects.run_project("fixture", projects.RunRequest(key=key, trust=True))
        assert result["ok"], result["output"]


def test_skipped_tests_do_not_count():
    assert not projects.test_outcome("python", 0, "Ran 1 test in 0.1s\nOK (skipped=1)")
    assert not projects.test_outcome("maven", 0, "Tests run: 4, Failures: 0, Errors: 0, Skipped: 4\nBUILD SUCCESS")
    assert projects.test_outcome("maven", 0, "Tests run: 4, Failures: 0, Errors: 0, Skipped: 3\nBUILD SUCCESS")


@pytest.mark.parametrize("n", range(1, len(CASES) + 1))
def test_fault_models(n):
    assert not all(row["ok"] for row in run_case(n, 0))
    assert sum(all(row["ok"] for row in run_case(n, k)) for k in range(1,4)) == 1


def test_lab_report(project):
    data = dict(choice=1, reasoning="先检查更新事务和写入的先后顺序，再通过失败日志排除其他原因。",
                cause="捕获异常以后方法正常退出导致事务提交。", summary="应当将异常抛给外层事务管理器并增加错误回滚回归用例。")
    with pytest.raises(HTTPException):
        projects.report(6, projects.LabReport(**{**data, "choice": 2}))
    result = projects.report(6, projects.LabReport(**data))
    evidence = db.get("evidence")
    assert len(evidence) == 1 and result["id"] == evidence[0]["id"]
    assert len(evidence[0]["dimensions"]) == 6 and result["score"] == 100
    assert evidence[0]["status"] == "已练习"
