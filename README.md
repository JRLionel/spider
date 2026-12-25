# Thunder

> 视频与音乐链接，拿回原文案与原片。**核心解析与下载零依赖、零费用；语音转写与文案总结可选接入阿里云百炼。**

把一条视频或笔记链接丢进来，拿回两样东西：

- **① 可编辑的口播文案**
- **② 原片本身** —— 视频 / 音频 / 图文原图 / 封面

这是做自媒体时最高频的重复劳动。Thunder把它变成一次点击，或者一条命令。

![工作台](docs/images/01-workspace.jpg)

---

## 目录

- [项目概述](#项目概述)
- [真实页面展示](#真实页面展示)
- [文件夹说明](#文件夹说明)
- [技术栈说明](#技术栈说明)
- [快速启动](#快速启动)
- [配置说明](#配置说明)
- [平台支持](#平台支持)
- [命令行速查](#命令行速查)
- [文档索引](#文档索引)
- [合规与使用边界](#合规与使用边界)
- [许可与致谢](#许可与致谢)

---

## 项目概述

### 它解决什么问题

做短视频拆解、仿写、二次创作时，前面永远卡着两步机械劳动：

1. 把视频里的口播抄成文字 —— 10 分钟的视频要花 40 分钟听打；
2. 把原片存到本地 —— 平台不给下载按钮，或者下下来带水印。

常见做法是调云端语音转写 API（按分钟计费，要申请 Key、管额度），或者用在线解析站
（要注册、要登录、一天限几条）。Thunder换了条路：**把公开页面与公开接口当作可编程入口**，
所有能力收敛到本机的一次点击 / 一条命令，不引入外部服务的账号与费用。

### 核心特性

| 特性 | 说明 |
|---|---|
| 零依赖 | 后端只依赖 Python 标准库，不需要 `pip install` 任何东西 |
| 零费用 | 解析与下载不调用任何付费 API，不需要平台 Key |
| 多平台 | 小红书、B站、抖音、网易云音乐、汽水音乐、Audius 开箱可用 |
| 本地优先 | 服务只监听 `127.0.0.1`，数据、登录态、下载记录全部保存在浏览器本地，后端不落盘 |
| 双形态 | 既是命令行工具，也是本地 Web 工作台 |
| 可扩展 | 所有来源都是适配器，私有适配器放进 `~/.bagaoji/adapters/` 即自动加载 |

### 能做什么，不能做什么

| 能力 | 状态 |
|---|---|
| 小红书链接解析（短链 / 完整链接 / 分享口令） | ✅ |
| 小红书图文正文直接取出、图集原图批量下载 | ✅ |
| 抖音公开作品免登录解析（视频多码率 / 图集 / 实况） | ✅ |
| B站 / 网易云 / 汽水音乐公开能力 | ✅ |
| Audius 公开音乐免登录、免会员 | ✅ |
| 视频语音转文字（ASR） | ✅ 可选，需配置 Key |
| 文案 AI 总结 | ✅ 可选，需配置 Key |
| 绕过会员 / 付费墙、私密内容、验证码 | ❌ 不做 |
| 快手 / 视频号 / YouTube / TikTok | ⚠️ 需自建适配器 |

如果你要的是「任何平台都一键出逐字稿」，本仓库不承诺这个。

---

## 真实页面展示

以下截图取自本机真实运行的服务（`python3 -m bagaoji.server` + 已构建前端），
数据来自一次真实的链接解析与一次真实的音频下载，非静态样张。

### 1. 工作台

粘贴链接或整段分享口令，自动识别来源平台；右侧展示解析结果卡，支持复制文案、
导出 Markdown、提取视频文案、AI 总结与一键下载。

![工作台](docs/images/01-workspace.jpg)

### 2. 解析历史

每次解析自动保存在当前浏览器（IndexedDB），清空站点数据或更换浏览器后会丢失；
支持统计、平台与类型筛选、详情展开、重新解析与再次下载。

![解析历史](docs/images/02-history.jpg)

### 3. 下载任务

下载由当前浏览器直接写入你选择的电脑文件夹（点击「选择文件夹」弹出系统文件夹选择框），
不落到运行服务的服务器磁盘；展示总进度、逐文件明细与保存位置。
选择文件夹需要 Chrome / Edge 且页面处于 HTTPS 安全上下文，否则回退为浏览器默认下载目录。

![下载任务](docs/images/03-tasks.jpg)

### 4. 设置

平台账号中心（网页登录 / 扫码 / Cookie 导入 / 验证 / 退出）、下载默认值与运行环境信息。
界面只展示脱敏摘要，从不回显完整 Cookie。

![设置](docs/images/04-settings.jpg)

---

## 文件夹说明

```text
spider/
├── backend/                    # Python 后端：CLI + 本地服务 + 适配器
│   ├── bagaoji/                # 主包
│   │   ├── adapters/           # 各来源适配器（小红书 / B站 / 抖音 / 网易云 / 汽水 / Audius）
│   │   ├── native/             # macOS 原生登录窗口（Swift 辅助程序）
│   │   ├── cli.py              # 命令行入口
│   │   ├── server.py           # 本地 HTTP 服务：/api/* + 静态托管前端
│   │   ├── engine.py           # 适配器注册、匹配与调度
│   │   ├── downloader.py       # 并发下载、断点与落盘
│   │   ├── platform_auth.py    # 平台登录态：网页登录 / 扫码 / Cookie / 验证
│   │   ├── asr.py              # 语音转写（百炼，可选）
│   │   ├── summarize.py        # 文案总结（百炼，可选）
│   │   ├── models.py           # MediaResult 等数据结构
│   │   ├── config.py           # 读取 backend/.env
│   │   └── auth.py             # Cookie / 会话读取与脱敏
│   ├── examples/               # 库用法示例与自建适配器模板
│   ├── tests/                  # 单元测试（unittest）
│   ├── tools/                  # 发布包构建脚本
│   ├── assets/                 # 图片资源
│   ├── .env.example            # 环境变量模板（复制为 .env）
│   ├── pyproject.toml          # 打包元数据与命令行入口
│   ├── README.md               # 后端完整说明
│   ├── SKILL.md                # 以 Skill 形态使用本项目时的说明
│   ├── CHANGELOG.md            # 版本变更
│   └── LICENSE                 # MIT
├── frontend/                   # Vue 3 + Vite 本地工作台
│   ├── src/
│   │   ├── api/                # 请求客户端与前后端共用类型
│   │   ├── components/         # 结果卡、历史行、任务卡、下载弹窗、登录面板、导航、Toast
│   │   ├── stores/             # 模块级 reactive 状态：工作台 / 历史 / 任务 / 转写 / 总结 / 设置
│   │   ├── styles/             # 设计变量与基础样式
│   │   ├── utils/              # URL 抽取、格式化、文件名安全化、Markdown 导出
│   │   ├── views/              # 工作台 / 解析历史 / 下载任务 / 设置
│   │   ├── App.vue             # 应用外壳：侧边导航、离线提示、全局下载弹窗与 Toast
│   │   └── router.ts           # hash 路由
│   ├── public/                 # 静态资源
│   └── vite.config.ts          # 构建配置与 /api 开发代理
├── docs/                       # 架构、功能、扩展、登录、站点调研等文档
│   └── images/                 # README 截图
├── .github/ISSUE_TEMPLATE/     # Issue 表单（来源站投稿 / 其他问题）
├── .gitignore
└── README.md                   # 本文件
```

运行期生成、**不在仓库里**的内容：

| 路径 | 作用 |
|---|---|
| 浏览器 IndexedDB（库名 `bagaoji`） | 解析历史、下载记录与平台登录会话；仅保存在当前浏览器，清空站点数据或更换浏览器后会丢失 |
| `~/.bagaoji/cookies.json` / `cookies.txt` | 命令行工具主动写入的登录态，权限 600 |
| `~/.bagaoji/adapters/*.py` | 私有适配器，启动时自动加载 |
| `frontend/dist/` | 前端构建产物，由后端同源托管 |

---

## 技术栈说明

### 后端

| 项目 | 选型 | 说明 |
|---|---|---|
| 语言 | Python 3.9+ | 兼容到 3.13 |
| 依赖 | **标准库 only** | 无第三方运行时依赖 |
| HTTP 服务 | `http.server`（`ThreadingHTTPServer`） | 只监听 `127.0.0.1`，同源托管前端 |
| 实时进度 | SSE + 轮询降级 | 推送断开后自动切到 900ms 轮询 |
| 存储 | 浏览器 IndexedDB | 解析历史、下载记录与平台登录会话由前端保存在浏览器本地，后端不落盘 |
| 并发 | `ThreadPoolExecutor` | 图集并发落盘，默认 4 线程 |
| 登录态 | 浏览器 IndexedDB + macOS 原生窗口（Swift） | 受控网页登录 / B站扫码 / Cookie 导入，请求时由前端传入 Cookie |
| 可选 AI | 阿里云百炼 | 语音转写走多模态接口；文案总结走 OpenAI 兼容接口 |

### 前端

| 项目 | 选型 |
|---|---|
| 框架 | Vue 3.5（`<script setup>` + Composition API） |
| 语言 | TypeScript 5.7 |
| 构建 | Vite 6 |
| 路由 | vue-router 4.5（hash 模式） |
| 样式 | 手写 CSS + 设计变量，**无 UI 组件库** |
| 状态 | 模块级 `reactive` store，不引入 Pinia |
| 其他 | `qrcode`（B站扫码登录） |

前端构建产物由后端同源托管，因此**不需要配置 CORS**。

---

## 快速启动

### 环境要求

| 依赖 | 版本 | 是否必需 |
|---|---|---|
| Python | 3.9+ | 必需 |
| Node.js | 18+ | 构建前端时需要 |
| ffmpeg / ffprobe | 任意较新版本 | 仅语音转写时需要 |

### 一、克隆并构建前端

```bash
git clone https://github.com/JRLionel/spider.git
cd spider/frontend

npm install
npm run build        # 产物输出到 frontend/dist
```

### 二、启动本地服务

```bash
cd ../backend

# 可选：需要转写 / 总结时再配置
cp .env.example .env

python3 -m bagaoji.server
```

启动后访问 <http://127.0.0.1:8765/>（默认会自动打开浏览器）。

常用参数：

```bash
python3 -m bagaoji.server --port 8765 --no-browser --verbose
```

### 三、前端开发模式（热更新）

```bash
cd frontend && npm run dev        # http://127.0.0.1:5173，/api 自动代理到 8765
cd backend  && python3 -m bagaoji.server --no-browser   # 另一个终端
```

### 四、命令行用法

```bash
cd backend

# ① 取文案（图文笔记直接拿正文）
python3 -m bagaoji "https://xhslink.cn/o/xxxxxxxx"

# ② 解析 + 下载素材到本地
python3 -m bagaoji --download "https://xhslink.cn/o/xxxxxxxx" --out ~/Desktop/扒稿

# ③ 查看已加载的适配器与登录态
python3 -m bagaoji --list
python3 -m bagaoji --auth
```

也可以装成全局命令：

```bash
pipx install .        # 或 pip install .
bagaoji "https://xhslink.cn/o/xxxxxxxx"
```

### 五、跑测试

```bash
cd backend
python3 -m unittest discover -s tests -v
```

---

## 配置说明

解析与下载**不需要任何配置**。只有「语音转写」和「文案 AI 总结」需要百炼 Key。

```bash
cp backend/.env.example backend/.env
```

| 变量 | 作用 | 默认值 |
|---|---|---|
| `DASHSCOPE_API_KEY` | 百炼 API Key，转写与总结共用 | 空（功能不可用） |
| `BAILIAN_WS_HOST` | 百炼服务 Host | 空 |
| `BAILIAN_WORKSPACE` | 百炼工作空间 ID，可替代 `HOST` | 空 |
| `ASR_MODEL` | 语音转写模型（非实时接口） | `qwen-audio-3.0-asr-flash` |
| `SUMMARY_MODEL` | 文案总结模型 | `deepseek-v4.1-flash-1017` |

说明：

- 已存在的环境变量优先，不会被 `.env` 覆盖。
- 未配置 Key 时，工作台会把「语音转写 / AI 总结」标为不可用，其余功能不受影响。
- `.env` 已被 `.gitignore` 排除，**不要提交进仓库**。

---

## 平台支持

| 平台 | 解析 | 正文 / 文案 | 视频 | 音频 | 登录 |
|---|---|---|---|---|---|
| 小红书 | ✅ | ✅ 图文直取 | ✅ | — | 可选（缓解风控） |
| 哔哩哔哩 | ✅ | 可选 ASR | ✅ | — | 按场景（高画质） |
| 抖音 | ✅ | 可选 ASR | ✅ | 背景音乐元信息 | 可选（受限作品） |
| 网易云音乐 | ✅ | 歌词 | — | 需登录态与曲目权益 | 必须 |
| 汽水音乐 | ✅ | 歌词 | — | 按平台公开范围 | 未接入 VIP |
| Audius | ✅ | — | — | ✅ | 免登录 |
| 快手 / 视频号 / YouTube / TikTok | — | — | — | — | 需自建适配器 |

登录态管理：工作台「设置 → 平台账号」支持网页登录、B站扫码、手动导入 Cookie、
验证与退出，会话按平台隔离保存在本机。

---

## 命令行速查

| 参数 | 作用 |
|---|---|
| `--mode parse\|text\|both` | 只要直链 / 只要文案（默认）/ 都要 |
| `--download` | 把媒体实际下载到本地 |
| `--transcribe` | 提取视频语音文案 |
| `--only video\|audio\|image` | 只下载某一种媒体 |
| `--img-mode jpg\|raw\|webp` | 图片画质：统一 JPEG / 原始文件 / 最小体积 |
| `--workers 4` | 图集并发线程数 |
| `--out DIR` | 每条结果保存成 Markdown，媒体落在同目录 |
| `--media-dir DIR` | 媒体落盘目录 |
| `--cookie STR` / `--cookie-file PATH` | 本次调用使用的登录态 |
| `--auth` | 查看各来源登录要求与当前凭据（不回显内容） |
| `--json` | 结构化输出 |
| `--engine NAME` | 强制指定适配器 |
| `--list` | 列出已注册适配器 |
| `-q` / `--quiet` | 减少进度输出 |

支持整段分享口令、多链接批量，以及从 stdin 读入：

```bash
cat urls.txt | python3 -m bagaoji --download
```

---

## 文档索引

| 文档 | 内容 |
|---|---|
| [后端完整说明](backend/README.md) | 能力清单、命令详解、登录态与适配器开发 |
| [前端说明](frontend/README.md) | 页面、目录结构与开发约定 |
| [社区图文说明](docs/community.md) | 面向使用者的分步指引，可直接转发 |
| [实现架构](docs/architecture.md) | 一条链接的完整链路与设计要点 |
| [功能清单](docs/features.md) | 已实现能力逐项标注实现位置 |
| [扩展指南](docs/extending.md) | 自建适配器：契约、加载机制、排错 |
| [平台登录](docs/platform-login.md) | 各平台登录门槛与流程 |
| [免登录与会员边界](docs/no-login-membership.md) | 能力边界的调研结论 |
| [站点调研](docs/sites.md) | 第三方来源站调研记录 |
| [变更记录](backend/CHANGELOG.md) | 版本变更 |

---

## 合规与使用边界

**做什么**：只处理公开可访问的内容，只读取公开页面与公开接口返回的数据；结果供学习、
拆解与创作参考。

**不做什么**：不含绕过付费墙、登录限制或人机验证的实现；不含破解、代持账号或批量抓取；
不内置、不共享、不上传任何账号凭据；不长期分发平台签发的媒体直链。

**你需要自己负责**：登录态由你自持（Cookie 等同账号凭证，勿提交进仓库）；
遵守各来源站的服务条款、robots 约定与著作权规则；控制请求频率；
媒体直链有时效，需要留存请实际落盘。

---

## 许可与致谢

本项目基于 [bagaoji](https://github.com/hope0719/bagaoji)（MIT，© 2026 hope0719），
在其基础上整理为本仓库形态。

[MIT](backend/LICENSE)
