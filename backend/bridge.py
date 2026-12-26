"""Local companion bridge for cloud-deployed DevForge.

The public cloud backend runs on Linux and cannot read the user's Windows disk.
This small HTTP server runs on the user's own computer, listens on 127.0.0.1
only, and accepts requests exclusively from the DevForge web page origin plus
the local desktop origins. It reuses the same read-only project safety checks
as the desktop app (path validation, redaction, snapshot test runs).

Start it with:  .venv\\Scripts\\python.exe -m backend.bridge
"""
from __future__ import annotations

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from pydantic import ValidationError

from . import projects
from .projects import HTTPException, RunRequest

PORT = int(os.getenv("DEVFORGE_BRIDGE_PORT", "8791"))
DEFAULT_ORIGINS = {
    "http://134.175.132.41",
    "http://127.0.0.1:8790",
    "http://localhost:8790",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
}
ORIGINS = DEFAULT_ORIGINS | {
    item.strip().rstrip("/")
    for item in os.getenv("DEVFORGE_BRIDGE_ORIGINS", "").split(",")
    if item.strip()
}
MAX_BODY = 1024 * 1024


class BridgeServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, allowed_origins=None):
        super().__init__(address, BridgeHandler)
        self.allowed_origins = set(ORIGINS if allowed_origins is None else allowed_origins)


class BridgeHandler(BaseHTTPRequestHandler):
    server_version = "DevForgeBridge/1.0"

    def log_message(self, fmt, *args):
        sys.stderr.write("[bridge %s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    # ---- plumbing -------------------------------------------------------
    def _send(self, status: int, payload: dict, origin: str | None = None):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _prepare(self):
        """Reject DNS rebinding and unknown web origins. Returns (ok, origin)."""
        port = self.server.server_port
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}:
            self._send(403, {"detail": "仅允许通过本机地址访问桥接"})
            return False, None
        origin = self.headers.get("Origin")
        if origin is not None:
            origin = origin.strip().rstrip("/")
            if origin not in self.server.allowed_origins:
                self._send(403, {"detail": "仅允许 DevForge 页面访问本机桥接"})
                return False, None
        return True, origin

    def _has_marker(self, origin):
        if self.headers.get("X-DevForge-Bridge") == "1":
            return True
        self._send(403, {"detail": "缺少本机桥接标识"}, origin)
        return False

    @staticmethod
    def _q(query, key):
        return (query.get(key) or [""])[0]

    def _root(self, query):
        raw = self._q(query, "root")
        if not raw.strip():
            raise HTTPException(400, "缺少工程目录")
        return projects.project_root(raw)

    # ---- HTTP verbs -----------------------------------------------------
    def do_OPTIONS(self):
        ok, origin = self._prepare()
        if not ok:
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-DevForge-Bridge")
        self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        ok, origin = self._prepare()
        if not ok or not self._has_marker(origin):
            return
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query, keep_blank_values=True)
        try:
            if parsed.path == "/health":
                self._send(200, {"ok": True, "service": "DevForge Bridge", "version": "1.0.0", "os": os.name}, origin)
            elif parsed.path == "/tree":
                self._send(200, projects.tree_info(self._root(query), self._q(query, "path")), origin)
                return
            elif parsed.path == "/file":
                part = int(self._q(query, "part") or 0)
                self._send(200, projects.read_source(self._root(query), self._q(query, "path"), part), origin)
            elif parsed.path == "/git":
                self._send(200, projects.git_info(self._root(query)), origin)
            else:
                self._send(404, {"detail": "本机桥接接口不存在"}, origin)
        except HTTPException as exc:
            self._send(exc.status_code, {"detail": exc.detail}, origin)
        except (ValueError, TypeError):
            self._send(400, {"detail": "请求参数不正确"}, origin)
        except Exception:
            self._send(500, {"detail": "本机桥接处理失败，请查看桥接窗口日志"}, origin)

    def do_POST(self):
        ok, origin = self._prepare()
        if not ok or not self._has_marker(origin):
            return
        if not (self.headers.get("Content-Type") or "").lower().startswith("application/json"):
            self._send(415, {"detail": "需要 JSON 数据"}, origin)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length > MAX_BODY:
            self._send(413, {"detail": "请求数据过大"}, origin)
            return
        if length <= 0:
            self._send(400, {"detail": "请求数据为空"}, origin)
            return
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"detail": "JSON 数据格式不正确"}, origin)
            return
        if not isinstance(data, dict):
            self._send(400, {"detail": "JSON 数据格式不正确"}, origin)
            return
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/check":
                raw = data.get("path")
                if not isinstance(raw, str) or not raw.strip():
                    raise HTTPException(400, "请输入本机工程的绝对路径")
                root = projects.project_root(raw)
                projects.entries(root)
                self._send(200, {"path": str(root)}, origin)
            elif parsed.path == "/run":
                root_raw = data.get("root")
                if not isinstance(root_raw, str) or not root_raw.strip():
                    raise HTTPException(400, "缺少工程目录")
                if data.get("trust") is not True:
                    raise HTTPException(400, "仅能对本人信任的工程手动执行测试")
                root = projects.project_root(root_raw)
                try:
                    req = RunRequest(key=str(data.get("key") or ""), path=str(data.get("path") or ""), trust=True)
                except ValidationError:
                    raise HTTPException(400, "测试入口参数不正确")
                if not projects.TEST_LOCK.acquire(blocking=False):
                    raise HTTPException(409, "已有任务在执行，请稍后再试")
                try:
                    run = projects.execute_tests(root, req, str(data.get("project") or "")[:64])
                except OSError:
                    raise HTTPException(400, "无法准备测试快照，请检查权限、文件锁定和剩余空间")
                finally:
                    projects.TEST_LOCK.release()
                self._send(200, run, origin)
            else:
                self._send(404, {"detail": "本机桥接接口不存在"}, origin)
        except HTTPException as exc:
            self._send(exc.status_code, {"detail": exc.detail}, origin)
        except Exception:
            self._send(500, {"detail": "本机桥接处理失败，请查看桥接窗口日志"}, origin)


def run(port: int | None = None):
    port = PORT if port is None else port
    try:
        server = BridgeServer(("127.0.0.1", port))
    except OSError:
        print(f"无法启动本机桥接：端口 {port} 已被占用，或本机桥接已经在运行。")
        raise SystemExit(1)
    print(f"DevForge 本机桥接已启动：http://127.0.0.1:{port}")
    print("请保持此窗口打开；关闭窗口或按 Ctrl+C 停止。")
    print("仅接受来自 DevForge 页面与本机桌面版的请求：" + "、".join(sorted(ORIGINS)))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n本机桥接已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()