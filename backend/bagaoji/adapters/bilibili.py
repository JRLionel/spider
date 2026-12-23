#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""哔哩哔哩专线（公用：短链 → BV/av → view + playurl）。

链路
----
    b23.tv / bili2233.cn / bili.im 短链
        --302-->  bilibili.com/video/BVxxxxxxxxxx
        --BV 号-->  x/web-interface/view（标题 / UP 主 / 封面 / 分 P 列表）
        --每个 cid-->  x/player/playurl?platform=html5（mp4 直链）

实测结论
--------
1. **免登录可用，但画质被限档**。匿名请求 `accept_quality` 只有 64 / 16
   （720P / 360P），1080P 及以上要登录态，所以 `auth_hint` 写明这一点。
2. **直链不校验 Referer**。实测不带 Referer、或拿 b23.tv 当 Referer 都是 206，
   因此下载器不用为它改动。
3. **风控表现为 HTTP 412 或 code -352/-509**。匿名请求偶发被拦，此时补一个
   真实 buvid（`x/frontend/finger/spi` 取 b_3 / b_4）重试一次即可。
4. **分 P 必须逐个 cid 取直链**，view 接口只给 cid，不给播放地址。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request

from ..access import set_access
from ..models import MediaResult, VideoStream
from .base import Adapter

__all__ = ["BilibiliAdapter"]

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_14_6) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

SHORT_HOSTS = ("b23.tv", "bili2233.cn", "bili.im")
VIEW_API = "https://api.bilibili.com/x/web-interface/view"
PLAY_API = "https://api.bilibili.com/x/player/playurl"
SPI_API = "https://api.bilibili.com/x/frontend/finger/spi"

_BVID_RE = re.compile(r"(BV[0-9A-Za-z]{10})")
_AVID_RE = re.compile(r"(?:^|/|[?&])av(\d+)", re.I)

#: 匿名可取的最高画质（qn）。112=1080P 高码率，匿名时服务端会自己降档
DEFAULT_QN = 112

_RISK_CODES = (-352, -412, -509)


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
    """跟随 302 拿到真实视频页地址。

    必须用 GET：bili2233.cn 对 HEAD 直接返回 -404。
    只读 `Location`、不拉最终页面，省一次大页面请求。
    """
    current = url
    for _ in range(hops):
        req = urllib.request.Request(current, headers={"User-Agent": UA})
        try:
            with _NO_REDIRECT.open(req, timeout=timeout) as r:
                return r.geturl() or current
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if not loc:
                raise
            current = urllib.parse.urljoin(current, loc)
    return current


def video_id_of(url):
    """从地址里抽 BV 号或 av 号，返回 `(bvid, aid)`。"""
    text = url or ""
    m = _BVID_RE.search(text)
    if m:
        return m.group(1), None
    m = _AVID_RE.search(text)
    if m:
        return None, m.group(1)
    return None, None


def _api_get(url, timeout=20, cookie=None):
    headers = {
        "User-Agent": UA,
        "Referer": "https://www.bilibili.com/",
        "Accept": "application/json, text/plain, */*",
    }
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _buvid_cookie(timeout=15):
    """取一个真实 buvid，用于绕过匿名风控。取不到返回 `None`。"""
    try:
        data = _api_get(SPI_API, timeout=timeout)
        b3 = (data.get("data") or {}).get("b_3") or ""
        b4 = (data.get("data") or {}).get("b_4") or ""
        if b3:
            return "buvid3=%s; buvid4=%s" % (b3, b4)
    except Exception:
        pass
    return None


def api(url, timeout=20, cookie=None):
    """调 B 站 JSON 接口，被风控拦时补 buvid 重试一次。"""
    try:
        data = _api_get(url, timeout=timeout, cookie=cookie)
    except urllib.error.HTTPError as e:
        if e.code != 412 or cookie:
            raise
        data = None
    if data is not None and data.get("code") not in _RISK_CODES:
        return data
    retry_cookie = cookie or _buvid_cookie(timeout=min(timeout, 15))
    if not retry_cookie:
        return data or {"code": -412, "message": "触发风控且未能取到 buvid"}
    return _api_get(url, timeout=timeout, cookie=retry_cookie)


# ---------------------------------------------------------------- 解析

def _quality_label(play):
    """把 `quality` 数值翻译成 `accept_description` 里的中文档位名。"""
    q = play.get("quality")
    quals = play.get("accept_quality") or []
    descs = play.get("accept_description") or []
    if q in quals:
        i = quals.index(q)
        if i < len(descs):
            return descs[i]
    return str(q) if q else None


def page_streams(bvid, aid, page, qn, timeout, cookie):
    """取一个分 P 的直链，返回 `VideoStream`（取不到返回 `None`）。"""
    query = {
        "otype": "json", "fnver": "0", "fnval": "1", "player": "3",
        "qn": str(qn), "cid": str(page.get("cid")),
        "platform": "html5", "high_quality": "1",
    }
    if bvid:
        query["bvid"] = bvid
    else:
        query["aid"] = str(aid)
    play = api(PLAY_API + "?" + urllib.parse.urlencode(query),
               timeout=timeout, cookie=cookie)
    if play.get("code") != 0:
        return None
    data = play.get("data") or {}
    durl = data.get("durl") or []
    if not durl or not durl[0].get("url"):
        return None
    first = durl[0]
    backups = [first["backup_url"]] if first.get("backup_url") else []
    return VideoStream(
        url=first["url"],
        quality=_quality_label(data),
        size=first.get("size") or None,
        duration=page.get("duration") or None,
        backups=backups,
    )


def _stats(stat):
    out = {}
    for key, label in (("view", "播放"), ("like", "点赞"), ("reply", "评论"),
                       ("favorite", "收藏"), ("coin", "投币"), ("share", "分享")):
        v = (stat or {}).get(key)
        if v:
            out[label] = str(v)
    return out


# ---------------------------------------------------------------- 适配器

class BilibiliAdapter(Adapter):
    """哔哩哔哩专线：免登录拿元信息与 720P/360P 直链，分 P 逐个取。"""

    name = "bilibili"
    label = "哔哩哔哩"
    domains = ("bilibili.com",) + SHORT_HOSTS
    login_free = True
    note = "短链 → BV 号 → view + playurl。免登录可取 720P/360P 直链，分 P 逐个取。"
    auth_hint = ("非必需。免登录只能拿到 720P/360P；带上登录态 Cookie 可解锁 "
                 "1080P 及以上画质。")

    # ------------------------------------------------------------ 解析

    def parse(self, url, qn=DEFAULT_QN, timeout=20, **opts):
        res = MediaResult(
            input_url=url, platform="bilibili", platform_label="哔哩哔哩",
            source="bilibili/web-api",
        )
        cookie = self.cookie(**opts)

        # 1) 短链展开
        target = url
        if is_short_url(url):
            try:
                target = expand_short(url, timeout=min(timeout, 25))
            except Exception as e:
                res.error = "短链展开失败：%s" % e
                return res

        # 2) 取视频号
        bvid, aid = video_id_of(target)
        if not bvid and not aid:
            res.error = ("链接里没有找到 BV 号或 av 号。请确认是视频页链接"
                         "（如 https://www.bilibili.com/video/BV1eNGR6rETx）。")
            return res
        res.item_id = bvid or ("av%s" % aid)
        res.item_url = ("https://www.bilibili.com/video/%s" % res.item_id)

        # 3) 元信息
        query = {"bvid": bvid} if bvid else {"aid": aid}
        try:
            view = api(VIEW_API + "?" + urllib.parse.urlencode(query),
                       timeout=timeout, cookie=cookie)
        except Exception as e:
            res.error = "请求视频信息失败：%s" % e
            return res
        if view.get("code") != 0:
            res.error = "视频信息获取失败：%s（code=%s）" % (
                view.get("message") or "未知错误", view.get("code"))
            return res
        data = view.get("data") or {}
        pages = data.get("pages") or []

        # 4) 逐个分 P 取直链
        streams = []
        for page in pages:
            try:
                s = page_streams(bvid, aid, page, qn, timeout, cookie)
            except Exception:
                s = None
            if s is not None:
                streams.append(s)

        res.ok = True
        res.kind = "video"
        res.title = (data.get("title") or "").strip() or None
        res.desc = (data.get("desc") or "").strip() or None
        res.author = (data.get("owner") or {}).get("name")
        res.cover = data.get("pic")
        res.duration = data.get("duration") or None
        res.video_streams = streams
        res.stats = _stats(data.get("stat"))
        res.extra = {
            "bvid": data.get("bvid") or bvid,
            "aid": data.get("aid") or aid,
            "tname": data.get("tname"),
            "pubdate": data.get("pubdate"),
            "pages": [{"cid": p.get("cid"), "part": p.get("part"),
                       "duration": p.get("duration")} for p in pages],
            "qn": qn,
        }
        if not streams:
            res.error = ("元信息已取到，但没能拿到播放直链"
                         "（可能是充电专属/付费视频，或被风控拦截）。")
            set_access(
                res, "metadata_only",
                message="仅取到公开元信息，未能取得可匿名播放的直链。",
            )
        else:
            res.extra["asr_required"] = True
            set_access(
                res, "full",
                message="公开视频，免登录即可播放；匿名画质由平台档位决定。",
            )
        return res
