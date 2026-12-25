"""适配器公共工具：域名匹配、短链展开与内嵌 JSON 截取。

各来源的差异（UA、请求头、签名）留在各自的适配器里，这里只收敛重复的
通用逻辑，避免每个适配器各复制一份。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

__all__ = ["expand_short", "get_json", "host_of", "is_host", "match_host",
           "slice_json"]


def host_of(url):
    return (urllib.parse.urlparse(url or "").hostname or "").lower()


def match_host(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


def is_host(url, domains):
    host = host_of(url)
    return bool(host) and match_host(host, domains)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_NO_REDIRECT = urllib.request.build_opener(_NoRedirect)


def expand_short(url, user_agent, timeout=25, hops=5):
    """跟随 302 拿到真实地址，只读 `Location`、不拉最终页面。"""
    current = url
    for _ in range(hops):
        req = urllib.request.Request(current, headers={"User-Agent": user_agent})
        try:
            with _NO_REDIRECT.open(req, timeout=timeout) as r:
                return r.geturl() or current
        except urllib.error.HTTPError as e:
            loc = e.headers.get("Location")
            if not loc:
                raise
            current = urllib.parse.urljoin(current, loc)
    return current


def slice_json(s, start):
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


def get_json(url, headers=None, timeout=20):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))
