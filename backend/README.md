# Thunder bagaoji

> 视频转文案，链接转原片。**核心解析与下载零依赖、零费用；语音转写与文案总结可选接入阿里云百炼。**

把一条视频或笔记链接丢进来，拿回两样东西：

- **① 可编辑的口播文案**
- **② 原片本身** —— 视频 / 音频 / 图文原图 / 封面

这是做自媒体时最高频的重复劳动。Thunder把它变成一条命令。

```bash
python3 -m bagaoji "https://xhslink.cn/o/xxxxxxxx" --download --out ~/Desktop/扒稿
```

核心能力不需要 `pip install` 任何东西，不需要任何平台 API Key，也不产生调用费用。
语音转写与文案总结是可选项：转写需要本机有 `ffmpeg`，两者都需要在 `backend/.env`
配置百炼 `DASHSCOPE_API_KEY`；不配置也不影响解析与下载。

> 📖 **不想看代码，只想先跑起来？**
> 看 [社区图文说明](../docs/community.md) —— 面向使用者的分步指引（含 Windows 说明、
> 链接怎么拿、常见问题），可以直接转发给朋友。

---

## 它解决什么问题

做短视频拆解、仿写、二次创作时，前面永远卡着两步机械劳动：

1. 把视频里的口播抄成文字 —— 10 分钟的视频要花 40 分钟听打；
2. 把原片存到本地 —— 平台不给下载按钮，或者下下来带水印。

常见做法是调云端语音转写 API（按分钟计费，还要申请 Key、管额度），
或用在线解析站（要注册、要登录、一天限几条）。

Thunder换了条路：**把公开页面与公开接口当作可编程入口**，所有能力收敛到本地一条命令，
不引入外部服务的账号与费用。

---

## 能做什么，不能做什么

| 能力 | 状态 | 说明 |
|---|---|---|
| 小红书链接解析 | ✅ 已实现 | 短链 / 完整链接 / 整段分享口令均可 |
| 小红书图文正文 | ✅ 直接取出 | 不排队、不消耗额度、不经过转写服务 |
| 小红书图集原图 | ✅ 批量下载 | 无签名原图直链，三档画质，并发落盘 |
| 小红书视频原片 | ✅ 可下载 | 多清晰度可选，自动跳过重复编码变体 |
| 抖音公开作品 | ✅ 免登录 | 视频多码率、图集原图、实况；不绕过私密/付费内容 |
| B站 / 网易云 / 汽水音乐 | ✅ 公开能力 | 元信息与平台允许的匿名媒体；付费/会员限制如实标注 |
| Audius 公开音乐 | ✅ 免登录、免会员 | 官方 API；门控曲目只保留元信息 |
| 视频语音转文字（ASR） | ✅ 可选 | 视频 → MP3 → 百炼非实时接口；需配置 Key，单次 5 分钟以内 |
| 文案 AI 总结 | ✅ 可选 | 正文或转写稿 → 百炼 OpenAI 兼容接口；由用户点按触发 |
| 需要登录才完整的来源 | ✅ 平台登录中心 | B站、抖音、小红书、网易云支持受控网页登录；B站另支持扫码 |
| 快手 / 视频号 / YouTube / TikTok 等 | ⚠️ 需自建适配器 | 接入方式见 [扩展指南](../docs/extending.md) |

两句话总结：

- **能**：多平台公开内容免登录解析、视频 / 音频 / 图片下载；配置百炼 Key 后可按需转写与总结。
- **不能**：绕过会员 / 付费墙、私密内容、验证码或账号限制；在未配置 Key 时自动转写或总结。

如果你要的是「任何平台都一键出逐字稿」，本仓库不承诺这个。

---

## 快速开始

**要求：Python 3.9+，没有别的依赖。**

```bash
git clone https://github.com/hope0719/bagaoji.git
cd bagaoji/backend

# ① 取文案（图文笔记直接拿正文，视频笔记提示需转写）
python3 -m bagaoji "https://xhslink.cn/o/xxxxxxxx"

# ② 解析 + 下载素材到本地
python3 -m bagaoji --download "https://xhslink.cn/o/xxxxxxxx" --out ~/Desktop/扒稿

# ③ 只要最高画质原图
python3 -m bagaoji --download --only image --img-mode raw "https://xhslink.cn/o/xxxxxxxx"

# ④ 看已加载的适配器与登录态说明
python3 -m bagaoji --list
python3 -m bagaoji --auth
```

也可以装成命令行工具：

```bash
pipx install .        # 或 pip install .
bagaoji "https://xhslink.cn/o/xxxxxxxx"
```

### 本地 Web 工作台

`frontend/` 是一套 Vue 3 + Vite 的本地工作台：粘贴链接、看文案与原片、批量下载、
看任务进度、平台登录与默认值设置。构建后由内置本地服务同源托管，不需要配置 CORS。

```bash
# ① 构建前端（需要 Node.js 18+）
cd ../frontend
npm install
npm run build
cd ../backend

# ② 启动本地服务（默认 http://127.0.0.1:8765，启动后自动打开浏览器）
python3 -m bagaoji.server
python3 -m bagaoji.server --port 8765 --no-browser --verbose   # 常用参数
```

前端开发模式（热更新）：

```bash
cd ../frontend && npm run dev    # http://127.0.0.1:5173，/api 自动代理到 8765
python3 -m bagaoji.server --no-browser   # 另一个终端
```

说明：

- 服务只监听 `127.0.0.1`，不对外网开放；任务在服务进程内执行，关闭页面不会中断下载。
- 下载任务通过 SSE 推送进度，断开后自动退化为 900ms 轮询。
- 平台登录会话、解析历史与下载记录全部由前端保存在浏览器本地（IndexedDB），后端不落盘任何用户数据；请求时由前端把所需 Cookie 随请求体传给后端。

### 作为库使用

```python
import bagaoji

r = bagaoji.parse("https://xhslink.cn/o/xxxxxxxx")
if r.ok:
    print(r.title, r.author, len(r.image_items))
    print(r.transcript)                       # 图文笔记 = 正文原文
    for item in r.image_items:
        print(item.width, item.height, item.url)
```

完整示例见 [`examples/parse_and_download.py`](examples/parse_and_download.py)。

---

## 平台支持

| 平台 | 解析 | 正文 / 文案 | 视频 | 音频 | 状态 |
|---|---|---|---|---|---|
| 小红书 | ✅ | ✅ 图文直取 | ✅ | — | 开箱可用 |
| 哔哩哔哩 | ✅ | 可选 ASR | ✅ | — | 公开视频可用 |
| 抖音 | ✅ | 可选 ASR | ✅ | 背景音乐元信息 | 公开作品可用 |
| 网易云音乐 | ✅ | 歌词 | — | 视登录 / 曲目权益 | 元信息免登录 |
| 汽水音乐 | ✅ | 歌词 | — | 完整或试听 | 按平台公开范围 |
| Audius | ✅ | — | — | ✅ | 公开曲目免会员 |
| 快手 / 视频号 / YouTube / TikTok | — | — | — | — | 需自建适配器 |

各平台登录门槛、扫码流程与会话保存规则见 [平台登录说明](../docs/platform-login.md)。

---

## 命令速查

| 参数 | 作用 |
|---|---|
| `--mode parse\|text\|both` | 只要直链 / 只要文案（默认）/ 都要 |
| `--download` | 把媒体实际下载到本地 |
| `--transcribe` | 提取视频语音文案（视频 → MP3 → 百炼 ASR） |
| `--only video\|audio\|image` | 只下载某一种媒体 |
| `--img-mode jpg\|raw\|webp` | 图片画质：统一 JPEG（默认）/ 原始文件 / 最小体积 |
| `--workers 4` | 图集并发线程数 |
| `--all-videos` | 下载全部视频编码变体（默认只下第一路） |
| `--out DIR` | 每条结果保存成 Markdown，媒体落在同目录 |
| `--media-dir DIR` | 媒体落盘目录（默认同 `--out`） |
| `--timeout 120` | 单文件下载超时秒数 |
| `--cookie STR` | 本次调用使用的登录态 Cookie（`"a=1; b=2"`） |
| `--cookie-file PATH` | 从文件读 Cookie（JSON 映射表或纯文本） |
| `--auth` | 查看哪些来源需要登录、怎么取 Cookie、当前已读到哪些凭据 |
| `--json` | 结构化输出 |
| `--engine NAME` | 强制指定适配器（对照排错） |
| `--list` | 列出已注册适配器 |
| `-q` / `--quiet` | 减少进度输出 |
| `--version` | 版本号 |

也支持**整段分享口令**（自动抽链）、**多条链接批量**、以及从 **stdin** 读入：

```bash
cat urls.txt | python3 -m bagaoji --download
```

---

## 登录态：需要登录的来源

本地工作台优先在「设置 → 平台账号」管理登录态：B站、抖音、小红书和网易云音乐
在 macOS 或装有 Edge / Chrome 的 Windows 上可直接点击「网页登录」，在独立临时窗口完成
官方登录并自动保存会话；远程 Linux 服务器部署会使用无头 Chromium（`/opt/bagaoji-chrome`）
把登录窗口以内嵌画布形式推到浏览器里交互（点击/输入经 `browser/.../input` 与 `.../frames` 转发）。
各平台也都保留扫码登录（B站、网易云音乐）或按指引手动导入 Cookie。登录状态按平台隔离保存在浏览器本地。

CLI 使用 Cookie 的四种方式（优先级从高到低）：

```bash
# ① 单次命令传入
python3 -m bagaoji --cookie "a=1; b=2" "https://<来源站>/xxxx"

# ② 从文件读
python3 -m bagaoji --cookie-file ~/my_cookie.txt "https://<来源站>/xxxx"

# ③ 环境变量（当前终端会话内有效）
export BAGAOJI_COOKIE="a=1; b=2"

# ④ 长期配置文件（推荐）
mkdir -p ~/.bagaoji
echo '{"_default": "a=1; b=2", "mysource": "该来源专用 Cookie"}' > ~/.bagaoji/cookies.json
```

完整优先级：`--cookie` → `--cookie-file` → `BAGAOJI_COOKIE_<适配器名>` →
`BAGAOJI_COOKIE` → `~/.bagaoji/sessions.json`（仅命令行兼容读取） → `~/.bagaoji/cookies.json` →
`~/.bagaoji/cookies.txt`。`--auth` 只显示字符数与 Cookie 名，**不回显凭据内容**。

三条提醒：

- **Cookie 等同于登录凭证**：不要提交进 git、不要贴进 issue、不要发给别人。
- **Cookie 会过期**：用到一半突然提示未登录，先重新复制一份再排查其他原因。
- **请使用你自己的账号**，并遵守对应站点的服务条款。

---

## 接入你自己的来源

所有来源都是适配器。把自建适配器放进 `~/.bagaoji/adapters/`，启动时自动加载，
**不需要 fork 本仓库**：

```python
# ~/.bagaoji/adapters/my_source.py
from bagaoji.adapters.base import Adapter
from bagaoji.models import MediaResult

class MyAdapter(Adapter):
    name = "mysource"
    label = "我的来源"
    domains = ("example.com",)
    login_free = True

    def parse(self, url, **opts):
        res = MediaResult(input_url=url, platform=self.name, platform_label=self.label)
        # ... 解析逻辑 ...
        res.ok, res.title, res.transcript = True, "...", "..."
        return res

ADAPTER = MyAdapter()
```

```bash
python3 -m bagaoji --list                      # 确认已加载
python3 -m bagaoji --engine mysource "<链接>"   # 指定适配器解析
```

需要登录态时不要自己读环境变量，统一用 `self.cookie(**opts)`，四种凭据传入方式自动生效。
契约、加载机制、端点形态与排错表见 [扩展指南](../docs/extending.md) 与
[`examples/custom_adapter_template.py`](examples/custom_adapter_template.py)。

---

## 投稿与反馈

发现新的可用来源站、某个站已经失效、或者有踩坑记录，都欢迎提交。
不需要会写代码，给出链接与现象即可，核验与接入由维护者处理：

- [新建 Issue](https://github.com/hope0719/bagaoji/issues/new/choose)（模板：投稿来源站 / 其他问题）
- 也可以直接发 Pull Request 改 [站点调研记录](../docs/sites.md)

这个项目的价值不在「宣称支持多少站点」，而在「公布哪些站点真的能用」，
所以「某个站已经废了」同样是有用的反馈。

---

## 目录结构

```text
bagaoji/
├── backend/
│   ├── bagaoji/            # Python 包：CLI + 本地服务 + 适配器
│   ├── examples/           # 库用法与自建适配器模板
│   ├── tests/              # 单元测试（unittest）
│   ├── tools/              # 商城发布包构建
│   ├── assets/             # 图片资源
│   ├── pyproject.toml      # 打包元数据与命令行入口
│   ├── README.md           # 本文件
│   ├── SKILL.md            # Skill 形态说明
│   ├── CHANGELOG.md        # 版本变更
│   └── LICENSE             # MIT
├── frontend/               # Vue 3 + Vite 本地工作台
├── docs/                   # 架构、功能、扩展、登录、社区说明
└── .github/ISSUE_TEMPLATE/ # Issue 表单
```

后端模块逐项职责见 [功能清单 §10](../docs/features.md)，更深一层的调用链路见
[实现架构](../docs/architecture.md)。

### 测试

```bash
cd backend            # 在仓库根目录下执行
python3 -m unittest discover -s tests -v
```

### 运行期生成（不在仓库里）

| 路径 | 作用 |
|---|---|
| 浏览器 IndexedDB（库名 `bagaoji`） | 解析历史、下载记录与平台登录会话；仅保存在当前浏览器，清空站点数据或更换浏览器后会丢失 |
| `~/.bagaoji/cookies.json` / `cookies.txt` | 命令行工具主动写入的登录态；权限 600 |
| `~/.bagaoji/adapters/*.py` | 私有适配器，启动时自动加载 |
| `frontend/dist/` | 前端构建产物，由本地服务同源托管 |

---

## 更多文档

| 文档 | 内容 |
|---|---|
| [社区图文说明](../docs/community.md) | 面向使用者的分步指引，可直接转发 |
| [实现架构](../docs/architecture.md) | 一条链接的完整链路、实测记录与设计要点 |
| [功能清单](../docs/features.md) | 已实现能力逐项标注实现位置，并列出明确未实现的能力 |
| [扩展指南](../docs/extending.md) | 自建适配器：契约、加载机制、登录态接入与排错 |
| [平台登录](../docs/platform-login.md) | 各平台登录门槛、扫码 / 网页登录流程与会话保存规则 |
| [站点调研](../docs/sites.md) | 第三方来源站调研记录，仅作历史参考 |
| [免登录与会员边界](../docs/no-login-membership.md) | 调研结论与能力边界 |
| [变更记录](CHANGELOG.md) | 版本变更 |
| [SKILL.md](SKILL.md) | 以 Skill 形态使用本项目时的说明与排错表 |

---

## 合规与使用边界

**本项目做什么**

- 只处理**公开可访问**的内容，只读取公开页面与公开接口返回的数据。
- 结果供学习、拆解与创作参考。

**本项目不做什么**

- 不含任何绕过付费墙、登录限制或人机验证的实现。
- 不含破解、代持账号或批量抓取功能。
- 不内置、不共享、不上传任何账号凭据；受控网页登录只读取本次独立登录窗口产生的会话。
- 不缓存、不长期分发平台签发的媒体直链。

**你需要自己负责的部分**

- **登录态由你自持**：Cookie 是你的账号凭证，请自行保管，勿提交进仓库或对外分享。
- 遵守各来源站的**服务条款**、robots 约定、**著作权与平台规则**。
- 控制**请求频率**，避免给来源站造成压力。
- 媒体直链**有时效**（数小时至数天），需要留存请实际落盘，不要写入缓存或对外分发。

各来源站的接口形态来自对**公开前端页面**的分析与真实验证；本仓库不发布任何具体的
加密密钥、签名实现或替换方法。需要那部分内容的，请自行评估合规风险后实现。

---

## 许可

[MIT](LICENSE) © 2026 hope0719

---

<p align="center"><sub>别人扒你，不如你扒别人。 —— Thunder</sub></p>
