#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""抖音公开作品专线（短链 / 分享链接 → 公开详情接口）。

链路参考开源项目 ``jiuhunwl/short_videos`` 的免 Cookie 解析思路，但保持
本项目“只用公开接口、不绕过私密/付费内容”的边界：

    v.douyin.com 短链
        --302-->  /video/{aweme_id} 或 /note/{aweme_id}
        --移动端 UA-->  api.amemv.com/aweme/v1/aweme/detail/
        --> video.bit_rate / play_addr（视频）
        --> images[]（图集原图与实况视频）

该公开详情接口不需要 Cookie、登录或签名，因此这里不读取用户的登录态。
私密作品、仅好友可见作品、付费或平台明确拦截的内容不会因此变得可访问。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from ..access import set_access
from ..models import ImageItem, MediaResult, VideoStream
from .base import Adapter

__all__ = ["DouyinAdapter"]

UA_MOBILE = (
    "Mozilla/5.0 (Linux; Android 13; 2210132C Build/TKQ1.220829.002) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 "
    "Mobile Safari/537.36"
)
UA_DESKTOP = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)

SHORT_HOSTS = ("v.douyin.com",)
DETAIL_API = "https://api.amemv.com/aweme/v1/aweme/detail/"
ORIGINAL_PLAY_API = "https://aweme.snssdk.com/aweme/v1/play/"

_AWEME_ID_RE = re.compile(r"\d{15,20}")
_PATH_ID_RE = re.compile(
    r"/(?:video|note|share/video|share/note)/(\d{15,20})(?:[/?#]|$)", re.I
)


# ---------------------------------------------------------------- 基础

def host_of(url):
    return (urllib.parse.urlparse(url or "").hostname or "").lower()


def is_short_url(url):
    h = host_of(url)
    return any(h == d or h.endswith("." + d) for d in SHORT_HOSTS)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_NO_REDIRECT = urllib.request.build_opener(_NoRedirect)


def expand_short(url, timeout=20, hops=5):
    """只读 302 Location 展开短链，不拉最终视频页。"""
    current = url
    for _ in range(hops):
        req = urllib.request.Request(current, headers={"User-Agent": UA_DESKTOP})
        try:
            with _NO_REDIRECT.open(req, timeout=timeout) as r:
                return r.geturl() or current
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if not loc:
                raise
            current = urllib.parse.urljoin(current, loc)
    return current


def aweme_id_of(url):
    """从短链展开后的作品地址中提取 15～20 位作品 ID。"""
    text = url or ""
    m = _PATH_ID_RE.search(text)
    if m:
        return m.group(1)
    parsed = urllib.parse.urlparse(text)
    query = urllib.parse.parse_qs(parsed.query)
    for key in ("aweme_id", "modal_id", "vid", "item_id"):
        for value in query.get(key) or []:
            if _AWEME_ID_RE.fullmatch(str(value)):
                return str(value)
    path = urllib.parse.unquote(parsed.path or "").rstrip("/")
    tail = path.rsplit("/", 1)[-1] if path else ""
    if tail.endswith(".html"):
        tail = tail[:-5]
    return tail if _AWEME_ID_RE.fullmatch(tail) else None


def _as_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _https(url):
    value = str(url or "").strip()
    if value.startswith("http://"):
        return "https://" + value[len("http://"):]
    return value


def _clean_play_url(url):
    """把带水印的 playwm 路径归一为公开播放路径。"""
    return _https(url).replace("playwm", "play")


def _url_list(node):
    if isinstance(node, dict):
        values = node.get("url_list") or node.get("urlList") or []
        return [_https(v) for v in values if isinstance(v, str) and v]
    if isinstance(node, list):
        return [_https(v) for v in node if isinstance(v, str) and v]
    return []


def _api_detail(aweme_id, aid, timeout, cookie=None):
    query = urllib.parse.urlencode({
        "aweme_id": aweme_id,
        "aid": aid,
        "device_platform": "web",
        "version_code": "190500",
        "version_name": "19.5.0",
    })
    headers = {
        "User-Agent": UA_MOBILE,
        "Accept": "application/json, text/plain, */*",
    }
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(DETAIL_API + "?" + query, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    if _as_int(data.get("status_code")) != 0:
        raise ValueError("详情接口 status_code=%s" % data.get("status_code"))
    detail = data.get("aweme_detail")
    if not isinstance(detail, dict) or not detail:
        raise ValueError("详情接口未返回作品数据")
    if str(detail.get("aweme_id")) != str(aweme_id):
        raise ValueError("详情接口返回的作品 ID 不匹配")
    return detail


def fetch_detail(aweme_id, timeout=20, cookie=None):
    """先取视频详情；图集/实况缺少媒体信息时再换 aid 重试。"""
    errors = []
    for aid in ("392139", "6383"):
        try:
            detail = _api_detail(aweme_id, aid, timeout, cookie=cookie)
        except Exception as e:                 # noqa: BLE001 - 尝试下一个公开入口
            errors.append(str(e))
            continue
        images = detail.get("images") or detail.get("image_list")
        if images or _has_video(detail):
            return detail
        errors.append("详情缺少媒体字段")
    raise RuntimeError("；".join(errors) or "公开详情接口未返回作品")


def _has_video(detail):
    video = detail.get("video") or {}
    return bool(video.get("bit_rate") or video.get("bitRateList")
                or video.get("play_addr") or video.get("playAddr")
                or video.get("uri") or video.get("playApi"))


# ---------------------------------------------------------------- 媒体提取

def _rate_rows(video):
    rows = video.get("bit_rate") or video.get("bitRateList") or []
    rows = [r for r in rows if isinstance(r, dict)]
    return sorted(
        rows,
        key=lambda r: _as_float(r.get("bit_rate") or r.get("bitRate")) or 0,
        reverse=True,
    )


def _rate_urls(row):
    urls = []
    play_addr = row.get("play_addr") or {}
    urls.extend(_url_list(play_addr))
    for item in row.get("playAddr") or []:
        if isinstance(item, dict) and item.get("src"):
            urls.append(_https(item["src"]))
    return list(dict.fromkeys(_clean_play_url(u) for u in urls if u))


def _video_id(video):
    for node in (video.get("play_addr") or {}, video):
        if isinstance(node, dict) and node.get("uri"):
            return str(node["uri"])
    for item in video.get("playAddr") or []:
        if isinstance(item, dict) and item.get("uri"):
            return str(item["uri"])
    return None


def video_streams(detail):
    """提取视频档位；优先使用公开播放接口，再以各码率直链作备用。"""
    video = detail.get("video") or {}
    duration_ms = _as_float(video.get("duration"))
    duration = duration_ms / 1000.0 if duration_ms and duration_ms >= 1000 else duration_ms
    streams = []
    seen = set()

    rows = _rate_rows(video)
    primary_vid = _video_id(video)
    if primary_vid:
        base = ORIGINAL_PLAY_API + "?" + urllib.parse.urlencode({
            "video_id": primary_vid,
            "ratio": "default",
            "line": "0",
        })
        backups = []
        for row in rows:
            backups.extend(_rate_urls(row))
        backups.extend(_clean_play_url(u) for u in _url_list(video.get("play_addr")))
        backups = list(dict.fromkeys(u for u in backups if u and u != base))[:4]
        streams.append(VideoStream(
            url=base,
            quality="original",
            width=_as_int(video.get("width")),
            height=_as_int(video.get("height")),
            size=_as_int(video.get("data_size")),
            duration=duration,
            backups=backups,
        ))
        seen.add(base)

    for row in rows:
        urls = _rate_urls(row)
        if not urls:
            continue
        play_addr = row.get("play_addr") or {}
        width = _as_int(play_addr.get("width") or row.get("width"))
        height = _as_int(play_addr.get("height") or row.get("height"))
        quality = row.get("gear_name") or row.get("gearName")
        stream = VideoStream(
            url=urls[0],
            quality=quality,
            width=width,
            height=height,
            size=_as_int(play_addr.get("data_size") or row.get("data_size")),
            duration=duration,
            backups=[u for u in urls[1:] if u != urls[0]][:4],
        )
        if stream.url not in seen:
            streams.append(stream)
            seen.add(stream.url)

    if not streams:
        urls = _clean_play_url_list(video.get("play_addr"))
        for item in video.get("playAddr") or []:
            if isinstance(item, dict) and item.get("src"):
                urls.append(_clean_play_url(item["src"]))
        urls = list(dict.fromkeys(urls))
        if urls:
            streams.append(VideoStream(
                url=urls[0],
                quality=(video.get("gear_name") or video.get("gearName")),
                width=_as_int(video.get("width")),
                height=_as_int(video.get("height")),
                size=_as_int(video.get("data_size")),
                duration=duration,
                backups=urls[1:5],
            ))
    return streams[:6]


def _clean_play_url_list(node):
    return [_clean_play_url(u) for u in _url_list(node) if u]


def _image_entries(detail):
    images = detail.get("images") or detail.get("image_list") or []
    items, live = [], []
    for node in images:
        if not isinstance(node, dict):
            continue
        urls = _url_list(node)
        url = (node.get("urlList") or [None])[0] or (urls[0] if urls else None)
        url = _https(url)
        if not url:
            continue
        video = node.get("video") or {}
        live_urls = _clean_play_url_list(video.get("play_addr"))
        for addr in video.get("playAddr") or []:
            if isinstance(addr, dict) and addr.get("src"):
                live_urls.append(_clean_play_url(addr["src"]))
        play_api = video.get("playApi")
        if isinstance(play_api, str) and play_api:
            live_urls.append(_clean_play_url(play_api))
        live_url = live_urls[0] if live_urls else None
        items.append(ImageItem(
            url=url,
            width=_as_int(node.get("width")),
            height=_as_int(node.get("height")),
            fallback_url=urls[-1] if len(urls) > 1 else None,
            live_photo=bool(live_url),
        ))
        if live_url:
            live.append({"image": url, "video": live_url})
    return items, live


def _cover(detail, images):
    video = detail.get("video") or {}
    for node in (
        video.get("origin_cover"),
        video.get("originCover"),
        detail.get("cover"),
        video.get("cover"),
    ):
        urls = _url_list(node)
        if urls:
            return urls[0]
    if isinstance(video.get("originCover"), str):
        return _https(video["originCover"])
    return images[0].url if images else None


def _stats(detail):
    source = detail.get("statistics") or {}
    out = {}
    for key, label in (
        ("play_count", "播放"),
        ("digg_count", "点赞"),
        ("comment_count", "评论"),
        ("share_count", "分享"),
        ("collect_count", "收藏"),
    ):
        value = source.get(key)
        if value not in (None, "", 0, "0"):
            out[label] = str(value)
    return out


def _music(detail):
    music = detail.get("music") or {}
    play = _url_list(music.get("play_url"))
    cover = _url_list(music.get("cover_thumb") or music.get("cover_thumb_medium"))
    return {
        "title": music.get("title") or music.get("music_name"),
        "author": music.get("author") or music.get("owner_nickname"),
        "url": play[0] if play else None,
        "cover": cover[0] if cover else None,
    }


# ---------------------------------------------------------------- 适配器

class DouyinAdapter(Adapter):
    """抖音公开作品：免 Cookie 解析视频、图集与实况。"""

    name = "douyin"
    label = "抖音"
    domains = ("douyin.com", "iesdouyin.com")
    login_free = True
    note = "公开分享链接 → 详情接口。免登录、免 Cookie 解析视频、图集与实况直链。"
    auth_hint = "无需登录。只解析平台公开的作品；私密、仅好友可见或付费内容不会绕过。"

    @classmethod
    def matches(cls, url):
        """汽水音乐也在 douyin.com 下，不能抢走 music/qishui 链接。"""
        if not super().matches(url):
            return False
        parsed = urllib.parse.urlparse(url or "")
        host = (parsed.hostname or "").lower()
        path = (parsed.path or "").lower()
        if host == "music.douyin.com" or host == "qishui.douyin.com":
            return False
        return "qishui" not in path

    def parse(self, url, timeout=20, **opts):
        res = MediaResult(
            input_url=url,
            platform=self.name,
            platform_label=self.label,
            source="douyin/public-detail",
        )
        cookie = self.cookie(**opts)

        target = url
        aweme_id = aweme_id_of(target)
        if is_short_url(target) or not aweme_id:
            try:
                target = expand_short(target, timeout=min(timeout, 20))
            except Exception as e:               # noqa: BLE001 - 面向用户返回错误
                res.error = "短链展开失败：%s" % e
                return res
            aweme_id = aweme_id_of(target)
        if not aweme_id:
            res.error = "链接里没有找到抖音作品 ID，请使用 App 分享出来的作品链接。"
            return res

        try:
            detail = fetch_detail(aweme_id, timeout=timeout, cookie=cookie)
        except Exception as e:                   # noqa: BLE001
            res.error = ("公开详情接口没有返回该作品（可能已删除、设为私密，"
                         "或平台风控）：%s" % e)
            return res

        images, live = _image_entries(detail)
        streams = [] if images else video_streams(detail)
        author = detail.get("author") or {}
        res.item_id = aweme_id
        res.kind = "note" if images else "video"
        res.item_url = "https://www.douyin.com/%s/%s" % (
            "note" if images else "video", aweme_id
        )
        res.title = (detail.get("desc") or "").strip()[:120] or None
        res.desc = (detail.get("desc") or "").strip() or None
        res.author = author.get("nickname")
        res.cover = _cover(detail, images)
        duration = _as_float((detail.get("video") or {}).get("duration"))
        res.duration = duration / 1000.0 if duration and duration >= 1000 else duration
        res.image_items = images
        res.video_streams = streams
        res.stats = _stats(detail)
        res.extra = {
            "aweme_id": aweme_id,
            "music": _music(detail),
            "login_free": True,
            "login_used": bool(cookie),
        }
        if live:
            res.extra["live_photos"] = live
        set_access(
            res, "full",
            message="平台公开作品，免登录即可解析。",
        )

        if not streams and not images:
            res.ok = True
            set_access(
                res, "metadata_only",
                message="仅取到公开元信息，没有可下载媒体。",
            )
        else:
            res.ok = True
            if res.kind == "video":
                res.extra["asr_required"] = True
        return res
