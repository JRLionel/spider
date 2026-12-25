"""百炼 HTTP 公共调用：语音转写与文案总结共用。

两处能力都走“带 Bearer Key 的 JSON POST + 把 HTTP 错误翻译成可照做的中文
提示 + 有限重试”。这里只保留最小公共层，业务异常类型与提示细节由调用方注入。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

__all__ = ["error_detail", "explain_http", "post_json", "retryable"]


def error_detail(body):
    """从百炼错误响应里提取可展示的细节文本。"""
    try:
        data = json.loads(body or "")
    except (ValueError, TypeError):
        return (body or "").strip()[:200]
    if not isinstance(data, dict):
        return (body or "").strip()[:200]
    error = data.get("error")
    if isinstance(error, dict):
        detail = error.get("message") or error.get("code") or ""
        if detail:
            return str(detail)
    detail = data.get("message") or data.get("code") or ""
    return str(detail) if detail else ""


def explain_http(code, body, service="请求"):
    """把通用 HTTP 状态码翻译成面向用户的提示。"""
    if code == 401:
        return "百炼 API Key 无效或已过期，请检查 backend/.env 的 DASHSCOPE_API_KEY"
    if code == 403:
        return "百炼拒绝了本次请求（余额不足或未开通该模型）：%s" % (
            error_detail(body) or "403")
    if code == 429:
        return "调用频率超限，请稍后再试"
    return "%s请求失败（HTTP %s）：%s" % (
        service, code, error_detail(body) or "未知错误")


def post_json(url, payload, api_key, error_cls, *, service="请求",
              extra_headers=None, timeout=120, explain=None):
    """发送 JSON POST；失败时抛出 ``error_cls(message)``。"""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": "Bearer %s" % api_key,
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        message = explain(e.code, body) if explain else explain_http(
            e.code, body, service=service)
        raise error_cls(message)
    except urllib.error.URLError as e:
        raise error_cls("无法连接百炼服务：%s" % (e.reason,))
    except (TimeoutError, OSError) as e:
        raise error_cls("请求百炼服务超时或网络异常：%s" % (e,))


def retryable(message):
    return any(k in message for k in ("超时", "网络异常", "无法连接",
                                      "HTTP 5", "频率超限", "HTTP 429"))
