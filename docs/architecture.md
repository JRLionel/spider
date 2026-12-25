# 实现架构与设计要点

这份文档面向「想知道它背后怎么跑」的读者：从一条链接进来到文案、原片落盘，
中间经过了什么，以及几个关键设计为什么这么定。

只想先用起来，看 [README](../backend/README.md) 或 [社区图文说明](community.md)；
想知道现在支持哪些能力，看 [功能清单](features.md)。

---

## 1. 完整链路：一条小红书链接发生了什么

这一节按**信息源**拆开讲：以「用户在小红书 App 里复制了一条分享链接，粘贴进工作台」为例，
从输入到最终产出**文案 / 视频 / 图片**，后台逐步做了什么。CLI 与 Web 走的是同一套后端，
只是入口不同。

### 总览

```text
用户粘贴链接 / 整段分享口令
   │
   ├─ Web 工作台   WorkspaceView → POST /api/parse
   └─ CLI          python3 -m bagaoji "<链接>"
   │
   ▼
engine.parse()                     # 抽链 + 按域名选适配器
   │  downloader.pick_url()         # 从整段口令里取第一个 http(s)
   │  engine.pick_adapter()         # 匹配 xhslink.com/.cn、xhsurl.com/.cn、xiaohongshu.com/rednote.com
   ▼
XhsAdapter.parse()                 # bagaoji/adapters/xhs.py
   1. 短链 302 展开 → 带 xsec_token 的笔记页地址
   2. 移动端 UA GET 笔记页（失败最多尝试 2 次）
   3. 从 window.__INITIAL_STATE__ 括号平衡截取 JSON
   4. 定位 noteData.data.noteData
   ├─ 图文笔记 → transcript = desc（正文直取）；imageList → 原图直链
   └─ 视频笔记 → video.media.stream → 多编码 / 清晰度直链；transcript 留空
   ▼
MediaResult                        # 统一数据结构（models.py）
   │
   ├─ 文案：图文笔记已就绪；视频点「提取视频文案」→ POST /api/transcribe
   ├─ 图片 / 视频：点「下载」→ POST /api/download → 下载线程 → 本地文件
   └─ AI 总结：点「总结」→ POST /api/summarize
   ▼
前端结果卡 / 解析历史 / Markdown 导出 / 本地落盘
```

Web 端的服务入口是 `bagaoji/server.py`，业务逻辑并不在 HTTP 层重写：
`/api/parse` 直接调用 `engine.parse()`，`/api/download` 直接调用 `downloader.download_media()`，
`/api/transcribe` / `/api/summarize` 分别调用 `asr.py` / `summarize.py`。

### 第 1 步：输入归一与分流

| 操作 | 位置 | 说明 |
|---|---|---|
| 从整段分享口令抽链接 | `downloader.pick_url()` | 用户经常直接粘贴「文案 + 链接 + 表情」的整段口令，这里只取第一个 `http(s)` 链接 |
| 按域名选适配器 | `engine.pick_adapter()` | 遍历已注册适配器做域名匹配，含子域；小红书短链 4 个域名与笔记域名都已覆盖 |
| 选不到适配器 | `engine.parse()` | 返回「公开层当前覆盖哪些来源」，而不是抛一个看不懂的异常 |
| 显式指定适配器 | CLI `--engine xhs` / 请求体 `engine` | 跳过域名匹配，便于排错与对照 |

> 对其它信息源来说，入口之后的契约完全相同：适配器只需把页面 / 接口数据收敛成
> `MediaResult`，后面的下载、转写、总结、历史与进度推送都无需改动。

### 第 2 步：展开短链，拿到笔记页

| 操作 | 位置 | 说明 |
|---|---|---|
| 识别短链域名 | `is_short_url()` / `SHORT_HOSTS` | `xhslink.com`、`xhslink.cn`、`xhsurl.com`、`xhsurl.cn`；缺一个都会让对应链接静默失败 |
| 跟随 302 | `expand_short()` | 用移动端 UA 请求短链，拿到带 `xsec_token` 的真实笔记页地址 |
| 网络错误翻译 | `ShortLinkError` / `_explain_net_error()` | 把证书、HTTP、DNS 错误翻成用户能照做的提示，不笼统地说「链接已失效」 |
| 提取笔记 ID | `note_id_of()` | 从 `/explore/{id}`、`/discovery/item/{id}`、`/item/{id}` 中取 16～32 位十六进制 ID |
| 校验 `xsec_token` | `XhsAdapter.parse()` | 缺令牌直接拦截并提示「不要手动删掉问号后面的参数」 |

### 第 3 步：拉取笔记页

`_http_get()` 统一做三件事：

1. **强制移动端 UA** —— 桌面 UA 拿到的 HTML 不含笔记数据，这是最常见的翻车点；
2. **解 gzip** —— 平台可能压缩响应；
3. **带可选 Cookie** —— 免登录即可工作，带上登录态只是让风控场景更稳。

解析阶段默认最多尝试 2 次，失败间隔 1.5 秒；瞬时失败能自愈，确定性失败则如实报错。

### 第 4 步：解析内嵌 JSON

| 操作 | 位置 | 说明 |
|---|---|---|
| 定位状态对象 | `parse_state()` | 找到 `window.__INITIAL_STATE__` |
| 截取 JSON | `_slice_json()` | 从第一个 `{` 开始按大括号平衡截取，跳过字符串内部，避免被正文里的花括号干扰 |
| 修正 JS 字面量 | `parse_state()` | 把 `undefined` / `NaN` 修正为 `null`，再交给 `json.loads` |
| 定位笔记对象 | `note_from_state()` | 取 `noteData.data.noteData`；取不到通常意味着令牌失效、笔记删除或设为私密 |

### 第 5 步：按内容类型分岔

小红书返回的 `note` 对象里，`type` 决定后续产出路径：

| 产出 | 图文笔记 | 视频笔记 |
|---|---|---|
| **文案** | `desc` 直接写入 `transcript`，不走 ASR、不排队、不耗额度 | `transcript` 留空，标记 `extra.asr_required = true`，等用户按需转写 |
| **图片** | `imageList` → `ImageItem` 列表，按 `fileId` 拼无签名原图直链 | 若笔记同时带 `imageList`，也一并提取（封面 / 配图） |
| **视频** | 无 | `video.media.stream` → `VideoStream` 列表，带清晰度、体积、时长与备用地址 |
| **封面** | `imageList[0]` | `imageList[0]`，没有则回退视频首帧的 `firstFrameFileid` |
| **元信息** | 标题、正文、作者、点赞 / 收藏 / 评论 / 分享、作品 ID 与规范地址 | 同左，另含时长 |

关键细节：

- **图片直链不带签名**：`https://sns-img-hw.xhscdn.com/{fileId}` 长期有效；
  页面上带签名的临时地址只作兜底。`jpg` 模式追加 `?imageView2/2/w/0/format/jpg`，
  `webp` 模式追加 `?imageView2/2/w/0/format/webp`，`raw` 模式直出原文件。
- **视频按编码排序**：`h264 → h265 → h266 → av1`，每路保留 `masterUrl` 与
  `backupUrls`；下载时主地址失败会自动切备用地址。
- **互动数据为 0 的项不写入**，避免结果里出现一排「点赞 0」。

### 第 6 步：返回前端并由浏览器存档

`POST /api/parse` 做的是无状态薄封装：

1. 接收 `urls`、`engine`、`img_mode`、可选 `cookie` 与 `cookies` 映射，一次最多 20 条；
2. 逐条调用 `engine.parse()`，单条异常只影响自己，不中断整批；
3. 后端不落盘任何数据，直接返回 `{"results": [...], "summary": {...}}`；
4. 前端 `WorkspaceView` 渲染结果卡，并把成功结果写入浏览器 IndexedDB（库名
   `bagaoji`），按 `platform:item_id` 去重，重复解析只刷新内容（已生成的转写稿 /
   总结不会被覆盖）。清空站点数据或更换浏览器后记录会丢失。

### 第 7 步：产出文案

**图文笔记**：解析完成时 `transcript` 已经是正文。前端结果卡可直接复制、导出 Markdown；
CLI 默认模式也会把文案打印出来。

**视频笔记**：用户在结果卡上点「提取视频文案」（CLI 用 `--transcribe`）后，走
`POST /api/transcribe`，服务端创建一个转写任务：

1. `asr_ready()` 检查 `ffmpeg` / `ffprobe`、`DASHSCOPE_API_KEY`、`ASR_MODEL` 是否就绪；
2. `transcribe_media_result()` 校验时长，超过 5 分钟直接给出明确提示；
3. `_pick_stream()` 优先挑体积最小的一路视频（转写只要音轨，下载量越小越好）；
4. `extract_audio()` 用 `ffmpeg` 把视频转成 16kHz 单声道 MP3；远程直读被 CDN 拒绝时，
   自动回退成「先下载到临时文件再转码」，并先探测是否真的含音轨；
5. `transcribe_audio()` 把 MP3 以 Base64 Data URI 提交百炼非实时 ASR，依次读取
   `output.text` / `output.sentence.text` / `output.choices[].message.content[].text`；
6. 转写结果返回前端（由前端写回浏览器本地历史），同时通过 SSE 推送
   `preparing → transcribing → done` 阶段。

> 转写**不会自动触发**，必须用户点按，避免无意消耗额度。单次上限 5 分钟，
> `ASR_MODEL` 必须是**非流式**模型（以 `-streaming` 结尾的实时模型会被提前拦截）。

### 第 8 步：产出视频与图片

用户点「下载」后，前端把选中的解析结果、保存目录、媒体类型、并发数等提交给
`POST /api/download`。服务端：

1. 把前端回传的 JSON 还原成 `MediaResult`，过滤掉没有媒体的结果；
2. 校验 `only` / `workers` / `timeout`，创建媒体目录；
3. `_create_task()` 生成任务并开后台线程执行，立即返回任务快照；
4. `download_media()` 按类型落盘：

| 类型 | 策略 | 落盘细节 |
|---|---|---|
| **视频** | 串行，默认只下第一路；`--all-videos` 才下全部编码变体（上限 4 路） | 主地址失败自动切 `backups`；最多尝试 3 次、间隔递增，404 / 41x 等确定性错误不重试 |
| **图片** | 线程池并发，默认 4 线程 | 按作品内顺序补零命名：`标题_图01.jpg`、`标题_图02.jpg`…… |
| **音频** | 串行（当前小红书适配器不产出 `audio_url`） | 有则按 `标题 - 作者_音频.mp3` 命名 |

所有文件都走同一套下载器：

- 256 KB 分块流式写入 `.part`，完成后 `os.replace` 原子落盘；
- 按响应头 `Content-Type` 修正扩展名（URL 没扩展名时不会把 WebM 误存成 `.mp4`）；
- 标题做文件名安全化，重名自动追加 `(2)`、`(3)`。

下载过程中通过 `GET /api/tasks/{id}/events`（SSE）推送 `file_start` /
`file_progress` / `file_done` / `task_done`；SSE 断开时前端自动降级为 900ms 轮询。
任务结束后，前端根据任务快照把落盘文件清单写入浏览器 IndexedDB 的下载记录，
并给对应历史累加下载次数。

CLI 同步骤用 `--download --out DIR` 完成，并可额外生成一份 Markdown（`to_markdown()`）。

### 第 9 步：AI 总结（可选）

用户在结果卡或解析历史里点「总结」后，走 `POST /api/summarize`：

1. 取 `transcript`，没有则退回 `desc`；视频还没有转写稿时提示先提取文案；
2. 截断到 6 万字以内，调用百炼 OpenAI 兼容接口（默认 `deepseek-v4.1-flash-1017`）；
3. 默认关闭思考（`enable_thinking=False`），输出 400 字以内的中文要点；
4. 总结返回前端并写回浏览器本地历史 payload，重新解析时不会被覆盖。

### 最终产出对照

| 想要什么 | 触发方式 | 实际产出 |
|---|---|---|
| **文案** | 解析图文笔记 / 视频点「提取视频文案」 | `MediaResult.transcript`；可复制、导出 Markdown、写入浏览器本地历史 |
| **图片** | 下载，`only=image` 或默认全部 | `标题_图01.jpg` 等原图，顺序与笔记一致 |
| **视频** | 下载，`only=video` 或默认全部 | `标题.mp4` 等原片；主域名失败自动切备用 |
| **音频** | 下载，`only=audio` 或默认全部 | 完整音频命名 `_音频`；公开试听片段命名 `_试听片段` |
| **归档** | CLI `--out DIR` / Web 下载 | Markdown 文案 + 同目录媒体文件 |
| **AI 总结** | 点「总结」 | 写回浏览器本地历史的 `summary`，不自动调用 |

---

## 2. 实测验证记录

以下均为真实跑通的结果，不是文档转述：

| 场景 | 链接类型 | 结果 |
|---|---|---|
| 图集笔记 | `xhslink.cn/o/...` | 5 张原图落盘（1920×2560 + 4×1242×1660），全部经文件类型校验为 JPEG |
| 图文单图 | `xhslink.cn/o/...` | 正文 1200×1600，正文 661 字直取，互动数据完整 |
| 视频笔记 | `xhslink.com/o/...` | h264 / h265 两档 720×1280 识别正确（29.9MB / 35.3MB），封面与时长可取 |

---

## 3. 设计要点

这几个点都是踩过坑之后定下来的，改动前请先读原因。

### 3.1 为什么小红书要单独一条通道

通用解析站对小红书常常只做到「拿到图」，但拼出来的图片直链会**丢掉图床的 OSS 路径前缀**（如 `oss-ae/`），实测直接 404：

```text
别处给的：   https://sns-img-hw.xhscdn.com/notes_pre_post/1040g3v8...    -> 404
笔记页里的：  oss-ae/notes_pre_post/1040g3v8...                            -> 200
```

而这个前缀**因笔记而异**（实测两篇笔记一有一无），无法靠猜补全，必须从笔记页取原始 `fileId`。
因此小红书走独立通道：短链 → token → 笔记页 → 内嵌 JSON。

### 3.2 三条硬性约束（小红书）

1. **`xsec_token` 是硬性必需**，不是统计参数。删掉后请求同一篇笔记只会返回空骨架页
   （不同笔记 ID 的页面字节数完全一致），笔记数据键根本不存在。
   → 必须用 App 里「分享 → 复制链接」得到的链接，不要手动删问号后的参数。
2. **短链有 4 个域名**：`xhslink.com` / `xhslink.cn` / `xhsurl.com` / `xhsurl.cn`。
   只识别 `.com` 会让 `.cn` **静默失败**——返回 200 但没有任何内容。四个都已覆盖。
3. **必须用移动端 UA**。桌面 UA 拿到的 HTML 里不含笔记数据，这是最常见的翻车点。

### 3.3 图片直链不要签名

`fileId` 直接拼图床域名即可，**长期有效**；页面上那些带签名的临时地址
（形如 `sns-webpic-qc.xhscdn.com/{时间}/{md5}/...`）反而会过期，只作兜底。

同一张 1242×1660 实测：`raw` 823 KB / `jpg` 88 KB / `webp` 53 KB。

### 3.4 下载器的三个细节

- **按响应头 `Content-Type` 反推扩展名**：有些代理直链 URL 上没有扩展名，
  按 URL 猜会得到假的 `.mp4`（实际是 WebM）。
- **退避重试 + 备用域名切换**：CDN 会偶发 403/5xx，而签名本身往往还有效
  （实测同一签名 URL 前一次被拒、紧接着重试即成功）。只有 403/408/429/5xx
  与网络错误才重试；404 这类确定性错误重试无意义。
- **图集并发、视频串行**：图集常见 9~18 张，并发收益明显；视频体积大，串行避免抢带宽。
  视频默认只下第一路——同一分辨率常同时给 h264/h265 两个编码变体，全下等于白拉一倍体积。
