# 交接手册：B站 / 网易云音乐 / 汽水音乐 适配器

> 交付日期：2026-12-22
> 输入是链接（可以直接粘整段分享口令），输出是 `MediaResult`：元信息 + 媒体直链。
> 三个适配器都遵循仓库既有的 `Adapter` 契约，**没有改动** `models.py`、`engine.py`、`downloader.py`。

---

## 0. 三十秒验证

```bash
cd backend
python3 -m bagaoji --list                      # 内置适配器都在
python3 -m bagaoji --mode parse --json "<链接>"  # 看解析结果
python3 -m bagaoji --download "<链接>" --out ~/Desktop/扒稿
```

> 三个来源都没有现成的口播文案：网易云与汽水的歌词在 `extra.lyric`（不是 `transcript`），
> B站是视频、可以加 `--transcribe` 提取语音文案（需在 `backend/.env` 配百炼 Key）。
> 所以默认的 `--mode text` 对三者都拿不到正文，要用 `--mode parse` 或 `--download`。

交付时用这三条链接实测通过：

| 来源 | 测试链接 | 结果 |
|---|---|---|
| B站 | `https://m.bilibili.com/video/BV1eNGR6rETx` | 标题/UP主/封面/时长齐全，720P mp4 直链 104 MB，直链实测 206 |
| 网易云 | `分享莫文蔚的单曲《阴天》https://163cn.tv/bnNt7eJ0 (@网易云音乐)` | 《阴天》/莫文蔚/专辑封面/43 行歌词；**无直链**（见 §3） |
| 汽水 | `《哪里都是你》@汽水音乐 https://qishui.douyin.com/s/i46e4BKk/` | 歌名/歌手/封面/歌词 + 试听直链，已实际下载出 972 KB 的 m4a |

---

## 1. 交付内容

| 文件 | 状态 | 作用 |
|---|---|---|
| `backend/bagaoji/adapters/bilibili.py` | 新增 | B站：短链 → BV/av → view + playurl |
| `backend/bagaoji/adapters/netease.py` | 新增 | 网易云：短链 → 歌曲 id → detail + lyric（+ 可选 eapi 直链） |
| `backend/bagaoji/adapters/soda.py` | 新增 | 汽水：短链 → track_id → 分享页内嵌 JSON |
| `backend/bagaoji/adapters/__init__.py` | 改动 | 加三行 `import` 与三行 `register(...)` |

其余文件一律未动。新增适配器的写法与 `adapters/xhs.py` 保持一致：模块顶部写链路与实测坑，
模块级放纯函数，底部是 `Adapter` 子类（`parse()`）。

---

## 2. 三条链路

### 2.1 B站 `bilibili/web-api`

```
b23.tv / bili2233.cn / bili.im
    --302-->  bilibili.com/video/BVxxxxxxxxxx
    --BV 号-->  x/web-interface/view     （标题 / UP主 / 封面 / 时长 / 分P 列表）
    --每个 cid-->  x/player/playurl?platform=html5   （mp4 直链）
```

- 字段映射：`title` / `desc` / `author`(UP主) / `cover` / `duration` / `stats`(播放点赞等)，
  每个分 P 一路 `VideoStream`（`quality` 取 `accept_description` 里的中文档位名）。
- `extra`：`bvid`、`aid`、`tname`、`pubdate`、`pages`、`qn`、`asr_required`。
- 可选参数：`qn`（默认 112，匿名时服务端自己降档）、`timeout`。
- 实测结论：
  1. 免登录可用，但 `accept_quality` 只有 64/16（720P/360P）。
  2. **直链不校验 Referer**——不带 Referer、拿 b23.tv 当 Referer 都是 206，所以下载器不用改。
  3. 风控是 HTTP 412 或 `code` -352/-509，匿名被拦时自动去 `x/frontend/finger/spi` 取真实 buvid 重试一次。
  4. 短链必须用 GET 展开（bili2233.cn 对 HEAD 返回 -404）。

### 2.2 网易云 `netease/web-api`

```
163cn.tv
    --302-->  y.music.163.com/m/song?id=xxxx
    --歌曲 id-->  /api/song/detail   （元信息，公开）
              -->  /api/song/lyric   （歌词，公开）
              -->  eapi/song/enhance/player/url/v1   （直链，需登录态 + AES）
```

- 字段映射：`title`(歌名) / `author`(歌手，`/` 分隔) / `cover`(专辑图) / `duration`(秒)。
- 歌词放在 **`extra.lyric`**（LRC 原文）与 `extra.lyric_translation`，**不要**当成 `transcript`——
  那个字段是留给 ASR 口播文案的。
- `extra`：`album`、`song_id`、`fee`、`level`、`audio_source`、`audio_unavailable_reason`。
- 可选参数：`level`（默认 `exhigh`）、`timeout`。
- 实测结论：
  1. 元信息与歌词免登录、免加密，直接 GET 即可。
  2. **直链免登录一律拿不到**：eapi、weapi、旧版 `/api/.../player/url`、`song/media/outer/url`
     四条路都试过，匿名全部返回 `url=null`（`cannotListenReason=1`），连 `fee=0` 的免费歌也一样。
     因此适配器只在有 Cookie 时才请求直链，没有就只给元信息 + 歌词，并在 `extra` 里写明原因。
  3. eapi 签名本身不难（固定密钥 + md5 摘要串），缺的是登录态；依赖 `cryptography`，
     按**可选依赖**处理——没装就跳过直链，不影响元信息。签名实现见 `netease.py` 的 `_eapi_params`，
     本手册不复制密钥与算法细节。

### 2.3 汽水音乐 `soda/share-page`

```
qishui.douyin.com/s/xxxx
    --302-->  music.douyin.com/qishui/share/track?track_id=xxxx
    --移动端 UA-->  分享页 HTML
    --括号平衡截取-->  _ROUTER_DATA → loaderData.track_page.audioWithLyricsOption
    -->  trackName / artistName / coverURL / duration / url / lyrics.sentences
```

- 字段映射：`title` / `author` / `cover` / `duration`(整首秒数) / `audio_url`(试听直链)。
- `extra`：`album`、`track_id`、`playable_level`、`encrypted`、`bit_rates`、
  `is_preview` / `start_ms` / `duration_ms` / `full_duration_ms`、`lyric`(LRC)。
- 实测结论：
  1. **必须用移动端 UA**。桌面 UA 的页面里没有 `_ROUTER_DATA`，只有一份不含曲目数据的 `_SSR_DATA`。
  2. 元信息、歌词、试听直链在同一份 JSON 里，不需要额外接口、不需要签名或加密（`encrypt=false`）。
  3. **付费曲目只给试听片段**：实测《哪里都是你》`group_playable_level=pay`，
     `playable_range` 是 `{start: 130752, duration: 54912}`，即 2 分 10 秒起的 60 秒。
     直链本身是完整可播的 m4a，但只有片段。
  4. 直链不校验 Referer，带不带都是 200。
  5. 适配器重写了 `matches()`：除汽水域名外也认 `douyin.com/qishui/...`，
     但**不抢抖音普通链接**（`douyin.com/video/...` 仍然无适配器）。

---

## 3. 能力边界（接手前务必读）

| 来源 | 元信息 | 直链 | 限制 | 原因 |
|---|---|---|---|---|
| B站 | ✅ | ✅ 720P/360P | 拿不到 1080P+ | 匿名被限档，需登录态 |
| 网易云 | ✅ 含歌词 | ❌ 免登录拿不到 | 直链必须有登录态 | 平台对匿名播放统一拦截 |
| 汽水 | ✅ 含歌词 | ⚠️ 仅试听片段 | 付费曲目只有约 60 秒 | 平台按 `playable_range` 裁剪 |

两个容易踩的坑：

- **汽水的 `duration` 是整首时长，`audio_url` 却可能只有 60 秒**。判断是否片段只看
  `extra.is_preview`，别拿 `duration` 当下载体积的参考。
- **网易云/汽水的歌词在 `extra.lyric`，不在 `transcript`**。要喂给下游文案流程的话自己取。

---

## 4. 未验证事项（交接重点）

以下几条**代码已写但没有实测条件**，接手后请优先验证：

1. **网易云带登录态的 eapi 直链** —— 手头没有 Cookie，这条路径完全没跑过。
   用 `BAGAOJI_COOKIE_NETEASE` 或 `--cookie` 传浏览器里的 `MUSIC_U` 等字段后跑一次，
   确认 `audio_url` 能填上。失败时看 `extra.audio_unavailable_reason`。
2. **汽水登录态能否解锁整首** —— 未验证，`auth_hint` 里已如实写"未验证"。
3. **B站登录态能否拿到 1080P+** —— 未验证，逻辑上只是把 Cookie 透传给接口。
4. **B站分 P 视频** —— 只测了单 P；多 P 时每个 cid 一路 `VideoStream`，
   下载器默认只下第一路（`--all-videos` 可全下，且内部上限 4 路）。
5. **网易云歌单/专辑/歌手页** —— 显式报错，不支持单曲以外的链接。

---

## 5. 失效表现与排错

| 症状 | 可能原因 | 处理 |
|---|---|---|
| B站 `error` 含 code -412/-352 | 匿名风控 | 适配器会自动补 buvid 重试一次；仍失败就带 Cookie 再试 |
| B站 `元信息已取到，但没能拿到播放直链` | 充电专属/付费视频，或风控 | 带登录态重试 |
| 汽水 `分享页里没有曲目数据` | 用了桌面 UA / 链接失效 / 页面结构变了 | 先确认走的是移动端 UA；再确认链接是 App 分享出来的 |
| 网易云 `没有查到这首歌` | 已下架或 id 有误 | 换个链接验证 |
| 网易云直链为空 | 没给登录态，或歌曲需 VIP / 无版权 | 看 `extra.audio_unavailable_reason` |
| 全部来源突然集体失败 | 本机证书或网络问题 | 先检查本机网络与证书，再逐个平台运行公开链接回归样例 |

排查顺序固定：**先 `--list` 确认适配器已注册，再用 `--engine <name>` 强制指定适配器排除分发问题**。

### 5.1 已知问题（未修，待接手决定）

1. ~~**CLI 把 `kind="audio"` 显示成"图文笔记"**~~（2026-12-22 已修）。
   CLI、Markdown、Web 结果卡与历史记录现已统一支持 `audio → 音频`，并补齐音频播放/下载。
2. **`--transcribe` 只对 `kind == "video"` 生效**，音频来源（网易云/汽水）走不了 CLI 的转写，
   但它们的歌词已经在 `extra.lyric` 里，通常不需要 ASR。
3. **短链展开只读 `Location`、不拉最终页面**——这是实测踩出来的：汽水分享页又大又慢，
   早先用 `urlopen` 跟随跳转会把页面一起拉下来，CLI 下载时直接读超时。三个适配器的
   `expand_short` 都换成了"不跟随跳转 + 手动读 Location + 最多 5 跳"。

---

## 6. 维护须知

- **接口会变，这是常态**。三个来源都不是官方开放接口，签名、字段、限流随时可能调整。
  平台改版后先看对应适配器顶部的"实测结论"块，验证后直接更新那里的结论，别只改代码。
- **改代码前先跑 §0 的三条测试链接**，它们是当前的回归基线。
- **不要写死行号**（仓库既有约定），文档里一律用文件 + 函数名。
- **新来源照 `docs/extending.md` 写**，`~/.bagaoji/adapters/` 下的私有适配器会被自动加载，不必改本仓库。
- **Python 3.9**：不要用 `match`、运行时 `X | Y` 联合类型等 3.10+ 语法，注解统一配
  `from __future__ import annotations`。后端改完记得重启 8765 上的本地服务。
- **依赖策略**：核心仍是标准库零依赖。`cryptography` 只在网易云直链路径按需 import，
  引入新的第三方依赖前先说明必要性并征得同意。

---

## 7. 合规

三个来源解析出的音视频与歌词，著作权与邻接权均归原平台及权利人所有。
本实现仅供个人学习与技术研究，不要用于批量抓取、二次分发或商业用途。
汽水与网易云的直链还额外涉及平台账号与付费内容，请自行评估风险。

---

## 8. 后续可做

- [x] 更新 `docs/features.md` 与 `docs/sites.md`：两处仍写着"内置且唯一可用的来源是小红书"，已过时。
- [x] 新增免登录公开适配器：抖音公开作品、Audius 官方公开曲目；调研与边界见
      [no-login-membership.md](no-login-membership.md)。
- [x] 统一 `extra.access`：区分完整可用 / 试听片段 / 仅元信息，试听下载自动标注。
- [ ] 验证 §4 的五条未验证事项。
- [ ] 汽水会员整首：属于受保护内容，本项目不实现绕过；仅保平台公开的整首或试听能力。
- [ ] 网易云多音质档位（`level` 参数已预留）。
- [ ] B站字幕直取（当前需要 ASR）。
- [ ] 抖音：汽水适配器已避开抖音域名，接抖音时不会冲突。
