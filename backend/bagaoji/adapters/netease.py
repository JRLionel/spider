#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""网易云音乐专线（公用：短链 → 歌曲 id → detail + lyric，直链需登录态）。

链路
----
    163cn.tv 短链
        --302-->  y.music.163.com/m/song?id=xxxx
        --歌曲 id-->  /api/song/detail（元信息，公开）
                  -->  /api/song/lyric（歌词，公开）
                  -->  eapi/song/enhance/player/url/v1（直链，需登录态 + AES）

实测结论
--------
1. **元信息与歌词免登录、免加密**：`/api/song/detail` 与 `/api/song/lyric`
   直接 GET 就能拿到，实测《阴天》《晴天》均正常。
2. **直链免登录拿不到**。eapi、weapi、旧版 `/api/.../player/url`、
   `song/media/outer/url` 四条路都试过，匿名一律返回 `url=null`
   （`cannotListenReason=1`），连 `fee=0` 的免费歌也一样。因此直链只在
   有登录态时才去请求，没有就只给元信息 + 歌词。
3. **eapi 加密本身不难**：固定 AES-ECB 密钥 + md5 摘要串，缺的是登录态。
   加密依赖 `cryptography`，按可选依赖处理——没装就跳过直链，不影响元信息。
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from hashlib import md5

from ..access import set_access
from ..models import MediaResult
from .base import Adapter

__all__ = ["NeteaseAdapter"]

UA = ("Mozilla/5.0 (Windows NT 10.0; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Safari/537.36 Chrome/91.0.4472.164 NeteaseMusicDesktop/2.10.2.200154")

SHORT_HOSTS = ("163cn.tv",)
DETAIL_API = "https://music.163.com/api/song/detail"
LYRIC_API = "https://music.163.com/api/song/lyric"
EAPI_URL = "https://interface3.music.163.com/eapi/song/enhance/player/url/v1"

#: eapi 固定密钥（客户端写死的常量）
AES_KEY = b"e82ckenh8dichen8"

_ID_RE = re.compile(r"[?&#]id=(\d+)")
_PLAYLIST_RE = re.compile(r"/(?:playlist|album|artist)/", re.I)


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
    """跟随 302 拿到真实地址，只读 `Location`、不拉最终页面。"""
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


def song_id_of(url):
    m = _ID_RE.search(url or "")
    return m.group(1) if m else None


def _http_get(url, timeout=20, referer="https://music.163.com/"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _merge_cookies(cookie):
    """把客户端固定参数补进用户 Cookie（已存在的不覆盖）。"""
    pairs = {}
    for item in (cookie or "").split(";"):
        if "=" in item:
            k, v = item.split("=", 1)
            pairs[k.strip()] = v.strip()
    for k, v in (("os", "pc"), ("appver", "8.9.75"), ("deviceId", "pyncm!")):
        pairs.setdefault(k, v)
    return "; ".join("%s=%s" % (k, v) for k, v in pairs.items())


# ---------------------------------------------------------------- eapi

def _eapi_params(url, payload):
    """复现 eapi 签名，返回十六进制 params；没装 cryptography 返回 `None`。"""
    try:
        from cryptography.hazmat.primitives import padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:
        return None
    path = urllib.parse.urlparse(url).path.replace("/eapi/", "/api/")
    body = json.dumps(payload)
    digest = md5(("nobody%suse%smd5forencrypt" % (path, body)).encode("utf-8")).hexdigest()
    text = "%s-36cd479b6b5-%s-36cd479b6b5-%s" % (path, body, digest)
    padder = padding.PKCS7(algorithms.AES(AES_KEY).block_size).padder()
    data = padder.update(text.encode("utf-8")) + padder.finalize()
    enc = Cipher(algorithms.AES(AES_KEY), modes.ECB()).encryptor()
    return "".join("%02x" % b for b in (enc.update(data) + enc.finalize()))


def player_url(song_id, level, cookie, timeout=20):
    """取播放直链，返回 `(url, 原因)`。拿不到时 url 为 `None`。"""
    header = {"os": "pc", "appver": "8.9.75", "osver": "", "deviceId": "pyncm!"}
    payload = {"ids": [int(song_id)], "level": level, "encodeType": "flac",
               "header": json.dumps(header)}
    params = _eapi_params(EAPI_URL, payload)
    if params is None:
        return None, "未安装 cryptography，无法复现 eapi 签名"
    body = urllib.parse.urlencode({"params": params}).encode("utf-8")
    req = urllib.request.Request(EAPI_URL, data=body, headers={
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded",
        "Cookie": _merge_cookies(cookie),
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        return None, "直链接口请求失败：%s" % e
    item = (data.get("data") or [{}])[0]
    if item.get("url"):
        return item["url"], None
    return None, "接口未返回直链（歌曲可能需 VIP、无版权，或登录态已失效）"


# ---------------------------------------------------------------- 适配器

class NeteaseAdapter(Adapter):
    """网易云音乐专线：免登录拿元信息与歌词；带上登录态才能拿播放直链。"""

    name = "netease"
    label = "网易云音乐"
    domains = ("music.163.com",) + SHORT_HOSTS
    login_free = True
    note = "短链 → 歌曲 id → detail + lyric。免登录拿元信息与歌词；直链需登录态。"
    auth_hint = ("免登录只能拿到歌名/歌手/封面/歌词。要拿播放直链必须带登录态 Cookie"
                 "（浏览器登录后复制 MUSIC_U 等字段）。")

    # ------------------------------------------------------------ 解析

    def parse(self, url, level="exhigh", timeout=20, **opts):
        res = MediaResult(
            input_url=url, platform="netease", platform_label="网易云音乐",
            source="netease/web-api",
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
        if _PLAYLIST_RE.search(target):
            res.error = "暂只支持单曲链接，歌单/专辑/歌手页请先进入具体歌曲再复制链接。"
            return res

        # 2) 取歌曲 id
        song_id = song_id_of(target)
        if not song_id:
            res.error = "链接里没有找到歌曲 id（形如 music.163.com/song?id=277775）。"
            return res
        res.item_id = song_id
        res.item_url = "https://music.163.com/song?id=%s" % song_id

        # 3) 元信息（公开接口）
        try:
            detail = _http_get("%s?ids=%s" % (DETAIL_API, urllib.parse.quote("[%s]" % song_id)),
                               timeout=timeout)
        except Exception as e:
            res.error = "请求歌曲信息失败：%s" % e
            return res
        songs = detail.get("songs") or []
        if not songs:
            res.error = "没有查到这首歌（可能已下架或 id 有误）。"
            return res
        song = songs[0]
        album = song.get("album") or {}
        artists = [a.get("name") for a in (song.get("artists") or []) if a.get("name")]

        res.ok = True
        res.kind = "audio"
        res.title = (song.get("name") or "").strip() or None
        res.author = " / ".join(artists) or None
        res.cover = album.get("picUrl")
        res.duration = (song.get("duration") or 0) / 1000.0 or None
        privileges = detail.get("privileges") or []
        privilege = privileges[0] if privileges and isinstance(privileges[0], dict) else {}
        fee = (privilege.get("fee") if privilege.get("fee") is not None
               else (song.get("privilege") or {}).get("fee"))
        res.extra = {
            "album": album.get("name"),
            "song_id": song_id,
            "fee": fee,
            "level": level,
        }
        fee = res.extra["fee"]
        membership_required = fee in (1, 4)

        # 4) 歌词（公开接口，失败不影响主流程）
        try:
            lyric = _http_get("%s?id=%s&lv=1&kv=1&tv=-1" % (LYRIC_API, song_id),
                              timeout=timeout)
            lrc = ((lyric.get("lrc") or {}).get("lyric") or "").strip()
            tlyric = ((lyric.get("tlyric") or {}).get("lyric") or "").strip()
            if lrc:
                res.extra["lyric"] = lrc
            if tlyric:
                res.extra["lyric_translation"] = tlyric
        except Exception:
            pass

        # 5) 直链（需登录态）
        if cookie:
            audio_url, reason = player_url(song_id, level, cookie, timeout=timeout)
            res.audio_url = audio_url
            if audio_url:
                res.extra["audio_source"] = "eapi"
                set_access(
                    res, "full",
                    login_required=True,
                    membership_required=membership_required,
                    message=("已使用本机登录态取得直链；会员/付费属性仍以平台权益为准。"
                             if membership_required else
                             "已使用本机登录态取得公开歌曲直链。"),
                )
            else:
                res.extra["audio_unavailable_reason"] = reason
                set_access(
                    res, "metadata_only",
                    login_required=True,
                    membership_required=membership_required,
                    message="仅取得公开元信息与歌词，平台未返回可播放直链。",
                )
        else:
            res.extra["audio_unavailable_reason"] = (
                "未提供登录态。免登录时网易云直链接口一律返回空，"
                "可用 BAGAOJI_COOKIE_NETEASE 或 --cookie 传入。")
            set_access(
                res, "metadata_only",
                login_required=True,
                membership_required=membership_required,
                message="网易云匿名接口只返回公开元信息与歌词，不绕过登录或会员限制。",
            )
        return res
