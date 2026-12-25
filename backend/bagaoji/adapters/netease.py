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
   有 `cryptography` 时优先使用，未安装时走内置纯 Python AES-128，保证零第三方依赖。
"""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from hashlib import md5

from ..access import set_access
from ..models import MediaResult
from ..textsource import set_lyric
from . import _common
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
    return _common.host_of(url)


def is_short_url(url):
    return _common.is_host(url, SHORT_HOSTS)


def expand_short(url, timeout=25, hops=5):
    """跟随 302 拿到真实地址，只读 `Location`、不拉最终页面。"""
    return _common.expand_short(url, UA, timeout=timeout, hops=hops)


def song_id_of(url):
    m = _ID_RE.search(url or "")
    return m.group(1) if m else None


def _http_get(url, timeout=20, referer="https://music.163.com/"):
    return _common.get_json(url, headers={"User-Agent": UA, "Referer": referer},
                            timeout=timeout)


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

# AES-128 S-box（仅加密需要）
_SBOX = bytes.fromhex(
    "637c777bf26b6fc53001672bfed7ab76"
    "ca82c97dfa5947f0add4a2af9ca472c0"
    "b7fd9326363ff7cc34a5e5f171d83115"
    "04c723c31896059a071280e2eb27b275"
    "09832c1a1b6e5aa0523bd6b329e32f84"
    "53d100ed20fcb15b6acbbe394a4c58cf"
    "d0efaafb434d338545f9027f503c9fa8"
    "51a3408f929d38f5bcb6da2110fff3d2"
    "cd0c13ec5f974417c4a77e3d645d1973"
    "60814fdc222a908846eeb814de5e0bdb"
    "e0323a0a4906245cc2d3ac629195e479"
    "e7c8376d8dd54ea96c56f4ea657aae08"
    "ba78252e1ca6b4c6e8dd741f4bbd8b8a"
    "703eb5664803f60e613557b986c11d9e"
    "e1f8981169d98e949b1e87e9ce5528df"
    "8ca1890dbfe6426841992d0fb054bb16"
)
_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1b, 0x36)


def _aes128_round_keys(key):
    words = [list(key[i * 4:(i + 1) * 4]) for i in range(4)]
    for i in range(4, 44):
        temp = list(words[i - 1])
        if i % 4 == 0:
            temp = temp[1:] + temp[:1]
            temp = [_SBOX[b] for b in temp]
            temp[0] ^= _RCON[i // 4 - 1]
        words.append([words[i - 4][j] ^ temp[j] for j in range(4)])
    return [[b for word in words[r * 4:r * 4 + 4] for b in word] for r in range(11)]


def _xtime(value):
    return ((value << 1) ^ 0x1b) & 0xff if value & 0x80 else (value << 1) & 0xff


def _aes128_encrypt_block(block, round_keys):
    state = list(block)

    def add_round_key(round_index):
        rk = round_keys[round_index]
        for i in range(16):
            state[i] ^= rk[i]

    add_round_key(0)
    for round_index in range(1, 11):
        state[:] = [_SBOX[b] for b in state]
        # ShiftRows（state 按列优先排列：index = row + 4 * col）
        shifted = list(state)
        for row in range(1, 4):
            for col in range(4):
                shifted[row + 4 * col] = state[row + 4 * ((col + row) % 4)]
        state[:] = shifted
        if round_index != 10:
            for col in range(4):
                i = 4 * col
                a0, a1, a2, a3 = state[i:i + 4]
                t0 = _xtime(a0) ^ (_xtime(a1) ^ a1) ^ a2 ^ a3
                t1 = a0 ^ _xtime(a1) ^ (_xtime(a2) ^ a2) ^ a3
                t2 = a0 ^ a1 ^ _xtime(a2) ^ (_xtime(a3) ^ a3)
                t3 = (_xtime(a0) ^ a0) ^ a1 ^ a2 ^ _xtime(a3)
                state[i:i + 4] = [t0, t1, t2, t3]
        add_round_key(round_index)
    return bytes(state)


def _aes_ecb_encrypt_pure(key, data):
    round_keys = _aes128_round_keys(key)
    pad_len = 16 - (len(data) % 16)
    padded = data + bytes([pad_len]) * pad_len
    return b"".join(
        _aes128_encrypt_block(padded[i:i + 16], round_keys)
        for i in range(0, len(padded), 16)
    )


def _aes_pkcs7_ecb_hex(text):
    raw = text.encode("utf-8")
    try:
        from cryptography.hazmat.primitives import padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    except ImportError:
        return _aes_ecb_encrypt_pure(AES_KEY, raw).hex()
    padder = padding.PKCS7(algorithms.AES(AES_KEY).block_size).padder()
    data = padder.update(raw) + padder.finalize()
    enc = Cipher(algorithms.AES(AES_KEY), modes.ECB()).encryptor()
    return (enc.update(data) + enc.finalize()).hex()


def _eapi_params(url, payload):
    """复现 eapi 签名，返回十六进制 params。"""
    path = urllib.parse.urlparse(url).path.replace("/eapi/", "/api/")
    body = json.dumps(payload)
    digest = md5(("nobody%suse%smd5forencrypt" % (path, body)).encode("utf-8")).hexdigest()
    text = "%s-36cd479b6b5-%s-36cd479b6b5-%s" % (path, body, digest)
    return _aes_pkcs7_ecb_hex(text)


# ---------------------------------------------------------------- weapi（扫码登录接口需要）

_WEAPI_NONCE = b"0CoJUm6Qyw8W8jud"
_WEAPI_IV = b"0102030405060708"
_WEAPI_MODULUS = int(
    "00e0b509f6259df8642dbc35662901477df22677ec152b5ff68ace615bb7b725"
    "152b3ab17a876aea8a5aa76d2e417629ec4ee341f56135fccf695280104e0312e"
    "cbda92557c93870114af6c9d05c4f7f0c3685b7a46bee255932575cce10b424d"
    "813cfe4875d3e82047b97ddef52741d546b8e289dc6935b3ece0462db0a22b8e7",
    16,
)
_WEAPI_EXPONENT = 0x10001
_WEAPI_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def _aes_cbc_encrypt_pure(key, iv, data):
    round_keys = _aes128_round_keys(key)
    pad_len = 16 - (len(data) % 16)
    padded = data + bytes([pad_len]) * pad_len
    previous = iv
    out = bytearray()
    for offset in range(0, len(padded), 16):
        block = bytes(a ^ b for a, b in zip(padded[offset:offset + 16], previous))
        encrypted = _aes128_encrypt_block(block, round_keys)
        out.extend(encrypted)
        previous = encrypted
    return bytes(out)


def weapi_params(payload):
    """生成 weapi 表单参数（网易云新版扫码登录接口要求）。"""
    import secrets

    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    first = base64.b64encode(
        _aes_cbc_encrypt_pure(_WEAPI_NONCE, _WEAPI_IV, text.encode("utf-8"))
    ).decode("ascii")
    secret = "".join(secrets.choice(_WEAPI_ALPHABET) for _ in range(16))
    params = base64.b64encode(
        _aes_cbc_encrypt_pure(secret.encode("ascii"), _WEAPI_IV, first.encode("ascii"))
    ).decode("ascii")
    number = int(secret[::-1].encode("ascii").hex(), 16)
    enc_sec_key = format(pow(number, _WEAPI_EXPONENT, _WEAPI_MODULUS), "x").zfill(256)
    return {"params": params, "encSecKey": enc_sec_key}


def player_url(song_id, level, cookie, timeout=20):
    """取播放直链，返回 `(url, 原因)`。拿不到时 url 为 `None`。"""
    header = {"os": "pc", "appver": "8.9.75", "osver": "", "deviceId": "pyncm!"}
    payload = {"ids": [int(song_id)], "level": level, "encodeType": "flac",
               "header": json.dumps(header)}
    params = _eapi_params(EAPI_URL, payload)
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
            set_lyric(res, lrc)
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
                    message="仅取得公开元信息与歌词：%s" % reason,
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
