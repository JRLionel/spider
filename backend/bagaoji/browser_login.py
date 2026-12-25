#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""受控浏览器登录桥接。

登录页在独立、非持久化的受控窗口中打开：
- macOS：Swift/WKWebView 原生小工具；
- Windows 等桌面环境：本机 Edge / Chrome 的临时用户目录窗口（CDP 驱动，见
  ``web_login_cdp.py``）。

用户完成登录后，只读取适用于目标站点的 Cookie 交给本机后端；不会读取用户日常
浏览器的资料，也不会把 Cookie 输出到日志或前端。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import web_login_cdp
from .auth import COOKIE_DIR

__all__ = [
    "BrowserLoginError",
    "BrowserLoginCancelled",
    "NativeWebLogin",
    "cookie_header",
    "native_supported",
    "embedded_supported",
]


class BrowserLoginError(Exception):
    """浏览器登录流程中可直接展示给用户的错误。"""


class BrowserLoginCancelled(BrowserLoginError):
    """用户取消或关闭了登录窗口。"""


def _visible_browser_available():
    """运行后端的那台电脑能否直接弹出可见的受控浏览器窗口。"""
    if sys.platform == "darwin":
        return True
    if sys.platform == "win32":
        return web_login_cdp.browser_available()
    if sys.platform.startswith("linux"):
        return web_login_cdp.browser_available() and bool(
            os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
        )
    return False


def native_supported():
    """是否能在运行后端的那台电脑上拉起可见的受控网页登录窗口。

    macOS 使用 Swift/WKWebView 小工具；Windows（装有 Edge/Chrome）使用独立临时窗口。
    """
    return _visible_browser_available()


def embedded_supported():
    """是否可用服务端无头浏览器 + 前端内嵌画布的方式完成网页登录。

    适用于部署在无桌面的远程服务器上的场景：登录窗口以画面流的形式嵌进
    当前浏览器，点击/键盘操作转发到服务端浏览器，无需在用户电脑上装任何东西。
    """
    if _visible_browser_available():
        return False
    return web_login_cdp.headless_available()


def _source_path():
    return Path(__file__).with_name("native") / "macos_web_login.swift"


def _helper_path():
    if sys.platform != "darwin":
        raise BrowserLoginError("当前平台不使用 macOS 原生登录组件")
    source = _source_path()
    if not source.is_file():
        raise BrowserLoginError("浏览器登录组件缺失")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    destination = Path(COOKIE_DIR) / "bin" / ("web-login-" + digest)
    if destination.is_file() and os.access(str(destination), os.X_OK):
        return destination

    compiler = shutil.which("swiftc")
    if not compiler:
        raise BrowserLoginError("未找到 macOS Swift 编译器，无法启动网页登录窗口")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(
        destination.name + ".tmp.%s" % os.getpid()
    )
    command = [
        compiler,
        "-O",
        "-framework",
        "AppKit",
        "-framework",
        "WebKit",
        "-parse-as-library",
        str(source),
        "-o",
        str(temporary),
    ]
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=120,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            if len(detail) > 300:
                detail = detail[-300:]
            raise BrowserLoginError(
                "无法启动网页登录组件" + ("：%s" % detail if detail else "")
            )
        os.chmod(str(temporary), 0o700)
        os.replace(str(temporary), str(destination))
    except BrowserLoginError:
        raise
    except Exception as e:  # noqa: BLE001 - 子进程编译边界
        raise BrowserLoginError("无法启动网页登录组件：%s" % e)
    finally:
        try:
            temporary.unlink()
        except OSError:
            pass
    return destination


def cookie_header(cookies, host):
    """把 WebKit 返回的 Cookie 列表转换为请求头，丢弃不安全字段。"""
    host = str(host or "").strip().lower()
    pairs = {}
    for item in cookies or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        value = str(item.get("value") or "")
        domain = str(item.get("domain") or "").strip().lower().lstrip(".")
        if not name or not value or not domain:
            continue
        if host != domain and not host.endswith("." + domain):
            continue
        if any(token in name for token in (";", "=", "\r", "\n")):
            continue
        if "\r" in value or "\n" in value:
            continue
        pairs[name] = value
    return "; ".join("%s=%s" % item for item in pairs.items())


class NativeWebLogin:
    """运行一次原生网页登录窗口。"""

    def __init__(self, url, cookie_name, title, timeout=300, embed=None):
        self.url = str(url)
        self.cookie_name = str(cookie_name)
        self.title = str(title)
        self.timeout = max(5, int(timeout))
        self.embed = dict(embed) if isinstance(embed, dict) else None
        self._process = None
        self._cdp = None
        self._lock = threading.RLock()

    def start(self):
        if sys.platform != "darwin":
            if self._cdp is None:
                try:
                    if _visible_browser_available():
                        self._cdp = web_login_cdp.CdpWebLogin(
                            self.url, self.cookie_name, self.timeout
                        )
                    elif web_login_cdp.headless_available():
                        self._cdp = web_login_cdp.HeadlessWebLogin(
                            self.url, self.cookie_name, self.timeout, embed=self.embed
                        )
                    else:
                        raise BrowserLoginError(
                            "当前服务所在电脑没有可用的 Edge / Chrome 或内嵌浏览器组件，"
                            "请改用扫码登录或手动导入 Cookie"
                        )
                except web_login_cdp.CdpLoginError as e:
                    raise BrowserLoginError(str(e))
            try:
                self._cdp.start()
            except web_login_cdp.CdpLoginError as e:
                raise BrowserLoginError(str(e))
            return
        executable = _helper_path()
        with self._lock:
            if self._process is not None:
                return
            try:
                self._process = subprocess.Popen(
                    [
                        str(executable),
                        self.url,
                        self.cookie_name,
                        self.title,
                    ],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
            except OSError as e:
                raise BrowserLoginError("无法打开网页登录窗口：%s" % e)

    def wait(self):
        if self._cdp is not None:
            try:
                return self._cdp.wait()
            except web_login_cdp.CdpLoginError as e:
                message = str(e)
                if message == "cancelled":
                    raise BrowserLoginCancelled("登录已取消")
                if message == "window_closed":
                    raise BrowserLoginCancelled("登录窗口已关闭")
                raise BrowserLoginError(message)
        with self._lock:
            process = self._process
        if process is None:
            raise BrowserLoginError("网页登录窗口尚未启动")
        try:
            stdout, stderr = process.communicate(timeout=self.timeout)
        except subprocess.TimeoutExpired:
            self.cancel()
            raise BrowserLoginError("登录窗口等待超时，请重新打开")

        if process.returncode == 3:
            raise BrowserLoginCancelled("登录窗口已关闭")
        if process.returncode == -15:
            raise BrowserLoginCancelled("登录已取消")
        if process.returncode != 0:
            detail = (stderr or "").strip()
            raise BrowserLoginError(
                "网页登录失败" + ("：%s" % detail if detail else "")
            )
        line = next(
            (part.strip() for part in reversed((stdout or "").splitlines()) if part.strip()),
            "",
        )
        if not line:
            raise BrowserLoginError("登录窗口未返回会话")
        try:
            payload = json.loads(line)
        except ValueError:
            raise BrowserLoginError("登录窗口返回了无法识别的数据")
        cookies = payload.get("cookies") if isinstance(payload, dict) else None
        if not isinstance(cookies, list):
            raise BrowserLoginError("登录窗口没有返回 Cookie")
        return cookies

    @property
    def embedded(self):
        """是否为前端内嵌画布模式（服务端无头浏览器）。"""
        if isinstance(self._cdp, web_login_cdp.HeadlessWebLogin):
            return True
        if self._cdp is not None or sys.platform == "darwin":
            return False
        # start() 的浏览器选择在后台线程里完成，提前询问时按环境判断
        return (not _visible_browser_available()) and web_login_cdp.headless_available()

    def dispatch_input(self, event):
        deadline = time.monotonic() + 8.0
        while self._cdp is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if not isinstance(self._cdp, web_login_cdp.HeadlessWebLogin):
            raise BrowserLoginError("当前登录窗口不需要网页内交互")
        try:
            self._cdp.dispatch_input(event)
        except web_login_cdp.CdpLoginError as e:
            raise BrowserLoginError(str(e))

    def frame_stream(self):
        # 画面流可能比后台线程启动更早连进来，等受控会话就绪后再订阅
        deadline = time.monotonic() + min(max(5, self.timeout), 20)
        while self._cdp is None and time.monotonic() < deadline:
            time.sleep(0.05)
        cdp = self._cdp
        if not isinstance(cdp, web_login_cdp.HeadlessWebLogin):
            return
        try:
            yield from cdp.iter_frames()
        except Exception:  # noqa: BLE001 - 画面流中断不视为致命错误
            return

    def cancel(self):
        if self._cdp is not None:
            self._cdp.cancel()
            return
        with self._lock:
            process = self._process
        if process is None or process.poll() is not None:
            return
        try:
            process.terminate()
            process.wait(timeout=3)
        except Exception:  # noqa: BLE001 - 尽力关闭原生窗口
            try:
                process.kill()
            except Exception:  # noqa: BLE001
                pass
