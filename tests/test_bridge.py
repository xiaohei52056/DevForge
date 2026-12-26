"""Checks for the local bridge used by cloud deployments."""
import json
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from backend import bridge, db, projects


@pytest.fixture
def live():
    with TemporaryDirectory(dir=Path(__file__).resolve().parents[2], prefix="forge-bridge-") as temp:
        root = Path(temp)
        (root / "src").mkdir()
        (root / "src" / "Hello.java").write_text("class Hello {}\n", encoding="utf-8")
        (root / "app.properties").write_text("password=private\nname=hello", encoding="utf-8")
        server = bridge.BridgeServer(("127.0.0.1", 0))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield root, f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)


def call(url, method="GET", data=None, headers=None):
    body = None if data is None else json.dumps(data).encode("utf-8")
    request = urllib.request.Request(url, data=body, method=method, headers={
        "Origin": "http://134.175.132.41",
        "X-DevForge-Bridge": "1",
        **({"Content-Type": "application/json"} if body is not None else {}),
        **(headers or {}),
    })
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return response.status, dict(response.headers), json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        raw = error.read()
        return error.code, dict(error.headers), json.loads(raw) if raw else None


def test_bridge_preflight_and_reads(live):
    root, base = live
    opts = urllib.request.Request(base + "/health", method="OPTIONS", headers={
        "Origin": "http://134.175.132.41",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "x-devforge-bridge",
        "Access-Control-Request-Private-Network": "true",
    })
    with urllib.request.urlopen(opts, timeout=10) as response:
        assert response.status == 204
        assert response.headers["Access-Control-Allow-Origin"] == "http://134.175.132.41"
        assert response.headers["Access-Control-Allow-Private-Network"] == "true"

    status, _, health = call(base + "/health")
    assert status == 200 and health["ok"]

    status, _, checked = call(base + "/check", "POST", {"path": f'"{root}"'})
    assert status == 200 and Path(checked["path"]) == root.resolve()

    status, _, tree = call(base + "/tree?root=" + urllib.request.quote(str(root)))
    assert status == 200 and [item["name"] for item in tree["items"]] == ["src", "app.properties"]

    status, _, text = call(base + "/file?root=" + urllib.request.quote(str(root)) + "&path=app.properties")
    assert status == 200 and text["redacted"] and "private" not in text["text"] and "name=hello" in text["text"]

    status, _, blocked = call(base + "/file?root=" + urllib.request.quote(str(root)) + "&path=../outside.txt")
    assert status == 400 and "只能读取" in blocked["detail"] or "只可读取" in blocked["detail"]


def test_bridge_security_checks(live):
    root, base = live
    status, _, _ = call(base + "/health", headers={"Origin": "http://evil.example"})
    assert status == 403
    request = urllib.request.Request(base + "/health", headers={"Origin": "http://134.175.132.41"})
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request, timeout=10)
    assert error.value.code == 403
    status, _, _ = call(base + "/health", headers={"Host": "evil.example"})
    assert status == 403
    status, _, _ = call(base + "/tree?root=" + urllib.request.quote(str(root)), headers={"X-DevForge-Bridge": ""})
    assert status == 403


def test_bridge_git_and_run(live):
    root, base = live
    if shutil.which("git"):
        subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "add", "src/Hello.java"], cwd=root, check=True, capture_output=True)
        subprocess.run(["git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                        "commit", "-m", "fixture baseline"], cwd=root, check=True, capture_output=True)
        status, _, git = call(base + "/git?root=" + urllib.request.quote(str(root)))
        assert status == 200 and "fixture baseline" in git["log"]

    (root / "src" / "test_hello.py").write_text(
        "import unittest\nfrom pathlib import Path\nclass Fixture(unittest.TestCase):\n"
        "    def test_ok(self):\n        Path('bridge-only.txt').write_text('x')\n        self.assertEqual(2 + 2, 4)\n",
        encoding="utf-8",
    )
    status, _, run = call(base + "/run", "POST", {"root": str(root), "path": "src", "key": "python",
                                                  "trust": True, "project": "fixture"})
    assert status == 200 and run["ok"] and run["code"] == 0 and run["project"] == "fixture"
    assert not (root / "src" / "bridge-only.txt").exists()


def test_record_bridge_run(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB", tmp_path / "bridge.sqlite3")
    db.init()
    db.put("projects", [{"id": "fixture", "name": "Fixture", "path": "", "docs": []}])
    with pytest.raises(projects.HTTPException):
        projects.record_run("missing", projects.RunRecord(
            id="r1", created="2026-12-26T12:00:00", ok=True, command="python -m unittest", code=0,
            durationMs=12, output="ok"))
    saved = projects.record_run("fixture", projects.RunRecord(
        id="r1", created="2026-12-26T12:00:00", ok=True, command="python -m unittest", path="src",
        code=0, sha="a" * 64, durationMs=12, output="password=secret\nRan 1 test\nOK"))
    assert saved["project"] == "fixture" and "secret" not in saved["output"]
    assert db.get("runs")[0]["id"] == "r1"