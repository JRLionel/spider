#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取网易云音乐账号的「我喜欢的音乐」列表。

由前端传入当前浏览器保存的网易云登录态 Cookie，只读取歌曲元信息（歌名、
歌手、专辑、封面、时长），不下载音频，也不绕过会员/版权限制。后端不缓存
也不持久化列表数据，每次调用都实时抓取；由前端在一次网站会话内复用内存
里的结果。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

__all__ = ["NeteaseLikedError", "list_liked"]

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
REFERER = "https://music.163.com/"
ACCOUNT_API = "https://music.163.com/api/nuser/account/get"
PLAYLIST_API = "https://music.163.com/api/user/playlist"
DETAIL_API = "https://music.163.com/api/v6/playlist/detail"
LIKE_API = "https://music.163.com/api/song/like/get"
SONG_DETAIL_API = "https://music.163.com/api/song/detail"

LIKE_SPECIAL_TYPE = 5
DETAIL_CHUNK = 200


class NeteaseLikedError(Exception):
    """可直接展示给用户的错误。"""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = message
        self.status = status


# ---------------------------------------------------------------- 请求

def _request_json(url, cookie, timeout=20):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": REFERER,
        "Cookie": cookie,
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        raise NeteaseLikedError("网易云接口请求失败（HTTP %s）" % e.code, 502)
    except Exception as e:                       # noqa: BLE001 - 网络边界
        raise NeteaseLikedError("网易云接口请求失败：%s" % e, 502)
    try:
        payload = json.loads(raw)
    except ValueError:
        raise NeteaseLikedError("网易云返回了非 JSON 响应", 502)
    if not isinstance(payload, dict):
        raise NeteaseLikedError("网易云返回了异常响应", 502)
    return payload


def _check_code(payload, default_message):
    code = payload.get("code")
    if code == 200:
        return payload
    if code in (301, 250):
        raise NeteaseLikedError("网易云登录态已失效，请到设置页重新登录", 401)
    message = payload.get("message") or payload.get("msg") or default_message
    raise NeteaseLikedError("读取网易云喜欢列表失败：%s" % message, 502)


# ---------------------------------------------------------------- 会话

def _account(cookie, timeout=20):
    payload = _request_json(ACCOUNT_API, cookie, timeout=timeout)
    account = payload.get("account") or {}
    profile = payload.get("profile") or {}
    uid = str(account.get("id") or "")
    if not uid:
        raise NeteaseLikedError("网易云登录态已失效，请到设置页重新登录", 401)
    name = profile.get("nickname") or account.get("userName") or ""
    return uid, name


# ---------------------------------------------------------------- 数据抓取

def _song_item(song):
    album = song.get("al") or song.get("album") or {}
    artists = song.get("ar") or song.get("artists") or []
    song_id = str(song.get("id") or "")
    duration = song.get("dt") or song.get("duration") or 0
    return {
        "id": song_id,
        "name": (song.get("name") or "").strip(),
        "artists": [
            a.get("name") for a in artists
            if isinstance(a, dict) and a.get("name")
        ],
        "album": (album.get("name") or "").strip(),
        "cover": album.get("picUrl") or "",
        "duration": round(duration / 1000.0, 3) or None,
        "fee": song.get("fee"),
        "url": "https://music.163.com/song?id=%s" % song_id,
    }


def _liked_playlist(cookie, uid, timeout=20):
    query = urllib.parse.urlencode({"uid": uid, "limit": 1000, "offset": 0})
    payload = _check_code(
        _request_json("%s?%s" % (PLAYLIST_API, query), cookie, timeout=timeout),
        "获取用户歌单失败",
    )
    playlists = [p for p in (payload.get("playlist") or []) if isinstance(p, dict)]
    liked = next(
        (p for p in playlists if p.get("specialType") == LIKE_SPECIAL_TYPE),
        None,
    )
    if liked is None:
        liked = next(
            (
                p for p in playlists
                if str(p.get("userId")) == uid and "喜欢" in str(p.get("name") or "")
            ),
            None,
        )
    if liked is None:
        raise NeteaseLikedError(
            "没有找到「我喜欢的音乐」歌单，请确认网易云登录态有效", 401
        )
    return liked


def _fetch_by_like_ids(cookie, uid, timeout=20):
    """歌单详情未返回全部曲目时，按喜欢 id 列表分批补全。"""
    payload = _check_code(
        _request_json("%s?uid=%s" % (LIKE_API, uid), cookie, timeout=timeout),
        "获取喜欢歌曲失败",
    )
    ids = [str(i) for i in (payload.get("ids") or []) if str(i).isdigit()]
    songs = {}
    for start in range(0, len(ids), DETAIL_CHUNK):
        chunk = ids[start:start + DETAIL_CHUNK]
        query = urllib.parse.urlencode({"ids": json.dumps(chunk)})
        detail = _check_code(
            _request_json("%s?%s" % (SONG_DETAIL_API, query), cookie, timeout=timeout),
            "获取歌曲详情失败",
        )
        for song in detail.get("songs") or []:
            if isinstance(song, dict) and song.get("id"):
                songs[str(song["id"])] = _song_item(song)
    return [songs[song_id] for song_id in ids if song_id in songs]


def _fetch_tracks(cookie, playlist, uid, timeout=20):
    playlist_id = str(playlist.get("id"))
    count = int(playlist.get("trackCount") or 0)
    query = urllib.parse.urlencode({"id": playlist_id, "n": 100000, "s": 8})
    payload = _check_code(
        _request_json("%s?%s" % (DETAIL_API, query), cookie, timeout=timeout),
        "获取歌单歌曲失败",
    )
    detail = payload.get("playlist") or {}
    tracks = [
        t for t in (detail.get("tracks") or [])
        if isinstance(t, dict) and t.get("id")
    ]
    items = [_song_item(t) for t in tracks]
    if count and len(items) < count:
        try:
            fallback = _fetch_by_like_ids(cookie, uid, timeout=timeout)
        except NeteaseLikedError:
            fallback = []
        if len(fallback) > len(items):
            items = fallback
    return items


def _fetch_account_liked(cookie, timeout=20):
    """校验登录态并拉取完整喜欢列表。"""
    uid, name = _account(cookie, timeout=timeout)
    playlist = _liked_playlist(cookie, uid, timeout=timeout)
    items = _fetch_tracks(cookie, playlist, uid, timeout=timeout)
    return {
        "uid": uid,
        "name": name,
        "fetched_at": time.time(),
        "items": items,
        "playlist": {
            "id": str(playlist.get("id") or ""),
            "name": playlist.get("name") or "我喜欢的音乐",
            "track_count": int(playlist.get("trackCount") or len(items)),
        },
    }


# ---------------------------------------------------------------- 对外

def list_liked(offset=0, limit=50, keyword="", timeout=20, cookie=None):
    try:
        offset = max(0, int(offset))
    except (TypeError, ValueError):
        offset = 0
    try:
        limit = max(1, min(100000, int(limit)))
    except (TypeError, ValueError):
        limit = 50
    keyword = str(keyword or "").strip()

    if not cookie:
        raise NeteaseLikedError("请先在设置页登录网易云音乐，再查看喜欢列表", 401)
    data = _fetch_account_liked(cookie, timeout=timeout)

    items = data["items"]
    if keyword:
        needle = keyword.casefold()
        items = [
            item for item in items
            if needle in item["name"].casefold()
            or needle in item["album"].casefold()
            or any(needle in artist.casefold() for artist in item["artists"])
        ]

    total = len(items)
    page = items[offset:offset + limit]
    playlist = data["playlist"]
    return {
        "ok": True,
        "account": {"id": data["uid"], "name": data["name"]},
        "playlist": {
            "id": playlist["id"],
            "name": playlist["name"],
            "track_count": playlist["track_count"],
            "url": "https://music.163.com/#/playlist?id=%s" % playlist["id"],
        },
        "total": total,
        "liked_total": len(data["items"]),
        "offset": offset,
        "limit": limit,
        "items": page,
        "fetched_at": data["fetched_at"],
    }
