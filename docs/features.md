# 已实现功能清单

本文件按功能域盘点 bagaoji **当前代码里真实存在**的能力，用于回答两个问题：

- 这个工具现在能做什么？
- 哪些事情它刻意不做？

每条目都标注了实现位置（文件 + 函数/类），便于对照源码。行号不写死，避免重构后失效。

> 定位一句话：**链接 / 分享口令 → 文案 + 元信息 + 媒体原片**。
> 核心解析与下载为纯 Python 标准库、零依赖、零费用。语音转写与文案总结为可选能力，
> 需自行在 `backend/.env` 配置百炼 API Key。内置免登录来源包括小红书、B站、
> 抖音、网易云音乐、汽水音乐与 Audius。

---

## 0. 功能总览

| 功能域 | 状态 | 一句话 |
|---|---|---|
| 输入与链接识别 | 已实现 | 整段口令抽链、多链接批量、stdin、按域名选适配器 |
| 小红书解析 | 已实现 | 短链展开、图文正文直取、图集原图、视频多清晰度 |
| 抖音公开解析 | 已实现 | 免 Cookie 视频、图集、实况 |
| B站 / 网易云 / 汽水 | 已实现 | 公开元信息与各自允许的匿名媒体 |
| Audius 公开音乐 | 已实现 | 官方 API、免登录、免会员 |
| 媒体下载 | 已实现 | 视频 / 音频 / 图片、试听标注、重试、备用域名、图集并发 |
| 输出 | 已实现 | 文本 / JSON / Markdown 落盘 |
| 平台登录 | 已实现 | 分平台受控网页登录、扫码登录、Cookie 导入、会话持久化、状态验证与退出 |
| 可访问状态 | 已实现 | 完整 / 试听 / 仅元信息，前端、CLI、历史与 Markdown 一致 |
| 适配器清单 | 已实现 | `--list` 展示当前可用来源 |
| 扩展机制 | 已实现 | `~/.bagaoji/adapters/*.py` 自动加载，无需 fork |
| 其他平台 | 未实现 | 快手 / 视频号 / YouTube / TikTok 等需自建适配器 |
| 视频语音转写（ASR） | 已实现（可选） | 视频 → MP3 → 百炼非实时 ASR，需在 `backend/.env` 配置 Key |
| 文案 AI 总结 | 已实现（可选） | 正文 / 转写稿 → 百炼 OpenAI 兼容接口，由用户点按触发 |

---

## 1. 输入与链接识别

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 整段分享口令自动抽链 | 从「文案 + 链接 + 引导语」混杂的整段口令里提取第一个 `http(s)` 链接，并剥掉尾部中英文标点 | `bagaoji/downloader.py` 的 `pick_url()` |
| 多链接批量 | 一次传多条链接，逐条处理；单条失败不中断，结束时汇总成功数 | `bagaoji/cli.py` 的 `main()` |
| stdin 管道输入 | `cat urls.txt \| python3 -m bagaoji --download`，每行一条链接或口令 | `bagaoji/cli.py` 的 `_read_stdin_urls()` |
| 按域名选择适配器 | 遍历已注册适配器做域名匹配（含子域）；匹配不到时明确列出「公开层当前覆盖哪些来源」，而不是抛异常 | `bagaoji/engine.py` 的 `pick_adapter()` / `parse()` |
| 强制指定适配器 | `--engine NAME`，绕过域名匹配，便于排错与对照 | `bagaoji/engine.py` 的 `pick_adapter()` |
| 批量解析接口 | `parse_many()`，逐条返回 `MediaResult`，单条失败不影响其他条 | `bagaoji/engine.py` 的 `parse_many()` |

---

## 2. 小红书解析（内置适配器）

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 4 个短链域名 | `xhslink.com` / `xhslink.cn` / `xhsurl.com` / `xhsurl.cn`，避免 `.cn` 静默失败 | `bagaoji/adapters/xhs.py` 的 `SHORT_HOSTS` |
| 短链 302 展开 | 跟随跳转，拿到带 `xsec_token` 的真实笔记页地址 | `bagaoji/adapters/xhs.py` 的 `expand_short()` |
| 短链展开失败如实报错 | 网络 / 证书 / HTTP 错误翻译成可照做的提示，不再伪装成「链接已失效」 | `bagaoji/adapters/xhs.py` 的 `ShortLinkError` / `_explain_net_error()` |
| `xsec_token` 缺失拦截 | 明确提示「不要手动删掉问号后面的参数」 | `bagaoji/adapters/xhs.py` 的 `parse()` |
| 移动端 UA | 桌面 UA 拿不到笔记数据，统一使用移动端 UA | `bagaoji/adapters/xhs.py` 的 `UA_MOBILE` |
| 内嵌 JSON 解析 | 括号平衡截取 `window.__INITIAL_STATE__`，修正 `undefined` / `NaN` 后解析 | `bagaoji/adapters/xhs.py` 的 `parse_state()` / `_slice_json()` |
| 定位笔记对象 | 从 `noteData.data.noteData` 取出笔记 dict | `bagaoji/adapters/xhs.py` 的 `note_from_state()` |
| 图文笔记正文直取 | 正文即文案，`transcript = desc`，不排队、不走转写 | `bagaoji/adapters/xhs.py` 的 `parse()` |
| 图集原图直链 | 用 `fileId` 拼**无签名**、长期有效的图床直链；带签名的临时 URL 仅作兜底 | `bagaoji/adapters/xhs.py` 的 `build_image_url()` / `image_entries()` |
| 三档图片画质 | `jpg`（统一转 JPEG，默认）/ `raw`（原始文件）/ `webp`（最小体积） | `bagaoji/adapters/xhs.py` 的 `build_image_url()` |
| 视频多清晰度 | 按 `h264` → `h265` → `h266` → `av1` 排序，带边长、体积、时长、备用地址 | `bagaoji/adapters/xhs.py` 的 `video_streams()` |
| 元信息聚合 | 标题、正文、作者、封面、点赞 / 收藏 / 评论 / 分享 | `bagaoji/adapters/xhs.py` 的 `parse()` |
| 视频首帧封面 | 无 `imageList` 时回退到视频首帧 fileId | `bagaoji/adapters/xhs.py` 的 `cover_url()` |
| 动图标记 | `livePhoto` 记录为 `ImageItem.live_photo`（仅标记，不单独落盘） | `bagaoji/adapters/xhs.py` 的 `image_entries()` |

### 数据模型

统一收敛到 `bagaoji/models.py`：

- `MediaResult`：`ok`、`platform`、`kind`、`title`、`desc`、`author`、`duration`、
  `transcript`、`stats`、`video_streams`、`image_items`、`cover`、`audio_url`、
  `item_id`、`item_url`、`error`、`extra`
- `VideoStream`：`url`、`codec`、`quality`、`width`、`height`、`size`、`duration`、`backups`
- `ImageItem`：`url`、`file_id`、`width`、`height`、`fallback_url`、`variants`、`live_photo`

便捷属性：`video_urls`、`image_urls`、`has_media`；序列化：`to_dict(keep_streams=True)`。

## 2.1 其他内置公开来源

| 来源 | 能力 | 边界 | 实现位置 |
|---|---|---|---|
| 哔哩哔哩 | 短链 → BV/av → view + playurl，分 P 直链 | 匿名画质由平台档位决定 | `bagaoji/adapters/bilibili.py` |
| 抖音 | 短链 → 公开详情，视频多码率、图集、实况 | 只解析公开作品，不绕过私密/付费内容 | `bagaoji/adapters/douyin.py` |
| 网易云音乐 | 公开元信息、歌词；可选本机登录态直链 | 匿名不返回直链；不绕过会员权益 | `bagaoji/adapters/netease.py` |
| 汽水音乐 | 公开分享页元信息、歌词、完整或试听直链 | 付费曲只根据平台公开范围返回试听 | `bagaoji/adapters/soda.py` |
| Audius | 官方公开 API 曲目解析与串流 | 门控曲目只保留公开元信息 | `bagaoji/adapters/audius.py` |

各适配器统一在 `MediaResult.extra.access` 写入 `full` / `preview` /
`metadata_only`，并附 `login_required`、`membership_required` 与面向用户的说明。

---

## 3. 媒体下载

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 流式下载 | 256 KB 分块边下边写，`.part` 临时文件，成功后 `os.replace` 原子落盘 | `bagaoji/downloader.py` 的 `_download_once()` |
| 进度输出 | 有 `Content-Length` 时显示「已下 / 总量（百分比）」，1.5 秒节流；无则只显示已下载体积 | `bagaoji/downloader.py` 的 `_download_once()` |
| 按 `Content-Type` 修正扩展名 | URL 没有扩展名时不会被误存成 `.mp4`（实际可能是 WebM） | `bagaoji/downloader.py` 的 `_download_once()` / `CT_EXT` |
| 退避重试 | 默认 3 次，间隔递增；404 / 41x 等确定性错误直接放弃 | `bagaoji/downloader.py` 的 `download_file()` |
| 备用域名切换 | 主直链失败时依次尝试 `VideoStream.backups` | `bagaoji/adapters/xhs.py` + `bagaoji/downloader.py` 的 `download_media()` |
| 图集并发 | 线程池并发下载图片，默认 4 线程 | `bagaoji/downloader.py` 的 `download_media()` |
| 视频串行 | 视频体积大，串行下载避免抢带宽 | `bagaoji/downloader.py` 的 `download_media()` |
| 编码变体控制 | 默认只下第一路，`--all-videos` 才下全部（上限 4 路） | `bagaoji/downloader.py` 的 `download_media()` |
| 媒体类型筛选 | `--only video\|audio\|image` | `bagaoji/cli.py` 的 `build_parser()` |
| 视频提取音频 | 视频结果（B站 / 抖音 / 小红书）点「提取音频」后预设仅音频下载，复用 `only="audio"` 下载任务与 ffmpeg 原始音轨流复制逻辑，不转码 | `bagaoji/downloader.py` 的 `download_media()`、`frontend/src/stores/downloadDialog.ts` 的 `openDownload()` |
| 重名避让 | 目标已存在则追加 `(2)`、`(3)`… | `bagaoji/downloader.py` 的 `_unique_path()` |
| 文件名安全化 | 标题中的 `\/:*?"<>|` 与换行替换为下划线，长度截断 | `bagaoji/downloader.py` 的 `safe_name()` |
| 图集有序命名 | 按作品内顺序补零命名，便于按序查看 / 上传 | `bagaoji/downloader.py` 的 `download_media()` |
| 体积人类化 | `human()` 输出 `88.0KB` / `29.9MB` 形式 | `bagaoji/downloader.py` 的 `human()` |

> 小红书适配器仍只产出视频与图片；网易云、汽水与 Audius 的结果已接入音频
> 播放和下载。试听片段会命名为 `标题_试听片段.*`，封面仍只输出 URL。

---

## 4. 输出

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 三种视图 | `--mode text`（默认，只要文案）/ `parse`（元信息 + 直链 + 封面）/ `both` | `bagaoji/cli.py` 的 `_emit()` |
| JSON 输出 | `--json`，含 `video_streams`、`image_details`、`downloads`，便于管道消费 | `bagaoji/cli.py` 的 `_emit()` / `bagaoji/models.py` 的 `to_dict()` |
| Markdown 落盘 | `--out DIR` 每条结果生成一个 `.md`：元数据表、互动、文案、直链、已落盘文件 | `bagaoji/cli.py` 的 `to_markdown()` |
| 媒体目录可分离 | `--media-dir` 与 `--out` 分开，便于文案与素材分开放 | `bagaoji/cli.py` 的 `main()` |
| 多结果重名处理 | 多条结果标题相同而落到同一个 `.md` 时自动加 `(2)`、`(3)` | `bagaoji/cli.py` 的 `main()` |
| 文案缺省提示 | 视频笔记且无逐字稿时，提示加 `--transcribe` 可提取语音文案 | `bagaoji/cli.py` 的 `_emit()` |
| 退出码 | 全部成功 `0`；有失败 `1`；参数错误 / 未启用 `2` | `bagaoji/cli.py` 的 `main()` |

### 命令行参数（完整）

| 参数 | 作用 |
|---|---|
| `--mode parse\|text\|both` | 视图选择，默认 `text` |
| `--download` | 实际下载媒体 |
| `--transcribe` | 提取视频语音文案（视频 → MP3 → 百炼 ASR） |
| `--only video\|audio\|image` | 只下载某一类 |
| `--img-mode jpg\|raw\|webp` | 图片画质，默认 `jpg` |
| `--workers N` | 图集并发线程数，默认 4 |
| `--all-videos` | 下载全部视频编码变体 |
| `--out DIR` | Markdown 输出目录 |
| `--media-dir DIR` | 媒体落盘目录，默认同 `--out` |
| `--timeout N` | 单文件下载超时秒数，默认 120 |
| `--cookie STR` | 本次调用使用的 Cookie |
| `--cookie-file PATH` | 从文件读取 Cookie |
| `--json` | 结构化输出 |
| `--engine NAME` | 强制指定适配器 |
| `--auth` | 查看登录态说明与本地凭据来源 |
| `--list` | 列出已注册适配器 |
| `-q` / `--quiet` | 减少进度输出 |
| `--version` | 版本号 |

---

## 5. 语音转写（可选，ASR）

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 视频 → MP3 | 用 `ffmpeg` 直接把视频直链转成 16kHz 单声道 MP3；远程读取失败时自动回退「先下载再转码」 | `bagaoji/asr.py` 的 `extract_audio()` |
| 时长上限 | 单次识别只支持 5 分钟以内的视频，超长直接给出明确提示 | `bagaoji/asr.py` 的 `MAX_DURATION` / `transcribe_media_result()` |
| 百炼非实时 ASR | MP3 以 Base64 Data URI 提交，读取 `output.text`；纯标准库 HTTP 调用 | `bagaoji/asr.py` 的 `transcribe_audio()` |
| 多清晰度回退 | 优先挑体积最小的一路视频；主直链失败时依次尝试备用域名 | `bagaoji/asr.py` 的 `_pick_stream()` |
| 配置读取 | 从 `backend/.env` 读取 `DASHSCOPE_API_KEY` / `BAILIAN_WS_HOST` / `ASR_MODEL`，已存在的环境变量优先 | `bagaoji/config.py` 的 `asr_settings()` |
| 可用性自检 | `/api/health` 返回 `asr.enabled` 与原因（缺 Key、缺 ffmpeg、模型是流式等） | `bagaoji/asr.py` 的 `asr_ready()` |
| Web 转写任务 | `POST /api/transcribe` 创建任务，SSE 推送阶段；同一时间最多 2 个任务 | `bagaoji/server.py` 的 `_run_asr()` / `_api_transcribe()` |
| CLI 转写 | `--transcribe` 在解析后直接输出语音文案，并写入 Markdown | `bagaoji/cli.py` 的 `main()` |

> 语音转写默认**不自动触发**：界面里需要点「提取视频文案」，避免无意消耗额度。
> `ASR_MODEL` 必须是**非流式**模型（如 `qwen-audio-3.0-asr-flash`），
> `*-streaming` 属于实时 WebSocket 模型，HTTP 接口无法使用。

---

## 5.5 文案总结（可选，AI）

| 功能 | 说明 | 实现位置 |
|---|---|---|
| OpenAI 兼容调用 | 用标准库 urllib 调百炼 `/compatible-mode/v1/chat/completions`，默认 `deepseek-v4.1-flash-1017` | `bagaoji/summarize.py` 的 `summarize_text()` |
| 总结来源 | 优先用视频转写稿，其次用图文笔记正文；视频还没有文案时提示先提取 | `bagaoji/server.py` 的 `_api_summarize()` |
| 用户触发 | 工作台结果卡与解析历史里各有一个「总结」按钮，不自动调用 | `frontend/src/stores/summary.ts` |
| 结果持久化 | 总结返回前端写回浏览器本地历史 payload，重新解析时不会被覆盖 | `frontend/src/stores/summary.ts`、`frontend/src/storage/history.ts` |
| 配置读取 | 从 `backend/.env` 读取 `DASHSCOPE_API_KEY` / `BAILIAN_WS_HOST` / `SUMMARY_MODEL` | `bagaoji/config.py` 的 `summary_settings()` |
| 可用性自检 | `/api/health` 返回 `summary.enabled` 与原因 | `bagaoji/summarize.py` 的 `summarize_ready()` |

> 总结默认关闭思考（`enable_thinking=False`），单次输入截断到 6 万字以内；
> 与语音转写一样，只有用户明确点按才会产生调用费用。

---

## 6. 平台登录与会话管理

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 按平台会话库 | 设置页为 B站、抖音、小红书、网易云、汽水独立展示登录状态；Cookie 由前端保存在浏览器 IndexedDB，请求时随请求体传给后端；CLI 仍保留显式 Cookie 优先级 | `frontend/src/storage/platformSessions.ts`、`bagaoji/platform_auth.py`、`bagaoji/auth.py` 的 `resolve()` |
| 扫码登录 | B站支持生成二维码、轮询等待/已扫码/确认状态并校验账号 | `bagaoji/platform_auth.py` 的 `start_qr_login()` / `poll_qr_login()` |
| 受控网页登录 | B站、抖音、小红书、网易云打开独立 WebKit 官方登录窗口，登录后自动回传并保存或验证账号 | `bagaoji/browser_login.py`、`bagaoji/native/macos_web_login.swift` |
| 会话持久化 | 默认写入浏览器 IndexedDB（库名 `bagaoji`），也可选择仅保留在当前页面内存中；后端不落盘 | `frontend/src/storage/platformSessions.ts` |
| 状态展示 | 设置页显示未登录、已保存、已登录、登录失效、验证失败、账号昵称与验证时间 | `frontend/src/components/PlatformLoginPanel.vue` |
| 分平台调用 | 适配器通过 `self.cookie()` 只读取当前平台的登录态 | `bagaoji/adapters/base.py` 的 `cookie()` |
| 两种文件格式 | JSON 映射表（按适配器名区分）、纯文本（TAB 分隔或单行裸 Cookie） | `bagaoji/auth.py` 的 `_from_cookie_file()` |
| 换行规整 | Cookie 中的换行折叠为单行，避免破坏请求头 | `bagaoji/auth.py` 的 `normalize()` |
| 脱敏展示 | 只显示字符数与 Cookie 名，不回显内容 | `bagaoji/auth.py` 的 `mask()` |
| 凭据来源盘点 | `--auth` 列出当前实际读到的本地凭据来源 | `bagaoji/auth.py` 的 `available_sources()` |

约束：本项目不内置、不上传、不写入日志任何凭据。

---

## 7. 运维与清单

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 适配器清单 | `--list`：名称、标签、是否免登录、说明、登录态收益 | `bagaoji/engine.py` 的 `describe()` |
| 解析阶段重试 | 笔记页拉取失败时按 `retries` 重试，间隔 1.5 秒 | `bagaoji/adapters/xhs.py` 的 `parse()` |

---

## 8. 扩展与二次开发

| 功能 | 说明 | 实现位置 |
|---|---|---|
| 私有适配器自动加载 | 把 `*.py` 放进 `~/.bagaoji/adapters/`，启动时自动注册，无需修改本仓库 | `bagaoji/adapters/__init__.py` 的 `load_user_adapters()` |
| 三种注册写法 | 模块内 `ADAPTER` / `ADAPTERS`，或直接定义 `Adapter` 子类（自动实例化） | `bagaoji/adapters/__init__.py` 的 `load_user_adapters()` |
| 加载失败不致命 | 单个私有适配器导入失败只跳过并记录，不影响主流程 | `bagaoji/adapters/__init__.py` 的 `load_user_adapters()` |
| 适配器基类 | `matches()` 域名匹配、`cookie()` 凭据、`info()` 元信息 | `bagaoji/adapters/base.py` 的 `Adapter` |
| 作为库使用 | `parse()` / `parse_many()` / `pick_adapter()` / `available_adapters()` / `resolve_cookie()` | `bagaoji/__init__.py` |
| 可安装 CLI | `pip install .` 或 `pipx install .` 后可直接执行 `bagaoji` | `pyproject.toml` 的 `[project.scripts]` |
| 模板与示例 | `examples/custom_adapter_template.py`、`examples/parse_and_download.py` | `examples/` |
| 接入文档 | 适配器契约、端点形态、检查清单与排错表 | `docs/extending.md` |

---

## 9. 明确未实现（能力边界）

| 项 | 现状 |
|---|---|
| 快手 / 视频号 / YouTube / TikTok 等 | 无内置适配器；需自建并放入 `~/.bagaoji/adapters/` |
| 超长视频转写（>5 分钟） | 同步 ASR 单次上限 5 分钟，超长视频直接提示，不做切片 |
| 说话人分离 / 热词 | 接口支持，但当前界面与 CLI 未暴露这些参数 |
| 封面自动下载 | 仅输出 URL，下载器不落盘封面 |
| 会员/付费内容完整解锁 | 不提供；汽水付费曲只返回平台公开试听，网易云匿名只返回公开元信息与歌词 |
| 动图（Live Photo）分离保存 | 保留图片与实况视频元信息，不自动成对落盘 |
| 绕过登录 / 付费 / 人机验证 | 不提供，且与项目定位相悖 |
| 代理 / 限速 / 断点续传 | 无；有失败重试，但不支持断点续传 |
| 批量并行解析 | 多条链接串行解析；仅图集下载是并发的 |

---

## 10. 模块与职责

| 模块 | 职责 |
|---|---|
| `bagaoji/cli.py` | 参数解析、输出渲染、Markdown 导出、批量主流程 |
| `bagaoji/engine.py` | 适配器选择与解析分发 |
| `bagaoji/adapters/__init__.py` | 适配器注册表与私有适配器加载 |
| `bagaoji/adapters/base.py` | 适配器基类：域名匹配与登录态 |
| `bagaoji/adapters/xhs.py` | 小红书专线：短链 → 笔记页 → 内嵌 JSON |
| `bagaoji/adapters/bilibili.py` | B站：短链 → BV/av → view + playurl |
| `bagaoji/adapters/douyin.py` | 抖音公开作品：视频、图集、实况 |
| `bagaoji/adapters/netease.py` | 网易云：公开元信息、歌词与可选登录态直链 |
| `bagaoji/adapters/soda.py` | 汽水：公开分享页、歌词与完整/试听直链 |
| `bagaoji/adapters/audius.py` | Audius 官方公开音乐 API |
| `bagaoji/access.py` | 统一完整 / 试听 / 仅元信息状态 |
| `bagaoji/downloader.py` | 链接抽取、文件下载、重试、并发、命名 |
| `bagaoji/asr.py` | 视频抽音轨、MP3 转码、百炼非实时 ASR |
| `bagaoji/summarize.py` | 调百炼 OpenAI 兼容接口生成文案总结 |
| `bagaoji/config.py` | 读取 `.env` 中的百炼凭据与模型配置 |
| `bagaoji/models.py` | 统一数据结构 |
| `bagaoji/auth.py` | Cookie 读取、优先级、脱敏与指引 |
| `bagaoji/platform_auth.py` | 按平台会话库、受控网页登录、扫码登录、状态验证与退出 |
| `bagaoji/__init__.py` | 库级导出与版本号 |

---

## 维护提示

新增或移除用户可见能力时，请同步更新本文件：

1. 在对应功能域表格里增删一行，并写明实现位置（文件 + 函数/类）；
2. 若触及能力边界（第 9 节），一并调整；
3. 若新增模块，补进第 10 节。
