#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按平台管理登录态、二维码登录与状态验证。

Web 服务端不持久化任何登录态：Cookie 由前端保存在浏览器本地存储（IndexedDB），
每次请求随请求体传入；登录 / 验证结果也原样返回前端自行保存。本模块只负责
平台定义、验证与登录流程编排。``~/.bagaoji/sessions.json`` 仅保留只读兼容，
供命令行工具继续读取历史遗留的本地会话文件。
"""

from __future__ import annotations

import copy
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .adapters import netease as netease_adapter
from .auth import COOKIE_DIR, mask, normalize
from . import browser_login

__all__ = [
    "SESSIONS_PATH",
    "PLATFORMS",
    "PlatformAuthError",
    "snapshot",
    "build_cookie_record",
    "verify_record",
    "verify_records",
    "resolve_cookie",
    "logout",
    "start_qr_login",
    "poll_qr_login",
    "start_browser_login",
    "poll_browser_login",
    "cancel_browser_login",
    "browser_login_input",
    "browser_login_frames",
    "reset_runtime",
]

SESSIONS_PATH = os.environ.get("BAGAOJI_SESSIONS_PATH") or os.path.join(
    COOKIE_DIR, "sessions.json"
)

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
QR_TTL = 180
BROWSER_TTL = 300

PLATFORMS = [
    {
        "name": "bilibili",
        "label": "B站",
        "group": "视频笔记",
        "requirement": "conditional",
        "requirement_label": "按场景登录",
        "benefit": "公开视频可匿名解析；登录后可按平台权益获取 1080P 及以上画质。",
        "login_modes": ["browser", "qr", "cookie"],
        "login_url": "https://passport.bilibili.com/login",
        "verify_supported": True,
    },
    {
        "name": "douyin",
        "label": "抖音",
        "group": "视频笔记",
        "requirement": "optional",
        "requirement_label": "可选登录",
        "benefit": "公开作品无需登录；私密、仅好友可见和付费内容仍由平台权限控制。",
        "login_modes": ["browser", "cookie"],
        "login_url": "https://www.douyin.com/user/self",
        "verify_supported": False,
    },
    {
        "name": "xhs",
        "label": "小红书",
        "group": "视频笔记",
        "requirement": "optional",
        "requirement_label": "可选登录",
        "benefit": "公开笔记无需登录；账号登录态可用于缓解风控，私密内容仍受平台限制。",
        "login_modes": ["browser", "cookie"],
        "login_url": "https://www.xiaohongshu.com/explore",
        "verify_supported": False,
    },
    {
        "name": "netease",
        "label": "网易云音乐",
        "group": "音乐",
        "requirement": "required",
        "requirement_label": "必须登录",
        "benefit": "匿名可读取公开元信息与歌词；音频直链需要登录态及对应歌曲权益。",
        "login_modes": ["browser", "qr", "cookie"],
        "login_url": "https://music.163.com/#/login",
        "verify_supported": True,
    },
    {
        "name": "soda",
        "label": "汽水音乐",
        "group": "音乐",
        "requirement": "conditional",
        "requirement_label": "暂未接入",
        "benefit": "汽水 VIP 使用客户端专用鉴权（设备信息与专用请求头），网页工作台当前仅解析公开分享页。",
        "login_modes": [],
        "login_url": "",
        "verify_supported": False,
    },
]

_DEFS = {item["name"]: item for item in PLATFORMS}
_LOCK = threading.RLock()
_QR_SESSIONS = {}
_BROWSER_SESSIONS = {}
_BROWSER_COOKIE_NAMES = {
    "bilibili": "SESSDATA",
    "douyin": "sessionid",
    "xhs": "web_session",
    "netease": "MUSIC_U",
}
_BROWSER_URLS = {
    "bilibili": "https://passport.bilibili.com/login",
    "douyin": "https://www.douyin.com/user/self",
    "xhs": "https://www.xiaohongshu.com/explore",
    "netease": "https://music.163.com/#/login",
}
# 内嵌窗口（窄屏手机视口）专用的登录页：手机版页面排版完整，不会横向溢出
_BROWSER_EMBED = {
    "bilibili": {
        "url": "https://passport.bilibili.com/h5-app/passport/login",
        "mobile": True,
    },
    "netease": {
        "url": "https://music.163.com/m/login",
        "mobile": True,
    },
}


class PlatformAuthError(Exception):
    """登录流程中可直接展示给用户的错误。"""


# ---------------------------------------------------------------- 会话记录（只读兼容）

def _read_store():
    """只读兼容命令行工具遗留的本地会话文件；Web 服务不再写入该文件。"""
    path = os.path.expanduser(SESSIONS_PATH)
    if not os.path.isfile(path):
        return {"version": 1, "platforms": {}}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"version": 1, "platforms": {}}
    if not isinstance(data, dict) or not isinstance(data.get("platforms"), dict):
        return {"version": 1, "platforms": {}}
    return data


def _record_from(records, platform):
    if not isinstance(records, dict):
        return {}
    value = records.get(platform)
    return copy.deepcopy(value) if isinstance(value, dict) else {}


def _definition(platform):
    name = str(platform or "").strip().lower()
    item = _DEFS.get(name)
    if item is None:
        raise PlatformAuthError("不支持的登录平台：%s" % platform)
    return name, item


def _public_platform(platform, definition=None, record=None):
    name, definition = _definition(platform)
    record = record if record is not None else {}
    cookie = normalize(record.get("cookie"))
    login_available = bool(definition["login_modes"])
    status = record.get("status") if cookie else "logged_out"
    if not login_available:
        status = "unsupported"
    elif status not in ("logged_out", "logged_in", "saved", "expired", "error"):
        status = "saved" if cookie else "logged_out"
    labels = {
        "logged_out": "未登录",
        "logged_in": "已登录",
        "saved": "已保存",
        "expired": "登录失效",
        "error": "验证失败",
        "unsupported": "暂未接入",
    }
    account = record.get("account")
    if not isinstance(account, dict):
        account = {}
    return {
        "name": name,
        "label": definition["label"],
        "group": definition["group"],
        "requirement": definition["requirement"],
        "requirement_label": definition["requirement_label"],
        "benefit": definition["benefit"],
        "login_modes": list(definition["login_modes"]),
        "login_available": login_available,
        "login_url": definition["login_url"],
        "verify_supported": bool(definition["verify_supported"]),
        "session_saved": bool(cookie) and login_available,
        "stored_session": bool(cookie),
        "logged_in": status == "logged_in",
        "status": status,
        "status_label": labels[status],
        "cookie_masked": mask(cookie),
        "account": {
            "id": str(account.get("id") or "") or None,
            "name": str(account.get("name") or "") or None,
            "avatar": str(account.get("avatar") or "") or None,
            "level": account.get("level"),
        },
        "updated_at": record.get("updated_at"),
        "verified_at": record.get("verified_at"),
        "message": (
            "汽水 VIP 登录态使用客户端专用鉴权，当前网页工作台尚未接入。"
            if status == "unsupported" else record.get("message")
        ),
    }


def _verified_record(
    platform,
    definition,
    cookie,
    remember,
    source,
    timeout=15,
    account=None,
):
    """验证来自导入 / 扫码 / 受控网页窗口的 Cookie，返回待前端保存的记录。"""
    value = normalize(cookie)
    if not value:
        raise PlatformAuthError("平台未返回有效登录会话")
    now = time.time()
    status = "saved"
    account = dict(account or {})
    verified_at = None
    message = ""
    verifier = _VERIFIERS.get(platform)
    if verifier is not None and definition["verify_supported"]:
        try:
            result = verifier(value, timeout=timeout)
            if result.get("valid"):
                status = "logged_in"
                account = result.get("account") or account
                verified_at = now
            else:
                status = "expired"
                message = result.get("message") or "登录态验证失败"
                verified_at = now
        except Exception as e:                   # noqa: BLE001 - 网络失败保留会话
            message = (
                "登录态已保存，暂时无法验证：%s" % e
                if source == "cookie"
                else "登录已完成，暂时无法验证账号：%s" % e
            )
    if source == "cookie" and not message and status == "saved":
        message = "登录态已保存；该平台暂不提供自动状态校验。"
    return {
        "cookie": value,
        "remember": bool(remember),
        "status": status,
        "account": account,
        "updated_at": now,
        "verified_at": verified_at,
        "message": message,
        "source": source,
    }


def snapshot(records=None):
    """生成平台登录状态快照。

    ``records`` 为前端传入的会话记录；不传时只读兼容本地遗留的会话文件
    （供命令行工具使用），Web 服务始终显式传入。
    """
    if records is None:
        records = _read_store().get("platforms") or {}
    rows = [
        _public_platform(item["name"], record=_record_from(records, item["name"]))
        for item in PLATFORMS
    ]
    return {
        "platforms": rows,
        "storage_path": "浏览器本地存储（IndexedDB）",
        "native_browser_login": browser_login.native_supported(),
        "embedded_browser_login": browser_login.embedded_supported(),
        "summary": {
            "saved": sum(1 for row in rows if row["session_saved"]),
            "logged_in": sum(1 for row in rows if row["logged_in"]),
        },
    }


def resolve_cookie(name):
    """命令行兼容：按平台读取本地遗留会话文件中的登录态。"""
    platform = str(name or "").strip().lower()
    if platform not in _DEFS or not _DEFS[platform]["login_modes"]:
        return None
    records = _read_store().get("platforms") or {}
    record = _record_from(records, platform)
    if record.get("status") == "expired":
        return None
    return normalize(record.get("cookie"))


# ---------------------------------------------------------------- 平台状态验证

def _request_json(url, method="GET", data=None, headers=None, timeout=15):
    headers = dict(headers or {})
    headers.setdefault("User-Agent", UA)
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode("utf-8")
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", "replace")
        try:
            payload = json.loads(raw)
        except ValueError:
            raise PlatformAuthError("平台返回了非 JSON 响应")
        return payload, resp.headers


def _cookie_from_headers(headers):
    pairs = {}
    get_all = getattr(headers, "get_all", None)
    values = get_all("Set-Cookie") if get_all else []
    for line in values or []:
        first = str(line).split(";", 1)[0]
        if "=" not in first:
            continue
        key, value = first.split("=", 1)
        key = key.strip()
        if key:
            pairs[key] = value.strip()
    return "; ".join("%s=%s" % item for item in pairs.items())


def _merge_cookie_parts(*parts):
    pairs = {}
    for part in parts:
        for item in str(part or "").split(";"):
            if "=" not in item:
                continue
            key, value = item.split("=", 1)
            key = key.strip()
            if key:
                pairs[key] = value.strip()
    return "; ".join("%s=%s" % item for item in pairs.items())


def _verify_bilibili(cookie, timeout=15):
    payload, _ = _request_json(
        "https://api.bilibili.com/x/web-interface/nav",
        headers={"Cookie": cookie, "Referer": "https://www.bilibili.com/"},
        timeout=timeout,
    )
    data = payload.get("data") or {}
    if payload.get("code") != 0 or not data.get("isLogin"):
        return {"valid": False, "message": payload.get("message") or "登录态已失效"}
    return {
        "valid": True,
        "account": {
            "id": str(data.get("mid") or ""),
            "name": data.get("uname") or "",
            "avatar": data.get("face") or "",
            "level": data.get("level_info", {}).get("current_level"),
        },
    }


def _verify_netease(cookie, timeout=15):
    payload, _ = _request_json(
        "https://music.163.com/api/nuser/account/get",
        headers={"Cookie": cookie, "Referer": "https://music.163.com/"},
        timeout=timeout,
    )
    account = payload.get("account") or {}
    profile = payload.get("profile") or {}
    if not account.get("id"):
        return {"valid": False, "message": payload.get("message") or "登录态已失效"}
    return {
        "valid": True,
        "account": {
            "id": str(account.get("id")),
            "name": profile.get("nickname") or account.get("userName") or "",
            "avatar": profile.get("avatarUrl") or "",
        },
    }


_VERIFIERS = {
    "bilibili": _verify_bilibili,
    "netease": _verify_netease,
}


def build_cookie_record(platform, cookie, remember=True, timeout=15):
    """验证手动导入的 Cookie，返回 (脱敏状态, 待前端保存的记录)。"""
    platform, definition = _definition(platform)
    if "cookie" not in definition["login_modes"]:
        raise PlatformAuthError("%s 当前版本不支持导入 Cookie" % definition["label"])
    if not normalize(cookie):
        raise PlatformAuthError("Cookie 不能为空")
    record = _verified_record(
        platform, definition, cookie, remember, "cookie", timeout=timeout
    )
    return _public_platform(platform, definition, record), record


def verify_record(platform, record, timeout=15):
    """验证前端传入的一条会话记录，返回 (脱敏状态, 更新后的记录)。"""
    platform, definition = _definition(platform)
    record = copy.deepcopy(record) if isinstance(record, dict) else {}
    if not definition["login_modes"]:
        return _public_platform(platform, definition, record), record
    cookie = normalize(record.get("cookie"))
    if not cookie:
        return _public_platform(platform, definition, record), record
    verifier = _VERIFIERS.get(platform)
    if verifier is None or not definition["verify_supported"]:
        record["status"] = "saved"
        record["message"] = "该平台暂不提供自动状态校验。"
        return _public_platform(platform, definition, record), record
    now = time.time()
    try:
        result = verifier(cookie, timeout=timeout)
        record["verified_at"] = now
        if result.get("valid"):
            record["status"] = "logged_in"
            record["account"] = result.get("account") or {}
            record["message"] = ""
        else:
            record["status"] = "expired"
            record["message"] = result.get("message") or "登录态已失效"
    except Exception as e:                       # noqa: BLE001
        record["status"] = "error"
        record["message"] = "状态验证失败：%s" % e
    record["updated_at"] = now
    return _public_platform(platform, definition, record), record


def verify_records(records, timeout=15):
    """批量验证前端传入的会话记录，返回 (状态快照, 更新后的记录表)。"""
    source = records if isinstance(records, dict) else {}
    updated = {}
    for name, record in source.items():
        if isinstance(record, dict):
            updated[str(name).strip().lower()] = copy.deepcopy(record)
    for definition in PLATFORMS:
        name = definition["name"]
        record = updated.get(name)
        if not isinstance(record, dict) or not record.get("cookie"):
            continue
        if not definition["verify_supported"]:
            continue
        _row, new_record = verify_record(name, record, timeout=timeout)
        updated[name] = new_record
    return snapshot(updated), updated


def logout(platform):
    platform, definition = _definition(platform)
    return _public_platform(platform, definition, {})


# ---------------------------------------------------------------- 二维码登录

def _bili_qr_start(timeout=15):
    query = urllib.parse.urlencode({
        "source": "main-fe-header",
        "go_url": "https://www.bilibili.com/",
    })
    payload, _ = _request_json(
        "https://passport.bilibili.com/x/passport-login/web/qrcode/generate?" + query,
        headers={"Referer": "https://www.bilibili.com/"},
        timeout=timeout,
    )
    data = payload.get("data") or {}
    if payload.get("code") != 0 or not data.get("qrcode_key") or not data.get("url"):
        raise PlatformAuthError(payload.get("message") or "无法生成 B站登录二维码")
    return data["qrcode_key"], data["url"]


def _bili_qr_poll(key, timeout=15):
    query = urllib.parse.urlencode({"qrcode_key": key, "source": "main-fe-header"})
    payload, headers = _request_json(
        "https://passport.bilibili.com/x/passport-login/web/qrcode/poll?" + query,
        headers={"Referer": "https://www.bilibili.com/"},
        timeout=timeout,
    )
    data = payload.get("data") or {}
    if payload.get("code") != 0:
        return {"status": "error", "message": payload.get("message") or "二维码校验失败"}
    code = data.get("code")
    if code == 86101:
        return {"status": "waiting", "message": "等待扫码"}
    if code == 86090:
        return {"status": "scanned", "message": "已扫码，请在手机上确认"}
    if code == 86038:
        return {"status": "expired", "message": "二维码已过期"}
    if code != 0:
        return {"status": "error", "message": data.get("message") or "登录失败"}
    cookie = _cookie_from_headers(headers)
    login_url = data.get("url") or ""
    if login_url:
        query_data = urllib.parse.parse_qs(urllib.parse.urlparse(login_url).query)
        parts = []
        for name in ("SESSDATA", "bili_jct", "DedeUserID", "DedeUserID__ckMd5"):
            if query_data.get(name):
                parts.append("%s=%s" % (name, urllib.parse.unquote(query_data[name][0])))
        cookie = _merge_cookie_parts(cookie, "; ".join(parts))
    if not cookie:
        return {"status": "error", "message": "登录成功但平台未返回会话"}
    return {"status": "confirmed", "message": "登录成功", "cookie": cookie}


def _netease_weapi(path, payload, timeout=15):
    """调用网易云 weapi 接口；新版风控下明文 /api 扫码确认会返回 8821。"""
    body = netease_adapter.weapi_params(payload)
    result, headers = _request_json(
        "https://music.163.com/weapi/" + path,
        method="POST",
        data=body,
        headers={
            "Referer": "https://music.163.com/",
            "Cookie": "os=pc; appver=8.9.75",
            "Origin": "https://music.163.com",
        },
        timeout=timeout,
    )
    return result, headers


def _netease_qr_start(timeout=15):
    payload, _ = _netease_weapi("login/qrcode/unikey", {"type": 1}, timeout=timeout)
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    key = payload.get("unikey") or data.get("unikey")
    if payload.get("code") != 200 or not key:
        raise PlatformAuthError(payload.get("message") or "无法生成网易云登录二维码")
    url = "https://music.163.com/login?codekey=%s" % urllib.parse.quote(str(key))
    return str(key), url


def _netease_qr_poll(key, timeout=15):
    payload, headers = _netease_weapi(
        "login/qrcode/client/login",
        {"key": key, "type": 1},
        timeout=timeout,
    )
    code = payload.get("code")
    if code == 800:
        return {"status": "expired", "message": "二维码已过期"}
    if code == 801:
        return {"status": "waiting", "message": "等待扫码"}
    if code == 802:
        return {"status": "scanned", "message": "已扫码，请在手机上确认"}
    if code != 803:
        message = payload.get("message") or "登录失败"
        if payload.get("code") in (8810, 8821, 8822):
            message = "平台风控拦截（code=%s），请改用「网页登录」完成登录" % payload.get("code")
        return {"status": "error", "message": message}
    cookie = _merge_cookie_parts(
        _cookie_from_headers(headers),
        payload.get("cookie") if isinstance(payload.get("cookie"), str) else "",
    )
    if not cookie:
        return {"status": "error", "message": "登录成功但平台未返回会话"}
    return {"status": "confirmed", "message": "登录成功", "cookie": cookie}


_QR_PROVIDERS = {
    "bilibili": (_bili_qr_start, _bili_qr_poll),
    "netease": (_netease_qr_start, _netease_qr_poll),
}


def _cleanup_qr(now=None):
    now = now or time.time()
    expired = [
        sid for sid, item in _QR_SESSIONS.items()
        if now - item["created_at"] > QR_TTL + 120
    ]
    for sid in expired:
        _QR_SESSIONS.pop(sid, None)


def start_qr_login(platform, remember=True, timeout=15):
    platform, definition = _definition(platform)
    provider = _QR_PROVIDERS.get(platform)
    if provider is None or "qr" not in definition["login_modes"]:
        raise PlatformAuthError("%s 暂不支持应用内扫码登录" % definition["label"])
    try:
        key, qr_url = provider[0](timeout=timeout)
    except PlatformAuthError:
        raise
    except Exception as e:                       # noqa: BLE001
        raise PlatformAuthError("生成登录二维码失败：%s" % e)
    session_id = secrets.token_urlsafe(18)
    now = time.time()
    with _LOCK:
        _cleanup_qr(now)
        _QR_SESSIONS[session_id] = {
            "platform": platform,
            "key": key,
            "qr_url": qr_url,
            "remember": bool(remember),
            "created_at": now,
            "status": "waiting",
            "message": "等待扫码",
        }
    return {
        "session_id": session_id,
        "qr_url": qr_url,
        "status": "waiting",
        "message": "等待扫码",
        "expires_in": QR_TTL,
    }


def poll_qr_login(platform, session_id, timeout=15):
    platform, definition = _definition(platform)
    provider = _QR_PROVIDERS.get(platform)
    if provider is None:
        raise PlatformAuthError("%s 暂不支持应用内扫码登录" % definition["label"])
    with _LOCK:
        session = copy.deepcopy(_QR_SESSIONS.get(session_id))
    if not session or session["platform"] != platform:
        raise PlatformAuthError("登录会话不存在或已过期")
    if time.time() - session["created_at"] > QR_TTL:
        with _LOCK:
            _QR_SESSIONS.pop(session_id, None)
        return {"status": "expired", "message": "二维码已过期", "platform": None}
    try:
        result = provider[1](session["key"], timeout=timeout)
    except PlatformAuthError:
        raise
    except Exception as e:                       # noqa: BLE001
        raise PlatformAuthError("查询扫码状态失败：%s" % e)
    status = result.get("status") or "error"
    if status != "confirmed":
        with _LOCK:
            if session_id in _QR_SESSIONS:
                _QR_SESSIONS[session_id]["status"] = status
                _QR_SESSIONS[session_id]["message"] = result.get("message")
        return {
            "status": status,
            "message": result.get("message") or "",
            "platform": None,
        }

    record = _verified_record(
        platform,
        definition,
        result["cookie"],
        session["remember"],
        "qr",
        timeout=timeout,
        account=result.get("account"),
    )
    row = _public_platform(platform, definition, record)
    with _LOCK:
        if session_id in _QR_SESSIONS:
            _QR_SESSIONS[session_id]["status"] = "confirmed"
            _QR_SESSIONS[session_id]["message"] = "登录成功"
    return {
        "status": "confirmed",
        "message": row.get("message") or "登录成功",
        "platform": row,
        "record": record,
    }


def _cleanup_browser(now=None):
    now = now or time.time()
    with _LOCK:
        for sid, item in list(_BROWSER_SESSIONS.items()):
            if now - item["created_at"] > BROWSER_TTL + 120:
                _BROWSER_SESSIONS.pop(sid, None)
                launcher = item.get("launcher")
            else:
                launcher = None
            if launcher is not None:
                launcher.cancel()


def _set_browser_state(session_id, **changes):
    with _LOCK:
        item = _BROWSER_SESSIONS.get(session_id)
        if item is not None:
            item.update(changes)


def _run_browser_login(session_id, platform, remember, timeout):
    url = _BROWSER_URLS[platform]
    cookie_name = _BROWSER_COOKIE_NAMES[platform]
    launcher = browser_login.NativeWebLogin(
        url,
        cookie_name,
        "登录%s" % _DEFS[platform]["label"],
        timeout=timeout,
        embed=_BROWSER_EMBED.get(platform),
    )
    with _LOCK:
        item = _BROWSER_SESSIONS.get(session_id)
        if item is None or item["cancel_event"].is_set():
            return
        item["launcher"] = launcher
    try:
        launcher.start()
        _set_browser_state(
            session_id,
            status="waiting",
            message="请在登录窗口完成登录",
        )
        with _LOCK:
            item = _BROWSER_SESSIONS.get(session_id)
            cancelled = item is None or item["cancel_event"].is_set()
        if cancelled:
            launcher.cancel()
            raise browser_login.BrowserLoginCancelled("登录已取消")
        cookies = launcher.wait()
        host = urllib.parse.urlparse(url).hostname or ""
        cookie = browser_login.cookie_header(cookies, host)
        if not cookie:
            raise browser_login.BrowserLoginError("登录完成但未取得可用会话")
        _set_browser_state(
            session_id,
            status="waiting",
            message="正在验证账号",
        )
        record = _verified_record(
            platform,
            _DEFS[platform],
            cookie,
            remember,
            "browser",
            timeout=15,
        )
        row = _public_platform(platform, _DEFS[platform], record)
    except browser_login.BrowserLoginCancelled as e:
        _set_browser_state(
            session_id,
            status="cancelled",
            message=str(e),
            platform_state=None,
            platform_record=None,
        )
    except Exception as e:                       # noqa: BLE001 - 后台登录边界
        _set_browser_state(
            session_id,
            status="error",
            message=str(e),
            platform_state=None,
            platform_record=None,
        )
    else:
        if row.get("status") == "expired":
            _set_browser_state(
                session_id,
                status="error",
                message=row.get("message") or "登录态验证失败",
                platform_state=row,
                platform_record=record,
            )
        else:
            _set_browser_state(
                session_id,
                status="confirmed",
                message=row.get("message") or "登录成功",
                platform_state=row,
                platform_record=record,
            )


def start_browser_login(platform, remember=True, timeout=BROWSER_TTL):
    platform, definition = _definition(platform)
    if (
        "browser" not in definition["login_modes"]
        or platform not in _BROWSER_URLS
    ):
        raise PlatformAuthError("%s 暂不支持网页登录窗口" % definition["label"])
    session_id = secrets.token_urlsafe(18)
    now = time.time()
    with _LOCK:
        _cleanup_browser(now)
        _BROWSER_SESSIONS[session_id] = {
            "platform": platform,
            "remember": bool(remember),
            "created_at": now,
            "status": "opening",
            "message": "正在打开登录窗口",
            "cancel_event": threading.Event(),
            "launcher": None,
            "platform_state": None,
            "platform_record": None,
        }
    worker = threading.Thread(
        target=_run_browser_login,
        args=(session_id, platform, bool(remember), max(30, int(timeout))),
        name="bagaoji-web-login-%s" % platform,
        daemon=True,
    )
    worker.start()
    return {
        "session_id": session_id,
        "status": "opening",
        "message": "正在打开登录窗口",
        "expires_in": BROWSER_TTL,
    }


def poll_browser_login(platform, session_id):
    platform, _ = _definition(platform)
    with _LOCK:
        item = _BROWSER_SESSIONS.get(session_id)
        if not item or item["platform"] != platform:
            raise PlatformAuthError("网页登录会话不存在或已过期")
        result = {
            "status": item["status"],
            "message": item.get("message") or "",
            "platform": copy.deepcopy(item.get("platform_state")),
            "record": copy.deepcopy(item.get("platform_record")),
        }
    return result


def cancel_browser_login(platform, session_id):
    platform, _ = _definition(platform)
    with _LOCK:
        item = _BROWSER_SESSIONS.get(session_id)
        if not item or item["platform"] != platform:
            raise PlatformAuthError("网页登录会话不存在或已过期")
        item["cancel_event"].set()
        launcher = item.get("launcher")
        item["status"] = "cancelled"
        item["message"] = "登录已取消"
    if launcher is not None:
        launcher.cancel()
    return {"status": "cancelled", "message": "登录已取消"}


def _browser_launcher(platform, session_id, wait=0.0):
    platform, _ = _definition(platform)
    deadline = time.monotonic() + wait
    while True:
        with _LOCK:
            item = _BROWSER_SESSIONS.get(session_id)
            if not item or item["platform"] != platform:
                raise PlatformAuthError("网页登录会话不存在或已过期")
            launcher = item.get("launcher")
            status = item.get("status")
        if launcher is not None:
            break
        if status in ("error", "cancelled", "confirmed"):
            raise PlatformAuthError("网页登录会话已结束")
        if time.monotonic() >= deadline:
            raise PlatformAuthError("登录窗口尚未就绪，请稍候重试")
        time.sleep(0.1)
    if not getattr(launcher, "embedded", False):
        raise PlatformAuthError("当前登录会话不是内嵌窗口模式")
    return launcher


def browser_login_input(platform, session_id, event):
    launcher = _browser_launcher(platform, session_id, wait=2.0)
    try:
        launcher.dispatch_input(event)
    except browser_login.BrowserLoginError as e:
        raise PlatformAuthError(str(e))
    return {"ok": True}


def browser_login_frames(platform, session_id):
    platform, _ = _definition(platform)
    deadline = time.monotonic() + 12.0
    while True:
        with _LOCK:
            item = _BROWSER_SESSIONS.get(session_id)
            if not item or item["platform"] != platform:
                return iter(())
            launcher = item.get("launcher")
            status = item.get("status")
        if launcher is not None:
            break
        if status in ("error", "cancelled", "confirmed") or time.monotonic() >= deadline:
            return iter(())
        time.sleep(0.1)
    if not getattr(launcher, "embedded", False):
        return iter(())
    return launcher.frame_stream()


def reset_runtime():
    """测试辅助：清空内存会话与二维码缓存。"""
    with _LOCK:
        launchers = [
            item.get("launcher") for item in _BROWSER_SESSIONS.values()
            if item.get("launcher") is not None
        ]
    for launcher in launchers:
        launcher.cancel()
    with _LOCK:
        _QR_SESSIONS.clear()
        _BROWSER_SESSIONS.clear()
