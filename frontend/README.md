# Thunder · 本地工作台（前端）

bagaoji 的 Web 界面：Vue 3 + TypeScript + Vite，手写 CSS，无 UI 组件库。
后端 API 由 `backend/bagaoji/server.py` 提供，默认 `127.0.0.1:8765`。

## 页面

| 路由 | 页面 | 内容 |
|---|---|---|
| `#/` | 工作台 | 粘贴链接 / 分享口令、按平台解析、结果卡（文案 / 媒体 / 总结 / 原始 JSON）、一键下载 |
| `#/history` | 解析历史 | 统计、搜索、平台与类型筛选、分页、详情展开、重新解析与再次下载 |
| `#/tasks` | 下载任务 | 任务列表、总进度、文件明细、落盘路径 |
| `#/settings` | 设置 | 平台账号中心（网页登录 / 扫码 / Cookie 导入 / 验证 / 退出）、下载默认值、适配器与环境信息 |

结果卡支持复制文案、导出 Markdown、提取视频文案、AI 总结；
下载任务优先走 SSE 推送进度，连接失败自动切到 900ms 轮询。

## 开发

需要 Node.js 18+。

```bash
npm install
npm run dev        # http://127.0.0.1:5173，/api 代理到 127.0.0.1:8765
```

另开一个终端启动后端：

```bash
cd ../backend
python3 -m bagaoji.server --no-browser
```

## 构建

```bash
npm run build      # vue-tsc 类型检查 + 产物输出到 dist/
```

构建完成后直接启动后端即可同源访问（无需额外配置 CORS）：

```bash
cd ../backend
python3 -m bagaoji.server
```

## 结构

```text
src/
├── api/           # 请求客户端（/api/*）与前后端共用类型
├── components/    # 结果卡、历史行、任务卡、下载弹窗、平台登录面板、导航、Toast 等
├── stores/        # 模块级 reactive 状态：工作台、历史、任务、转写、总结、设置、会话
├── styles/        # 设计变量与基础样式
├── utils/         # URL 抽取、格式化、文件名安全化、Markdown 导出
├── views/         # 工作台 / 解析历史 / 下载任务 / 设置
├── App.vue        # 应用外壳：侧边导航、离线提示、全局下载弹窗与 Toast
├── main.ts        # 创建应用并挂载路由
└── router.ts      # hash 路由与页面标题
```

## 约定

- 路由使用 hash 模式，后端按 `index.html` 回退，刷新不会 404。
- 类型以 `api/types.ts` 为准，字段与后端 `MediaResult` / `to_dict()` 保持一致。
- 界面不显示完整 Cookie，只显示服务端返回的脱敏摘要。
- 所有下载路径都指「运行后端服务的那台电脑」，不是浏览器所在设备。
- 任务进度优先 SSE；SSE 断开自动降级为轮询。
