"""文案来源判断：正文 / 字幕 / 歌词优先，ASR 只作兜底。

适配器解析时把原生文本写入 `transcript`（或音乐的 `extra.lyric`），并用
`extra.text_source` 标明来源；只有视频既没有字幕也没有正文时，才标记
`extra.asr_required = True`，交给用户按需触发语音转写。
"""

from __future__ import annotations

import re

__all__ = [
    "SOURCE_LABELS",
    "content_text",
    "label_of",
    "lrc_to_text",
    "mark_asr_required",
    "set_lyric",
    "set_transcript",
    "text_source",
]

SOURCE_LABELS = {
    "desc": "正文",
    "subtitle": "字幕",
    "lyric": "歌词",
    "asr": "语音转写",
}

_LRC_TIME_RE = re.compile(r"\[\d{1,2}:\d{1,2}(?:[.:]\d{1,3})?\]")
_LRC_META_RE = re.compile(
    r"^\[(?:ar|ti|al|by|offset|length|re|ve):.*\]$", re.I)


def label_of(source):
    return SOURCE_LABELS.get(source or "", "")


def set_transcript(res, text, source):
    """写入原生/转写文案并记录来源；写入成功后不再需要 ASR。"""
    text = (text or "").strip()
    if not text:
        return False
    res.transcript = text
    res.extra["text_source"] = source
    res.extra.pop("asr_required", None)
    return True


def mark_asr_required(res):
    """视频没有原生文案且存在可转写视频流时，标记需要 ASR。"""
    if res.kind != "video" or (res.transcript or "").strip():
        res.extra.pop("asr_required", None)
        return False
    if getattr(res, "video_streams", None):
        res.extra["asr_required"] = True
        return True
    res.extra.pop("asr_required", None)
    return False


def set_lyric(res, lyric):
    """写入 LRC 歌词，并把歌词视为音乐来源的原生文本。"""
    lyric = (lyric or "").strip()
    if not lyric:
        return False
    res.extra["lyric"] = lyric
    if not (res.transcript or "").strip():
        res.extra["text_source"] = "lyric"
    return True


def lrc_to_text(lyric):
    """把 LRC 转成纯文本（去掉时间标签与元信息行）。"""
    lines = []
    for raw in (lyric or "").splitlines():
        line = raw.strip()
        if not line or _LRC_META_RE.match(line):
            continue
        line = _LRC_TIME_RE.sub("", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def text_source(res):
    """当前结果的文案来源；未知来源返回空串。"""
    source = res.extra.get("text_source")
    if isinstance(source, str) and source in SOURCE_LABELS:
        return source
    if isinstance(res.extra.get("lyric"), str) and res.extra["lyric"].strip():
        return "lyric"
    return ""


def content_text(res):
    """用于总结/导出的文本，返回 ``(text, source)``。

    优先级：`transcript`（正文/字幕/转写）> `desc`（简介）> 歌词纯文本。
    """
    transcript = (res.transcript or "").strip()
    if transcript:
        return transcript, text_source(res)
    desc = (res.desc or "").strip()
    if desc:
        return desc, "desc"
    lyric = res.extra.get("lyric")
    if isinstance(lyric, str):
        text = lrc_to_text(lyric)
        if text:
            return text, "lyric"
    return "", ""
