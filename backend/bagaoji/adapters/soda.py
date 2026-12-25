#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""汽水音乐专线（公用：短链 → track_id → 分享页内嵌 JSON）。

链路
----
    qishui.douyin.com/s/xxxx 短链
        --302-->  music.douyin.com/qishui/share/track?track_id=xxxx
        --移动端 UA-->  分享页 HTML
        --括号平衡截取-->  _ROUTER_DATA → loaderData.track_page.audioWithLyricsOption
        -->  trackName / artistName / coverURL / duration / url / lyrics.sentences

实测结论
--------
1. **必须用移动端 UA**。桌面 UA 拿到的页面里没有 `_ROUTER_DATA`，
   只有一份不含曲目数据的 `_SSR_DATA`。
2. **元信息、歌词、试听直链都在同一份 JSON 里**，不需要额外接口，
   也不需要任何签名或加密——`encrypt` 字段实测为 `false`。
3. **付费曲目只给试听片段**。实测《哪里都是你》`group_playable_level=pay`，
   `playable_range` 是 `{start: 130752, duration: 54912}`，即从 2 分 10 秒起
   的 60 秒试听，直链本身是完整可播的 m4a（约 0.97 MB）。因此结果里必须
   标出 `is_preview`，否则会把片段当成整首。
4. **直链不校验 Referer**，带不带 Referer 都是 200。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from ..access import set_access
from ..models import MediaResult, VideoStream
from ..textsource import set_lyric
from . import _common
from .base import Adapter

__all__ = ["SodaAdapter"]

UA_MOBILE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) "
             "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 "
             "Mobile/15E148 Safari/604.1")

SHORT_HOSTS = ("qishui.douyin.com",)
SHARE_URL = "https://music.douyin.com/qishui/share/track"
_ROUTER_KEY = "_ROUTER_DATA"


# ---------------------------------------------------------------- 基础

def host_of(url):
    return _common.host_of(url)


def is_short_url(url):
    return _common.is_host(url, SHORT_HOSTS)


def expand_short(url, timeout=25, hops=5):
    """跟随 302 拿到真实地址。

    只读 `Location`、不去拉最终页面：分享页又大又慢，拉它既浪费又容易超时。
    """
    return _common.expand_short(url, UA_MOBILE, timeout=timeout, hops=hops)


def track_id_of(url):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url or "").query)
    v = q.get("track_id") or []
    return v[0] if v and v[0].isdigit() else None


def ugc_video_id_of(url):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url or "").query)
    v = q.get("ugc_video_id") or []
    return v[0] if v and v[0].isdigit() else None


def parse_router_data(html):
    """从分享页 HTML 里取出 `_ROUTER_DATA` 并解析为 dict。"""
    i = html.find(_ROUTER_KEY)
    if i < 0:
        return None
    j = html.find("{", i)
    if j < 0:
        return None
    blob = _common.slice_json(html, j)
    if not blob:
        return None
    try:
        return json.loads(blob)
    except Exception:
        return None


def audio_option(data):
    """定位 `audioWithLyricsOption`（元信息 + 试听直链 + 歌词都在这里）。"""
    track_page = ((data or {}).get("loaderData") or {}).get("track_page") or {}
    option = track_page.get("audioWithLyricsOption")
    return option if isinstance(option, dict) else None


def video_option(data):
    """定位 `ugc_video_page.videoOptions`（含视频直链、标题与音轨的分享页）。"""
    page = ((data or {}).get("loaderData") or {}).get("ugc_video_page") or {}
    option = page.get("videoOptions")
    if isinstance(option, dict) and option.get("url"):
        return option
    return None


def _video_preview_info(option):
    """判断 ugc_video 的公开范围是整段还是试听片段。"""
    full_ms = int(float(option.get("duration") or 0) * 1000)
    start, end = option.get("previewStart"), option.get("previewEnd")
    dur = int((end - start) * 1000) if (start is not None and end is not None) else None
    if dur and full_ms and dur < full_ms - 1000:
        return {"is_preview": True, "start_ms": int(float(start or 0) * 1000),
                "duration_ms": dur, "full_duration_ms": full_ms}
    return {"is_preview": False, "full_duration_ms": full_ms or None}


def to_lrc(sentences):
    """把逐句歌词转成 LRC 文本。"""
    out = []
    for s in sentences or []:
        if not isinstance(s, dict):
            continue
        ms = int(s.get("startMs") or 0)
        text = s.get("text")
        if not text:
            text = "".join(w.get("text", "") for w in (s.get("words") or [])
                           if isinstance(w, dict))
        out.append("[%02d:%02d.%03d]%s" % (ms // 60000, (ms % 60000) // 1000,
                                          ms % 1000, text))
    return "\n".join(out)


def _preview_info(option):
    """判断直链是整首还是试听片段。"""
    full_ms = int(float(option.get("duration") or 0) * 1000)
    rng = option.get("playable_range") or {}
    start, dur = rng.get("start"), rng.get("duration")
    if dur is None:
        start = option.get("previewStart")
        end = option.get("previewEnd")
        dur = int((end - start) * 1000) if (start is not None and end is not None) else None
    if dur and full_ms and dur < full_ms - 1000:
        return {"is_preview": True, "start_ms": start, "duration_ms": dur,
                "full_duration_ms": full_ms}
    return {"is_preview": False, "full_duration_ms": full_ms or None}


def _cover(option, track_info):
    if option.get("coverURL"):
        return option["coverURL"]
    cov = ((track_info or {}).get("album") or {}).get("url_cover") or {}
    urls, uri = cov.get("urls") or [], cov.get("uri")
    if urls and uri:
        return "%s%s~c5_500x500.jpg" % (urls[0], uri)
    return None


# ---------------------------------------------------------------- 适配器

class SodaAdapter(Adapter):
    """汽水音乐专线：分享页内嵌 JSON 直取，免登录、免签名、免解密。"""

    name = "soda"
    label = "汽水音乐"
    domains = SHORT_HOSTS + ("music.douyin.com", "qishui.com")
    login_free = True
    note = "短链 → track_id → 分享页内嵌 JSON。免登录拿元信息、歌词与试听直链。"
    auth_hint = ("非必需。付费曲目免登录只给约 60 秒试听片段，"
                 "汽水 VIP 使用客户端专用鉴权，当前网页适配器尚未接入。")

    @classmethod
    def matches(cls, url):
        """除汽水域名外，也认 `douyin.com/qishui/...`，但不抢抖音普通链接。"""
        if super().matches(url):
            return True
        h = cls.host_of(url)
        if not (h == "douyin.com" or h.endswith(".douyin.com")):
            return False
        return "qishui" in (urllib.parse.urlparse(url or "").path or "")

    # ------------------------------------------------------------ 解析

    def parse(self, url, timeout=25, **opts):
        res = MediaResult(
            input_url=url, platform="soda", platform_label="汽水音乐",
            source="soda/share-page",
        )

        # 1) 取 track_id / ugc_video_id（短链先展开）
        target = url
        track_id = track_id_of(target)
        video_id = ugc_video_id_of(target)
        if not track_id and not video_id:
            try:
                target = expand_short(url, timeout=min(timeout, 25))
            except Exception as e:
                res.error = "短链展开失败：%s" % e
                return res
            track_id = track_id_of(target)
            video_id = ugc_video_id_of(target)
        if not track_id and not video_id:
            res.error = ("链接里没有找到 track_id 或 ugc_video_id。"
                         "请用汽水音乐 App 分享出来的链接"
                         "（形如 https://qishui.douyin.com/s/xxxx/）。")
            return res
        res.item_id = track_id or video_id
        if track_id:
            res.item_url = "%s?track_id=%s" % (SHARE_URL, track_id)
        elif "ugc_video" in target:
            res.item_url = target
        else:
            res.item_url = ("https://music.douyin.com/qishui/share/ugc_video"
                            "?ugc_video_id=%s" % video_id)

        # 2) 拉分享页（必须移动端 UA）
        try:
            headers = {
                "User-Agent": UA_MOBILE,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            }
            req = urllib.request.Request(res.item_url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                html = r.read().decode("utf-8", "replace")
        except Exception as e:
            res.error = "请求分享页失败：%s" % e
            return res

        # 3) 内嵌 JSON：曲目页 / 含视频的 ugc_video 分享页
        data = parse_router_data(html)
        option = audio_option(data)
        if option is not None:
            return self._parse_track(res, option, track_id or "")
        video = video_option(data)
        if video is not None:
            return self._parse_video(res, video)
        res.error = ("分享页里没有曲目数据（链接可能已失效，或页面结构已变）。"
                     "若桌面 UA 请求会走到这里——本专线只认移动端页面。")
        return res

    def _parse_track(self, res, option, track_id):
        """普通曲目分享页：元信息 + 歌词 + 音频直链。"""
        track_info = option.get("trackInfo") or {}
        artists = [a.get("name") for a in (track_info.get("artists") or [])
                   if isinstance(a, dict) and a.get("name")]

        res.ok = True
        res.kind = "audio"
        res.title = (option.get("trackName") or track_info.get("name") or "").strip() or None
        res.author = option.get("artistName") or " / ".join(artists) or None
        res.cover = _cover(option, track_info)
        res.duration = float(option.get("duration") or 0) or None
        res.audio_url = option.get("url") or None
        res.extra = {
            "album": (track_info.get("album") or {}).get("name"),
            "track_id": track_id,
            "playable_level": option.get("group_playable_level"),
            "encrypted": bool(option.get("encrypt")),
            "bit_rates": track_info.get("bit_rates"),
        }
        res.extra.update(_preview_info(option))

        lyric = to_lrc(((option.get("lyrics") or {}).get("sentences")) or [])
        set_lyric(res, lyric)

        if not res.audio_url:
            res.error = "元信息已取到，但页面没有给出试听直链。"
            set_access(
                res, "metadata_only",
                membership_required=str(option.get("group_playable_level") or "").lower()
                in ("pay", "vip"),
                message="仅取得公开元信息与歌词，页面没有给出可播放直链。",
            )
        elif res.extra.get("is_preview"):
            set_access(
                res, "preview",
                membership_required=True,
                message="平台只公开试听片段；不绕过会员或付费限制，下载会标注为试听。",
            )
        else:
            set_access(
                res, "full",
                message="平台公开分享页给出了完整可播直链。",
            )
        return res

    def _parse_video(self, res, option):
        """ugc_video 分享页：只给视频直链，音频在下载时从视频中提取。"""
        video_url = option.get("url") or None
        res.ok = True
        # 汽水音乐来源统一按音乐结果展示（只保留媒体）
        res.kind = "audio"
        res.title = (option.get("videoName") or "").strip() or None
        res.author = (option.get("artistName") or "").strip() or None
        res.cover = option.get("coverURL") or option.get("firstFrameURL") or None
        res.duration = float(option.get("duration") or 0) or None
        width = option.get("width")
        height = option.get("height")
        res.video_streams = [VideoStream(
            url=video_url,
            width=int(width) if width else None,
            height=int(height) if height else None,
            duration=res.duration,
            quality=("%sx%s" % (width, height)) if width and height else None,
        )]
        # 页面没有单独音频直链：音频入口指向同一个视频，下载时只提取原始音轨
        res.audio_url = video_url
        res.extra = {
            "page": "ugc_video",
            "track_id": str(option.get("video_id") or res.item_id or ""),
            "video_id": str(option.get("video_id") or ""),
            "width": width,
            "height": height,
            "playable_level": option.get("group_playable_level"),
            "audio_from_video": True,
            "audio_ext": ".m4a",
        }
        res.extra.update(_video_preview_info(option))
        if not video_url:
            res.error = "元信息已取到，但页面没有给出视频直链。"
            set_access(
                res, "metadata_only",
                membership_required=str(option.get("group_playable_level") or "").lower()
                in ("pay", "vip"),
                message="仅取得公开元信息，页面没有给出可播放直链。",
            )
        elif res.extra.get("is_preview"):
            set_access(
                res, "preview",
                membership_required=True,
                message="平台只公开试听片段；不绕过会员或付费限制，下载会标注为试听。",
            )
        else:
            set_access(
                res, "full",
                message="平台公开分享页给出了完整视频；音频下载时从视频中直接提取。",
            )
        return res
