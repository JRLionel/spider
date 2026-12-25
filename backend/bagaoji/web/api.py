"""业务接口实现：解析、下载、转写、总结与平台登录。

后端不持久化任何用户数据：解析历史 / 下载记录 / 登录态全部由前端保存在
浏览器本地存储里，这里只做无状态计算并返回结果。每个函数只处理数据并
返回可直接序列化的对象，HTTP 细节留在 handler.py。
"""

from __future__ import annotations

import os
import sys
import time

from .. import __version__
from .. import platform_auth
from ..adapters import USER_ADAPTER_DIR, all_adapters
from ..asr import asr_ready
from ..auth import GUIDE, JSON_PATH, available_sources, mask, normalize
from ..engine import available_adapters, parse
from ..models import MediaResult
from ..netease_liked import NeteaseLikedError, list_liked as list_liked_songs
from ..summarize import SummaryError, summarize_ready, summarize_text
from ..textsource import content_text, label_of, text_source
from . import asr_tasks, state, tasks
from .state import ApiError, log


# ---------------------------------------------------------------- GET

def health():
    dist = state.resolve_dist()
    return {
        "ok": True,
        "version": __version__,
        "python": sys.version.split()[0],
        "frontend_built": dist.is_dir(),
        "dist": str(dist),
        "adapters": len(all_adapters()),
        "asr": asr_ready(),
        "summary": summarize_ready(),
    }


def adapters():
    return {
        "adapters": available_adapters(),
        "user_adapter_dir": USER_ADAPTER_DIR,
    }


def auth_info():
    snap = platform_auth.snapshot({})
    saved = [p for p in snap["platforms"] if p["session_saved"]]
    return {
        "cookie_set": bool(saved),
        "cookie_masked": saved[0]["cookie_masked"] if saved else mask(None),
        "sources": available_sources(),
        "guide": GUIDE,
        "json_path": JSON_PATH,
        "storage_path": snap["storage_path"],
        "platforms": snap["platforms"],
    }


def netease_liked(data):
    cookie = normalize(data.get("cookie"))
    try:
        return list_liked_songs(
            offset=data.get("offset") or 0,
            limit=data.get("limit") or 50,
            keyword=data.get("keyword") or "",
            cookie=cookie,
        )
    except NeteaseLikedError as e:
        raise ApiError(e.message, e.status)


def tasks_list():
    with state.LOCK:
        items = [tasks.fmt_task(t) for t in state.TASKS.values()]
    items.sort(key=lambda t: t["created_at"], reverse=True)
    return {"tasks": items}


def download_task(task_id):
    task = state.TASKS.get(task_id)
    if not task:
        raise ApiError("任务不存在", 404)
    with state.LOCK:
        return tasks.fmt_task(task)


def delete_task(task_id):
    with state.LOCK:
        task = state.TASKS.get(task_id)
        if not task:
            raise ApiError("任务不存在", 404)
        if task["status"] not in ("done", "failed"):
            raise ApiError("任务仍在运行，不能清除", 409)
        state.TASKS.pop(task_id, None)
    return {"ok": True}


def asr_task(task_id):
    task = state.ASR_TASKS.get(task_id)
    if not task:
        raise ApiError("转写任务不存在", 404)
    with task["lock"]:
        return asr_tasks.fmt_asr(task)


# ---------------------------------------------------------------- POST

def parse_links(data):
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
    cookies = {}
    raw_cookies = data.get("cookies")
    if isinstance(raw_cookies, dict):
        for name, value in raw_cookies.items():
            cleaned = normalize(value)
            if cleaned:
                cookies[str(name).strip().lower()] = cleaned

    started = time.time()
    log("开始解析 %d 条链接（engine=%s）" % (len(urls), engine or "auto"))
    results = []
    for i, u in enumerate(urls, 1):
        try:
            r = parse(u, engine=engine, img_mode=img_mode,
                      cookie=explicit_cookie, cookies=cookies)
            results.append(r)
            if r.ok:
                log("  %d/%d ✓ %s：%s" % (i, len(urls),
                                          r.platform_label or r.platform or "-",
                                          r.title or u))
            else:
                log("  %d/%d ✗ %s" % (i, len(urls), r.error or u))
        except Exception as e:                   # noqa: BLE001 - 单条失败不中断
            results.append(MediaResult(input_url=u, error=str(e)))
            log("  %d/%d ✗ %s：%s" % (i, len(urls), u, e))
    payload = [r.to_dict() for r in results]
    ok_count = sum(1 for r in results if r.ok)
    log("解析结束：成功 %d/%d，用时 %.1f 秒"
        % (ok_count, len(results), time.time() - started))
    return {
        "ok": True,
        "results": payload,
        "summary": {
            "total": len(payload),
            "ok": ok_count,
            "elapsed": round(time.time() - started, 2),
        },
    }


def download_create(data):
    raw_results = data.get("results") or []
    if not isinstance(raw_results, list) or not raw_results:
        raise ApiError("请先提供解析结果")
    if len(raw_results) > 20:
        raise ApiError("一次最多下载 20 条结果")
    results = [tasks.result_from_payload(r) for r in raw_results]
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
    task_id = tasks.create_task(good, opts)
    with state.LOCK:
        snapshot = tasks.fmt_task(state.TASKS[task_id])
    return {"ok": True, "task_id": task_id, "task": snapshot}


def transcribe_create(data):
    ready = asr_ready()
    if not ready["enabled"]:
        raise ApiError(ready["reason"], 400)
    raw = data.get("result")
    if not isinstance(raw, dict):
        raise ApiError("请先提供一条解析结果")
    res = tasks.result_from_payload(raw)
    if not res.ok:
        raise ApiError("这条解析结果本身没有成功，无法转写")
    if not res.video_streams:
        raise ApiError("这条结果没有视频，无法转写")
    if (res.transcript or "").strip():
        source = label_of(text_source(res))
        raise ApiError("这条结果已有%s文案，无需再转写"
                       % (source or "现成"), 400)
    log("收到转写请求：%s" % (res.title or res.input_url))
    task_id = asr_tasks.create_asr_task(res)
    task = state.ASR_TASKS.get(task_id)
    snapshot = None
    if task:
        with task["lock"]:
            snapshot = asr_tasks.fmt_asr(task)
    return {"ok": True, "task_id": task_id, "task": snapshot}


def summarize(data):
    ready = summarize_ready()
    if not ready["enabled"]:
        raise ApiError(ready["reason"], 400)
    raw = data.get("result")
    if not isinstance(raw, dict):
        raise ApiError("请先提供一条解析结果")
    res = tasks.result_from_payload(raw)
    if not res.ok:
        raise ApiError("这条解析结果本身没有成功，无法总结")
    text, _source = content_text(res)
    if not text:
        if res.kind == "video":
            raise ApiError("这条视频还没有获取文案，请先提取视频文案再总结")
        raise ApiError("这条内容没有可总结的文案")
    started = time.time()
    log("开始总结：《%s》（%d 字）" % (res.title or res.input_url, len(text)))
    try:
        result = summarize_text(text, title=res.title)
    except SummaryError as e:
        log("总结失败：《%s》%s" % (res.title or res.input_url, e.message))
        raise ApiError(e.message, 502)
    summary = result.get("summary") or ""
    log("总结完成：《%s》%d 字，模型 %s，用时 %.1f 秒"
        % (res.title or res.input_url, len(summary),
           result.get("model") or "-", time.time() - started))
    return {
        "ok": True,
        "summary": summary,
        "model": result.get("model"),
        "usage": result.get("usage"),
    }


# ---------------------------------------------------------------- 平台登录

def _records_of(data):
    records = data.get("records")
    if not isinstance(records, dict):
        return {}
    return {
        str(name).strip().lower(): record
        for name, record in records.items()
        if isinstance(record, dict)
    }


def platform_auth_snapshot(data):
    return platform_auth.snapshot(_records_of(data))


def platform_cookie(data):
    try:
        row, record = platform_auth.build_cookie_record(
            data.get("platform"),
            data.get("cookie"),
            remember=bool(data.get("remember", True)),
        )
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
    log("验证 %s 登录态：%s" % (row["label"], row["cookie_masked"]))
    return {"ok": True, "platform": row, "record": record}


def platform_verify(platform, data):
    try:
        row, record = platform_auth.verify_record(platform, data.get("record"))
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
    return {"ok": True, "platform": row, "record": record}


def platform_refresh(data):
    try:
        snap, records = platform_auth.verify_records(_records_of(data))
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
    return {"ok": True, **snap, "records": records}


def platform_logout(platform):
    try:
        row = platform_auth.logout(platform)
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
    log("已退出 %s 登录" % row["label"])
    return {"ok": True, "platform": row}


def platform_qr_start(platform, data):
    try:
        result = platform_auth.start_qr_login(
            platform, remember=bool(data.get("remember", True))
        )
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
    return {"ok": True, **result}


def platform_qr_poll(platform, session_id):
    try:
        return platform_auth.poll_qr_login(platform, session_id)
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)


def platform_browser_start(platform, data):
    try:
        result = platform_auth.start_browser_login(
            platform, remember=bool(data.get("remember", True))
        )
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
    return {"ok": True, **result}


def platform_browser_poll(platform, session_id):
    try:
        return platform_auth.poll_browser_login(platform, session_id)
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)


def platform_browser_cancel(platform, session_id):
    try:
        result = platform_auth.cancel_browser_login(platform, session_id)
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
    return {"ok": True, **result}


def platform_browser_input(platform, session_id, data):
    event = data.get("event") if isinstance(data.get("event"), dict) else data
    try:
        return platform_auth.browser_login_input(platform, session_id, event)
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)


def platform_browser_frames(platform, session_id):
    try:
        return platform_auth.browser_login_frames(platform, session_id)
    except platform_auth.PlatformAuthError as e:
        raise ApiError(str(e), 400)
