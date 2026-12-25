"""转写任务：队列与进度事件。"""

from __future__ import annotations

import threading
import time
import traceback
import uuid

from ..asr import ASRError, transcribe_media_result
from . import state
from .state import log


def fmt_asr(task):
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


def emit_asr(task, event):
    """写入转写任务事件流并唤醒 SSE 订阅者。"""
    with task["lock"]:
        task["seq"] += 1
        event["seq"] = task["seq"]
        task["events"].append(event)
        if len(task["events"]) > 2000:
            del task["events"][:500]
        task["cond"].notify_all()


def run_asr(task_id, res):
    task = state.ASR_TASKS.get(task_id)
    if task is None:
        return
    try:
        with state.ASR_SEM:
            with task["lock"]:
                task["status"] = "running"
                task["stage"] = "preparing"
                task["cond"].notify_all()
            emit_asr(task, {"type": "asr_status", "stage": "preparing",
                            "message": "正在下载视频并提取音轨…"})
            log("转写任务 %s 开始：《%s》" % (task_id, task["title"]))

            def on_progress(ev):
                stage = ev.get("stage") or task["stage"]
                with task["lock"]:
                    task["stage"] = stage
                emit_asr(task, {"type": "asr_status", "stage": stage,
                                "message": ev.get("message") or ""})
                if ev.get("message"):
                    log("  %s" % ev.get("message"))

            result = transcribe_media_result(res, progress=on_progress)
            with task["lock"]:
                task["transcript"] = result.get("text")
                task["usage"] = result.get("usage")
                task["model"] = result.get("model")
                task["status"] = "done"
                task["stage"] = "done"
                task["ended_at"] = time.time()
            emit_asr(task, {"type": "asr_done",
                            "transcript": result.get("text"),
                            "usage": result.get("usage"),
                            "model": result.get("model")})
            log("转写完成：《%s》%d 字，模型 %s，用时 %.1f 秒"
                % (task["title"], len(result.get("text") or ""),
                   result.get("model") or "-",
                   task["ended_at"] - task["created_at"]))
    except ASRError as e:
        with task["lock"]:
            task["status"] = "failed"
            task["stage"] = "failed"
            task["error"] = e.message
            task["ended_at"] = time.time()
        emit_asr(task, {"type": "asr_error", "error": e.message})
        log("转写失败：《%s》%s" % (task["title"], e.message))
    except Exception as e:                       # noqa: BLE001 - 任务边界
        log("转写任务失败：%s\n%s" % (e, traceback.format_exc()))
        with task["lock"]:
            task["status"] = "failed"
            task["stage"] = "failed"
            task["error"] = "转写失败：%s" % e
            task["ended_at"] = time.time()
        emit_asr(task, {"type": "asr_error", "error": task["error"]})
    finally:
        with task["lock"]:
            task["cond"].notify_all()
        prune_asr_tasks()


def prune_asr_tasks():
    with state.ASR_LOCK:
        if len(state.ASR_TASKS) <= state.MAX_ASR_TASKS:
            return
        finished = [t for t in state.ASR_TASKS.values()
                    if t["status"] in ("done", "failed")]
        finished.sort(key=lambda t: t["created_at"])
        for t in finished[:max(0, len(state.ASR_TASKS) - state.MAX_ASR_TASKS)]:
            state.ASR_TASKS.pop(t["id"], None)


def create_asr_task(res):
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
    with state.ASR_LOCK:
        state.ASR_TASKS[task_id] = task
    threading.Thread(target=run_asr, args=(task_id, res),
                     name="bagaoji-asr-%s" % task_id, daemon=True).start()
    return task_id
