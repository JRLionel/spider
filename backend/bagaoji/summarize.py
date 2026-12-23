#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文案总结：把笔记正文或视频转写稿交给百炼，生成中文要点总结。

链路
----
    文案 --OpenAI 兼容 Chat--> 百炼 deepseek-v4.1-flash-1017 --> 总结文本

为什么用 OpenAI 兼容接口
------------------------
百炼的兼容接口就是标准 Chat Completions 形态，用 urllib 拼一个 JSON 请求
即可，不需要任何第三方 SDK，符合本项目的「纯标准库」约束。业务空间专属
域名 `https://{WorkspaceId}.cn-beijing.maas.aliyuncs.com` 与语音转写共用。

几个约定
--------
1. **只在用户点击时调用**：解析、下载、转写都不会自动触发总结，避免无谓
   消耗额度。
2. **默认关闭思考**：`enable_thinking=False`，总结类任务不需要思维链，
   响应更快、更省 Token。
3. **原文超长时截断**：单次输入限制在 6 万字以内，超出部分截掉并在提示词
   里注明，避免请求体过大。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from .config import summary_settings

__all__ = ["SummaryError", "summarize_ready", "summarize_text"]

#: 单次提交给模型的原文上限（字符）
MAX_INPUT_CHARS = 60000
#: 总结输出上限（含思维链；默认已关闭思考）
MAX_OUTPUT_TOKENS = 2000

_SYSTEM_PROMPT = (
    "你是一名中文内容编辑，擅长把口语化的视频文案和笔记正文整理成"
    "清晰易读的要点总结。只输出总结本身，不要复述原文，也不要解释"
    "你的思考过程。"
)


class SummaryError(Exception):
    """面向终端用户的总结错误，消息可直接展示。"""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------- 环境

def summarize_ready():
    """返回总结能力状态，供 `/api/health` 与前端按钮判断。"""
    cfg = summary_settings()
    reason = ""
    if not cfg["api_key"]:
        reason = "未配置 DASHSCOPE_API_KEY（backend/.env）"
    elif not cfg["endpoint"]:
        reason = "未配置 BAILIAN_WS_HOST 或 BAILIAN_WORKSPACE（backend/.env）"
    return {
        "enabled": not reason,
        "model": cfg["model"],
        "key_set": bool(cfg["api_key"]),
        "reason": reason,
    }


# ---------------------------------------------------------------- HTTP

def _explain_http(code, body):
    detail = ""
    try:
        data = json.loads(body)
        error = data.get("error")
        if isinstance(error, dict):
            detail = error.get("message") or error.get("code") or ""
        if not detail:
            detail = data.get("message") or data.get("code") or ""
    except (ValueError, TypeError):
        detail = (body or "").strip()[:200]
    if code == 401:
        return "百炼 API Key 无效或已过期，请检查 backend/.env 的 DASHSCOPE_API_KEY"
    if code == 403:
        return "百炼拒绝了本次请求（余额不足或未开通该模型）：%s" % (detail or "403")
    if code == 429:
        return "调用频率超限，请稍后再试"
    return "总结请求失败（HTTP %s）：%s" % (code, detail or "未知错误")


def _post_json(url, payload, api_key, timeout=120):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": "Bearer %s" % api_key,
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise SummaryError(_explain_http(e.code, e.read().decode("utf-8", "replace")))
    except urllib.error.URLError as e:
        raise SummaryError("无法连接百炼服务：%s" % (e.reason,))
    except (TimeoutError, OSError) as e:
        raise SummaryError("请求百炼服务超时或网络异常：%s" % (e,))


def _retryable(message):
    return any(k in message for k in ("超时", "网络异常", "无法连接",
                                      "HTTP 5", "频率超限", "HTTP 429"))


# ---------------------------------------------------------------- 提示词

def _user_prompt(title, text, truncated):
    parts = ["请总结以下内容，用简体中文输出，控制在 400 字以内。", ""]
    if title:
        parts.append("标题：%s" % title)
        parts.append("")
    parts.append("正文：")
    parts.append(text)
    if truncated:
        parts.append("")
        parts.append("（原文过长，以上仅为前 %d 字。）" % MAX_INPUT_CHARS)
    parts += [
        "",
        "输出格式：",
        "- 先用一句话概括核心内容；",
        "- 再用 3-5 个要点列出关键信息，每条一行；",
        "- 如果原文有明确的行动建议或金句，最后单独列出。",
    ]
    return "\n".join(parts)


# ---------------------------------------------------------------- 总结

def summarize_text(text, title=None, retries=1):
    """调用百炼 OpenAI 兼容接口生成总结。

    :return: `{"summary", "model", "usage", "request_id"}`
    """
    text = (text or "").strip()
    if not text:
        raise SummaryError("没有可总结的文案")

    ready = summarize_ready()
    if not ready["enabled"]:
        raise SummaryError(ready["reason"])
    cfg = summary_settings()

    truncated = len(text) > MAX_INPUT_CHARS
    payload = {
        "model": cfg["model"],
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _user_prompt(
                (title or "").strip(), text[:MAX_INPUT_CHARS], truncated)},
        ],
        "temperature": 0.3,
        "max_completion_tokens": MAX_OUTPUT_TOKENS,
        "enable_thinking": False,
    }

    resp, last = None, None
    for attempt in range(max(1, retries + 1)):
        try:
            resp = _post_json(cfg["endpoint"], payload, cfg["api_key"])
            break
        except SummaryError as e:
            last = e
            if attempt >= retries or not _retryable(e.message):
                raise
            time.sleep(1.5)
    if resp is None:
        raise last or SummaryError("总结请求失败")

    choices = resp.get("choices") or []
    choice = (choices[0] if choices else {}) or {}
    message = choice.get("message") or {}
    summary = (message.get("content") or "").strip()
    if not summary:
        finish = choice.get("finish_reason")
        hint = "（输出被截断）" if finish == "length" else ""
        raise SummaryError("模型没有返回总结内容%s，请稍后重试" % hint)
    return {
        "summary": summary,
        "model": cfg["model"],
        "usage": resp.get("usage") or {},
        "request_id": resp.get("id"),
    }
