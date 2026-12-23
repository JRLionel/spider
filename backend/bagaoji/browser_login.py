#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""受控浏览器登录桥接。

登录页在独立、非持久化的 WKWebView 中打开。用户完成登录后，原生小工具读取
适用于目标站点的 Cookie，通过子进程管道交给本机后端；不会读取用户日常浏览器
的资料，也不会把 Cookie 输出到日志或前端。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

from .auth import COOKIE_DIR

__all__ = [
    "BrowserLoginError",
    "BrowserLoginCancelled",
    "NativeWebLogin",
    "cookie_header",
]


class BrowserLoginError(Exception):
    """浏览器登录流程中可直接展示给用户的错误。"""


class BrowserLoginCancelled(BrowserLoginError):
    """用户取消或关闭了登录窗口。"""


def _source_path():
    return Path(__file__).with_name("native") / "macos_web_login.swift"


def _helper_path():
    if sys.platform != "darwin":
        raise BrowserLoginError("网页登录窗口当前仅支持 macOS")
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

    def __init__(self, url, cookie_name, title, timeout=300):
        self.url = str(url)
        self.cookie_name = str(cookie_name)
        self.title = str(title)
        self.timeout = max(5, int(timeout))
        self._process = None
        self._lock = threading.RLock()

    def start(self):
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

    def cancel(self):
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
