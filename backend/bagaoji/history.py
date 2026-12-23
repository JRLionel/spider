#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析历史与下载记录 —— 标准库 sqlite3 持久化，零额外依赖。

数据库默认放在 `~/.bagaoji/history.db`，与 cookies 同一目录；可用环境变量
`BAGAOJI_HISTORY_DB` 指向别的文件（测试用）。两张表：

- history   每次解析的结果，按「平台 + 作品 ID」去重；重复解析只刷新内容
- downloads 每个下载任务里每条结果的落盘文件，用 history_id 关联回 history

读写都在模块内的锁里串行完成；连接按调用创建、用完即关，不跨线程共享。
数据库出错时直接抛给调用方，由 server 记录日志，不影响解析和下载主流程。
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time

__all__ = [
    "DB_PATH",
    "delete_item",
    "find_id",
    "get_item",
    "list_items",
    "save_download",
    "save_results",
    "save_summary",
    "save_transcript",
]

DB_PATH = os.environ.get("BAGAOJI_HISTORY_DB") or os.path.expanduser(
    "~/.bagaoji/history.db")

_LOCK = threading.RLock()
_INITIALIZED = set()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS history (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    dedupe_key       TEXT NOT NULL UNIQUE,
    created_at       REAL NOT NULL,
    parsed_at        REAL NOT NULL,
    platform         TEXT,
    platform_label   TEXT,
    kind             TEXT,
    item_id          TEXT,
    input_url        TEXT NOT NULL,
    item_url         TEXT,
    title            TEXT,
    author           TEXT,
    cover            TEXT,
    duration         REAL,
    ok               INTEGER NOT NULL DEFAULT 1,
    video_count      INTEGER NOT NULL DEFAULT 0,
    image_count      INTEGER NOT NULL DEFAULT 0,
    best_quality     TEXT,
    payload          TEXT NOT NULL,
    download_count   INTEGER NOT NULL DEFAULT 0,
    last_download_at REAL
);
CREATE INDEX IF NOT EXISTS idx_history_parsed ON history(parsed_at DESC);
CREATE INDEX IF NOT EXISTS idx_history_platform ON history(platform);

CREATE TABLE IF NOT EXISTS downloads (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id     TEXT NOT NULL,
    history_id  INTEGER,
    created_at  REAL NOT NULL,
    status      TEXT NOT NULL,
    out_dir     TEXT,
    title       TEXT,
    error       TEXT,
    files       TEXT NOT NULL DEFAULT '[]',
    UNIQUE(task_id, history_id)
);
CREATE INDEX IF NOT EXISTS idx_downloads_history
    ON downloads(history_id, created_at DESC);
"""

_INSERT_HISTORY = """
INSERT INTO history (
    dedupe_key, created_at, parsed_at, platform, platform_label, kind,
    item_id, input_url, item_url, title, author, cover, duration, ok,
    video_count, image_count, best_quality, payload
) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(dedupe_key) DO UPDATE SET
    parsed_at      = excluded.parsed_at,
    platform_label = excluded.platform_label,
    kind           = excluded.kind,
    item_url       = excluded.item_url,
    title          = excluded.title,
    author         = excluded.author,
    cover          = excluded.cover,
    duration       = excluded.duration,
    ok             = excluded.ok,
    video_count    = excluded.video_count,
    image_count    = excluded.image_count,
    best_quality   = excluded.best_quality,
    payload        = excluded.payload
"""


# ---------------------------------------------------------------- 内部工具

def _connect():
    path = os.path.abspath(os.path.expanduser(DB_PATH))
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    if path not in _INITIALIZED:
        with _LOCK:
            if path not in _INITIALIZED:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.executescript(_SCHEMA)
                conn.commit()
                _INITIALIZED.add(path)
    return conn


def _dedupe_key(res):
    platform = (res.platform or "").strip()
    item_id = (res.item_id or "").strip()
    if item_id:
        return "%s:%s" % (platform, item_id)
    return "%s:url:%s" % (platform, (res.input_url or "").strip())


def _best_quality(streams):
    best = None
    best_score = -1
    for s in streams:
        score = (s.height or 0) * 1000000 + (s.size or 0)
        if score > best_score:
            best_score = score
            best = s
    if best is None:
        return None
    if best.quality:
        return str(best.quality)
    if best.width and best.height:
        return "%dx%d" % (best.width, best.height)
    if best.height:
        return "%dP" % best.height
    return None


def _like(value):
    escaped = (value.replace("\\", "\\\\")
               .replace("%", "\\%")
               .replace("_", "\\_"))
    return "%" + escaped + "%"


def _filters(keyword, platform, kind):
    where = []
    params = []
    keyword = (keyword or "").strip()
    if keyword:
        like = _like(keyword)
        where.append("(title LIKE ? ESCAPE '\\' OR author LIKE ? ESCAPE '\\' "
                     "OR input_url LIKE ? ESCAPE '\\')")
        params.extend([like, like, like])
    platform = (platform or "").strip()
    if platform:
        where.append("platform = ?")
        params.append(platform)
    if kind == "video":
        where.append("ok = 1 AND kind = 'video'")
    elif kind == "audio":
        where.append("ok = 1 AND kind = 'audio'")
    elif kind == "note":
        where.append("ok = 1 AND kind <> 'video' AND kind <> 'audio'")
    return where, params


def _fmt_item(row):
    item = dict(row)
    item.pop("dedupe_key", None)
    item["ok"] = bool(item.get("ok"))
    try:
        item["payload"] = json.loads(item.get("payload") or "{}")
    except ValueError:
        item["payload"] = {}
    return item


def _fmt_download(row):
    download = dict(row)
    try:
        download["files"] = json.loads(download.get("files") or "[]")
    except ValueError:
        download["files"] = []
    return download


def _stats(conn):
    all_count = video = audio = note = week = 0
    cutoff = time.time() - 7 * 86400
    for row in conn.execute("SELECT kind, ok, parsed_at FROM history"):
        all_count += 1
        if row["ok"]:
            if row["kind"] == "video":
                video += 1
            elif row["kind"] == "audio":
                audio += 1
            else:
                note += 1
        if (row["parsed_at"] or 0) >= cutoff:
            week += 1
    platforms = [
        {
            "value": row["platform"] or "",
            "label": row["platform_label"] or row["platform"] or "未知来源",
            "count": row["count"],
        }
        for row in conn.execute(
            "SELECT platform, MAX(platform_label) AS platform_label, "
            "COUNT(*) AS count FROM history GROUP BY platform ORDER BY count DESC")
    ]
    return {"all": all_count, "video": video, "audio": audio, "note": note,
            "week": week, "platforms": platforms}


# ---------------------------------------------------------------- 写入

def _upsert(conn, res, now):
    key = _dedupe_key(res)
    # 重新解析时结果里没有文案 / 总结，别把之前生成的覆盖掉
    if not (res.transcript or "").strip() or not (res.summary or "").strip():
        row = conn.execute(
            "SELECT payload FROM history WHERE dedupe_key=?", (key,)).fetchone()
        if row:
            try:
                existing = json.loads(row["payload"] or "{}")
            except ValueError:
                existing = {}
            if not isinstance(existing, dict):
                existing = {}
            if not (res.transcript or "").strip() and existing.get("transcript"):
                res.transcript = existing["transcript"]
            if not (res.summary or "").strip() and existing.get("summary"):
                res.summary = existing["summary"]
    streams = res.video_streams or []
    images = res.image_items or []
    conn.execute(_INSERT_HISTORY, (
        key, now, now, res.platform or "", res.platform_label or "",
        res.kind or "", res.item_id, res.input_url or "", res.item_url,
        res.title, res.author, res.cover, res.duration,
        1 if res.ok else 0, len(streams), len(images),
        _best_quality(streams),
        json.dumps(res.to_dict(), ensure_ascii=False),
    ))
    row = conn.execute(
        "SELECT id FROM history WHERE dedupe_key=?", (key,)).fetchone()
    return row["id"] if row else None


def save_results(results, now=None):
    """保存一批解析结果，返回与输入同序的 history id 列表。"""
    if not results:
        return []
    now = time.time() if now is None else now
    ids = []
    with _LOCK:
        conn = _connect()
        try:
            for res in results:
                ids.append(_upsert(conn, res, now))
            conn.commit()
        finally:
            conn.close()
    return ids


def save_transcript(res, transcript):
    """把语音转写文案写回对应历史的 payload。

    历史里还没有这条记录时，按当前解析结果补一条带上文案的记录。
    """
    transcript = (transcript or "").strip()
    if not transcript:
        return
    res.transcript = transcript
    _save_payload_field(res, "transcript", transcript)


def save_summary(res, summary):
    """把 AI 总结写回对应历史的 payload，规则同 `save_transcript`。"""
    summary = (summary or "").strip()
    if not summary:
        return
    res.summary = summary
    _save_payload_field(res, "summary", summary)


def _save_payload_field(res, field, value):
    key = _dedupe_key(res)
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT id, payload FROM history WHERE dedupe_key=?",
                (key,)).fetchone()
            if row is None:
                _upsert(conn, res, time.time())
            else:
                try:
                    payload = json.loads(row["payload"] or "{}")
                except ValueError:
                    payload = {}
                if not isinstance(payload, dict):
                    payload = {}
                payload[field] = value
                conn.execute(
                    "UPDATE history SET payload=? WHERE id=?",
                    (json.dumps(payload, ensure_ascii=False), row["id"]))
            conn.commit()
        finally:
            conn.close()


def find_id(res):
    """按去重键查一条解析结果对应的 history id；没有则返回 None。"""
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT id FROM history WHERE dedupe_key=?",
                (_dedupe_key(res),)).fetchone()
            return row["id"] if row else None
        finally:
            conn.close()


def save_download(task_id, status, out_dir, created_at, rows, task_error=None):
    """写入一个下载任务的结果行，并累加对应历史的下载次数。

    rows: [{"history_id": int|None, "title": str, "files": [...]}, ...]
    """
    with _LOCK:
        conn = _connect()
        try:
            conn.execute("DELETE FROM downloads WHERE task_id=?", (task_id,))
            for row in rows:
                files = row.get("files") or []
                conn.execute(
                    "INSERT OR REPLACE INTO downloads "
                    "(task_id, history_id, created_at, status, out_dir, title, "
                    "error, files) VALUES (?,?,?,?,?,?,?,?)",
                    (task_id, row.get("history_id"), created_at, status, out_dir,
                     row.get("title"), task_error,
                     json.dumps(files, ensure_ascii=False)),
                )
                history_id = row.get("history_id")
                saved = any(f.get("status") == "done" for f in files)
                if history_id and saved:
                    conn.execute(
                        "UPDATE history SET download_count = download_count + 1, "
                        "last_download_at = ? WHERE id = ?",
                        (created_at, history_id))
            conn.commit()
        finally:
            conn.close()


# ---------------------------------------------------------------- 读取

def list_items(limit=20, offset=0, keyword="", platform="", kind=""):
    """分页读取解析历史，附带全库统计。"""
    limit = max(1, min(int(limit or 20), 100))
    offset = max(0, int(offset or 0))
    where, params = _filters(keyword, platform, kind)
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""
    with _LOCK:
        conn = _connect()
        try:
            total = conn.execute(
                "SELECT COUNT(*) FROM history" + where_sql, params).fetchone()[0]
            rows = conn.execute(
                "SELECT * FROM history" + where_sql +
                " ORDER BY parsed_at DESC, id DESC LIMIT ? OFFSET ?",
                params + [limit, offset]).fetchall()
            stats = _stats(conn)
        finally:
            conn.close()
    return {
        "items": [_fmt_item(row) for row in rows],
        "total": total,
        "stats": stats,
    }


def get_item(history_id):
    """读取一条历史详情，附带它的下载记录；不存在返回 None。"""
    with _LOCK:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM history WHERE id=?", (history_id,)).fetchone()
            if not row:
                return None
            items = conn.execute(
                "SELECT * FROM downloads WHERE history_id=? "
                "ORDER BY created_at DESC, id DESC", (history_id,)).fetchall()
        finally:
            conn.close()
    return {
        "item": _fmt_item(row),
        "downloads": [_fmt_download(d) for d in items],
    }


def delete_item(history_id):
    """删除一条历史及其下载记录，返回是否真的删掉了。"""
    with _LOCK:
        conn = _connect()
        try:
            cursor = conn.execute("DELETE FROM history WHERE id=?", (history_id,))
            conn.execute("DELETE FROM downloads WHERE history_id=?", (history_id,))
            conn.commit()
            return cursor.rowcount > 0
        finally:
            conn.close()
