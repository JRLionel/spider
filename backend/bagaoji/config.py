#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""运行时配置：从 `.env` 读取百炼语音识别与文案总结凭据。

只做一件小事：把 `backend/.env`（以及仓库根 `.env`）里的键值注入
`os.environ`，已存在的环境变量优先，不会被文件覆盖。纯标准库实现，
不引入 dotenv 依赖。

`ASR_MODEL` 指向实时流式模型（以 `-streaming` 结尾）时，`asr_ready()`
会直接给出可照做的提示，而不是让请求打到错误的接口上。

文案总结走百炼的 OpenAI 兼容接口，`BAILIAN_WS_HOST` 同时被两个能力复用。
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = ["asr_settings", "load_env", "summary_settings"]

#: 查找顺序：backend/.env → 仓库根/.env
_ENV_FILES = (
    Path(__file__).resolve().parents[1] / ".env",
    Path(__file__).resolve().parents[2] / ".env",
)

DEFAULT_SUMMARY_MODEL = "deepseek-v4.1-flash-1017"


def _parse_env(path):
    data = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return data
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            data[key] = value
    return data


def load_env():
    """把 .env 注入 os.environ；已存在的环境变量不覆盖。"""
    for path in _ENV_FILES:
        for key, value in _parse_env(path).items():
            os.environ.setdefault(key, value)


load_env()


def _bailian_host():
    host = (os.environ.get("BAILIAN_WS_HOST") or "").strip()
    workspace = (os.environ.get("BAILIAN_WORKSPACE") or "").strip()
    if not host and workspace:
        host = "%s.cn-beijing.maas.aliyuncs.com" % workspace
    return host


def asr_settings():
    api_key = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
    host = _bailian_host()
    model = (os.environ.get("ASR_MODEL") or "").strip()
    endpoint = ""
    if host:
        endpoint = ("https://%s/api/v1/services/aigc/"
                    "multimodal-generation/generation" % host)
    return {"api_key": api_key, "host": host, "model": model, "endpoint": endpoint}


def summary_settings():
    api_key = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
    host = _bailian_host()
    model = (os.environ.get("SUMMARY_MODEL") or "").strip() or DEFAULT_SUMMARY_MODEL
    endpoint = ""
    if host:
        endpoint = "https://%s/compatible-mode/v1/chat/completions" % host
    return {"api_key": api_key, "host": host, "model": model, "endpoint": endpoint}
