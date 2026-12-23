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
from ..models import MediaResult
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
    return (urllib.parse.urlparse(url or "").hostname or "").lower()


def _match_host(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def is_short_url(url):
    return _match_host(host_of(url), SHORT_HOSTS)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_NO_REDIRECT = urllib.request.build_opener(_NoRedirect)


def expand_short(url, timeout=25, hops=5):
    """跟随 302 拿到真实地址。

    只读 `Location`、不去拉最终页面：分享页又大又慢，拉它既浪费又容易超时。
    """
    current = url
    for _ in range(hops):
        req = urllib.request.Request(current, headers={"User-Agent": UA_MOBILE})
        try:
            with _NO_REDIRECT.open(req, timeout=timeout) as r:
                return r.geturl() or current
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if not loc:
                raise
            current = urllib.parse.urljoin(current, loc)
    return current


def track_id_of(url):
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url or "").query)
    v = q.get("track_id") or []
    return v[0] if v and v[0].isdigit() else None


def _slice_json(s, start):
    """从 `s[start]`（应为 `{`）起按大括号平衡截出 JSON，跳过字符串内部。"""
    depth, in_str, quote, esc = 0, False, "", False
    for i in range(start, len(s)):
        c = s[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == quote:
                in_str = False
            continue
        if c in ('"', "'"):
            in_str, quote = True, c
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[start:i + 1]
    return None


def parse_router_data(html):
    """从分享页 HTML 里取出 `_ROUTER_DATA` 并解析为 dict。"""
    i = html.find(_ROUTER_KEY)
    if i < 0:
        return None
    j = html.find("{", i)
    if j < 0:
        return None
    blob = _slice_json(html, j)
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

        # 1) 取 track_id（短链先展开）
        target = url
        track_id = track_id_of(target)
        if not track_id:
            try:
                target = expand_short(url, timeout=min(timeout, 25))
            except Exception as e:
                res.error = "短链展开失败：%s" % e
                return res
            track_id = track_id_of(target)
        if not track_id:
            res.error = ("链接里没有找到 track_id。请用汽水音乐 App 分享出来的链接"
                         "（形如 https://qishui.douyin.com/s/xxxx/）。")
            return res
        res.item_id = track_id
        res.item_url = "%s?track_id=%s" % (SHARE_URL, track_id)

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

        # 3) 内嵌 JSON
        data = parse_router_data(html)
        option = audio_option(data)
        if option is None:
            res.error = ("分享页里没有曲目数据（链接可能已失效，或页面结构已变）。"
                         "若桌面 UA 请求会走到这里——本专线只认移动端页面。")
            return res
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
        if lyric:
            res.extra["lyric"] = lyric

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
