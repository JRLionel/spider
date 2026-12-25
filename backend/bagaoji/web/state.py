"""Web 服务共享状态与通用工具。"""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

#: 请求体上限，防止误传大文件把内存打满
MAX_BODY = 2 * 1024 * 1024
#: 任务记录上限（超出后清理最旧的已结束任务）
MAX_TASKS = 50
#: 转写任务记录上限
MAX_ASR_TASKS = 20
#: 同时进行的转写任务数，避免触发接口限流
ASR_WORKERS = 2

LOCK = threading.RLock()
TASKS = {}
ASR_LOCK = threading.RLock()
ASR_TASKS = {}
ASR_SEM = threading.Semaphore(ASR_WORKERS)
_DIST = None
VERBOSE = False
_LOG_LOCK = threading.Lock()


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status
        self.message = message


def log(msg):
    stamp = time.strftime("%H:%M:%S")
    with _LOG_LOCK:
        print("[bagaoji %s] %s" % (stamp, msg), file=sys.stderr, flush=True)


def default_dist():
    # backend/bagaoji/web/state.py -> 仓库根/frontend/dist
    return Path(__file__).resolve().parents[3] / "frontend" / "dist"


def resolve_dist():
    return _DIST or default_dist()


def set_dist(frontend=None):
    global _DIST
    if frontend:
        _DIST = Path(frontend).expanduser().resolve()


def is_verbose():
    return VERBOSE


def set_verbose(value):
    global VERBOSE
    VERBOSE = bool(value)
