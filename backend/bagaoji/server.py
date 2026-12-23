#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 Web 服务 —— 给前端界面提供一层薄 API，业务逻辑全部复用现有模块。

    python3 -m bagaoji.server               # 打开 http://127.0.0.1:8765
    python3 -m bagaoji.server --port 9000 --no-browser

只监听回环地址；不提供 CORS 通配；Cookie 只保存在进程内存里，
除非用户在界面上明确点击「写入本地文件」。

接口一览
--------
GET    /api/health             版本与运行状态
POST   /api/parse              解析链接（支持批量 / 整段口令）
POST   /api/download           用解析结果创建下载任务
GET    /api/history            解析历史（分页 / 搜索 / 平台 / 类型筛选）
GET    /api/history/{id}       单条历史 + 下载记录
DELETE /api/history/{id}       删除一条历史
GET    /api/tasks              任务列表
GET    /api/tasks/{id}         任务快照
GET    /api/tasks/{id}/events  下载进度 SSE
DELETE /api/tasks/{id}         清除已结束的任务记录
POST   /api/transcribe         创建视频语音转写任务
GET    /api/transcribe/{id}    转写任务快照
GET    /api/transcribe/{id}/events  转写进度 SSE
POST   /api/summarize          用 AI 总结一条结果的文案
GET    /api/adapters           已注册适配器
GET    /api/platform-auth      各平台登录状态（脱敏）
POST   /api/platform-auth/cookie             导入平台 Cookie
POST   /api/platform-auth/{platform}/qr/start 发起扫码登录
GET    /api/platform-auth/{platform}/qr/{id}  查询扫码状态
POST   /api/platform-auth/{platform}/browser/start 打开受控网页登录
GET    /api/platform-auth/{platform}/browser/{id}  查询网页登录状态
DELETE /api/platform-auth/{platform}/browser/{id}  取消网页登录
POST   /api/platform-auth/{platform}/verify   验证登录状态
POST   /api/platform-auth/{platform}/logout   退出平台登录
POST   /api/platform-auth/refresh            刷新已保存会话
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
import uuid
import webbrowser
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import __version__
from . import history as history_db
from . import platform_auth
from .adapters import USER_ADAPTER_DIR, all_adapters
from .asr import ASRError, asr_ready, transcribe_media_result
from .auth import GUIDE, JSON_PATH, available_sources, mask, normalize
from .downloader import download_media, human
from .engine import available_adapters, parse
from .models import ImageItem, MediaResult, VideoStream
from .summarize import SummaryError, summarize_ready, summarize_text

__all__ = ["main", "make_server"]

#: 请求体上限，防止误传大文件把内存打满
MAX_BODY = 2 * 1024 * 1024
#: 任务记录上限（超出后清理最旧的已结束任务）
MAX_TASKS = 50
#: 转写任务记录上限
MAX_ASR_TASKS = 20
#: 同时进行的转写任务数，避免触发接口限流
ASR_WORKERS = 2

_LOCK = threading.RLock()
_TASKS = {}
_ASR_LOCK = threading.RLock()
_ASR_TASKS = {}
_ASR_SEM = threading.Semaphore(ASR_WORKERS)
_DIST = None
_VERBOSE = False


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status
        self.message = message


# ---------------------------------------------------------------- 工具

_LOG_LOCK = threading.Lock()


def _log(msg):
    stamp = time.strftime("%H:%M:%S")
    with _LOG_LOCK:
        print("[bagaoji %s] %s" % (stamp, msg), file=sys.stderr, flush=True)


def _history_id(path):
    try:
        return int(path.rstrip("/").rsplit("/", 1)[-1])
    except (TypeError, ValueError):
        raise ApiError("历史记录不存在", 404)


def _default_dist():
    # backend/bagaoji/server.py -> 仓库根/frontend/dist
    return Path(__file__).resolve().parents[2] / "frontend" / "dist"


def _resolve_dist():
    return _DIST or _default_dist()


def _fmt_task(task):
    """任务快照（调用方需持有 _LOCK）。"""
    files = sorted(task["files"].values(),
                   key=lambda f: (f.get("result_index") or 0, f.get("kind") or "",
                                  f.get("index") or 0))
    planned = task["planned_files"]
    done = task["done_files"]
    loaded = sum(task["loaded"].values())
    known_total = sum(task["totals"].values())
    if task["status"] == "done":
        percent = 100
    elif known_total > 0:
        percent = min(99, int(loaded * 100 / known_total))
    elif planned:
        percent = min(99, int(done * 100 / planned))
    else:
        percent = 0
    return {
        "id": task["id"],
        "status": task["status"],
        "created_at": task["created_at"],
        "ended_at": task["ended_at"],
        "titles": list(task["titles"]),
        "planned_files": planned,
        "done_files": done,
        "percent": percent,
        "downloaded_bytes": loaded,
        "total_bytes": known_total,
        "files": [dict(f) for f in files],
        "notes": list(task["notes"]),
        "error": task["error"],
        "options": dict(task["options"]),
    }


def _emit(task, event):
    """写入任务事件流并唤醒所有 SSE 订阅者。"""
    with _LOCK:
        if event.get("type") == "file_start":
            key = event.get("key") or ("%s-%s" % (event.get("kind"), event.get("name")))
            event["key"] = key
            task["files"][key] = {
                "key": key,
                "result_index": event.get("result_index"),
                "kind": event.get("kind"),
                "index": event.get("index"),
                "total": event.get("total"),
                "name": event.get("name"),
                "url": event.get("url"),
                "status": "running",
                "bytes": 0,
                "total_bytes": 0,
                "path": None,
                "error": None,
            }
        elif event.get("type") == "file_progress":
            key = event.get("key")
            if key:
                loaded = int(event.get("loaded") or 0)
                total = int(event.get("total_bytes") or 0)
                task["loaded"][key] = max(task["loaded"].get(key, 0), loaded)
                if total:
                    task["totals"][key] = max(task["totals"].get(key, 0), total)
                f = task["files"].get(key)
                if f:
                    f["bytes"] = task["loaded"][key]
                    f["total_bytes"] = task["totals"].get(key, 0)
        elif event.get("type") == "file_done":
            key = event.get("key")
            f = task["files"].get(key)
            if f and f["status"] != "done" and f["status"] != "failed":
                ok = not event.get("error")
                f["status"] = "done" if ok else "failed"
                f["path"] = event.get("path")
                f["error"] = event.get("error")
                f["bytes"] = int(event.get("bytes") or f.get("bytes") or 0)
                if f["bytes"]:
                    task["loaded"][key] = max(task["loaded"].get(key, 0), f["bytes"])
                task["done_files"] += 1
        elif event.get("type") == "notice":
            task["notes"].append(str(event.get("message") or ""))

        task["seq"] += 1
        event["seq"] = task["seq"]
        task["events"].append(event)
        if len(task["events"]) > 4000:
            del task["events"][:1000]
        task["cond"].notify_all()

    etype = event.get("type")
    if etype == "file_start":
        _log("  ↓ 下载 %s" % (event.get("name") or event.get("kind") or "文件"))
    elif etype == "file_done":
        name = event.get("name") or event.get("kind") or "文件"
        if event.get("error"):
            _log("  ✗ %s 失败：%s" % (name, event.get("error")))
        else:
            _log("  ✓ %s（%s）" % (name, human(event.get("bytes") or 0)))


# ---------------------------------------------------------------- 下载任务

def _result_from_payload(d):
    """把前端回传的解析结果还原成 MediaResult。"""
    if not isinstance(d, dict):
        raise ApiError("results 里存在非法条目")
    res = MediaResult(
        input_url=d.get("input_url") or "",
        ok=bool(d.get("ok")),
        platform=d.get("platform") or "",
        platform_label=d.get("platform_label") or "",
        source=d.get("source") or "",
        kind=d.get("kind") or "",
        title=d.get("title"),
        desc=d.get("desc"),
        author=d.get("author"),
        duration=d.get("duration"),
        transcript=d.get("transcript"),
        summary=d.get("summary"),
        stats=dict(d.get("stats") or {}),
        cover=d.get("cover"),
        audio_url=d.get("audio_url"),
        item_id=d.get("item_id"),
        item_url=d.get("item_url"),
        error=d.get("error"),
        extra=dict(d.get("extra") or {}),
    )
    for s in d.get("video_streams") or []:
        if isinstance(s, dict) and s.get("url"):
            res.video_streams.append(VideoStream(
                url=s["url"],
                codec=s.get("codec"),
                quality=s.get("quality"),
                width=s.get("width"),
                height=s.get("height"),
                size=s.get("size"),
                duration=s.get("duration"),
                backups=list(s.get("backups") or []),
            ))
    for it in d.get("image_details") or []:
        if isinstance(it, dict) and it.get("url"):
            res.image_items.append(ImageItem(
                url=it["url"],
                file_id=it.get("file_id"),
                width=it.get("width"),
                height=it.get("height"),
                fallback_url=it.get("fallback_url"),
                variants=dict(it.get("variants") or {}),
                live_photo=bool(it.get("live_photo")),
            ))
    return res


def _planned_files(results, only, all_videos):
    n = 0
    for res in results:
        if only in (None, "video"):
            n += min(len(res.video_streams or []), 4 if all_videos else 1)
        if only in (None, "audio") and res.audio_url:
            n += 1
        if only in (None, "image"):
            n += len(res.image_items or [])
    return n


def _run_download(task_id, results, opts):
    task = _TASKS.get(task_id)
    if task is None:
        return
    with _LOCK:
        task["status"] = "running"
        task["cond"].notify_all()
    _log("下载任务 %s 开始：%d 条结果 → %s"
         % (task_id, len(results), opts["media_dir"]))
    try:
        for idx, res in enumerate(results, 1):
            _emit(task, {"type": "result_start", "result_index": idx,
                         "title": res.title or res.input_url})

            def on_progress(ev, _idx=idx):
                ev = dict(ev)
                ev["result_index"] = _idx
                _emit(task, ev)

            saved = download_media(
                res, opts["media_dir"], timeout=opts["timeout"], verbose=False,
                image_workers=opts["workers"], all_videos=opts["all_videos"],
                only=opts["only"], progress=on_progress,
            )
            if not saved:
                _emit(task, {"type": "notice", "result_index": idx,
                             "message": "《%s》没有可下载的媒体（可能是纯文字笔记）"
                                        % (res.title or res.input_url)})
            _emit(task, {"type": "result_done", "result_index": idx,
                         "title": res.title or res.input_url})
        with _LOCK:
            task["status"] = "done"
    except Exception as e:                       # noqa: BLE001 - 任务边界
        _log("下载任务失败：%s\n%s" % (e, traceback.format_exc()))
        with _LOCK:
            task["status"] = "failed"
            task["error"] = str(e)
    finally:
        with _LOCK:
            task["ended_at"] = time.time()
            _emit(task, {"type": "task_done", "status": task["status"],
                         "error": task["error"]})
            task["cond"].notify_all()
            snapshot = {
                "status": task["status"],
                "error": task["error"],
                "ended_at": task["ended_at"],
                "history_ids": list(task.get("history_ids") or []),
                "files": [dict(f) for f in task["files"].values()],
            }
        _save_download(task_id, results, opts, snapshot)
        _prune_tasks()
        _log("下载任务 %s %s，用时 %.1f 秒"
             % (task_id, "完成" if snapshot["status"] == "done" else "失败",
                snapshot["ended_at"] - task["created_at"]))


def _save_download(task_id, results, opts, snapshot):
    """下载任务结束后，把每个结果的落盘文件写进历史库。"""
    files_by_result = {}
    for f in snapshot["files"]:
        files_by_result.setdefault(f.get("result_index"), []).append(f)
    history_ids = snapshot["history_ids"]
    rows = []
    for idx, res in enumerate(results, 1):
        files = []
        for f in files_by_result.get(idx, []):
            if f.get("status") not in ("done", "failed"):
                continue
            files.append({
                "name": f.get("name"),
                "kind": f.get("kind"),
                "index": f.get("index"),
                "path": f.get("path"),
                "bytes": f.get("bytes") or 0,
                "status": f.get("status"),
                "error": f.get("error"),
            })
        rows.append({
            "history_id": history_ids[idx - 1] if idx - 1 < len(history_ids) else None,
            "title": res.title or res.input_url,
            "files": files,
        })
    try:
        history_db.save_download(
            task_id, snapshot["status"], opts["out_dir"],
            snapshot["ended_at"], rows, snapshot["error"])
    except Exception as e:                       # noqa: BLE001 - 记录失败不影响任务
        _log("写入下载记录失败：%s" % e)


def _prune_tasks():
    with _LOCK:
        finished = [t for t in _TASKS.values() if t["status"] in ("done", "failed")]
        if len(_TASKS) <= MAX_TASKS:
            return
        finished.sort(key=lambda t: t["created_at"])
        for t in finished[:max(0, len(_TASKS) - MAX_TASKS)]:
            _TASKS.pop(t["id"], None)


def _create_task(results, opts, history_ids=None):
    task_id = uuid.uuid4().hex[:12]
    task = {
        "id": task_id,
        "status": "queued",
        "created_at": time.time(),
        "ended_at": None,
        "titles": [r.title or r.input_url for r in results],
        "planned_files": _planned_files(results, opts["only"], opts["all_videos"]),
        "done_files": 0,
        "files": {},
        "loaded": {},
        "totals": {},
        "notes": [],
        "error": None,
        "options": {
            "out_dir": opts["out_dir"],
            "media_dir": opts["media_dir"],
            "only": opts["only"],
            "workers": opts["workers"],
            "all_videos": opts["all_videos"],
            "timeout": opts["timeout"],
        },
        "events": [],
        "seq": 0,
        "history_ids": list(history_ids or [None] * len(results)),
        # 与全局锁共用一把锁：notify 时调用方已持有 _LOCK
        "cond": threading.Condition(_LOCK),
    }
    with _LOCK:
        _TASKS[task_id] = task
    _log("创建下载任务 %s：%d 条结果，only=%s，目录 %s"
         % (task_id, len(results), opts["only"] or "全部", opts["media_dir"]))
    threading.Thread(target=_run_download, args=(task_id, results, opts),
                     name="bagaoji-download-%s" % task_id, daemon=True).start()
    return task_id


# ---------------------------------------------------------------- 转写任务

def _fmt_asr(task):
    """转写任务快照（调用方需持有 task["lock"]）。"""
    return {
        "id": task["id"],
        "status": task["status"],
        "stage": task["stage"],
        "title": task["title"],
        "created_at": task["created_at"],
        "ended_at": task["ended_at"],
        "transcript": task["transcript"],
        "usage": task["usage"],
        "model": task["model"],
        "error": task["error"],
    }


def _emit_asr(task, event):
    """写入转写任务事件流并唤醒 SSE 订阅者。"""
    with task["lock"]:
        task["seq"] += 1
        event["seq"] = task["seq"]
        task["events"].append(event)
        if len(task["events"]) > 2000:
            del task["events"][:500]
        task["cond"].notify_all()


def _run_asr(task_id, res):
    task = _ASR_TASKS.get(task_id)
    if task is None:
        return
    try:
        with _ASR_SEM:
            with task["lock"]:
                task["status"] = "running"
                task["stage"] = "preparing"
                task["cond"].notify_all()
            _emit_asr(task, {"type": "asr_status", "stage": "preparing",
                             "message": "正在下载视频并提取音轨…"})
            _log("转写任务 %s 开始：《%s》" % (task_id, task["title"]))

            def on_progress(ev):
                stage = ev.get("stage") or task["stage"]
                with task["lock"]:
                    task["stage"] = stage
                _emit_asr(task, {"type": "asr_status", "stage": stage,
                                 "message": ev.get("message") or ""})
                if ev.get("message"):
                    _log("  %s" % ev.get("message"))

            result = transcribe_media_result(res, progress=on_progress)
            try:
                history_db.save_transcript(res, result.get("text"))
            except Exception as e:               # noqa: BLE001 - 存文案失败不影响任务
                _log("写入转写文案失败：%s" % e)
            with task["lock"]:
                task["transcript"] = result.get("text")
                task["usage"] = result.get("usage")
                task["model"] = result.get("model")
                task["status"] = "done"
                task["stage"] = "done"
                task["ended_at"] = time.time()
            _emit_asr(task, {"type": "asr_done",
                             "transcript": result.get("text"),
                             "usage": result.get("usage"),
                             "model": result.get("model")})
            _log("转写完成：《%s》%d 字，模型 %s，用时 %.1f 秒"
                 % (task["title"], len(result.get("text") or ""),
                    result.get("model") or "-",
                    task["ended_at"] - task["created_at"]))
    except ASRError as e:
        with task["lock"]:
            task["status"] = "failed"
            task["stage"] = "failed"
            task["error"] = e.message
            task["ended_at"] = time.time()
        _emit_asr(task, {"type": "asr_error", "error": e.message})
        _log("转写失败：《%s》%s" % (task["title"], e.message))
    except Exception as e:                       # noqa: BLE001 - 任务边界
        _log("转写任务失败：%s\n%s" % (e, traceback.format_exc()))
        with task["lock"]:
            task["status"] = "failed"
            task["stage"] = "failed"
            task["error"] = "转写失败：%s" % e
            task["ended_at"] = time.time()
        _emit_asr(task, {"type": "asr_error", "error": task["error"]})
    finally:
        with task["lock"]:
            task["cond"].notify_all()
        _prune_asr_tasks()


def _prune_asr_tasks():
    with _ASR_LOCK:
        if len(_ASR_TASKS) <= MAX_ASR_TASKS:
            return
        finished = [t for t in _ASR_TASKS.values()
                    if t["status"] in ("done", "failed")]
        finished.sort(key=lambda t: t["created_at"])
        for t in finished[:max(0, len(_ASR_TASKS) - MAX_ASR_TASKS)]:
            _ASR_TASKS.pop(t["id"], None)


def _create_asr_task(res):
    task_id = uuid.uuid4().hex[:12]
    lock = threading.RLock()
    task = {
        "id": task_id,
        "status": "queued",
        "stage": "queued",
        "title": res.title or res.input_url,
        "created_at": time.time(),
        "ended_at": None,
        "transcript": None,
        "usage": None,
        "model": None,
        "error": None,
        "events": [],
        "seq": 0,
        "lock": lock,
        "cond": threading.Condition(lock),
    }
    with _ASR_LOCK:
        _ASR_TASKS[task_id] = task
    threading.Thread(target=_run_asr, args=(task_id, res),
                     name="bagaoji-asr-%s" % task_id, daemon=True).start()
    return task_id


# ---------------------------------------------------------------- 静态文件

_HINT_PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>扒稿机 · 本地工作台</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f1e7;
color:#211c15;font:15px/1.8 "PingFang SC",system-ui,sans-serif}
.card{max-width:640px;padding:40px 44px;background:#fffdf8;border:1px solid #e2d7c4;
border-radius:16px;box-shadow:0 20px 60px -40px rgba(33,28,21,.5)}
h1{font:600 28px/1.3 "Songti SC",serif;margin:0 0 8px}
code{font-family:"SF Mono",ui-monospace,monospace;background:#f3ede0;padding:2px 6px;border-radius:4px}
pre{background:#211c15;color:#f6f1e7;padding:16px 18px;border-radius:10px;overflow:auto}
a{color:#b8402a}
</style>
<div class="card"><h1>前端还没有构建</h1>
<p>后端 API 已在运行。构建一次前端，然后刷新本页：</p>
<pre>cd frontend
npm install
npm run build</pre>
<p>开发前端时也可以单独运行 <code>npm run dev</code>，并保持本服务在
<code>127.0.0.1:8765</code> 运行。</p>
<p><a href="/api/health">查看 API 状态</a></p></div></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "bagaoji/" + __version__
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------ 基础发送

    def log_message(self, fmt, *args):
        if _VERBOSE:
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
        if length > MAX_BODY:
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
                return self._json({
                    "ok": True,
                    "version": __version__,
                    "python": sys.version.split()[0],
                    "frontend_built": _resolve_dist().is_dir(),
                    "dist": str(_resolve_dist()),
                    "adapters": len(all_adapters()),
                    "asr": asr_ready(),
                    "summary": summarize_ready(),
                })
            if path == "/api/adapters":
                return self._json({
                    "adapters": available_adapters(),
                    "user_adapter_dir": USER_ADAPTER_DIR,
                })
            if path == "/api/platform-auth":
                return self._json(platform_auth.snapshot())
            if path.startswith("/api/platform-auth/"):
                rest = path[len("/api/platform-auth/"):].strip("/")
                parts = rest.split("/")
                if len(parts) == 3 and parts[1] == "qr":
                    return self._api_qr_poll(parts[0], parts[2])
                if len(parts) == 3 and parts[1] == "browser":
                    return self._api_browser_poll(parts[0], parts[2])
                raise ApiError("接口不存在", 404)
            if path == "/api/auth":
                snap = platform_auth.snapshot()
                saved = [p for p in snap["platforms"] if p["session_saved"]]
                return self._json({
                    "cookie_set": bool(saved),
                    "cookie_masked": saved[0]["cookie_masked"] if saved else mask(None),
                    "sources": available_sources(),
                    "guide": GUIDE,
                    "json_path": JSON_PATH,
                    "storage_path": snap["storage_path"],
                    "platforms": snap["platforms"],
                })
            if path == "/api/history":
                return self._api_history(query)
            if path.startswith("/api/history/"):
                history_id = _history_id(path)
                data = history_db.get_item(history_id)
                if not data:
                    raise ApiError("历史记录不存在", 404)
                return self._json(data)
            if path == "/api/tasks":
                with _LOCK:
                    items = [_fmt_task(t) for t in _TASKS.values()]
                items.sort(key=lambda t: t["created_at"], reverse=True)
                return self._json({"tasks": items})
            if path.startswith("/api/transcribe/"):
                rest = path[len("/api/transcribe/"):]
                if rest.endswith("/events"):
                    return self._sse_asr(rest[:-len("/events")])
                task = _ASR_TASKS.get(rest)
                if not task:
                    raise ApiError("转写任务不存在", 404)
                with task["lock"]:
                    return self._json(_fmt_asr(task))
            if path.startswith("/api/tasks/"):
                rest = path[len("/api/tasks/"):]
                if rest.endswith("/events"):
                    return self._sse(rest[:-len("/events")])
                task = _TASKS.get(rest)
                if not task:
                    raise ApiError("任务不存在", 404)
                with _LOCK:
                    return self._json(_fmt_task(task))
            if path.startswith("/api/"):
                raise ApiError("接口不存在", 404)
            return self._serve_static(path)
        except ApiError as e:
            return self._json({"error": e.message}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:                   # noqa: BLE001 - 服务边界
            _log("GET %s 失败：%s\n%s" % (path, e, traceback.format_exc()))
            return self._json({"error": str(e)}, 500)

    # ------------------------------------------------------------ POST

    def do_POST(self):
        path, _ = self._parts()
        try:
            data = self._read_json()
            if path == "/api/parse":
                return self._api_parse(data)
            if path == "/api/download":
                return self._api_download(data)
            if path == "/api/transcribe":
                return self._api_transcribe(data)
            if path == "/api/summarize":
                return self._api_summarize(data)
            if path == "/api/platform-auth/cookie":
                return self._api_platform_cookie(data)
            if path == "/api/platform-auth/refresh":
                return self._api_platform_refresh()
            if path.startswith("/api/platform-auth/"):
                rest = path[len("/api/platform-auth/"):].strip("/")
                parts = rest.split("/")
                if len(parts) == 2 and parts[1] == "verify":
                    return self._api_platform_verify(parts[0])
                if len(parts) == 2 and parts[1] == "logout":
                    return self._api_platform_logout(parts[0])
                if len(parts) == 3 and parts[1:] == ["qr", "start"]:
                    return self._api_qr_start(parts[0], data)
                if len(parts) == 3 and parts[1:] == ["browser", "start"]:
                    return self._api_browser_start(parts[0], data)
            raise ApiError("接口不存在", 404)
        except ApiError as e:
            return self._json({"error": e.message}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            return
        except Exception as e:                   # noqa: BLE001 - 服务边界
            _log("POST %s 失败：%s\n%s" % (path, e, traceback.format_exc()))
            return self._json({"error": str(e)}, 500)

    def do_DELETE(self):
        path, _ = self._parts()
        try:
            if path.startswith("/api/platform-auth/"):
                rest = path[len("/api/platform-auth/"):].strip("/")
                parts = rest.split("/")
                if len(parts) == 3 and parts[1] == "browser":
                    return self._api_browser_cancel(parts[0], parts[2])
            if path.startswith("/api/history/"):
                history_id = _history_id(path)
                if not history_db.delete_item(history_id):
                    raise ApiError("历史记录不存在", 404)
                return self._json({"ok": True})
            if path.startswith("/api/tasks/"):
                task_id = path[len("/api/tasks/"):]
                with _LOCK:
                    task = _TASKS.get(task_id)
                    if not task:
                        raise ApiError("任务不存在", 404)
                    if task["status"] not in ("done", "failed"):
                        raise ApiError("任务仍在运行，不能清除", 409)
                    _TASKS.pop(task_id, None)
                return self._json({"ok": True})
            raise ApiError("接口不存在", 404)
        except ApiError as e:
            return self._json({"error": e.message}, e.status)
        except Exception as e:                   # noqa: BLE001 - 服务边界
            return self._json({"error": str(e)}, 500)

    # ------------------------------------------------------------ 接口实现

    def _api_parse(self, data):
        urls = data.get("urls")
        if isinstance(urls, str):
            urls = [urls]
        if not urls:
            text = data.get("text") or ""
            urls = [line.strip() for line in str(text).splitlines() if line.strip()]
        urls = [str(u).strip() for u in (urls or []) if str(u).strip()]
        if not urls:
            raise ApiError("请至少提供一条链接或分享口令")
        if len(urls) > 20:
            raise ApiError("一次最多解析 20 条链接", 400)

        engine = data.get("engine") or None
        img_mode = data.get("img_mode") or "jpg"
        if img_mode not in ("jpg", "raw", "webp"):
            img_mode = "jpg"
        explicit_cookie = normalize(data.get("cookie"))

        started = time.time()
        _log("开始解析 %d 条链接（engine=%s）" % (len(urls), engine or "auto"))
        results = []
        for i, u in enumerate(urls, 1):
            try:
                r = parse(u, engine=engine, img_mode=img_mode, cookie=explicit_cookie)
                results.append(r)
                if r.ok:
                    _log("  %d/%d ✓ %s：%s" % (i, len(urls),
                                               r.platform_label or r.platform or "-",
                                               r.title or u))
                else:
                    _log("  %d/%d ✗ %s" % (i, len(urls), r.error or u))
            except Exception as e:               # noqa: BLE001 - 单条失败不中断
                results.append(MediaResult(input_url=u, error=str(e)))
                _log("  %d/%d ✗ %s：%s" % (i, len(urls), u, e))
        try:
            history_db.save_results(results)
        except Exception as e:                   # noqa: BLE001 - 存历史失败不影响解析
            _log("写入解析历史失败：%s" % e)
        payload = [r.to_dict() for r in results]
        ok_count = sum(1 for r in results if r.ok)
        _log("解析结束：成功 %d/%d，用时 %.1f 秒"
             % (ok_count, len(results), time.time() - started))
        return self._json({
            "ok": True,
            "results": payload,
            "summary": {
                "total": len(payload),
                "ok": ok_count,
                "elapsed": round(time.time() - started, 2),
            },
        })

    def _api_history(self, query):
        def _int(name, default, low, high):
            try:
                value = int((query.get(name) or [default])[0])
            except (TypeError, ValueError):
                value = default
            return max(low, min(high, value))

        limit = _int("limit", 20, 1, 100)
        offset = _int("offset", 0, 0, 10 ** 9)
        keyword = (query.get("keyword") or [""])[0]
        platform = (query.get("platform") or [""])[0]
        kind = (query.get("kind") or [""])[0]
        if kind not in ("video", "audio", "note"):
            kind = ""
        try:
            data = history_db.list_items(limit=limit, offset=offset,
                                         keyword=keyword, platform=platform,
                                         kind=kind)
        except Exception as e:                   # noqa: BLE001 - 服务边界
            raise ApiError("读取解析历史失败：%s" % e, 500)
        return self._json(data)

    def _api_download(self, data):
        raw_results = data.get("results") or []
        if not isinstance(raw_results, list) or not raw_results:
            raise ApiError("请先提供解析结果")
        if len(raw_results) > 20:
            raise ApiError("一次最多下载 20 条结果")
        results = [_result_from_payload(r) for r in raw_results]
        good = [r for r in results if r.ok and (r.video_streams or r.image_items
                                                or r.audio_url)]
        if not good:
            raise ApiError("这些结果里没有可下载的媒体")

        def _dir(value, default):
            p = os.path.expanduser(str(value or default)).strip()
            if not p:
                p = default
            return os.path.abspath(os.path.expanduser(p))

        out_dir = _dir(data.get("out_dir"), "~/Desktop/扒稿")
        media_dir = _dir(data.get("media_dir") or data.get("out_dir"), out_dir)
        only = data.get("only") or None
        if only not in (None, "video", "audio", "image"):
            raise ApiError("only 只能是 video / audio / image")
        try:
            workers = int(data.get("workers") or 4)
            timeout = int(data.get("timeout") or 120)
        except (TypeError, ValueError):
            raise ApiError("workers / timeout 必须是数字")
        workers = max(1, min(16, workers))
        timeout = max(5, min(900, timeout))
        all_videos = bool(data.get("all_videos"))

        try:
            os.makedirs(media_dir, exist_ok=True)
        except OSError as e:
            raise ApiError("无法创建目录 %s：%s" % (media_dir, e))

        opts = {
            "out_dir": out_dir,
            "media_dir": media_dir,
            "only": only,
            "workers": workers,
            "all_videos": all_videos,
            "timeout": timeout,
        }
        try:
            history_ids = [history_db.find_id(r) for r in good]
        except Exception as e:                   # noqa: BLE001 - 关联失败也能下载
            _log("查询历史记录失败：%s" % e)
            history_ids = [None] * len(good)

        task_id = _create_task(good, opts, history_ids)
        with _LOCK:
            snapshot = _fmt_task(_TASKS[task_id])
        return self._json({"ok": True, "task_id": task_id, "task": snapshot})

    def _api_transcribe(self, data):
        ready = asr_ready()
        if not ready["enabled"]:
            raise ApiError(ready["reason"], 400)
        raw = data.get("result")
        if not isinstance(raw, dict):
            raise ApiError("请先提供一条解析结果")
        res = _result_from_payload(raw)
        if not res.ok:
            raise ApiError("这条解析结果本身没有成功，无法转写")
        if not res.video_streams:
            raise ApiError("这条结果没有视频，无法转写")
        _log("收到转写请求：%s" % (res.title or res.input_url))
        task_id = _create_asr_task(res)
        task = _ASR_TASKS.get(task_id)
        snapshot = None
        if task:
            with task["lock"]:
                snapshot = _fmt_asr(task)
        return self._json({"ok": True, "task_id": task_id, "task": snapshot})

    def _api_summarize(self, data):
        ready = summarize_ready()
        if not ready["enabled"]:
            raise ApiError(ready["reason"], 400)
        raw = data.get("result")
        if not isinstance(raw, dict):
            raise ApiError("请先提供一条解析结果")
        res = _result_from_payload(raw)
        if not res.ok:
            raise ApiError("这条解析结果本身没有成功，无法总结")
        text = (res.transcript or res.desc or "").strip()
        if not text:
            if res.kind == "video":
                raise ApiError("这条视频还没有获取文案，请先提取视频文案再总结")
            raise ApiError("这条内容没有可总结的文案")
        started = time.time()
        _log("开始总结：《%s》（%d 字）" % (res.title or res.input_url, len(text)))
        try:
            result = summarize_text(text, title=res.title)
        except SummaryError as e:
            _log("总结失败：《%s》%s" % (res.title or res.input_url, e.message))
            raise ApiError(e.message, 502)
        summary = result.get("summary") or ""
        try:
            history_db.save_summary(res, summary)
        except Exception as e:                   # noqa: BLE001 - 存总结失败不影响返回
            _log("写入总结失败：%s" % e)
        _log("总结完成：《%s》%d 字，模型 %s，用时 %.1f 秒"
             % (res.title or res.input_url, len(summary),
                result.get("model") or "-", time.time() - started))
        return self._json({
            "ok": True,
            "summary": summary,
            "model": result.get("model"),
            "usage": result.get("usage"),
        })

    def _api_platform_cookie(self, data):
        try:
            platform = platform_auth.save_cookie(
                data.get("platform"),
                data.get("cookie"),
                remember=bool(data.get("remember", True)),
            )
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        _log("更新 %s 登录态：%s" % (platform["label"], platform["cookie_masked"]))
        return self._json({"ok": True, "platform": platform})

    def _api_platform_verify(self, platform):
        try:
            row = platform_auth.verify_platform(platform)
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        return self._json({"ok": True, "platform": row})

    def _api_platform_refresh(self):
        return self._json({"ok": True, **platform_auth.verify_all()})

    def _api_platform_logout(self, platform):
        try:
            row = platform_auth.logout(platform)
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        _log("已退出 %s 登录" % row["label"])
        return self._json({"ok": True, "platform": row})

    def _api_qr_start(self, platform, data):
        try:
            result = platform_auth.start_qr_login(
                platform, remember=bool(data.get("remember", True))
            )
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        return self._json({"ok": True, **result})

    def _api_qr_poll(self, platform, session_id):
        try:
            result = platform_auth.poll_qr_login(platform, session_id)
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        return self._json(result)

    def _api_browser_start(self, platform, data):
        try:
            result = platform_auth.start_browser_login(
                platform, remember=bool(data.get("remember", True))
            )
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        return self._json({"ok": True, **result})

    def _api_browser_poll(self, platform, session_id):
        try:
            result = platform_auth.poll_browser_login(platform, session_id)
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        return self._json(result)

    def _api_browser_cancel(self, platform, session_id):
        try:
            result = platform_auth.cancel_browser_login(platform, session_id)
        except platform_auth.PlatformAuthError as e:
            raise ApiError(str(e), 400)
        return self._json({"ok": True, **result})

    # ------------------------------------------------------------ SSE

    def _sse(self, task_id):
        task = _TASKS.get(task_id)
        if not task:
            raise ApiError("任务不存在", 404)
        return self._sse_task(task, _LOCK)

    def _sse_asr(self, task_id):
        task = _ASR_TASKS.get(task_id)
        if not task:
            raise ApiError("转写任务不存在", 404)
        return self._sse_task(task, task["lock"])

    def _sse_task(self, task, lock):
        try:
            since = int(self.headers.get("Last-Event-ID") or 0)
        except ValueError:
            since = 0
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            while True:
                with lock:
                    events = [e for e in task["events"] if e["seq"] > since]
                    finished = task["status"] in ("done", "failed")
                    stop = finished
                if events:
                    for e in events:
                        chunk = ("id: %d\nevent: %s\ndata: %s\n\n"
                                 % (e["seq"], e["type"],
                                    json.dumps(e, ensure_ascii=False)))
                        self.wfile.write(chunk.encode("utf-8"))
                        since = e["seq"]
                    self.wfile.flush()
                elif finished:
                    break
                else:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    with task["cond"]:
                        task["cond"].wait(1.0)
                if stop and not events:
                    break
            self.wfile.write(b"event: end\ndata: {}\n\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    # ------------------------------------------------------------ 静态

    def _serve_static(self, path):
        dist = _resolve_dist()
        if not dist.is_dir():
            body = _HINT_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        rel = urllib.parse.unquote(path.lstrip("/")) or "index.html"
        if rel.endswith("/"):
            rel += "index.html"
        target = (dist / rel).resolve()
        try:
            target.relative_to(dist.resolve())
        except ValueError:
            raise ApiError("非法路径", 403)
        if target.is_dir():
            target = target / "index.html"
        if not target.is_file():
            # hash 路由：未知路径统一回落到 index.html
            target = dist / "index.html"
            if not target.is_file():
                raise ApiError("文件不存在", 404)

        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",
                                                  "application/json"):
            ctype += "; charset=utf-8"
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if "/assets/" in ("/" + rel):
            self.send_header("Cache-Control", "public, max-age=31536000, immutable")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)


def make_server(host="127.0.0.1", port=8765, frontend=None):
    global _DIST
    if frontend:
        _DIST = Path(frontend).expanduser().resolve()
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    return httpd


def main(argv=None):
    global _VERBOSE
    ap = argparse.ArgumentParser(
        prog="bagaoji.server",
        description="扒稿机本地工作台：启动 API 与前端静态服务。")
    ap.add_argument("--host", default="127.0.0.1",
                    help="监听地址（默认 127.0.0.1，仅本机访问）")
    ap.add_argument("--port", type=int, default=8765, help="端口（默认 8765）")
    ap.add_argument("--frontend", metavar="DIR",
                    help="前端 dist 目录（默认 ../frontend/dist）")
    ap.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    ap.add_argument("--verbose", action="store_true",
                    help="打印 HTTP 请求行日志（操作记录默认会输出）")
    args = ap.parse_args(argv)
    _VERBOSE = args.verbose

    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print("⚠️ 正在监听 %s：本机上的其他设备将能访问此界面与你的 Cookie。"
              % args.host, file=sys.stderr)

    httpd = make_server(args.host, args.port, args.frontend)
    url = "http://%s:%d/" % ("127.0.0.1" if args.host in ("0.0.0.0", "::")
                             else args.host, args.port)
    dist = _resolve_dist()
    print("扒稿机本地工作台：%s" % url)
    print("  前端：%s" % ("已构建 %s" % dist if dist.is_dir()
                         else "未构建（先 cd frontend && npm install && npm run build）"))
    print("  API ：%sapi/health" % url)
    print("  退出：Ctrl+C")
    sys.stdout.flush()
    ready = asr_ready()
    _log("ASR：%s（模型 %s）"
         % ("可用" if ready["enabled"] else "不可用 - " + ready["reason"],
            ready["model"] or "未配置"))
    sm = summarize_ready()
    _log("AI 总结：%s（模型 %s）"
         % ("可用" if sm["enabled"] else "不可用 - " + sm["reason"],
            sm["model"] or "-"))
    _log("操作记录将打印在此终端。")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
