#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨平台受控网页登录：用本机 Edge / Chrome 的独立临时窗口完成登录。

macOS 仍优先使用 WKWebView 原生小工具；Windows（以及装有 Chromium 内核浏览器的
桌面环境）通过 Chrome DevTools Protocol 驱动一个使用临时用户目录的独立窗口：
- 不复用用户日常浏览器资料，关闭后临时目录会删除；
- 只读取 CDP 返回的目标站点 Cookie，用于拼装登录会话，不写入日志；
- 检测到登录 Cookie 或用户关闭窗口即结束进程。
"""

from __future__ import annotations

import base64
import glob
import http.client
import json
import os
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from pathlib import Path

__all__ = [
    "browser_available",
    "find_browser",
    "headless_available",
    "find_headless_browser",
    "CdpWebLogin",
    "HeadlessWebLogin",
    "CdpLoginError",
]

#: 内嵌登录窗口视口尺寸（前端画布按同一比例缩放）
EMBED_WIDTH = 480
EMBED_HEIGHT = 740
#: 无头浏览器默认 UA 带 HeadlessChrome，统一伪装成普通桌面 Chrome
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1"
)


class CdpLoginError(Exception):
    """网页登录窗口相关错误。"""


_WIN_RELATIVE = (
    ("PROGRAMFILES(X86)", r"Microsoft\Edge\Application\msedge.exe"),
    ("PROGRAMFILES", r"Microsoft\Edge\Application\msedge.exe"),
    ("LOCALAPPDATA", r"Microsoft\Edge\Application\msedge.exe"),
    ("PROGRAMFILES", r"Google\Chrome\Application\chrome.exe"),
    ("PROGRAMFILES(X86)", r"Google\Chrome\Application\chrome.exe"),
    ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe"),
)

_UNIX_NAMES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "microsoft-edge",
    "msedge",
    "chrome",
)


def find_browser():
    """返回可用于受控登录的 Chromium 内核浏览器路径。"""
    override = os.environ.get("BAGAOJI_LOGIN_BROWSER", "").strip()
    if override:
        return override if os.path.isfile(override) else None
    if sys.platform == "win32":
        for env_name, relative in _WIN_RELATIVE:
            root = os.environ.get(env_name)
            if not root:
                continue
            candidate = Path(root) / relative
            if candidate.is_file():
                return str(candidate)
        for name in ("msedge", "msedge.exe", "chrome", "chrome.exe"):
            found = shutil.which(name)
            if found:
                return found
        return None
    for name in _UNIX_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def browser_available():
    return bool(find_browser())


def find_headless_browser():
    """返回可用于「网页内嵌受控登录窗」的无头 Chromium 路径。"""
    override = os.environ.get("BAGAOJI_HEADLESS_BROWSER", "").strip()
    if override:
        return override if os.path.isfile(override) else None
    if sys.platform != "linux":
        return None
    candidates = [
        "/opt/bagaoji-chrome/chrome-headless-shell",
        shutil.which("chrome-headless-shell") or "",
        shutil.which("chromium") or "",
        shutil.which("chromium-browser") or "",
    ]
    candidates += sorted(
        glob.glob(
            "/root/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"
        ),
        reverse=True,
    )
    for candidate in candidates:
        if candidate and os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    return None


def headless_available():
    return bool(find_headless_browser())


def _launch_args(browser, url, profile_dir):
    args = [
        browser,
        "--user-data-dir=%s" % profile_dir,
        "--remote-debugging-port=0",
        "--remote-allow-origins=*",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--disable-extensions",
        "--disable-popup-blocking",
        "--disable-background-networking",
    ]
    extra = shlex.split(os.environ.get("BAGAOJI_LOGIN_EXTRA_ARGS", "") or "")
    args.extend(extra)
    if os.environ.get("BAGAOJI_LOGIN_NO_APP") == "1":
        # 无头/测试环境：直接把登录页作为普通目标打开
        args.append(url)
    else:
        args.append("--app=%s" % url)
        args.append("--window-size=520,760")
    return args


class _WebSocket:
    """极简 RFC6455 客户端，只为本地 CDP 通信服务。"""

    def __init__(self, host, port, path, timeout=5.0):
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._buf = b""
        self._fragments = []
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        request = (
            "GET %s HTTP/1.1\r\n"
            "Host: %s:%d\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
            % (path, host, port, key)
        )
        self._sock.sendall(request.encode("ascii"))
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise CdpLoginError("浏览器调试通道连接被拒绝")
            head += chunk
            if len(head) > 65536:
                raise CdpLoginError("浏览器调试通道握手异常")
        header, rest = head.split(b"\r\n\r\n", 1)
        self._buf = rest
        first_line = header.split(b"\r\n", 1)[0].decode("latin1")
        if " 101 " not in first_line:
            raise CdpLoginError("浏览器调试通道握手失败：%s" % first_line)

    def _read_into_buffer(self, timeout):
        self._sock.settimeout(max(0.05, timeout))
        try:
            chunk = self._sock.recv(65536)
        except socket.timeout:
            return False
        if not chunk:
            raise ConnectionError("websocket closed")
        self._buf += chunk
        return True

    def _need(self, count, deadline):
        while len(self._buf) < count:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout()
            if not self._read_into_buffer(remaining):
                raise socket.timeout()
        data, self._buf = self._buf[:count], self._buf[count:]
        return data

    def send_text(self, text):
        payload = text.encode("utf-8")
        frame = bytearray([0x81])
        length = len(payload)
        if length < 126:
            frame.append(0x80 | length)
        elif length < 65536:
            frame.append(0x80 | 126)
            frame += struct.pack("!H", length)
        else:
            frame.append(0x80 | 127)
            frame += struct.pack("!Q", length)
        mask = os.urandom(4)
        frame += mask
        frame += bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        self._sock.sendall(bytes(frame))

    def _send_control(self, opcode, payload):
        mask = os.urandom(4)
        masked = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        self._sock.sendall(bytes([0x80 | opcode, 0x80 | len(payload)]) + mask + masked)

    def _peek_frame(self):
        """尝试从缓冲区解析一条完整帧；数据不完整时保持缓冲区原样返回 None。"""
        buf = self._buf
        if len(buf) < 2:
            return None
        fin = bool(buf[0] & 0x80)
        opcode = buf[0] & 0x0F
        masked = bool(buf[1] & 0x80)
        length = buf[1] & 0x7F
        offset = 2
        if length == 126:
            if len(buf) < offset + 2:
                return None
            length = struct.unpack("!H", buf[offset:offset + 2])[0]
            offset += 2
        elif length == 127:
            if len(buf) < offset + 8:
                return None
            length = struct.unpack("!Q", buf[offset:offset + 8])[0]
            offset += 8
        mask = None
        if masked:
            if len(buf) < offset + 4:
                return None
            mask = buf[offset:offset + 4]
            offset += 4
        if len(buf) < offset + length:
            return None
        payload = buf[offset:offset + length]
        self._buf = buf[offset + length:]
        if mask:
            payload = bytes(byte ^ mask[i % 4] for i, byte in enumerate(payload))
        return fin, opcode, payload

    def recv_text(self, timeout):
        """读取一条文本消息；超时返回 None，未收完的半条消息留在缓冲区。"""
        deadline = time.monotonic() + max(0.05, timeout)
        while True:
            frame = self._peek_frame()
            if frame is None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                if not self._read_into_buffer(remaining):
                    return None
                continue
            fin, opcode, payload = frame
            if opcode == 0x9:
                self._send_control(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            if opcode == 0x8:
                raise ConnectionError("websocket closed")
            if opcode in (0x1, 0x0):
                self._fragments.append(payload)
                if fin:
                    data = b"".join(self._fragments)
                    self._fragments = []
                    return data.decode("utf-8", "replace")

    def close(self):
        try:
            self._sock.close()
        except OSError:
            pass


class CdpWebLogin:
    """通过 CDP 驱动一个独立临时浏览器窗口完成登录。"""

    def __init__(self, url, cookie_name, timeout=300):
        parsed = urllib.parse.urlparse(str(url))
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise CdpLoginError("invalid_login_url")
        self.url = str(url)
        self.host = parsed.hostname.lower()
        self.cookie_name = str(cookie_name)
        self.timeout = max(5, int(timeout))
        self.browser = find_browser()
        self.profile_dir = None
        self._process = None
        self._ws = None
        self._next_id = 0
        self._cancelled = False

    # ------------------------------------------------------------ 生命周期

    def start(self):
        if not self.browser:
            raise CdpLoginError(
                "未找到可用的 Microsoft Edge 或 Chrome 浏览器，"
                "请安装 Edge/Chrome 后重试，或改用扫码登录 / 导入 Cookie"
            )
        self.profile_dir = tempfile.mkdtemp(prefix="bagaoji-weblogin-")
        args = _launch_args(self.browser, self.url, self.profile_dir)
        try:
            self._process = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as e:
            self._cleanup_profile()
            raise CdpLoginError("无法打开网页登录窗口：%s" % e)

    def _publish_frame(self, data):
        with self._frame_cond:
            self._frame_seq += 1
            self._frame = {
                "image": data,
                "seq": self._frame_seq,
                "width": EMBED_WIDTH,
                "height": EMBED_HEIGHT,
            }
            self._frame_cond.notify_all()

    def wait(self):
        if self._cancelled:
            raise CdpLoginError("cancelled")
        if self._process is None:
            raise CdpLoginError("网页登录窗口尚未启动")
        deadline = time.monotonic() + self.timeout
        try:
            port = self._wait_debug_port(deadline)
            target = self._wait_page_target(port, deadline)
            self._connect(target["webSocketDebuggerUrl"])
            self._call("Network.enable", timeout=3.0)
            while True:
                if self._cancelled:
                    raise CdpLoginError("cancelled")
                if self._process.poll() is not None:
                    raise CdpLoginError("window_closed")
                if time.monotonic() >= deadline:
                    raise CdpLoginError("登录窗口等待超时，请重新打开")
                try:
                    cookies = self._call("Network.getAllCookies", timeout=2.0).get("cookies") or []
                except (socket.timeout, TimeoutError, ConnectionError):
                    self._sleep_check(0.2)
                    continue
                applicable = self._applicable(cookies)
                if any(item.get("name") == self.cookie_name for item in applicable):
                    return applicable
                self._sleep_check(0.5)
        finally:
            self._shutdown()

    def cancel(self):
        self._cancelled = True
        self._shutdown()

    def _sleep_check(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self._cancelled or (self._process and self._process.poll() is not None):
                return
            time.sleep(0.05)

    def _shutdown(self):
        if self._ws is not None:
            self._ws.close()
            self._ws = None
        process = self._process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=2)
            except Exception:  # noqa: BLE001 - 尽力关闭受控窗口
                try:
                    process.kill()
                    process.wait(timeout=2)
                except Exception:  # noqa: BLE001
                    pass
        self._process = None
        self._cleanup_profile()

    def _cleanup_profile(self):
        directory = self.profile_dir
        self.profile_dir = None
        if not directory:
            return
        for _ in range(3):
            shutil.rmtree(directory, ignore_errors=True)
            if not os.path.exists(directory):
                return
            time.sleep(0.2)

    # ------------------------------------------------------------ 调试端口

    def _wait_debug_port(self, deadline):
        port_file = Path(self.profile_dir) / "DevToolsActivePort"
        while time.monotonic() < deadline:
            if self._cancelled:
                raise CdpLoginError("cancelled")
            if self._process.poll() is not None:
                raise CdpLoginError("window_closed")
            if port_file.is_file():
                try:
                    lines = port_file.read_text(encoding="utf-8").splitlines()
                    if lines and lines[0].strip().isdigit():
                        return int(lines[0].strip())
                except OSError:
                    pass
            time.sleep(0.1)
        raise CdpLoginError("登录窗口等待超时，请重新打开")

    def _wait_page_target(self, port, deadline):
        while time.monotonic() < deadline:
            if self._cancelled:
                raise CdpLoginError("cancelled")
            if self._process.poll() is not None:
                raise CdpLoginError("window_closed")
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                conn.request("GET", "/json/list")
                resp = conn.getresponse()
                raw = resp.read()
                conn.close()
                targets = json.loads(raw.decode("utf-8", "replace"))
            except Exception:  # noqa: BLE001 - 调试端口可能尚未就绪
                targets = []
            for item in targets or []:
                if item.get("type") == "page" and item.get("webSocketDebuggerUrl"):
                    return item
            time.sleep(0.15)
        raise CdpLoginError("登录窗口等待超时，请重新打开")

    def _connect(self, ws_url):
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query
        self._ws = _WebSocket(host, port, path)

    def _call(self, method, params=None, timeout=5.0):
        self._next_id += 1
        message_id = self._next_id
        payload = {"id": message_id, "method": method}
        if params:
            payload["params"] = params
        self._ws.send_text(json.dumps(payload))
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout()
            text = self._ws.recv_text(remaining)
            if text is None:
                raise socket.timeout()
            try:
                message = json.loads(text)
            except ValueError:
                continue
            if message.get("id") != message_id:
                continue
            if "error" in message:
                raise CdpLoginError(
                    "浏览器调试接口返回错误：%s"
                    % ((message.get("error") or {}).get("message") or "unknown")
                )
            return message.get("result") or {}

    def _applicable(self, cookies):
        out = []
        for item in cookies or []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name") or "").strip()
            value = str(item.get("value") or "")
            domain = str(item.get("domain") or "").strip().lower().lstrip(".")
            if not name or not value or not domain:
                continue
            if self.host != domain and not self.host.endswith("." + domain):
                continue
            out.append({
                "name": name,
                "value": value,
                "domain": str(item.get("domain") or ""),
                "path": str(item.get("path") or "/"),
                "secure": bool(item.get("secure")),
            })
        return out


class HeadlessWebLogin(CdpWebLogin):
    """服务端无头 Chromium：把登录页面以画面流+输入转发的方式嵌进浏览器。

    适用于后端部署在无桌面的远程服务器：登录窗口不再弹在服务端，而是由前端
    在一个内嵌画布里展示并转发点击/键盘操作；登录成功后同样只取目标站点 Cookie。
    """

    def __init__(self, url, cookie_name, timeout=300, embed=None):
        parsed = urllib.parse.urlparse(str(url))
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise CdpLoginError("invalid_login_url")
        embed = embed if isinstance(embed, dict) else {}
        navigate_url = str(embed.get("url") or url)
        target = urllib.parse.urlparse(navigate_url)
        if target.scheme.lower() != "https" or not target.hostname:
            raise CdpLoginError("invalid_login_url")
        self.url = str(url)
        self.navigate_url = navigate_url
        self.mobile = bool(embed.get("mobile"))
        self.host = parsed.hostname.lower()
        self.cookie_name = str(cookie_name)
        self.timeout = max(5, int(timeout))
        self.browser = find_headless_browser()
        self.profile_dir = None
        self._process = None
        self._ws = None
        self._next_id = 0
        self._cancelled = False
        self._send_lock = threading.Lock()
        self._frame_cond = threading.Condition()
        self._frame = None
        self._frame_seq = 0
        self._closed = False

    def start(self):
        if not self.browser:
            raise CdpLoginError("未找到可用的无头浏览器组件")
        self.profile_dir = tempfile.mkdtemp(prefix="bagaoji-weblogin-")
        args = [
            self.browser,
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--disable-extensions",
            "--disable-sync",
            "--no-first-run",
            "--no-default-browser-check",
            "--remote-debugging-port=0",
            "--remote-allow-origins=*",
            "--user-data-dir=%s" % self.profile_dir,
            "--window-size=%d,%d" % (EMBED_WIDTH, EMBED_HEIGHT),
            "about:blank",
        ]
        extra = shlex.split(os.environ.get("BAGAOJI_HEADLESS_EXTRA_ARGS", "") or "")
        args[1:1] = extra
        try:
            self._process = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as e:
            self._cleanup_profile()
            raise CdpLoginError("无法启动内嵌浏览器：%s" % e)

    def _send(self, method, params=None):
        self._next_id += 1
        message_id = self._next_id
        payload = {"id": message_id, "method": method}
        if params:
            payload["params"] = params
        if self._ws is None:
            raise CdpLoginError("登录窗口尚未就绪")
        with self._send_lock:
            self._ws.send_text(json.dumps(payload))
        return message_id

    def wait(self):
        if self._cancelled:
            raise CdpLoginError("cancelled")
        if self._process is None:
            raise CdpLoginError("网页登录窗口尚未启动")
        deadline = time.monotonic() + self.timeout
        inflight = None
        poll_at = 0.0
        next_poll = 0.0
        shot_inflight = None
        shot_at = 0.0
        next_shot = 0.0
        last_frame_data = None
        last_frame_at = time.monotonic()
        try:
            port = self._wait_debug_port(deadline)
            target = self._wait_page_target(port, deadline)
            self._connect(target["webSocketDebuggerUrl"])
            self._call("Network.enable", timeout=3.0)
            self._call("Page.enable", timeout=3.0)
            ua = MOBILE_UA if self.mobile else DESKTOP_UA
            self._call(
                "Network.setUserAgentOverride",
                {"userAgent": ua, "acceptLanguage": "zh-CN,zh;q=0.9,en;q=0.8"},
                timeout=3.0,
            )
            self._call(
                "Emulation.setDeviceMetricsOverride",
                {
                    "width": EMBED_WIDTH,
                    "height": EMBED_HEIGHT,
                    "deviceScaleFactor": 1,
                    "mobile": self.mobile,
                },
                timeout=3.0,
            )
            if self.mobile:
                self._call(
                    "Emulation.setTouchEmulationEnabled",
                    {"enabled": True, "maxTouchPoints": 1},
                    timeout=3.0,
                )
            self._call("Page.navigate", {"url": self.navigate_url}, timeout=5.0)
            # 先导航再启动画面流，避免导航打断首次截帧；即使失败也有截图兜底
            try:
                self._call(
                    "Page.startScreencast",
                    {
                        "format": "jpeg",
                        "quality": 75,
                        "maxWidth": EMBED_WIDTH,
                        "maxHeight": EMBED_HEIGHT,
                        "everyNthFrame": 1,
                    },
                    timeout=3.0,
                )
            except (socket.timeout, CdpLoginError):
                pass
            while True:
                if self._cancelled:
                    raise CdpLoginError("cancelled")
                if self._process.poll() is not None:
                    raise CdpLoginError("window_closed")
                now = time.monotonic()
                if now >= deadline:
                    raise CdpLoginError("登录窗口等待超时，请重新打开")
                if inflight is not None and now - poll_at > 3.0:
                    inflight = None
                if inflight is None and now >= next_poll:
                    inflight = self._send("Network.getAllCookies")
                    poll_at = now
                    next_poll = now + 0.7
                if shot_inflight is not None and now - shot_at > 3.0:
                    shot_inflight = None
                # 画面流空闲时用截图兜底，保证首屏、点击后和刷新后的画面都能送达
                if (
                    shot_inflight is None
                    and now >= next_shot
                    and now - last_frame_at > 1.0
                ):
                    shot_inflight = self._send(
                        "Page.captureScreenshot",
                        {"format": "jpeg", "quality": 75, "fromSurface": True},
                    )
                    shot_at = now
                    next_shot = now + 0.6
                try:
                    text = self._ws.recv_text(min(0.15, max(0.02, deadline - now)))
                except socket.timeout:
                    continue
                except (ConnectionError, OSError):
                    raise CdpLoginError("window_closed")
                if text is None:
                    continue
                try:
                    message = json.loads(text)
                except ValueError:
                    continue
                method = message.get("method")
                if method == "Page.screencastFrame":
                    params = message.get("params") or {}
                    frame_id = params.get("sessionId")
                    if frame_id is not None:
                        try:
                            self._send("Page.screencastFrameAck", {"sessionId": frame_id})
                        except CdpLoginError:
                            pass
                    data = params.get("data")
                    if data and data != last_frame_data:
                        last_frame_data = data
                        last_frame_at = time.monotonic()
                        self._publish_frame(data)
                    continue
                message_id = message.get("id")
                if shot_inflight is not None and message_id == shot_inflight:
                    shot_inflight = None
                    data = (message.get("result") or {}).get("data")
                    if data and data != last_frame_data:
                        last_frame_data = data
                        last_frame_at = time.monotonic()
                        self._publish_frame(data)
                    continue
                if inflight is not None and message_id == inflight:
                    inflight = None
                    if "result" in message:
                        cookies = (message.get("result") or {}).get("cookies") or []
                        applicable = self._applicable(cookies)
                        if any(item.get("name") == self.cookie_name for item in applicable):
                            return applicable
        finally:
            self._shutdown()

    def dispatch_input(self, event):
        if not isinstance(event, dict):
            raise CdpLoginError("输入事件格式不正确")
        if self._cancelled or self._closed:
            raise CdpLoginError("登录窗口已关闭")
        deadline = time.monotonic() + 8.0
        while self._ws is None:
            if self._cancelled or self._closed:
                raise CdpLoginError("登录窗口已关闭")
            if time.monotonic() >= deadline:
                raise CdpLoginError("登录窗口尚未就绪")
            time.sleep(0.05)
        kind = str(event.get("type") or "")
        try:
            if kind == "click":
                x = round(float(event.get("x") or 0), 1)
                y = round(float(event.get("y") or 0), 1)
                x = max(0.0, min(EMBED_WIDTH - 1.0, x))
                y = max(0.0, min(EMBED_HEIGHT - 1.0, y))
                self._send("Input.dispatchMouseEvent", {
                    "type": "mousePressed", "x": x, "y": y,
                    "button": "left", "clickCount": 1,
                })
                self._send("Input.dispatchMouseEvent", {
                    "type": "mouseReleased", "x": x, "y": y,
                    "button": "left", "clickCount": 1,
                })
                return
            if kind == "move":
                x = max(0.0, min(EMBED_WIDTH - 1.0, float(event.get("x") or 0)))
                y = max(0.0, min(EMBED_HEIGHT - 1.0, float(event.get("y") or 0)))
                self._send("Input.dispatchMouseEvent", {
                    "type": "mouseMoved", "x": round(x, 1), "y": round(y, 1),
                })
                return
            if kind == "wheel":
                x = max(0.0, min(EMBED_WIDTH - 1.0, float(event.get("x") or 0)))
                y = max(0.0, min(EMBED_HEIGHT - 1.0, float(event.get("y") or 0)))
                delta = float(event.get("deltaY") or 0)
                self._send("Input.dispatchMouseEvent", {
                    "type": "mouseWheel", "x": round(x, 1), "y": round(y, 1),
                    "deltaX": 0, "deltaY": max(-2000.0, min(2000.0, delta)),
                })
                return
            if kind == "text":
                text = str(event.get("text") or "")
                if text:
                    self._send("Input.insertText", {"text": text[:2000]})
                return
            if kind == "reload":
                self._send("Page.reload", {"ignoreCache": True})
                return
            if kind == "key":
                key = str(event.get("key") or "")[:32]
                code = str(event.get("code") or "")[:32]
                vk = int(event.get("windowsVirtualKeyCode") or 0)
                base = {
                    "key": key,
                    "code": code,
                    "windowsVirtualKeyCode": vk,
                    "nativeVirtualKeyCode": vk,
                }
                down = {"type": "keyDown"}
                down.update(base)
                if event.get("text"):
                    down["text"] = str(event.get("text"))[:8]
                self._send("Input.dispatchKeyEvent", down)
                up = {"type": "keyUp"}
                up.update(base)
                self._send("Input.dispatchKeyEvent", up)
                return
        except (ConnectionError, OSError, CdpLoginError):
            raise CdpLoginError("登录窗口已关闭")
        raise CdpLoginError("不支持的输入事件")

    def iter_frames(self, keepalive=10.0):
        """逐帧产出最新画面；没有新画面时产出 None 作为保活；窗口关闭后结束。"""
        last_seq = 0
        while True:
            with self._frame_cond:
                if self._frame_seq <= last_seq and not self._closed:
                    self._frame_cond.wait(keepalive)
                frame = self._frame
                seq = self._frame_seq
                closed = self._closed
            if frame is not None and seq > last_seq:
                last_seq = seq
                yield frame
                continue
            if closed:
                return
            yield None

    def _shutdown(self):
        super()._shutdown()
        with self._frame_cond:
            self._closed = True
            self._frame_cond.notify_all()
