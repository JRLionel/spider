"""媒体流式转发：让浏览器把文件直接写进用户电脑上的目录。

Web 工作台的下载默认落在「打开页面的那台电脑」，由前端调用文件系统访问
API 拿到目录句柄后，通过本模块逐块取回字节流并写入本地文件。后端在这里
只做透明转发（视频/音频/图片直链）或按需临时提取音轨，不在服务器磁盘上
保留任何成品文件。
"""

from __future__ import annotations

import ipaddress
import os
import shutil
import socket
import tempfile
import urllib.error
import urllib.parse
import urllib.request

from .. import asr
from ..downloader import CT_EXT, download_file, human
from .state import ApiError, log

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CHUNK = 256 * 1024


def _ensure_public_url(url):
    """只允许 http(s) 公网地址，避免把本机服务当成任意内网代理。"""
    value = str(url or "").strip()
    parsed = urllib.parse.urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ApiError("媒体地址不合法")
    host = parsed.hostname
    if host.lower() in ("localhost", "localhost.localdomain"):
        raise ApiError("不允许访问本机地址")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ApiError("媒体域名解析失败：%s" % host, 502)
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            raise ApiError("不允许访问内网地址")
    return value


def _int(value, default, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def _send_stream(handler, stream, total, content_type):
    """把可读流写到 HTTP 响应，带 Content-Length 以便前端展示进度。"""
    handler.send_response(200)
    handler.send_header("Content-Type", content_type or "application/octet-stream")
    handler.send_header("Cache-Control", "no-store")
    if total and total > 0:
        handler.send_header("Content-Length", str(total))
    else:
        handler.send_header("Connection", "close")
        handler.close_connection = True
    handler.end_headers()
    try:
        while True:
            buf = stream.read(CHUNK)
            if not buf:
                break
            handler.wfile.write(buf)
            handler.wfile.flush()
    except (BrokenPipeError, ConnectionResetError):
        handler.close_connection = True


def _stream_remote(handler, url, referer, timeout):
    headers = {"User-Agent": UA}
    if referer:
        headers["Referer"] = str(referer)
    req = urllib.request.Request(url, headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        raise ApiError("上游返回 HTTP %s" % e.code, 502)
    except (urllib.error.URLError, OSError) as e:
        raise ApiError("连接上游失败：%s" % getattr(e, "reason", e), 502)
    with resp:
        try:
            total = int(resp.headers.get("Content-Length") or 0)
        except ValueError:
            total = 0
        ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        _send_stream(handler, resp, total, ctype or "application/octet-stream")


def _stream_extracted_audio(handler, url, referer, timeout, audio_ext):
    """从视频中提取原始音轨（不转码），转完即删，临时文件不残留。"""
    ext = str(audio_ext or ".m4a")
    if not ext.startswith(".") or not ext[1:].isalnum() or len(ext) > 8:
        ext = ".m4a"
    tmp = tempfile.mkdtemp(prefix="bagaoji-extract-")
    try:
        source = os.path.join(tmp, "source.bin")
        ok, _n, err, local = download_file(
            url, source, referer=referer, timeout=timeout, verbose=False
        )
        if not ok:
            raise ApiError("视频下载失败：%s" % (err or "未知错误"), 502)
        dest = os.path.join(tmp, "audio" + ext.lower())
        try:
            asr.extract_audio_track(local, dest, timeout=timeout)
        except asr.ASRError as e:
            raise ApiError(e.message, 502)
        if not os.path.isfile(dest) or os.path.getsize(dest) <= 0:
            raise ApiError("提取出的音频文件为空", 502)
        size = os.path.getsize(dest)
        ctype = CT_EXT.get(ext.lower())
        mime = {
            ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".aac": "audio/aac",
            ".ogg": "audio/ogg", ".wav": "audio/wav", ".flac": "audio/flac",
        }.get(ext.lower(), "application/octet-stream")
        with open(dest, "rb") as f:
            _send_stream(handler, f, size, mime)
        log("  ⇄ 已从视频提取音频并转发（%s）" % human(size))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def stream_to(handler, data):
    """POST /api/media/fetch：把一条媒体地址的字节流转发给当前浏览器。"""
    url = _ensure_public_url(data.get("url"))
    referer = data.get("referer") or None
    timeout = _int(data.get("timeout"), 180, 5, 900)
    extract = str(data.get("extract") or "").strip().lower()
    try:
        if extract == "audio":
            _stream_extracted_audio(handler, url, referer, timeout,
                                    data.get("audio_ext") or ".m4a")
        else:
            _stream_remote(handler, url, referer, timeout)
    except ApiError:
        raise
    except (BrokenPipeError, ConnectionResetError):
        handler.close_connection = True
