"""HTTP 路由与请求/响应处理。"""

from __future__ import annotations

import json
import sys
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler

from .. import __version__
from . import api, media, sse, state, static
from .state import ApiError, log


class Handler(BaseHTTPRequestHandler):
    server_version = "bagaoji/" + __version__
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------ 基础发送

    def log_message(self, fmt, *args):
        if state.is_verbose():
            sys.stderr.write("[http] " + (fmt % args) + "\n")

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError("Content-Length 非法")
        if length > state.MAX_BODY:
            raise ApiError("请求体过大", 413)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            raise ApiError("请求体不是合法 JSON")
        if not isinstance(data, dict):
            raise ApiError("请求体必须是 JSON 对象")
        return data

    def _parts(self):
        parsed = urllib.parse.urlparse(self.path)
        return parsed.path, urllib.parse.parse_qs(parsed.query)

    # ------------------------------------------------------------ GET

    def do_GET(self):
        path, query = self._parts()
        try:
            if path == "/api/health":
                return self._json(api.health())
            if path == "/api/adapters":
                return self._json(api.adapters())
            if path.startswith("/api/platform-auth/"):
                rest = path[len("/api/platform-auth/"):].strip("/")
                parts = rest.split("/")
                if len(parts) == 3 and parts[1] == "qr":
                    return self._json(api.platform_qr_poll(parts[0], parts[2]))
                if len(parts) == 3 and parts[1] == "browser":
                    return self._json(api.platform_browser_poll(parts[0], parts[2]))
                if len(parts) == 4 and parts[1] == "browser" and parts[3] == "frames":
                    return self._sse_browser(parts[0], parts[2])
                raise ApiError("接口不存在", 404)
            if path == "/api/auth":
                return self._json(api.auth_info())
            if path == "/api/tasks":
                return self._json(api.tasks_list())
            if path.startswith("/api/transcribe/"):
                rest = path[len("/api/transcribe/"):]
                if rest.endswith("/events"):
                    return self._sse_asr(rest[:-len("/events")])
                return self._json(api.asr_task(rest))
            if path.startswith("/api/tasks/"):
                rest = path[len("/api/tasks/"):]
                if rest.endswith("/events"):
                    return self._sse(rest[:-len("/events")])
                return self._json(api.download_task(rest))
            if path.startswith("/api/"):
                raise ApiError("接口不存在", 404)
            return self._serve_static(path)
        except ApiError as e:
            return self._json({"error": e.message}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:                   # noqa: BLE001 - 服务边界
            log("GET %s 失败：%s\n%s" % (path, e, traceback.format_exc()))
            return self._json({"error": str(e)}, 500)

    # ------------------------------------------------------------ POST

    def do_POST(self):
        path, _ = self._parts()
        try:
            data = self._read_json()
            if path == "/api/media/fetch":
                return media.stream_to(self, data)
            if path == "/api/parse":
                return self._json(api.parse_links(data))
            if path == "/api/download":
                return self._json(api.download_create(data))
            if path == "/api/transcribe":
                return self._json(api.transcribe_create(data))
            if path == "/api/summarize":
                return self._json(api.summarize(data))
            if path == "/api/netease/liked":
                return self._json(api.netease_liked(data))
            if path == "/api/platform-auth":
                return self._json(api.platform_auth_snapshot(data))
            if path == "/api/platform-auth/cookie":
                return self._json(api.platform_cookie(data))
            if path == "/api/platform-auth/refresh":
                return self._json(api.platform_refresh(data))
            if path.startswith("/api/platform-auth/"):
                rest = path[len("/api/platform-auth/"):].strip("/")
                parts = rest.split("/")
                if len(parts) == 2 and parts[1] == "verify":
                    return self._json(api.platform_verify(parts[0], data))
                if len(parts) == 2 and parts[1] == "logout":
                    return self._json(api.platform_logout(parts[0]))
                if len(parts) == 3 and parts[1:] == ["qr", "start"]:
                    return self._json(api.platform_qr_start(parts[0], data))
                if len(parts) == 3 and parts[1:] == ["browser", "start"]:
                    return self._json(api.platform_browser_start(parts[0], data))
                if len(parts) == 4 and parts[1] == "browser" and parts[3] == "input":
                    return self._json(api.platform_browser_input(parts[0], parts[2], data))
            raise ApiError("接口不存在", 404)
        except ApiError as e:
            return self._json({"error": e.message}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:                   # noqa: BLE001 - 服务边界
            log("POST %s 失败：%s\n%s" % (path, e, traceback.format_exc()))
            return self._json({"error": str(e)}, 500)

    def do_DELETE(self):
        path, _ = self._parts()
        try:
            if path.startswith("/api/platform-auth/"):
                rest = path[len("/api/platform-auth/"):].strip("/")
                parts = rest.split("/")
                if len(parts) == 3 and parts[1] == "browser":
                    return self._json(api.platform_browser_cancel(parts[0], parts[2]))
            if path.startswith("/api/tasks/"):
                return self._json(api.delete_task(path[len("/api/tasks/"):]))
            raise ApiError("接口不存在", 404)
        except ApiError as e:
            return self._json({"error": e.message}, e.status)
        except Exception as e:                   # noqa: BLE001 - 服务边界
            return self._json({"error": str(e)}, 500)

    # ------------------------------------------------------------ SSE

    def _sse(self, task_id):
        task = state.TASKS.get(task_id)
        if not task:
            raise ApiError("任务不存在", 404)
        return sse.stream_task(self, task, state.LOCK)

    def _sse_asr(self, task_id):
        task = state.ASR_TASKS.get(task_id)
        if not task:
            raise ApiError("转写任务不存在", 404)
        return sse.stream_task(self, task, task["lock"])

    def _sse_browser(self, platform, session_id):
        frames = api.platform_browser_frames(platform, session_id)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            for frame in frames:
                if frame is None:
                    self.wfile.write(b": ping\n\n")
                else:
                    payload = json.dumps(frame, ensure_ascii=False).encode("utf-8")
                    self.wfile.write(b"data: " + payload + b"\n\n")
                self.wfile.flush()
            self.wfile.write(b"event: end\ndata: {}\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    # ------------------------------------------------------------ 静态

    def _serve_static(self, path):
        body, ctype, cache = static.static_response(state.resolve_dist(), path)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if cache:
            self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)
