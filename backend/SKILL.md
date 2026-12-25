---
name: bagaoji
description: Thunder —— 把公开的视频、图文或音乐链接变成文案、元信息与原片。纯 Python 标准库实现，核心零依赖、零费用；支持小红书、B站、抖音公开作品、网易云、汽水与 Audius。当用户发来作品链接 / 短链 / 整段分享口令，或要求「提取视频文案」「扒一下这个文案」「下载视频」「把图集保存下来」「下载公开音乐」时使用。
agent_created: true
---

# Thunder bagaoji

把一条作品链接丢进来，拿回两样东西：

- **① 可编辑的口播文案**
- **② 原片本身** —— 视频 / 音频 / 图文原图 / 封面

这是做自媒体时最高频的重复劳动。Thunder把它变成一条命令。

---

## 何时使用

- 用户发来**小红书、B站、抖音、网易云、汽水、Audius 链接 / 短链 / 分享口令**
- 用户说「**把这条视频的文案提取出来**」「**扒一下这个文案**」「**提取口播稿**」
- 用户说「**下载无水印视频**」「**把图集原图保存下来**」「**去水印下载**」
- 用户**一次发来多条链接**（支持批量，也可从 stdin 读入）

---

## 怎么跑

本 skill 自带完整可执行包，**不需要 `pip install` 任何东西**。

```bash
# ① 先定位本 skill 的目录
S="$HOME/.workbuddy/skills/bagaoji"
# 若不确定装在哪，用下面这行自动定位：
# S="$(dirname "$(find "$HOME" -maxdepth 6 -type f -name SKILL.md -path '*bagaoji*' 2>/dev/null | head -1)")"

# ② 只取文案与元信息（默认行为）
PYTHONPATH="$S" python3 -m bagaoji "https://xhslink.cn/o/xxxxxxxx"

# ③ 连原片一起下载到指定目录
PYTHONPATH="$S" python3 -m bagaoji --download --out ~/Desktop/扒稿 "短链"

# ④ 只要图集原图（最大原始文件）
PYTHONPATH="$S" python3 -m bagaoji --download --only image --img-mode raw "短链"

# ⑤ 提取视频语音文案（需 ffmpeg + backend/.env 配置百炼 Key）
PYTHONPATH="$S" python3 -m bagaoji --transcribe "短链"

# ⑤ 批量：整段分享口令 / 多链接 / stdin 都可
PYTHONPATH="$S" python3 -m bagaoji --json "https://xhslink.cn/o/aaa" "https://xhslink.cn/o/bbb"
```

> **Windows 用户**：把 `python3` 换成 `python`。

---

## 常用参数

| 参数 | 作用 |
|---|---|
| `--mode {text,parse,both}` | `text`=只要文案（默认）/ `parse`=只要元信息与直链 / `both`=都要 |
| `--download` | 把媒体实际下载到本地 |
| `--transcribe` | 提取视频语音文案（视频 → MP3 → 百炼 ASR） |
| `--only {video,audio,image}` | 只下载某一种媒体 |
| `--img-mode {jpg,raw,webp}` | 图片质量：`jpg`=统一 JPEG（默认）/ `raw`=原始最大 / `webp`=最小 |
| `--out DIR` | 每条结果存为 Markdown 到该目录，媒体落在同目录 |
| `--media-dir DIR` | 媒体落盘目录（默认同 `--out`） |
| `--workers N` | 图集并发线程数（默认 4） |
| `--all-videos` | 下载全部视频编码变体（默认只下第一路） |
| `--cookie STR` / `--cookie-file PATH` | 携带登录态（部分来源登录后更完整） |
| `--json` | 结构化输出，便于程序化处理 |
| `--engine NAME` | 强制指定适配器（对照排错用） |
| `--list` | 列出已注册的适配器 |
| `--auth` | 查看登录态说明与本地已读到的凭据来源（**只显示字符数，不回显内容**） |
| `--version` | 版本号 |

---

## 输出

- **默认**：把人可读的结果打印到终端（文案 + 标题 + 时长 + 直链）
- **`--out DIR`**：写成 Markdown 文件，媒体同目录落盘，图集按 `_图01`、`_图02` 顺序命名
- **`--json`**：结构化结果，字段含 `ok` / `platform` / `work_type` / `title` / `transcript` / `video_streams` / `image_urls` / `error`

---

## 能力边界（先看这个，避免期待错位）

| 项 | 状态 | 说明 |
|---|---|---|
| **小红书**全家桶（文案 + 图集 + 视频） | ✅ **开箱可用** | 图文笔记正文直取，不需排队、不耗额度 |
| 抖音 / B站 / 网易云 / 汽水 / Audius | ✅ **公开能力可用** | 免登录解析公开内容；会员/付费限制不绕过，`extra.access` 如实标注 |
| 快手 / 视频号 / YouTube / TikTok 等 | ⚠️ **需自行接入** | 接入方法见 `docs/extending.md` |
| 视频语音转文字（ASR） | ✅ **可选** | 视频 → MP3 → 百炼非实时接口；需 `ffmpeg` + `backend/.env` 配置 Key，单次 5 分钟以内 |
| 文案 AI 总结 | ✅ **可选（Web 工作台）** | 笔记正文或转写稿 → 百炼 OpenAI 兼容接口；在工作台 / 解析历史里点「总结」触发，无 CLI 参数 |

**两句话总结**：能——多平台公开内容免登录解析与下载；配置百炼 Key 后可按需转写。不能——绕过会员/付费墙，或在未配置 Key 时自动转文字。

接入其他来源是**插件式**的：把写好的 `*.py` 放进 `~/.bagaoji/adapters/`，启动时自动加载，**无需 fork 本仓库**。

---

## 链接怎么拿（最容易翻车的一步）

1. 在小红书 App 里点笔记右上角「**分享 → 复制链接**」
2. 直接粘贴整段分享口令即可，程序会**自动抽取其中的链接**
3. ⚠️ **不要手动删掉链接里 `?` 后面的参数**（尤其是 `xsec_token`）——
   实测这是最高频的失败原因，删掉后会返回一个空壳页面且**没有任何报错提示**

---

## 排错

| 现象 | 处理 |
|---|---|
| 返回空结果 / 提示解析不出 | 链接可能被截断，重新复制完整链接（含 `?` 后参数） |
| 图片或视频 404 | 直链有时效性 → 重新解析拿新直链 |
| 大批量被限流 | 加请求间隔；改用 `--json` 分批复跑 |
| 提示平台不支持 | 当前未覆盖该来源；接入方法见 `docs/extending.md` |
| 需要登录态 | 跑 `--auth` 看说明，再用 `--cookie` 或 `--cookie-file` 传入**你自己的** Cookie |

---

## 设计原则

1. **零依赖** —— 只用 Python 标准库，系统 `python3` 直接跑
2. **零密钥** —— 不调用任何需要 API Key 的第三方服务，不产生费用
3. **适配器制** —— 每个来源站是一个独立适配器，可插拔
4. **如实说明来源能力** —— 按解析结果标注完整音频、试听或仅元信息

---

## 合规与使用边界

- 仅处理**公开可访问**的内容，用于学习、拆解与创作参考
- 不缓存、不长期分发平台签发的媒体直链
- 不含任何绕过付费墙、登录限制或人机验证的实现
- 不存储、不上传、不日志化任何凭据；**登录态由使用者自持**
- 使用者须自行遵守各来源站的服务条款、版权与平台规则

---

## 项目信息

- 开源仓库：https://github.com/hope0719/bagaoji
- 许可：MIT
- 面向使用者的图文说明：`docs/community.md`
- 第三方站点调研记录：`docs/sites.md`
- 适配器开发指南：`docs/extending.md`
