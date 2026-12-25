"""任务进度的 SSE 推送。"""

from __future__ import annotations

import json


def stream_task(handler, task, lock):
    """把任务事件流写给客户端，直到任务结束或连接断开。"""
    try:
        since = int(handler.headers.get("Last-Event-ID") or 0)
    except ValueError:
        since = 0
    handler.send_response(200)
    handler.send_header("Content-Type", "text/event-stream; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Connection", "close")
    handler.end_headers()
    handler.close_connection = True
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
                    handler.wfile.write(chunk.encode("utf-8"))
                    since = e["seq"]
                handler.wfile.flush()
            elif finished:
                break
            else:
                handler.wfile.write(b": ping\n\n")
                handler.wfile.flush()
                with task["cond"]:
                    task["cond"].wait(1.0)
            if stop and not events:
                break
        handler.wfile.write(b"event: end\ndata: {}\n\n")
        handler.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, OSError):
        return
