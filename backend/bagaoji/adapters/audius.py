#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audius 官方公开音乐接口适配器。

Audius 的播放授权由平台公开 API 给出，不需要账号、Cookie 或会员。这里只接受
``is_streamable=true`` 且未被门控的曲目；平台标为付费/门控的内容保持元信息，
不做绕权处理。
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

from ..access import set_access
from ..models import MediaResult
from .base import Adapter

__all__ = ["AudiusAdapter"]

API_ROOT = "https://api.audius.co/v1"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _get_json(url, timeout=20):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json",
        "Referer": "https://audius.co/",
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def resolve_track(url, timeout=20):
    query = urllib.parse.urlencode({"url": url, "app_name": "bagaoji"})
    payload = _get_json(API_ROOT + "/resolve?" + query, timeout=timeout)
    rows = payload.get("data") or []
    track = rows[0] if isinstance(rows, list) and rows else rows
    if not isinstance(track, dict) or not track.get("id"):
        raise ValueError("官方接口没有返回曲目")
    return track


def _artwork(track):
    art = track.get("artwork") or {}
    return art.get("1000x1000") or art.get("480x480") or art.get("150x150")


def _stream_url(track):
    stream = track.get("stream") or {}
    url = stream.get("url")
    if url:
        return url
    track_id = track.get("id")
    if track_id:
        return API_ROOT + "/tracks/%s/stream?app_name=bagaoji" % urllib.parse.quote(
            str(track_id)
        )
    return None


def _is_gated(track):
    return bool(track.get("is_stream_gated") or track.get("stream_conditions"))


def _is_unavailable(track):
    return bool(track.get("is_available") is False or track.get("is_streamable") is False)


class AudiusAdapter(Adapter):
    """Audius 官方公开曲目：免登录、免会员、不触碰门控音频。"""

    name = "audius"
    label = "Audius"
    domains = ("audius.co",)
    login_free = True
    note = "官方公开 API。免登录、免会员解析允许串流的曲目与下载直链。"
    auth_hint = "无需登录或会员；平台标为门控/付费的曲目只保留公开元信息。"

    def parse(self, url, timeout=20, **opts):
        res = MediaResult(
            input_url=url,
            platform=self.name,
            platform_label=self.label,
            source="audius/public-api",
        )
        try:
            track = resolve_track(url, timeout=timeout)
        except Exception as e:                   # noqa: BLE001 - 用户可读错误
            res.error = "Audius 公开接口解析失败：%s" % e
            return res

        track_id = str(track.get("id"))
        user = track.get("user") or {}
        permalink = track.get("permalink") or ""
        res.ok = True
        res.kind = "audio"
        res.item_id = track_id
        res.item_url = (
            "https://audius.co" + permalink
            if permalink.startswith("/")
            else permalink or url
        )
        res.title = (track.get("title") or "").strip() or None
        res.desc = (track.get("description") or "").strip() or None
        res.author = (
            user.get("name") or user.get("handle") or track.get("artist") or None
        )
        res.cover = _artwork(track)
        res.duration = float(track.get("duration") or 0) or None
        res.stats = {
            label: str(track.get(key))
            for key, label in (
                ("play_count", "播放"),
                ("favorite_count", "收藏"),
                ("repost_count", "分享"),
            )
            if track.get(key) not in (None, "", 0, "0")
        }
        res.extra = {
            "track_id": track_id,
            "genre": track.get("genre"),
            "mood": track.get("mood"),
            "release_date": track.get("release_date"),
            "is_stream_gated": bool(track.get("is_stream_gated")),
            "login_free": True,
        }

        if _is_gated(track):
            set_access(
                res, "metadata_only",
                membership_required=True,
                message="该曲目受平台门控，仅展示公开元信息，不获取受保护音频。",
            )
        elif _is_unavailable(track):
            set_access(
                res, "metadata_only",
                message="该曲目当前不可公开串流，仅保留已公开的元信息。",
            )
        else:
            res.audio_url = _stream_url(track)
            if res.audio_url:
                set_access(
                    res, "full",
                    message="Audius 官方公开曲目，免登录即可播放与下载。",
                )
            else:
                set_access(
                    res, "metadata_only",
                    message="官方接口未给出公开串流地址。",
                )
        return res
