"""媒体可访问状态。

适配器用同一套结构说明“拿到的是什么”，避免把试听片段误当成完整歌曲，
也避免把需要登录或会员权限的内容描述成匿名可用。
"""

from __future__ import annotations

__all__ = ["MODES", "access_info", "set_access"]

MODES = ("full", "preview", "metadata_only")


def access_info(mode, *, login_required=False, membership_required=False,
                message=None):
    """构造写入 ``MediaResult.extra['access']`` 的结构。"""
    if mode not in MODES:
        raise ValueError("unknown access mode: %s" % mode)
    return {
        "mode": mode,
        "login_required": bool(login_required),
        "membership_required": bool(membership_required),
        "message": (message or "").strip() or None,
    }


def set_access(res, mode, *, login_required=False, membership_required=False,
               message=None):
    """把统一的可访问状态写进解析结果的 ``extra``。"""
    res.extra["access"] = access_info(
        mode,
        login_required=login_required,
        membership_required=membership_required,
        message=message,
    )
    return res.extra["access"]
