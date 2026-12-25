#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地 Web 服务入口 —— 给前端界面提供一层薄 API，业务逻辑全部复用现有模块。

    python3 -m bagaoji.server               # 打开 http://127.0.0.1:8765
    python3 -m bagaoji.server --port 9000 --no-browser

只监听回环地址；不提供 CORS 通配；不持久化任何用户数据——解析历史、下载
记录与平台登录态全部由前端保存在浏览器本地存储（IndexedDB），每次请求由
前端把需要的 Cookie 随请求体传给后端。

实现按职责拆在 `bagaoji/web/` 下：
    state.py       共享状态、配置常量与 ApiError
    tasks.py       下载任务与进度事件
    asr_tasks.py   语音转写任务
    api.py         业务接口（解析 / 下载 / 转写 / 总结 / 平台登录）
    static.py      前端静态资源与兜底提示页
    sse.py         任务进度 SSE 推送
    handler.py     HTTP 路由与请求/响应处理

接口一览
--------
GET    /api/health             版本与运行状态
POST   /api/parse              解析链接（支持批量 / 整段口令，可携带 cookies 映射）
POST   /api/download           用解析结果创建下载任务
GET    /api/tasks              任务列表
GET    /api/tasks/{id}         任务快照
GET    /api/tasks/{id}/events  下载进度 SSE
DELETE /api/tasks/{id}         清除已结束的任务记录
POST   /api/transcribe         创建视频语音转写任务
GET    /api/transcribe/{id}    转写任务快照
GET    /api/transcribe/{id}/events  转写进度 SSE
POST   /api/summarize          用 AI 总结一条结果的文案
GET    /api/adapters           已注册适配器
POST   /api/netease/liked      读取网易云喜欢列表（请求体携带 cookie）
POST   /api/platform-auth      各平台登录状态（请求体携带 records）
POST   /api/platform-auth/cookie             验证平台 Cookie
POST   /api/platform-auth/{platform}/qr/start 发起扫码登录
GET    /api/platform-auth/{platform}/qr/{id}  查询扫码状态
POST   /api/platform-auth/{platform}/browser/start 打开受控网页登录
GET    /api/platform-auth/{platform}/browser/{id}  查询网页登录状态
DELETE /api/platform-auth/{platform}/browser/{id}  取消网页登录
POST   /api/platform-auth/{platform}/verify   验证登录状态（请求体携带 record）
POST   /api/platform-auth/{platform}/logout   退出平台登录
POST   /api/platform-auth/refresh            批量刷新会话（请求体携带 records）
"""

from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer

from .asr import asr_ready
from .summarize import summarize_ready
from .web import state
from .web.handler import Handler
from .web.state import log

__all__ = ["main", "make_server", "Handler"]


def make_server(host="127.0.0.1", port=8765, frontend=None):
    state.set_dist(frontend)
    httpd = ThreadingHTTPServer((host, port), Handler)
    httpd.daemon_threads = True
    return httpd


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="bagaoji.server",
        description="Thunder 本地工作台：启动 API 与前端静态服务。")
    ap.add_argument("--host", default="127.0.0.1",
                    help="监听地址（默认 127.0.0.1，仅本机访问）")
    ap.add_argument("--port", type=int, default=8765, help="端口（默认 8765）")
    ap.add_argument("--frontend", metavar="DIR",
                    help="前端 dist 目录（默认 ../frontend/dist）")
    ap.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    ap.add_argument("--verbose", action="store_true",
                    help="打印 HTTP 请求行日志（操作记录默认会输出）")
    args = ap.parse_args(argv)
    state.set_verbose(args.verbose)

    if args.host not in ("127.0.0.1", "localhost", "::1"):
        print("⚠️ 正在监听 %s：本机上的其他设备将能访问此界面与你的 Cookie。"
              % args.host, file=sys.stderr)

    httpd = make_server(args.host, args.port, args.frontend)
    url = "http://%s:%d/" % ("127.0.0.1" if args.host in ("0.0.0.0", "::")
                             else args.host, args.port)
    dist = state.resolve_dist()
    print("Thunder 本地工作台：%s" % url)
    print("  前端：%s" % ("已构建 %s" % dist if dist.is_dir()
                         else "未构建（先 cd frontend && npm install && npm run build）"))
    print("  API ：%sapi/health" % url)
    print("  退出：Ctrl+C")
    sys.stdout.flush()
    ready = asr_ready()
    log("ASR：%s（模型 %s）"
        % ("可用" if ready["enabled"] else "不可用 - " + ready["reason"],
           ready["model"] or "未配置"))
    sm = summarize_ready()
    log("AI 总结：%s（模型 %s）"
        % ("可用" if sm["enabled"] else "不可用 - " + sm["reason"],
           sm["model"] or "-"))
    log("操作记录将打印在此终端。")

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
