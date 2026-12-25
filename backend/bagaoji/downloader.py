"""下载器：把 `MediaResult` 里的直链落盘。

三个从实战里换来的设计点
------------------------
1. **按响应头 `Content-Type` 反推扩展名**。有些平台（例如视频代理直链）URL 路径上
   没有扩展名，按 URL 猜会得到假的 `.mp4`（实际是 WebM）。落盘后按真实类型改名。
2. **退避重试 + 备用域名切换**。CDN 会偶发 403/5xx，而签名本身往往还有效
   （实测同一签名 URL 前一次被拒、紧接着重试即成功）。只有 403/408/429/5xx
   与网络错误才重试；404 这类确定性错误重试无意义。
3. **图集并发、视频串行**。图集常见 9~18 张，并发收益明显；视频体积大，
   串行避免互相抢带宽。视频默认只下第一路——同一分辨率常同时给 h264/h265
   两个编码变体，全下等于白拉一倍体积。
"""

from __future__ import annotations

import concurrent.futures
import os
import re
import sys
import time
import urllib.parse
import urllib.request

from .asr import extract_audio_track
from .models import MediaResult

__all__ = [
    "CT_EXT", "safe_name", "download_base_name", "guess_ext", "human", "download_file",
    "download_media", "pick_url",
]

# 有些直链 URL 上没有扩展名，需要按真实 Content-Type 落盘
CT_EXT = {
    "video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov",
    "video/x-matroska": ".mkv", "video/x-flv": ".flv",
    "audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/aac": ".aac",
    "audio/wav": ".wav", "audio/ogg": ".ogg",
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
    "image/gif": ".gif", "image/heic": ".heic",
}

VIDEO_EXT = (".mp4", ".m4v", ".mov", ".webm", ".mkv", ".flv")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".gif")

URL_RE = re.compile(r"https?://[^\s\u4e00-\u9fff（）()【】\[\]，,。、；;\"'<>]+")


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def pick_url(text):
    """从一段分享文案里抽出第一个 http(s) 链接。

    用户常常直接粘贴整段分享口令，例如：
        `7.92 复制打开抖音，看看【xxx】的作品 https://v.douyin.com/xxxx/ 08/21`
    """
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(".,;)") if m else None


def safe_name(s, limit=60):
    """把标题转成安全的文件名。"""
    s = re.sub(r"[\\/:*?\"<>|\r\n\t]+", "_", (s or "")).strip(" ._")
    s = re.sub(r"\s+", " ", s)
    return (s[:limit] or "media")


def download_base_name(res, limit=80):
    """生成稳定的下载名；音视频优先使用「标题 - 作者」。"""
    title = safe_name(
        getattr(res, "title", None)
        or getattr(res, "item_id", None)
        or getattr(res, "input_url", None)
        or "media",
        limit=60,
    )
    author = safe_name(getattr(res, "author", None) or "", limit=36)
    if getattr(res, "kind", "") in ("audio", "video") and getattr(res, "author", None):
        return safe_name("%s - %s" % (title, author), limit=limit)
    return safe_name(title, limit=limit)


def guess_ext(url, default=".mp4"):
    """按 URL 路径猜扩展名。猜不准也没关系——落盘后会按 Content-Type 修正。"""
    path = urllib.parse.urlparse(url).path.lower()
    for e in VIDEO_EXT:
        if path.endswith(e):
            return e
    for e in IMAGE_EXT:
        if path.endswith(e):
            return e if e != ".jpeg" else ".jpg"
    if path.endswith(".mp3"):
        return ".mp3"
    return default


def human(n):
    """人类可读的体积。"""
    try:
        n = float(n)
    except Exception:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return "%dB" % int(n) if unit == "B" else "%.1f%s" % (n, unit)
        n /= 1024.0


def _unique_path(dest):
    stem, e = os.path.splitext(dest)
    k = 1
    while os.path.exists(dest):
        k += 1
        dest = "%s(%d)%s" % (stem, k, e)
    return dest


def _emit(progress, event):
    """回调进度。回调由调用方保证线程安全；这里只做兜底，绝不影响下载。"""
    if progress is None:
        return
    try:
        progress(event)
    except Exception:
        pass


def _download_once(url, dest, referer, timeout, verbose, progress=None, meta=None):
    """单次流式下载，落盘后按 Content-Type 修正扩展名。"""
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                             "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
    if referer:
        headers["Referer"] = referer
    tmp = dest + ".part"
    meta = meta or {}
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            total = int(r.headers.get("Content-Length") or 0)
            ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            got, last_tick = 0, 0.0
            if progress is not None:
                _emit(progress, dict(meta, type="file_progress", loaded=0, total_bytes=total))
            with open(tmp, "wb") as f:
                while True:
                    buf = r.read(262144)
                    if not buf:
                        break
                    f.write(buf)
                    got += len(buf)
                    tick = 0.3 if progress is not None else 1.5
                    if time.time() - last_tick > tick:
                        last_tick = time.time()
                        if progress is not None:
                            _emit(progress, dict(meta, type="file_progress",
                                                 loaded=got, total_bytes=total))
                        if verbose:
                            if total:
                                log("    ↓ %s / %s (%.0f%%)" % (human(got), human(total),
                                                                got * 100.0 / total))
                            else:
                                log("    ↓ %s" % human(got))
            if progress is not None:
                _emit(progress, dict(meta, type="file_progress", loaded=got, total_bytes=total))
        os.replace(tmp, dest)
        real = CT_EXT.get(ctype)
        if real and os.path.splitext(dest)[1].lower() != real:
            alt = os.path.splitext(dest)[0] + real
            k = 1
            while os.path.exists(alt):
                k += 1
                alt = "%s(%d)%s" % (os.path.splitext(dest)[0], k, real)
            os.replace(dest, alt)
            dest = alt
        return True, got, None, dest
    except Exception as e:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return False, 0, str(e), dest


def download_file(url, dest, referer=None, timeout=180, verbose=True, retries=3,
                  progress=None, meta=None):
    """带退避重试的下载，返回 `(ok, bytes, err, final_path)`。

    `progress` 为可选回调，收到 `{"type": "file_progress", "loaded", "total", ...}`。
    图集并发下载时回调来自多个线程，回调实现需自行加锁。
    """
    last_err = None
    for attempt in range(max(1, retries)):
        ok, n, err, path = _download_once(url, dest, referer, timeout, verbose,
                                          progress=progress, meta=meta)
        if ok:
            return True, n, None, path
        last_err = err
        if attempt + 1 >= max(1, retries):
            break
        if err and ("HTTP 404" in err or "HTTP 41" in err):
            break                                   # 确定性错误，重试无意义
        time.sleep(1.2 * (attempt + 1))
    return False, 0, last_err, dest


def download_media(res, media_dir, timeout=180, verbose=True, image_workers=4,
                   all_videos=False, only=None, progress=None):
    """把一条解析结果里的视频/音频/图片落盘，返回保存清单。

    :param res:          `MediaResult`
    :param media_dir:    落盘目录
    :param image_workers: 图集并发数（默认 4）
    :param all_videos:   True 则下载全部视频编码变体，默认只下第一路
    :param only:         `None` / `"video"` / `"audio"` / `"image"`，只下某一类
    :param progress:     可选进度回调，事件类型：`file_start` / `file_progress` /
                         `file_done`。图集并发下回调来自多个线程，实现需自行加锁。
    :return: `[{"kind", "path", "bytes", "url", ...}]`
    """
    os.makedirs(media_dir, exist_ok=True)
    base = download_base_name(res)
    referer = res.input_url
    saved = []

    want_video = only in (None, "video")
    want_audio = only in (None, "audio")
    want_image = only in (None, "image")

    streams = list(res.video_streams or [])
    if not all_videos:
        streams = streams[:1]
    streams = streams[:4]                  # 上限，避免一次拉过多大文件
    # 音频直接从视频提取的来源（如汽水音乐 ugc_video，以及只选音频下载的视频结果）：
    # 下载时提取，不重复拉流
    audio_from_video = want_audio and (
        (bool(res.audio_url) and bool((res.extra or {}).get("audio_from_video")))
        or (only == "audio" and not res.audio_url and bool(streams))
    )
    audios = [res.audio_url] if (
        want_audio and res.audio_url and not audio_from_video) else []
    images = list(res.image_items or []) if want_image else []
    access = (res.extra or {}).get("access") or {}
    access_mode = access.get("mode") or ""

    if not (want_video and streams or audios or images or audio_from_video):
        if only:
            log("  ⚠️ 没有可下载的 %s（该作品可能是纯文字笔记）" % only)
        else:
            log("  ⚠️ 没有可下载的媒体直链（该作品可能是纯文字笔记 / 直播回放）")
        return saved

    # --- 视频：串行，且主域名失败时自动切备用域名
    local_video = None
    video_streams = streams if want_video else []
    for i, s in enumerate(video_streams, 1):
        cands = [s.url] + [b for b in (s.backups or []) if b]
        ext = guess_ext(s.url, ".mp4")
        name = "%s%s" % (base, ext) if i == 1 else "%s_%d%s" % (base, i, ext)
        dest = _unique_path(os.path.join(media_dir, name))
        if verbose:
            log("  ⬇ 视频(%d/%d) %s：%s" % (i, len(streams), s.label(), os.path.basename(dest)))
        meta = {"kind": "video", "index": i, "total": len(streams),
                "name": os.path.basename(dest), "key": dest, "url": s.url}
        _emit(progress, dict(meta, type="file_start"))
        ok, n, err, fp = False, 0, None, dest
        for ci, cu in enumerate(cands):
            ok, n, err, fp = download_file(cu, dest, referer=referer,
                                           timeout=timeout, verbose=verbose,
                                           progress=progress, meta=meta)
            if ok:
                if ci and verbose:
                    log("    ℹ️ 主域名失败，已用备用地址成功")
                break
            if ci + 1 < len(cands) and verbose:
                log("    ↻ 切换备用地址重试…")
        _emit(progress, dict(meta, type="file_done", path=fp if ok else None,
                             bytes=n, error=None if ok else err))
        if ok:
            if verbose:
                log("    ✅ 完成 %s -> %s" % (human(n), fp))
            saved.append({"kind": "video", "path": fp, "bytes": n, "url": s.url})
            if local_video is None:
                local_video = fp
        else:
            log("    ❌ 失败：%s" % err)
            saved.append({"kind": "video", "path": None, "bytes": 0,
                          "url": s.url, "error": err})

    # --- 从视频提取音频：复用 asr.extract_audio_track，只做流复制不转码
    if audio_from_video:
        ext = (res.extra or {}).get("audio_ext") or ".m4a"
        suffix = "试听片段" if access_mode == "preview" else "音频"
        name = "%s_%s%s" % (base, suffix, ext)
        dest = _unique_path(os.path.join(media_dir, name))
        source_url = res.audio_url or (streams[0].url if streams else None)
        meta = {"kind": "audio", "index": 1, "total": 1,
                "name": os.path.basename(dest), "key": dest,
                "url": source_url}
        if verbose:
            log("  ⬇ 音频（从视频提取）：%s" % os.path.basename(dest))
        _emit(progress, dict(meta, type="file_start"))
        ok, n, err, fp = False, 0, None, dest
        try:
            if local_video:
                extract_audio_track(local_video, dest, timeout=timeout)
            else:
                candidates = []
                if streams:
                    first = streams[0]
                    candidates = [first.url] + [b for b in (first.backups or []) if b]
                elif res.audio_url:
                    candidates = [res.audio_url]
                last = None
                for cu in candidates:
                    try:
                        extract_audio_track(cu, dest, referer=referer,
                                            timeout=timeout)
                        last = None
                        break
                    except Exception as e:       # noqa: BLE001 - 尝试备用地址
                        last = e
                        try:
                            if os.path.exists(dest):
                                os.remove(dest)
                        except OSError:
                            pass
                if last is not None:
                    raise last
            if os.path.isfile(dest):
                n = os.path.getsize(dest)
                ok = n > 0
                if not ok:
                    err = "提取出的音频文件为空"
            else:
                err = "未能生成音频文件"
        except Exception as e:                   # noqa: BLE001 - 单文件失败不中断
            err = str(e)
        _emit(progress, dict(meta, type="file_done", path=fp if ok else None,
                             bytes=n, error=None if ok else err))
        if ok:
            if verbose:
                log("    ✅ 完成 %s -> %s" % (human(n), fp))
            saved.append({"kind": "audio", "path": fp, "bytes": n,
                          "url": source_url, "access_mode": access_mode or None})
        else:
            log("    ❌ 失败：%s" % err)
            saved.append({"kind": "audio", "path": None, "bytes": 0,
                          "url": source_url, "error": err,
                          "access_mode": access_mode or None})

    # --- 音频：串行
    if audios and access_mode == "preview" and verbose:
        log("  ℹ️ 当前是平台公开试听片段，将按试听文件命名")
    for i, u in enumerate(audios, 1):
        ext = guess_ext(u, ".mp3")
        suffix = "试听片段" if access_mode == "preview" else "音频"
        name = ("%s_%s%s" % (base, suffix, ext) if i == 1
                else "%s_%s%d%s" % (base, suffix, i, ext))
        dest = _unique_path(os.path.join(media_dir, name))
        if verbose:
            log("  ⬇ 音频：%s" % os.path.basename(dest))
        meta = {"kind": "audio", "index": i, "total": len(audios),
                "name": os.path.basename(dest), "key": dest, "url": u}
        _emit(progress, dict(meta, type="file_start"))
        ok, n, err, fp = download_file(u, dest, referer=referer, timeout=timeout,
                                       verbose=verbose, progress=progress, meta=meta)
        _emit(progress, dict(meta, type="file_done", path=fp if ok else None,
                             bytes=n, error=None if ok else err))
        if ok:
            saved.append({"kind": "audio", "path": fp, "bytes": n, "url": u,
                          "access_mode": access_mode or None})
        else:
            log("    ❌ 失败：%s" % err)
            saved.append({"kind": "audio", "path": None, "bytes": 0,
                          "url": u, "error": err,
                          "access_mode": access_mode or None})

    # --- 图片：并发，按作品内顺序补零命名，便于按序查看/上传
    if images:
        width = max(2, len(str(len(images))))
        tasks = []
        for i, item in enumerate(images, 1):
            dest = _unique_path(os.path.join(
                media_dir, "%s_图%0*d%s" % (base, width, i, guess_ext(item.url, ".jpg"))))
            tasks.append((i, item.url, dest))
        if verbose:
            log("  ⬇ 图片 %d 张（%d 并发）" % (len(tasks), min(image_workers, len(tasks))))

        def _one(i, u, d):
            meta = {"kind": "image", "index": i, "total": len(tasks),
                    "name": os.path.basename(d), "key": d, "url": u}
            _emit(progress, dict(meta, type="file_start"))
            try:
                ok, n, err, fp = download_file(u, d, referer, timeout, False,
                                               progress=progress, meta=meta)
            except Exception as e:
                ok, n, err, fp = False, 0, str(e), d
            _emit(progress, dict(meta, type="file_done", path=fp if ok else None,
                                 bytes=n, error=None if ok else err))
            return ok, n, err, fp

        results = {}
        with concurrent.futures.ThreadPoolExecutor(
                max_workers=max(1, min(image_workers, len(tasks)))) as ex:
            futs = {ex.submit(_one, i, u, d): (i, u, d)
                    for i, u, d in tasks}
            for fut in concurrent.futures.as_completed(futs):
                i, u, d = futs[fut]
                try:
                    ok, n, err, fp = fut.result()
                except Exception as e:
                    ok, n, err, fp = False, 0, str(e), d
                results[i] = (ok, n, err, fp, u)
        for i in sorted(results):
            ok, n, err, fp, u = results[i]
            if ok:
                if verbose:
                    log("    ✅ [%0*d] %s" % (width, i, os.path.basename(fp)))
                saved.append({"kind": "image", "index": i, "path": fp, "bytes": n, "url": u})
            else:
                log("    ❌ [%0*d] 失败：%s" % (width, i, err))
                saved.append({"kind": "image", "index": i, "path": None, "bytes": 0,
                              "url": u, "error": err})
    return saved
