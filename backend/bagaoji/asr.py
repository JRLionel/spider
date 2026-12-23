#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""视频语音转文字：视频 → MP3 → 百炼非实时 ASR。

链路
----
    视频直链 --ffmpeg--> 16kHz 单声道 MP3 --base64 Data URI--> 百炼 HTTP ASR
    --> output.text

为什么走非实时 HTTP
------------------
实时语音识别需要 WebSocket，会打破本项目的「纯标准库」约束；非实时
HTTP 接口用 urllib 就能调，且单次支持 5 分钟 / 2GB 以内的音频，覆盖
小红书绝大多数视频。

几个踩点
--------
1. **模型名必须是非流式的**：`ASR_MODEL` 若是 `*-streaming`（实时流模型），
   HTTP 接口会拒识，这里提前给出可照做的提示。
2. **音频走 Base64 Data URI**：接口虽然也收公网 URL，但我们的 MP3 只存在
   本地临时目录，没有公网地址；MP3 的 MIME 是 `audio/mpeg`。
3. **ffmpeg 直读远程地址可能被 CDN 拒绝**：失败的场景自动回退成「先下载
   到临时文件再转码」，避免因为部分 CDN 不支持 range 请求而整体失败。
4. **5 分钟是硬上限**：超长视频不在本模块切片，直接给出明确提示。
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

from .config import asr_settings

__all__ = ["ASRError", "MAX_DURATION", "asr_ready", "transcribe_media_result"]

#: 同步 ASR 单次时长上限（秒）
MAX_DURATION = 300.0
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


class ASRError(Exception):
    """面向终端用户的转写错误，消息可直接展示。"""

    def __init__(self, message):
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------- 环境

def _tool(name):
    env = os.environ.get(name.upper() + "_BIN")
    if env and os.path.isfile(env):
        return env
    return shutil.which(name)


def asr_ready():
    """返回 ASR 可用状态，供 `/api/health` 与前端按钮判断。"""
    cfg = asr_settings()
    ffmpeg, ffprobe = _tool("ffmpeg"), _tool("ffprobe")
    reason = ""
    if not cfg["api_key"]:
        reason = "未配置 DASHSCOPE_API_KEY（backend/.env）"
    elif not cfg["endpoint"]:
        reason = "未配置 BAILIAN_WS_HOST 或 BAILIAN_WORKSPACE（backend/.env）"
    elif not cfg["model"]:
        reason = "未配置 ASR_MODEL（backend/.env）"
    elif cfg["model"].lower().endswith("-streaming"):
        reason = ("ASR_MODEL=%s 是实时流式模型，HTTP 接口需要非流式模型"
                  % cfg["model"])
    elif not ffmpeg or not ffprobe:
        reason = "未找到 ffmpeg / ffprobe（macOS 可执行 brew install ffmpeg）"
    return {
        "enabled": not reason,
        "model": cfg["model"],
        "ffmpeg": ffmpeg,
        "key_set": bool(cfg["api_key"]),
        "reason": reason,
    }


# ---------------------------------------------------------------- ffmpeg

def _run(cmd, timeout):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
    except FileNotFoundError as e:
        raise ASRError("未找到 %s，请先安装 ffmpeg" % cmd[0]) from e
    except subprocess.TimeoutExpired as e:
        raise ASRError("音视频处理超时（%s）" % os.path.basename(cmd[0])) from e
    if p.returncode != 0:
        lines = (p.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        raise ASRError("音频处理失败：%s"
                       % (lines[-1] if lines else "ffmpeg 退出码 %s" % p.returncode))
    return p


def _ffmpeg_cmd(ffmpeg, source, dest, referer=None, remote=False):
    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
    if remote:
        headers = "User-Agent: %s\r\n" % UA
        if referer:
            headers += "Referer: %s\r\n" % referer
        cmd += ["-headers", headers]
    cmd += ["-i", source, "-vn", "-ac", "1", "-ar", "16000",
            "-b:a", "48k", "-f", "mp3", dest]
    return cmd


def _remove(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _download(url, dest, referer=None, timeout=180):
    from .downloader import download_file
    ok, _n, err, final = download_file(url, dest, referer=referer,
                                       timeout=timeout, verbose=False)
    if not ok:
        raise ASRError("视频下载失败：%s" % (err or "未知错误"))
    return final


def _probe_cmd(ffprobe, source, referer, remote, extra):
    cmd = [ffprobe, "-v", "error"]
    if remote:
        headers = "User-Agent: %s\r\n" % UA
        if referer:
            headers += "Referer: %s\r\n" % referer
        cmd += ["-headers", headers]
    return cmd + extra + [source]


def _has_audio(source, referer=None, remote=False, timeout=60):
    """探测是否含音轨；无法确定时返回 None。"""
    ffprobe = _tool("ffprobe")
    if not ffprobe:
        return None
    cmd = _probe_cmd(ffprobe, source, referer, remote,
                     ["-select_streams", "a", "-show_entries", "stream=index",
                      "-of", "csv=p=0"])
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
        if p.returncode != 0:
            return None
        return bool(p.stdout.strip())
    except (OSError, subprocess.TimeoutExpired):
        return None


def extract_audio(source, dest, referer=None, timeout=300):
    """把视频里的音轨转成 16kHz 单声道 MP3。"""
    ffmpeg = _tool("ffmpeg")
    if not ffmpeg:
        raise ASRError("未找到 ffmpeg，请先安装（macOS 可执行 brew install ffmpeg）")
    remote = urllib.parse.urlparse(source).scheme in ("http", "https")
    try:
        _run(_ffmpeg_cmd(ffmpeg, source, dest, referer, remote), timeout)
    except ASRError:
        if not remote:
            if _has_audio(source) is False:
                raise ASRError("这个视频没有可用的音轨，无法转写")
            raise
        # 部分 CDN 不支持 ffmpeg 远程读取；先确认有音轨，避免白下载整片
        if _has_audio(source, referer=referer, remote=True) is False:
            raise ASRError("这个视频没有可用的音轨，无法转写")
        local = _download(source, dest + ".source", referer=referer,
                          timeout=timeout)
        try:
            _run(_ffmpeg_cmd(ffmpeg, local, dest), timeout)
        except ASRError:
            if _has_audio(local) is False:
                raise ASRError("这个视频没有可用的音轨，无法转写")
            raise
        finally:
            _remove(local)
    if not os.path.isfile(dest) or os.path.getsize(dest) == 0:
        raise ASRError("这个视频没有可用的音轨，无法转写")
    return dest


def probe_duration(source, timeout=60):
    ffprobe = _tool("ffprobe")
    if not ffprobe:
        return None
    cmd = [ffprobe, "-v", "error", "-show_entries", "format=duration",
           "-of", "default=nw=1:nk=1", source]
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout)
        return float(p.stdout.decode("utf-8", "replace").strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


# ---------------------------------------------------------------- ASR

def _explain_http(code, body, model):
    detail = ""
    try:
        data = json.loads(body)
        detail = data.get("message") or data.get("code") or ""
    except (ValueError, TypeError):
        detail = (body or "").strip()[:200]
    if code == 401:
        return "百炼 API Key 无效或已过期，请检查 backend/.env 的 DASHSCOPE_API_KEY"
    if code == 403:
        return "百炼拒绝了本次请求（余额不足或未开通该模型）：%s" % (detail or "403")
    if code == 429:
        return "调用频率超限，请稍后再试"
    if code == 400:
        # 网关对无法识别的输入（如纯音乐/静音）或不支持的模型常返回空 JSON（{}）
        return ("ASR 请求失败（HTTP 400）：%s；请确认 ASR_MODEL=%s 可用，"
                "且音频中有可识别的语音"
                % (detail or "网关未返回错误详情", model))
    hint = ""
    if model and model.lower().endswith("-streaming"):
        hint = "；另外 ASR_MODEL 请使用非流式模型"
    return "ASR 请求失败（HTTP %s）：%s%s" % (code, detail or "未知错误", hint)


def _post_json(url, payload, api_key, model, timeout=180):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={
        "Authorization": "Bearer %s" % api_key,
        "Content-Type": "application/json",
        "X-DashScope-SSE": "disable",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise ASRError(_explain_http(e.code, e.read().decode("utf-8", "replace"), model))
    except urllib.error.URLError as e:
        raise ASRError("无法连接百炼服务：%s" % (e.reason,))
    except (TimeoutError, OSError) as e:
        raise ASRError("请求百炼服务超时或网络异常：%s" % (e,))


def _retryable(message):
    return any(k in message for k in ("超时", "网络异常", "无法连接",
                                      "HTTP 5", "频率超限", "HTTP 429"))


def transcribe_audio(path, retries=1):
    """调用百炼非实时 ASR，返回 `{text, usage, model, request_id}`。"""
    ready = asr_ready()
    if not ready["enabled"]:
        raise ASRError(ready["reason"])
    cfg = asr_settings()
    with open(path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("ascii")
    payload = {
        "model": cfg["model"],
        "input": {"messages": [{
            "role": "user",
            "content": [{
                "type": "input_audio",
                "input_audio": {"data": "data:audio/mpeg;base64," + encoded},
            }],
        }]},
        "parameters": {"format": "mp3", "sample_rate": "16000"},
    }

    resp, last = None, None
    for attempt in range(max(1, retries + 1)):
        try:
            resp = _post_json(cfg["endpoint"], payload, cfg["api_key"], cfg["model"])
            break
        except ASRError as e:
            last = e
            if attempt >= retries or not _retryable(e.message):
                raise
            time.sleep(1.5)
    if resp is None:
        raise last or ASRError("ASR 请求失败")

    output = resp.get("output") or {}
    text = (output.get("text") or "").strip()
    if not text:
        text = ((output.get("sentence") or {}).get("text") or "").strip()
    if not text:
        # Qwen3-ASR 系列的文本在 choices[].message.content[].text
        text = "".join(
            item.get("text") or ""
            for choice in (output.get("choices") or [])
            for item in ((choice.get("message") or {}).get("content") or [])
        ).strip()
    if not text:
        raise ASRError("ASR 没有返回文字（可能是静音或纯音乐视频）")
    return {
        "text": text,
        "usage": resp.get("usage") or {},
        "model": cfg["model"],
        "request_id": resp.get("request_id"),
    }


# ---------------------------------------------------------------- 编排

def _fmt_duration(seconds):
    total = int(round(seconds))
    minutes, sec = divmod(total, 60)
    return "%d 分 %d 秒" % (minutes, sec) if minutes else "%d 秒" % sec


def _too_long(seconds):
    return ("视频时长约 %s，超过单次识别 5 分钟上限，"
            "当前仅支持 5 分钟以内的视频" % _fmt_duration(seconds))


def _pick_stream(streams):
    """优先挑体积最小的一路：转写只要音轨，下载量越小越好。"""
    sized = [s for s in streams if getattr(s, "size", None)]
    return min(sized, key=lambda s: s.size) if sized else streams[0]


def transcribe_media_result(res, progress=None):
    """把一条 `MediaResult` 的视频语音转成文字。

    :param progress: 可选回调，收到 `{"stage": "preparing|transcribing|done",
                     "message": "..."}`。
    :return: `{"text", "usage", "model", "request_id"}`
    """
    ready = asr_ready()
    if not ready["enabled"]:
        raise ASRError(ready["reason"])

    streams = list(getattr(res, "video_streams", None) or [])
    if not streams:
        raise ASRError("这条结果没有可转写的视频")
    if getattr(res, "duration", None) and res.duration > MAX_DURATION + 1:
        raise ASRError(_too_long(res.duration))

    stream = _pick_stream(streams)
    referer = getattr(res, "item_url", None) or getattr(res, "input_url", None)
    workdir = tempfile.mkdtemp(prefix="bagaoji-asr-")
    mp3 = os.path.join(workdir, "audio.mp3")

    def notify(stage, message=""):
        if progress is None:
            return
        try:
            progress({"stage": stage, "message": message})
        except Exception:
            pass

    try:
        notify("preparing", "正在下载视频并提取音轨…")
        candidates = [stream.url] + [b for b in (stream.backups or []) if b]
        last = None
        for candidate in candidates:
            try:
                extract_audio(candidate, mp3, referer=referer)
                last = None
                break
            except ASRError as e:
                last = e
                _remove(mp3)
        if last is not None:
            raise last

        actual = probe_duration(mp3)
        if actual and actual > MAX_DURATION + 1:
            raise ASRError(_too_long(actual))

        notify("transcribing", "正在识别语音…")
        result = transcribe_audio(mp3)
        notify("done", "识别完成")
        return result
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
