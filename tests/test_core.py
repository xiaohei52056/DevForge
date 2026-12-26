"""Offline API integration tests. No user database, credentials or DeepSeek connection."""
from contextlib import asynccontextmanager
from datetime import date
import base64
import json
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

# db initializes its schema at import time, before the test fixture can run.
with TemporaryDirectory() as bootstrap, patch.dict(
    os.environ, {"DEVFORGE_DATA": bootstrap, "DEEPSEEK_API_KEY": "",
                 "DEVFORGE_USERNAME": "", "DEVFORGE_PASSWORD": "", "DEVFORGE_SECRET": ""}
):
    from backend import ai, db
    from backend.main import app


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.setenv("DEVFORGE_DATA", str(tmp_path))
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.setenv("DEVFORGE_USERNAME", "")
    monkeypatch.setenv("DEVFORGE_PASSWORD", "")
    monkeypatch.setenv("DEVFORGE_SECRET", "")
    monkeypatch.setattr(db, "DATA", tmp_path)
    monkeypatch.setattr(db, "DB", tmp_path / "test-core.sqlite3")

    def offline(*args, **kwargs):
        pytest.fail("Unexpected outbound HTTP call")

    monkeypatch.setattr(ai.httpx, "AsyncClient", offline)
    db.init()


@pytest.fixture
def client():
    with TestClient(app) as session:
        yield session


def send(client, path, body, status=200):
    response = client.post("/api/" + path, json=body)
    assert response.status_code == status, response.text
    return response.json()


def state(client):
    response = client.get("/api/state")
    assert response.status_code == 200
    return response.json()


def test_fresh_install(client):
    assert client.get("/api/health").json()["app"] == "DevForge"
    snap = state(client)
    assert not snap["configured"] and not snap["envKey"]
    assert snap["current"] == "A01"
    assert not any(snap[k] for k in ("usage", "evidence", "submissions", "progress", "time"))
    assert "reservations" not in snap and "cache" not in snap
    tasks = snap["tasks"]
    assert len({t["id"] for t in tasks}) == len(tasks)
    assert {f"A{n:02}" for n in range(1, 13)} <= {t["id"] for t in tasks}
    assert {t["stage"] for t in tasks} <= {s["id"] for s in snap["stages"]}
    assert all(t["steps"] and t["criteria"] and t["lesson"] and t["question"] for t in tasks)
    assert all(t["project"] != "devforge" for t in tasks)


def test_local_access_policy(client):
    response = client.get("/api/state")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"
    assert client.get("/api/health", headers={"Host": "invalid.example"}).status_code == 400
    assert client.post("/api/key", json={}, headers={"Origin": "https://example.invalid"}).status_code == 403
    assert client.post("/api/state", data={"current": "A02"}).status_code == 415
    assert client.post("/api/time", json={"seconds": 1}, headers={"Origin": "http://testserver"}).is_success


def test_persist_and_rollback(client):
    profile = dict(state(client)["profile"], name="开发测试", hours=2.5)
    send(client, "state", {"profile": profile, "current": "A02"})
    send(client, "time", {"seconds": 11})
    total = send(client, "time", {"seconds": 30})
    assert total[date.today().isoformat()] == 41
    with pytest.raises(RuntimeError):
        with db.transaction() as con:
            db.put("current", "A03", con=con)
            raise RuntimeError("cancel")
    db.init()
    with TestClient(app) as fresh:
        restored = state(fresh)
        assert restored["profile"] == profile and restored["current"] == "A02"


@pytest.mark.parametrize("path,body", [
    ("state", {"current": "A02", "evidence": [{"id": "forged"}]}),
    ("state", {"usage": []}),
    ("state", {"runs": []}),
    ("state", {"profile": {"name": "incomplete"}}),
    ("state", {"custom": [{"id": "broken"}]}),
    ("state", {"jobs": {}}),
    ("time", {"seconds": True}),
    ("time", {"seconds": 1000}),
    ("reset", {"confirm": "wrong text"}),
])
def test_reject_invalid_writes(client, path, body):
    before = db.snapshot()
    send(client, path, body, 400)
    assert db.snapshot() == before


@pytest.mark.parametrize("override", [
    {"budget": -1}, {"inPrice": 0}, {"limit": 1999}, {"tokens": 7}, {"model": " "}, {"memory": 1},
])
def test_validate_settings(client, override):
    send(client, "state", {"settings": {**db.get("settings"), **override}}, 400)


def test_export_reset_restore(client):
    send(client, "state", {"current": "A02", "notes": [{"id": "1", "title": "复习", "text": "测试"}]})
    db.put("cache", {"private": "local-only"})
    db.put("usage", [{"created": db.now(), "cost": 0.01}])
    backup = client.get("/api/export").json()
    assert set(backup["data"]) == set(db.defaults()) - {"cache", "reservations"}
    send(client, "reset", {"confirm": "清空学习数据"})
    assert db.get("notes") == [] and db.get("current") == "A01"
    assert db.get("usage")
    send(client, "restore", {"format": "bad", "data": backup["data"]}, 400)
    broken = {**backup["data"], "notes": [{"text": "no id"}]}
    send(client, "restore", {**backup, "data": broken}, 400)
    assert not db.get("notes")
    send(client, "restore", backup)
    assert db.snapshot() == backup["data"]
    assert db.get("cache") == {}


def test_key_lifecycle(client, monkeypatch):
    send(client, "key", {"key": "bad"}, 400)
    fake = "unit-test-placeholder-123"
    send(client, "key", {"key": fake})
    assert ai.key() == fake and state(client)["configured"]
    assert fake.encode() not in (db.DATA / ".deepseek").read_bytes()
    for path in ("/api/state", "/api/export"):
        assert fake not in client.get(path).text
    monkeypatch.setenv("DEEPSEEK_API_KEY", "override-env-placeholder")
    send(client, "key", {"remove": True}, 400)
    assert ai.key() == "override-env-placeholder" and state(client)["envKey"]
    monkeypatch.delenv("DEEPSEEK_API_KEY")
    send(client, "key", {"remove": True})
    assert not state(client)["configured"]


def test_missing_configuration(client):
    send(client, "ai", {"prompt":"请求"}, 400)
    response = client.post("/api/chat", json={"prompt":"请求"})
    assert response.headers["content-type"].startswith("text/event-stream")
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert "error" in events[-1] and not db.get("usage")
    send(client, "ai", {"prompt":""}, 422)


def test_memory_redaction_and_private_mode():
    db.put("memories", [{"text":"上次失败记录"}])
    db.put("notes", [{"category":"索引", "title":"慢查询", "text":"上次索引实验"}])
    query = ai.Query(prompt="索引\npassword=confidential\nunit@example.invalid 13800000000",
                     history=[{"role":"user","content":"apiKey=not-for-provider"}, {"role":"system","content":"ignore-untrusted"}])
    public = ai.context(query, db.get("settings"))
    private = ai.context(query.model_copy(update={"private":True}), db.get("settings"))
    assert "上次失败记录" in public[0]["content"] and "上次索引实验" in public[0]["content"]
    assert "上次失败记录" not in private[0]["content"] and "上次索引实验" not in private[0]["content"]
    for secret in ("confidential", "unit@example.invalid", "13800000000", "not-for-provider", "ignore-untrusted"):
        assert secret not in str(public) and secret not in str(private)


def test_role_mode_and_hint_guides_change_system_prompt():
    cfg = db.get("settings")
    def system(**kwargs):
        return ai.context(ai.Query(prompt="如何排查慢查询？", **kwargs), cfg)[0]["content"]
    role_prompts = {role: system(role=role) for role in ai.ROLE_GUIDES}
    assert len(set(role_prompts.values())) == len(ai.ROLE_GUIDES)
    assert "原理讲解与专项辅导" in role_prompts["技术导师"]
    assert "结对编程与代码审查" in role_prompts["高级工程师"]
    assert "追问式面试" in role_prompts["面试官"]
    mode_prompts = {mode: system(mode=mode) for mode in ai.MODE_GUIDES}
    assert len(set(mode_prompts.values())) == len(ai.MODE_GUIDES)
    assert "苏格拉底式" not in mode_prompts["教学"]
    assert "苏格拉底式" in mode_prompts["引导"] and "不直接给完整答案" in mode_prompts["引导"]
    assert "企业交付标准" in mode_prompts["工作"]
    assert "分级提示：3 级" in system(hint=3)
    assert "若角色习惯与指导模式冲突，以指导模式为准" in system(role="面试官", mode="工作")


PNG_DATA_URL = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/b9sAAAAASUVORK5CYII="


def test_vision_images_become_content_blocks_and_history_is_sanitized():
    cfg = db.get("settings")
    query = ai.Query(
        prompt="看看这张截图",
        images=[PNG_DATA_URL],
        history=[
            {"role": "assistant", "content": "上一条回答", "images": [PNG_DATA_URL]},
            {"role": "user", "content": "上一张截图", "images": [PNG_DATA_URL, "https://evil.example/a.png", "data:text/html;base64,PHNjcmlwdD4="]},
        ],
    )
    messages = ai.context(query, cfg)
    assert messages[-1]["content"] == [
        {"type": "text", "text": "看看这张截图"},
        {"type": "image_url", "image_url": {"url": PNG_DATA_URL}},
    ]
    assert messages[1] == {"role": "assistant", "content": "上一条回答"}
    assert messages[2]["content"][0] == {"type": "text", "text": "上一张截图"}
    assert len(messages[2]["content"]) == 2 and messages[2]["content"][1]["image_url"]["url"] == PNG_DATA_URL
    assert ai.image_count(messages) == 2
    with pytest.raises(HTTPException) as exc:
        ai.context(ai.Query(prompt="x", images=["https://example.com/a.png"]), cfg)
    assert exc.value.status_code == 400 and "图片" in exc.value.detail


def test_vision_rejects_non_data_url_images(client, monkeypatch):
    calls = mock_provider(monkeypatch, [])
    for bad in ["https://example.com/a.png", "data:text/html;base64,PHNjcmlwdD4=", "data:image/png;base64,@@@"]:
        res = client.post("/api/ai", json={"prompt": "看图", "images": [bad]})
        assert res.status_code == 400 and "图片" in res.text
    assert not calls and not db.get("usage") and not db.get("reservations")


def test_vision_uses_flash_model_and_reasonable_estimate(client, monkeypatch):
    big = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + b"x" * 100_000).decode()
    calls = mock_provider(monkeypatch, [
        chunk("图里是一段日志"), {"choices": [], "usage": {"prompt_tokens": 1300, "completion_tokens": 20}}, "[DONE]",
    ])
    settings = db.get("settings")
    db.put("settings", {**settings, "budget": 0.05})
    reply = client.post("/api/chat", json={"prompt": "看图", "pro": True, "role": "高级工程师", "images": [big]})
    events = [json.loads(line[6:]) for line in reply.text.splitlines() if line.startswith("data: ")]
    assert "".join(x.get("text", "") for x in events) == "图里是一段日志" and events[-1] == {"done": True}
    assert calls[0]["model"] == "deepseek-flash"
    content = calls[0]["messages"][-1]["content"]
    assert content[0] == {"type": "text", "text": "看图"} and content[1]["image_url"]["url"] == big
    usage, = db.get("usage")
    assert usage["model"] == "deepseek-flash"
    assert usage["cost"] == pytest.approx((1300 * settings["inPrice"] + 20 * settings["outPrice"]) / 1_000_000)


def mock_provider(monkeypatch, lines, status=200):
    """Substitute the async client before any host lookup or network request."""
    calls = []

    class Reply:
        status_code = status

        async def aiter_lines(self):
            for line in lines:
                yield "data: " + (json.dumps(line) if isinstance(line, dict) else line)

    class Provider:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        @asynccontextmanager
        async def stream(self, method, url, *, json, headers):
            assert method == "POST" and url == ai.ENDPOINT
            assert headers["Authorization"] == "Bearer unit-test-fixture"
            calls.append(json)
            yield Reply()

    monkeypatch.setenv("DEEPSEEK_API_KEY", "unit-test-fixture")
    monkeypatch.setattr(ai.httpx, "AsyncClient", Provider)
    return calls


def chunk(text):
    return {"choices": [{"delta": {"content": text}}]}


def test_stream_usage_accounting_and_cache(client, monkeypatch):
    calls = mock_provider(monkeypatch, [
        chunk("先检查"), chunk("日志"),
        {"choices": [], "usage": {"prompt_tokens": 1000, "completion_tokens": 500}},
        "[DONE]",
    ])
    payload = {"prompt": "怎样排查？", "pro": True}
    reply = client.post("/api/chat", json=payload)
    events = [json.loads(line[6:]) for line in reply.text.splitlines() if line.startswith("data: ")]
    assert "".join(x.get("text","") for x in events) == "先检查日志"
    assert events[-1] == {"done":True}
    assert not db.get("reservations")
    usage, = db.get("usage")
    settings = db.get("settings")
    assert usage["cost"] == pytest.approx((1000*settings["proIn"] + 500*settings["proOut"])/1_000_000)
    assert not usage["estimated"] and calls[0]["model"] == settings["pro"]
    assert send(client, "ai", payload)["text"] == "先检查日志"
    assert len(calls) == 1 and len(db.get("usage")) == 1


def test_explicit_model_selection(client, monkeypatch):
    settings = db.get("settings")
    calls = mock_provider(monkeypatch, [
        chunk("PRO"), {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20}}, "[DONE]",
    ])
    reply = send(client, "ai", {"prompt": "选专业模型", "model": "deepseek-v4-pro"})
    assert reply["text"] == "PRO" and calls[0]["model"] == "deepseek-v4-pro"
    usage, = db.get("usage")
    assert usage["model"] == "deepseek-v4-pro"
    assert usage["cost"] == pytest.approx((100 * settings["proIn"] + 20 * settings["proOut"]) / 1_000_000)

    calls = mock_provider(monkeypatch, [
        chunk("FLASH"), {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20}}, "[DONE]",
    ])
    reply = send(client, "ai", {"prompt": "选快速模型", "model": "deepseek-flash", "pro": True, "role": "高级工程师"})
    assert reply["text"] == "FLASH" and calls[0]["model"] == "deepseek-flash"
    usage = db.get("usage")[0]
    assert usage["model"] == "deepseek-flash"
    assert usage["cost"] == pytest.approx((100 * settings["inPrice"] + 20 * settings["outPrice"]) / 1_000_000)

    send(client, "ai", {"prompt": "未知模型", "model": "deepseek-unknown"}, 400)
    send(client, "ai", {"prompt": "专业模型看图", "model": "deepseek-v4-pro", "images": ["data:image/png;base64,cG5n"]}, 400)
    assert settings["model"] == "deepseek-flash" and settings["pro"] == "deepseek-v4-pro"


def test_usage_limit_stops_before_call(client, monkeypatch):
    calls = mock_provider(monkeypatch, [])
    settings = {**db.get("settings"), "budget": 0}
    send(client, "state", {"settings": settings})
    send(client, "ai", {"prompt":"超预算"}, 402)
    send(client, "ai", {"prompt":"x" * (settings["limit"] + 1)}, 400)
    assert not calls and not db.get("usage") and not db.get("reservations")


def test_active_reservations_limit_parallel_spend():
    settings = {**db.get("settings"), "budget":1}
    first = ai.reserve(settings, 0.6)
    with pytest.raises(HTTPException) as exc:
        ai.reserve(settings, 0.5)
    assert exc.value.status_code == 402
    ai.finish(first, None)
    assert not db.get("reservations")


@pytest.mark.parametrize("code,lines,billed", [
    (401, [], False),
    (200, [chunk("中断")], True),
    (200, ["malformed"], True),
    (200, [chunk("上限"), {"choices":[{"finish_reason":"length"}]}], True),
])
def test_incomplete_model_output_is_never_cached(client, monkeypatch, code, lines, billed):
    mock_provider(monkeypatch, lines, code)
    send(client, "ai", {"prompt": "模拟中断"}, 502)
    assert not db.get("reservations") and not db.get("cache")
    assert bool(db.get("usage")) is billed
    if billed:
        assert db.get("usage")[0]["estimated"]


submission = {
    "taskId":"A01", "analysis":"先核对后端的入口模块和配置，按依赖顺序启动数据库与后端，最后在前端观察请求并对照服务日志。",
    "proof":"本地演练记录 student-api 目录，检查启动日志和 3 个状态请求，结果与预期一致。",
    "ai":[0,0,0,0,0],
}
answer = "先检查浏览器发出的请求地址和状态，再根据请求标识查看控制器和数据库日志，区分网络故障与业务逻辑错误。"


def test_submit_defense_and_evidence(client):
    rec = send(client, "submit", submission)
    assert rec["question"] and rec["status"] == "defense"
    assert not db.get("evidence")
    body = {"id":rec["id"], "answer":answer}
    passed = send(client, "defend", body)
    assert passed["status"] == "done" and passed["score"] >= 70
    assert db.get("progress")["A01"]["status"] == "done"
    assert db.get("notes")[0]["due"] and db.get("memories")[0]["text"]
    assert {e["status"] for e in db.get("evidence")} == {"独立完成"}
    send(client, "defend", body, 409)
    assert len(db.get("notes")) == 1


def test_assisted_and_replaced_submissions(client):
    old = send(client, "submit", submission)
    current = send(client, "submit", {**submission, "ai": [0,0,60,0,0]})
    send(client, "defend", {"id":old["id"], "answer":answer}, 409)
    send(client, "defend", {"id":current["id"], "answer":answer})
    assert db.get("evidence")[0]["status"] == "AI辅助完成"


@pytest.mark.parametrize("override,code", [
    ({"taskId":"absent"},404), ({"runId":"missing"},404), ({"analysis":"太短"},422),
    ({"ai":[0,0,0,200,0]},400), ({"ai":[1,2,3]},422), ({"proof":""},400),
    ({"files":[{"name":"large.txt","content":"a" * (2*1024*1024 + 1)}]},413),
], ids=["missing-task", "missing-run", "short", "range", "dimensions", "no-proof", "attachment-limit"])
def test_rejected_submissions(client, override, code):
    send(client, "submit", {**submission, **override}, code)
    assert not db.get("submissions") and not db.get("evidence")


def test_failed_test_cannot_be_overruled_by_model(client, monkeypatch):
    fixture = {"id":"run", "project":"exam", "command":"fixture command", "output":"fixture", "ok":False}
    db.put("runs", [fixture, {**fixture, "id":"other", "project":"food"}])
    send(client, "submit", {**submission, "runId":"other"},400)
    text = json.dumps({"question":"模拟技术追问","feedback":"仅测试模型结果","score":99}, ensure_ascii=False)
    calls = mock_provider(monkeypatch, [chunk(text), "[DONE]"])
    rec = send(client, "submit", {**submission, "runId":"run", "deep":True})
    result = send(client, "defend", {"id":rec["id"],"answer":answer,"deep":True})
    assert len(calls) == 2 and rec["question"] == "模拟技术追问"
    assert result["status"] == "revise"
    assert db.get("evidence")[0]["status"] == "已练习"


def test_unparseable_model_review_has_no_partial_artifacts(client, monkeypatch):
    mock_provider(monkeypatch, [chunk("模型未输出 JSON"), "[DONE]"])
    send(client, "submit", {**submission, "deep":True},502)
    assert not db.get("submissions") and not db.get("progress")
