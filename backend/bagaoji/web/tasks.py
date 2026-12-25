"""下载任务：进度事件、落盘记录与任务快照。"""

from __future__ import annotations

import threading
import time
import traceback
import uuid

from ..downloader import download_media, human
from ..models import ImageItem, MediaResult, VideoStream
from . import state
from .state import ApiError, log


def fmt_task(task):
    """任务快照（调用方需持有 state.LOCK）。"""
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


def emit(task, event):
    """写入任务事件流并唤醒所有 SSE 订阅者。"""
    with state.LOCK:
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
        log("  ↓ 下载 %s" % (event.get("name") or event.get("kind") or "文件"))
    elif etype == "file_done":
        name = event.get("name") or event.get("kind") or "文件"
        if event.get("error"):
            log("  ✗ %s 失败：%s" % (name, event.get("error")))
        else:
            log("  ✓ %s（%s）" % (name, human(event.get("bytes") or 0)))


def result_from_payload(d):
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


def planned_files(results, only, all_videos):
    n = 0
    for res in results:
        if only in (None, "video"):
            n += min(len(res.video_streams or []), 4 if all_videos else 1)
        if only == "audio" and (res.audio_url or res.video_streams):
            n += 1
        elif only in (None, "audio") and res.audio_url:
            n += 1
        if only in (None, "image"):
            n += len(res.image_items or [])
    return n


def run_download(task_id, results, opts):
    task = state.TASKS.get(task_id)
    if task is None:
        return
    with state.LOCK:
        task["status"] = "running"
        task["cond"].notify_all()
    log("下载任务 %s 开始：%d 条结果 → %s"
        % (task_id, len(results), opts["media_dir"]))
    try:
        for idx, res in enumerate(results, 1):
            emit(task, {"type": "result_start", "result_index": idx,
                        "title": res.title or res.input_url})

            def on_progress(ev, _idx=idx):
                ev = dict(ev)
                ev["result_index"] = _idx
                emit(task, ev)

            saved = download_media(
                res, opts["media_dir"], timeout=opts["timeout"], verbose=False,
                image_workers=opts["workers"], all_videos=opts["all_videos"],
                only=opts["only"], progress=on_progress,
            )
            if not saved:
                emit(task, {"type": "notice", "result_index": idx,
                            "message": "《%s》没有可下载的媒体（可能是纯文字笔记）"
                                       % (res.title or res.input_url)})
            emit(task, {"type": "result_done", "result_index": idx,
                        "title": res.title or res.input_url})
        with state.LOCK:
            task["status"] = "done"
    except Exception as e:                       # noqa: BLE001 - 任务边界
        log("下载任务失败：%s\n%s" % (e, traceback.format_exc()))
        with state.LOCK:
            task["status"] = "failed"
            task["error"] = str(e)
    finally:
        with state.LOCK:
            task["ended_at"] = time.time()
            emit(task, {"type": "task_done", "status": task["status"],
                        "error": task["error"]})
            task["cond"].notify_all()
            snapshot = {
                "status": task["status"],
                "error": task["error"],
                "ended_at": task["ended_at"],
            }
        prune_tasks()
        log("下载任务 %s %s，用时 %.1f 秒"
            % (task_id, "完成" if snapshot["status"] == "done" else "失败",
               snapshot["ended_at"] - task["created_at"]))


def prune_tasks():
    with state.LOCK:
        finished = [t for t in state.TASKS.values()
                    if t["status"] in ("done", "failed")]
        if len(state.TASKS) <= state.MAX_TASKS:
            return
        finished.sort(key=lambda t: t["created_at"])
        for t in finished[:max(0, len(state.TASKS) - state.MAX_TASKS)]:
            state.TASKS.pop(t["id"], None)


def create_task(results, opts):
    task_id = uuid.uuid4().hex[:12]
    task = {
        "id": task_id,
        "status": "queued",
        "created_at": time.time(),
        "ended_at": None,
        "titles": [r.title or r.input_url for r in results],
        "planned_files": planned_files(results, opts["only"], opts["all_videos"]),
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
        # 与全局锁共用一把锁：notify 时调用方已持有 state.LOCK
        "cond": threading.Condition(state.LOCK),
    }
    with state.LOCK:
        state.TASKS[task_id] = task
    log("创建下载任务 %s：%d 条结果，only=%s，目录 %s"
        % (task_id, len(results), opts["only"] or "全部", opts["media_dir"]))
    threading.Thread(target=run_download, args=(task_id, results, opts),
                     name="bagaoji-download-%s" % task_id, daemon=True).start()
    return task_id
