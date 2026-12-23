# 免登录 / 免会员实现调研

> 调研日期：2026-12-22
> 目标：不要求最后用户注册、登录或购买会员，优先使用平台公开页面与官方公开 API；
> 不绕过密码、验证码、付费墙、DRM 或账号权益。

## 1. 参考项目

### `jiuhunwl/short_videos`

- 调研提交：`37372ca`（2026-12-19），MIT。
- 抖音公开详情接口确实可脱离 Cookie 使用：
  `api.amemv.com/aweme/v1/aweme/detail/`，视频 / 图集分别使用不同的 `aid`。
- 视频原画通过公开播放地址 302 取得，图集读取 `images[].url_list`，实况还带
  `images[].video`。
- B站仍受匿名画质档位限制，与本地交接实测一致。
- 网易云脚本的 `read_cookie()` 实际写入空 `MUSIC_U` 后继续走 eapi，本质仍是
  本地现有方案，并未提供新的免登录直链。
- README 声称支持汽水，但仓库没有对应实现；不能据此推断汽水会员曲可匿名解锁。
- 不采纳其硬编码 Cookie、第三方媒体代理、关闭 TLS 校验和自定义受保护内容解密逻辑。

### `CharlesPikachu/musicdl`

- 调研分支：`master`，PolyForm Noncommercial 1.0.0。
- 仓库明确声明：付费/订阅/受限内容必须通过授权渠道获取，禁止绕过付费墙、
  DRM 或许可限制。
- 官方公开源中 Audius 最适合接入本项目：公开搜索/解析 API，无需账号或会员，
  平台直接返回可公开串流地址。
- 其余一部分客户端依赖第三方聚合站、签名复现或受保护音频处理，不适合复制到
  本项目的默认链路；也不引入其非商业许可证代码或依赖。

## 2. 本轮实现

### 抖音公开适配器

`backend/bagaoji/adapters/douyin.py`

- 识别 `v.douyin.com` 短链与 `douyin.com` / `iesdouyin.com` 作品链接。
- 使用移动端 UA 请求公开详情接口，不读取 Cookie。
- 支持公开视频多码率、图集原图、实况视频、封面、作者、互动数据与背景音乐元信息。
- 原画播放地址作为首选，各码率直链作为备用。
- 私密、仅好友可见、付费或被平台拦截的作品如实失败，不做规避。

### Audius 官方公开音乐适配器

`backend/bagaoji/adapters/audius.py`

- 通过 `api.audius.co/v1/resolve` 解析公开曲目页。
- 使用官方返回的公开串流地址，无 Cookie、无会员。
- `is_stream_gated` 或带 `stream_conditions` 的曲目只保留公开元信息，不获取音频。

### 统一可访问状态

`backend/bagaoji/access.py` 向 `MediaResult.extra.access` 写入：

```json
{
  "mode": "full | preview | metadata_only",
  "login_required": false,
  "membership_required": false,
  "message": "面向用户的状态说明"
}
```

CLI、Web 结果卡、历史记录与 Markdown 均显示：

- `full`：完整可用；
- `preview`：试听片段；
- `metadata_only`：仅元信息。

试听音频下载时会自动命名为 `标题_试听片段.*`，不会冒充完整歌曲。

### 音频全链路补齐

- Web 结果卡与历史详情支持音频播放、复制直链、打开和下载；
- 历史统计与筛选新增「音频」；
- CLI 与 Markdown 修正 `audio → 音频`，并输出音频直链与可访问状态；
- 下载任务保留 `access_mode`，区分完整音频与试听片段。

## 3. 当前边界

| 来源 | 免登录 | 免会员 | 说明 |
|---|---:|---:|---|
| 小红书 | ✅ | ✅ | 公开正文、图集、公开视频 |
| 哔哩哔哩 | ✅ | ✅ | 公开视频；匿名画质由平台档位决定 |
| 抖音 | ✅ | ✅ | 仅平台公开作品 |
| Audius | ✅ | ✅ | 仅允许公开串流的曲目 |
| 网易云音乐 | ✅ | 视曲目 | 匿名取元信息与歌词，不绕过直链限制 |
| 汽水音乐 | ✅ | 视曲目 | 免费曲可完整播放；付费曲只展示平台公开试听 |

“免会员”在本项目中的定义是：**实现本身不要求购买会员，也不替用户绕过平台的
会员/付费限制**。平台只向匿名用户提供试听、歌词或元信息时，结果会如实标注。

## 4. 验证记录

- 单元测试：`cd backend && python3 -m unittest discover -s tests -v`
- 前端构建：`cd frontend && npm run build`
- Audius 真实链接 `https://audius.co/blopin/ambient-snow`：
  - 免登录解析成功；
  - 音频 Range 请求返回 `206`、`Content-Type: audio/mpeg`。
- 抖音公开详情接口已确认可达；不使用易失效的热榜事件 ID 作为固定回归样本。
