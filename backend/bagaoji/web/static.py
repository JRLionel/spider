"""前端静态资源解析与兜底提示页。"""

from __future__ import annotations

import mimetypes
import urllib.parse

from .state import ApiError

HINT_PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>Thunder · 本地工作台</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f6f1e7;
color:#211c15;font:15px/1.8 "PingFang SC",system-ui,sans-serif}
.card{max-width:640px;padding:40px 44px;background:#fffdf8;border:1px solid #e2d7c4;
border-radius:16px;box-shadow:0 20px 60px -40px rgba(33,28,21,.5)}
h1{font:600 28px/1.3 "Songti SC",serif;margin:0 0 8px}
code{font-family:"SF Mono",ui-monospace,monospace;background:#f3ede0;padding:2px 6px;border-radius:4px}
pre{background:#211c15;color:#f6f1e7;padding:16px 18px;border-radius:10px;overflow:auto}
a{color:#b8402a}
</style>
<div class="card"><h1>前端还没有构建</h1>
<p>后端 API 已在运行。构建一次前端，然后刷新本页：</p>
<pre>cd frontend
npm install
npm run build</pre>
<p>开发前端时也可以单独运行 <code>npm run dev</code>，并保持本服务在
<code>127.0.0.1:8765</code> 运行。</p>
<p><a href="/api/health">查看 API 状态</a></p></div></html>"""


def static_response(dist, path):
    """返回 ``(body, content_type, cache_control)``；找不到时回落 index.html。"""
    if not dist.is_dir():
        return HINT_PAGE.encode("utf-8"), "text/html; charset=utf-8", None

    rel = urllib.parse.unquote(path.lstrip("/")) or "index.html"
    if rel.endswith("/"):
        rel += "index.html"
    target = (dist / rel).resolve()
    try:
        target.relative_to(dist.resolve())
    except ValueError:
        raise ApiError("非法路径", 403)
    if target.is_dir():
        target = target / "index.html"
    if not target.is_file():
        # hash 路由：未知路径统一回落到 index.html
        target = dist / "index.html"
        if not target.is_file():
            raise ApiError("文件不存在", 404)

    ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/javascript",
                                              "application/json"):
        ctype += "; charset=utf-8"
    body = target.read_bytes()
    cache = ("public, max-age=31536000, immutable"
             if "/assets/" in ("/" + rel) else "no-cache")
    return body, ctype, cache
