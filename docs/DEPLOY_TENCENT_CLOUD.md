# DevForge 腾讯云公网部署说明（2026-12-26，含登录鉴权）

> 更新：2026-12-26 新增单账号登录鉴权（`backend/auth.py`、登录页、退出登录），重新部署并完成公网 27/27、无头浏览器与容器重启持久化验收。详见第 5、7 节。

## 1. 公网访问入口

- 主入口：<http://134.175.132.41/DevForge/>（首次打开显示登录页，需用服务器 `.env` 中配置的账号登录）
- 不带斜杠自动跳转：`http://134.175.132.41/DevForge` → 301 → `/DevForge/`
- 小写兼容：`http://134.175.132.41/devforge/` → 301 → `/DevForge/`
- 健康检查（公开）：<http://134.175.132.41/DevForge/api/health> → `{"app":"DevForge","version":"1.0.0"}`
- 登录态探测（公开）：`/DevForge/api/auth/session` → 未登录 `{"enabled":true,"authenticated":false,"user":""}`
- 当前无域名，仅提供公网 IP + HTTP（80 端口）；**没有 HTTPS**。
- 本地桌面版入口保持不变：`http://127.0.0.1:8790`，后端同时兼容根路径与 `/DevForge/` 前缀；本地 `.env` 已配置账号，同样需要登录。

## 2. 部署架构

```text
浏览器（公网 http://134.175.132.41）
   │  :80
   ▼
easyexam-web（nginx:1.27-alpine，既有容器，仅新增 location，不改镜像/端口/挂载）
   ├── /DevForge/  → http://devforge-app:8000（Docker 内部网络动态解析，原样透传 URI）
   ├── /           → 考易通前端（未改动）
   └── /api/       → 考易通后端 server:8080（未改动）

devforge-app（devforge-app:local，python:3.12-slim + uvicorn，1 worker）
   ├── 容器内 :8000，**不发布任何宿主机端口**，仅加入 easyexam_easyexam-net
   ├── /opt/devforge/data → /data（SQLite: forge.sqlite3）
   ├── /opt/devforge/web  → /app/dist:ro（前端构建产物）
   └── /opt/devforge/.env（DEEPSEEK_API_KEY、DEVFORGE_USERNAME、DEVFORGE_PASSWORD、DEVFORGE_SECRET，chmod 600，compose env_file 注入，不入库）
```

- 服务器：OpenCloudOS 9.6，4 vCPU / 3.6 GiB，Docker CE 29.x + Compose v5，Docker 已设置开机自启。
- `devforge-app` 为 `restart: unless-stopped`，`mem_limit: 256m`、`cpus: 0.75`、`pids_limit: 128`；实测常驻约 **41 MiB** 内存。加上原有三个考易通容器，整机内存仍有约 2.3 GiB 可用。
- 容器健康检查：每 30s 访问容器内 `http://127.0.0.1:8000/DevForge/api/health`。

## 3. 服务器目录

```text
/opt/devforge
├── compose.yaml                 # 对应仓库 deploy/compose.yaml
├── .env                         # DEEPSEEK_API_KEY + DEVFORGE_USERNAME/PASSWORD/SECRET（600，不入库）
├── app/
│   ├── Dockerfile               # python:3.12-slim + 腾讯 PyPI 镜像
│   ├── requirements.txt
│   └── backend/                 # 后端源码副本（含 auth.py 登录鉴权）
├── web/                         # 前端 dist 构建产物（index.html、assets、SVG）
├── data/
│   └── forge.sqlite3            # 从本地 data/ 快照迁移的初始学习数据
└── backup/
    ├── devforge-location.conf   # Nginx 片段
    ├── easyexam-default.conf.20261226-132702.bak   # 修改前 Nginx 配置备份
    └── pre-auth-20261226-142959/ # 加鉴权前的 .env、backend、web 备份
```

## 4. 关键配置

- **DeepSeek API Key**：仅写入服务器 `/opt/devforge/.env`（`DEEPSEEK_API_KEY=...`，权限 600），由 compose `env_file` 注入容器；不出现在仓库、前端或 `/api/state` 响应中。系统设置页显示「环境变量管理」。环境变量受管时，设置页不提供修改/移除密钥入口，修改密钥需改服务器 `.env` 后 `docker compose up -d --force-recreate app`。
- **登录鉴权（`backend/auth.py`）**：同一份 `.env` 中配置 `DEVFORGE_USERNAME`、`DEVFORGE_PASSWORD`、`DEVFORGE_SECRET`（随机 64 位 hex）。同时存在账号和密码时启用登录；未配置时保持原免登录行为（离线单测）。受保护的 `/api/*` 未登录返回 401 `请先登录。`；仅 `/api/health`、`/api/auth/session`、`/api/auth/login`、`/api/auth/logout` 公开。登录签发 HMAC-SHA256 签名 Cookie `devforge_session`（HttpOnly、SameSite=Lax、Path=/、7 天），令牌绑定当前凭据指纹，修改账号或密码后旧会话立即失效；退出登录清除 Cookie 并回到登录页。同一客户端 IP 10 分钟内最多 10 次失败登录，之后返回 429。登录已纳入原有跨站 Origin 校验（非白名单 Origin 的登录 POST 返回 403）。真实账号密码只存在于服务器 `.env` 与本地 `.env`，**不写入仓库或文档**。修改账号/密码/会话密钥：编辑服务器 `/opt/devforge/.env` 后 `cd /opt/devforge && docker compose up -d --force-recreate app`。
- **API 地址与静态资源**：Vite `base: '/DevForge/'`，前端 `apiUrl()` 统一加前缀；`index.html`、4 个 SVG 图标、懒加载 chunk、iframe 均走 `/DevForge/`。
- **后端子路径兼容**（`backend/main.py`）：ASGI 包装层将 `/DevForge/...` 去掉前缀后交给原 FastAPI 应用，根路径仍可用；`TrustedHostMiddleware` 默认仅 `localhost/127.0.0.1/testserver`，云端通过环境变量 `DEVFORGE_ALLOWED_HOSTS=134.175.132.41,10.1.0.9` 追加允许的主机，非法 Host 仍返回 400。
- **保留的原安全策略**：非白名单 `Origin` 的 POST 返回 403；POST 必须 `Content-Type: application/json`；API 响应 `Cache-Control: no-store`、`X-Frame-Options: DENY`。
- **Nginx 片段**：见仓库 `deploy/nginx/devforge-location.conf`，已追加到 `/opt/easyexam/nginx/default.conf` 的 server 块末尾；`proxy_buffering off` 支持 `/api/chat` 的 SSE 流式输出，`client_max_body_size 128m` 支持学习数据导入，静态资源与 API 同一 location 透传给 `devforge-app`。**未改 `compose.yaml`、未重建 easyexam-web，仅 `nginx -s reload`**。
- **数据迁移**：用 SQLite backup API 对本地 `data/forge.sqlite3` 做一致性快照后上传；线上首屏已保留 A01 进度、今日学习时长、50 个任务、5 个阶段。

## 5. 验收结果（2026-12-26，加鉴权后复验）

机器可读证据：`docs/evidence/deploy/public-verification.json`（27/27）、`browser-verification.json`、`restart-verification.json`；公网页面截图：`devforge-public-login.png`、`devforge-public-login-error.png`、`devforge-public-home.png`、`devforge-public-workbench.png`、`devforge-public-settings-api.png`。证据文件不包含真实密码、会话 Cookie 或 API Key。

| 项目 | 结果 |
|---|---|
| 公网入口 `/DevForge` → 301 `/DevForge/` | 通过 |
| `/DevForge/` 入口 HTML + 入口 JS/CSS 2 个 + 懒加载 chunk 46 个 + 4 个 SVG | 全部 200，主包含「退出登录」与 `/auth/login` 调用 |
| `/DevForge/api/health`（公开） | 200，`{"app":"DevForge","version":"1.0.0"}`，no-store/DENY/nosniff |
| 匿名 `/DevForge/api/auth/session` | 200，`{"enabled":true,"authenticated":false,"user":""}` |
| 匿名访问受保护 API（state/export/projects/labs/time/ai/chat/key 及 POST state） | 全部 401 `请先登录。` |
| 伪造/篡改 Cookie 访问 state | 401 |
| 跨站 Origin 登录 / 跨站 POST（即使已登录） | 均 403；非法 Host 400 |
| 错误密码、错误账号登录 | 401 `账号或密码不正确。`，不签发 Cookie |
| 正确账号登录 | 200 `{"ok":true,"user":"xiaohei"}`；Cookie `devforge_session`：HttpOnly、SameSite=Lax、Path=/、Max-Age=604800（7 天） |
| 登录后 `/DevForge/api/state` | 200，`configured=true`、`envKey=true`、current=A01、progress=[A01]、50 任务/5 阶段，响应不含密钥 |
| 登录后 `/DevForge/api/projects/labs` | 200，15 个故障实验 |
| 登录后同源 POST `/DevForge/api/state` | 200 `{"ok":true}` |
| 登录后 `/DevForge/api/ai`（命中服务端缓存） | 200，0.04s，回复 `OK`；用量记录保留 1 次真实调用（deepseek-flash，¥0.000384） |
| 登录后 SSE `/DevForge/api/chat`（同 payload 命中缓存） | 200 `text/event-stream`，输出文本事件 + `{"done":true}` |
| 退出登录后 | `/api/auth/logout` 200，Cookie 被清除，`/api/state` 回到 401，session 回到未登录 |
| 无头 Chrome 实际流程 | 匿名只显示登录页、不渲染应用壳；错误密码出现「账号或密码不正确。」并停留登录页；正确登录进入「成长驾驶舱」；Cookie HttpOnly/SameSite=Lax/7 天；刷新保持登录；切换「今日工作台」懒加载正常；设置页显示「环境变量管理」；退出登录回登录页且刷新后仍拦截；23 个静态资源全部 200；除故意错误密码触发的 401 外，控制台/页面/网络错误 0 |
| 容器重启后（`docker compose restart app`） | 自动恢复 healthy；同一登录 Cookie 仍有效；current=A01、50 任务、envKey=true 全部保留 |
| 考易通回归 | `GET /` 200（575 B）、`GET /api/health` 200 `easyexam-server UP 0.3.0-day2` |
| 公网端口探测 | 8000/8790/8080/3306/443 均 CLOSED/FILTERED；仅 80 对外开放（22 为 SSH） |

### 2026-12-26 全站输入框、弹窗表单与附件草稿记忆

- **范围**：为含输入框、筛选、弹窗表单与附件上传的页面统一补齐未提交内容记忆；登录密码、API Key、清空数据确认词和一次性备份恢复文件明确不暂存。
- **通用设施**：新增 `src/draft.ts`（`devforge:draft:*` localStorage 草稿 composable，支持防抖保存、页面离开/卸载 flush、恢复前 `prepare` 避免默认值覆盖旧草稿、`clear()` 提交后清理、存储异常静默降级）与 `src/attachments.ts`（IndexedDB `devforge-drafts/attachments` 承载图片等大体积附件，不可用时回退 localStorage）。
- **页面接入**：`Home`（提问/统计周期）、`Mentor`（文字按对话隔离 + 角色/模式/任务上下文/提示级别 + IndexedDB 图片附件，发送或删除会话后清理）、`Workbench`（新增 DeepSeek 开关记忆，原有服务端文字/附件草稿保留）、`Projects`（项目设置/新建、资料、新增训练弹窗）、`Career`（筛选、按岗位跟进表单、岗位与简历弹窗）、`Company`（按消息的优先级与回复）、`Lab`（筛选与按故障的排查草稿，重置/提交后清理）、`Interview`（面试设置、按场次的回答）、`Roadmap`（筛选、自定义选题、新增训练弹窗）、`Knowledge`（筛选、报告周期、笔记弹窗并隔离报告草稿）、`Settings`（未保存档案/设置/长期记忆与新增记忆输入，保存/恢复/清空后清理）、`Skills`（筛选）。
- **测试**：`vue-tsc --noEmit` 通过；`npm test -- --run` **26/26**（3 个文件，新增 `tests/draft.test.ts` 4 项）；`pytest -q` **82 passed**（需将 `D:\Git\cmd` 加入 PATH）；`npm run build` 通过，前端入口为 `assets/index-BdX1cH81.js`。
- **部署**：旧前端 `/opt/devforge/web` 备份到 `/opt/devforge/backup/drafts-20261226/web`（69 个文件），清空原目录后解压新包保持挂载 inode；`/DevForge/api/health` 正常，线上入口哈希已更新。仅前端资源更新，未重建后端容器。
- **公网浏览器验收**：`verify_mentor_draft.js` 回归 `ok=true`；新增 `verify_drafts_ui.js`（`docs/evidence/deploy/drafts-memory-verification.json`）12 组场景全部 `ok=true`：首页提问与周期、能力档案筛选、AI 导师文字+角色/模式/任务/提示+图片附件（切页与刷新后恢复，截图 `devforge-drafts-mentor-attachment.png`）、项目新建弹窗、求职岗位弹窗（账户当前 0 个岗位，筛选未触发，仅验证弹窗草稿）、培训路线筛选与新增任务弹窗、知识库筛选与笔记弹窗、系统设置档案与长期记忆、模拟面试设置、虚拟公司回复、故障实验室筛选与排查草稿、今日工作台文字+附件（刷新后恢复）。测试使用独立浏览器上下文，结束时通过 `/api/state` 还原 `progress/current` 快照（`progressRestored=true`），控制台/页面/失败请求均为 0。

### 2026-12-26 AI 私人导师：可选择 DeepSeek 最新两个模型

- **范围**：把 AI 导师输入框原来的「DeepSeek」勾选开关替换为模型下拉框，固定两个选项（以服务器 API Key 实时查询 `https://api.deepseek.com/models` 确认）：`DeepSeek-V4.1-Flash`（`deepseek-flash`，多模态，支持图片理解）与 `DeepSeek-V4-Pro`（`deepseek-v4-pro`，深度推理，仅文本）。系统设置页的「教学模型 / 评审与面试模型」同步改为二选一下拉，单价标签按两个模型分别标注。
- **前端**：新增 `src/models.ts` 作为模型清单唯一来源；`src/pages/Mentor.vue` 用 `.model-select`（`aria-label="选择模型"`）替换开关，选择写入 `localStorage`（`devforge:mentor:model`）并在会话记录中保存 `model`，刷新/切换会话后保持；请求体携带 `model`；选 Pro 时禁用图片添加按钮（附件已有图片会移除并提示），输入框占位、回复元信息与页脚均显示当前模型与能力说明。`src/pages/Settings.vue` 改为下拉选择。
- **后端（`backend/ai.py`、`backend/main.py`）**：新增 `MODELS` 白名单与 `Query.model`；显式 `model` 优先于 `pro` 开关，未知模型返回 400；显式选择 Pro 且带图片返回 400「DeepSeek-V4-Pro 不支持图片理解，请切换到 DeepSeek-V4.1-Flash。」；未选模型且带图仍自动用 Flash；计价与缓存指纹按实际模型；设置保存校验 `model/pro` 必须属于 `MODELS`。
- **验证**：`pytest -q` 82 passed（新增 `test_explicit_model_selection`：显式 Pro/Flash、计价、未知模型 400、Pro+图片 400）；`npm test -- --run` 22/22、`npm run build` 通过；公网前端入口更新为 `assets/index-6WqcKfPQ.js`。公网真实 API `verify_model_select_api.py`（`model-select-api-verification.json`）`ok=true`：`deepseek-flash` / `deepseek-v4-pro` 均 200 回复 `OK`，usage 记录两模型，未知模型与 Pro+图片均 400 且提示正确。浏览器 `verify_mentor_model_select.js`（`mentor-model-select-verification.json` / 截图 `devforge-mentor-model-select.png`）`ok=true`：下拉仅两项、默认 Flash、切换 Pro 后写入 localStorage 且图片按钮禁用、刷新后仍为 Pro、切回 Flash 图片按钮恢复、真实发送 payload `model=deepseek-v4-pro`、回复元信息显示「技术导师 · 教学模式 · DeepSeek-V4-Pro」，测试会话已删除，控制台/页面/失败请求 0。回归：`verify_mentor_wide.js` 含模型下拉断言 `ok=true`；`verify_mentor_draft.js` 调整为云端发送（`send_mode: cloud-model-select`）通过；公网回归 27/27。
- **部署备份**：改前 `backend/ai.py`、`backend/main.py`、`/opt/devforge/web` 备份于 `/opt/devforge/backup/model-select-20261226/`；重建 `devforge-app:local` 并 `docker compose up -d app`，前端清空 `/opt/devforge/web` 后解压新包。

### 2026-12-26 补充修复：AI 导师发送/停止与公网 HTTP 下的 UUID

- **现象**：公网 HTTP 页面在 AI 私人导师点击发送后一直显示「正在整理回复…」，再点「停止」弹出 `Cannot read properties of undefined (reading 'abort')`。
- **原因 1（主因）**：`src/store.ts` 的 `uid()` 直接调用 `crypto.randomUUID()`；该方法只在安全上下文（HTTPS 或 localhost）可用，公网纯 HTTP 下不存在，导致 `send()` 在进入 `try` 之前就抛出 `crypto.randomUUID is not a function`，`busy` 永远不复位。同时 `Mentor.vue` 的 `controller` 是普通 `let` 变量，模板中的 `controller.abort()` 拿到的是初始化时的 `undefined`，所以点击停止报第二个错误。
- **修复**：`uid()` 改为优先 `crypto.randomUUID()`，否则使用 `crypto.getRandomValues()` 生成并设置 UUID v4 版本/变体位，再不行退回 `Math.random()`；`tests/uid.test.ts` 新增 3 项覆盖。`Mentor.vue` 把会话 id 与消息构造移入 `try`，`finally` 统一复位 `busy`/清空 `controller`；模板改为 `@click="stop"`，内部 `controller?.abort()`，并在 `finally` 仅在仍是当前 controller 时置空，避免误伤后续请求。
- **验证**：`npm test` 22/22、`npm run build`、公网 27/27、登录浏览器验收通过；`verify_mentor_stop.js` 在公网 HTTP（非安全上下文）下拦截 `/api/chat` 模拟慢响应后点击「停止」：提示「已停止回复」、输入草稿恢复、按钮回到「发送」、无 abort/未定义报错、控制台/页面错误 0、不消耗 DeepSeek 额度。证据：`docs/evidence/deploy/mentor-stop-verification.json`、`devforge-mentor-stop.png`。

### 2026-12-26 AI 私人导师页改版（仅此页，保留现有紫色主题）

- **范围**：只重做 `src/pages/Mentor.vue`，其他页面、全局侧栏/顶栏与路由均未改动；配色继续沿用现有深紫主题。
- **布局（参考豆包对话页）**：左侧轻量历史会话栏（「新建对话」+ 会话列表 + DeepSeek 连接状态）；右侧为对话主区——空会话时居中显示大标题「有什么我能帮你的吗？」、当前导师/任务上下文与「为你推荐」问题胶囊；有消息时用户气泡靠右、导师回复平铺展示；底部为大圆角输入框 + 胶囊工具条，收拢了导师角色、指导模式、任务上下文、分级提示、DeepSeek 开关以及发送/停止按钮。
- **交互**：点击推荐问题会直接发送；历史会话切换/删除、保存笔记、加入记忆、长期记忆入口、离线本地课程检索、SSE 流式输出、停止回复与草稿恢复全部保留。
- **固定输入框与单一滚动区（同日追加）**：AI 私人导师页占满可视区域并禁用整页外层滚动，只有中间聊天记录区 `.feed` 上下滚动；底部输入框固定在窗口底部，不随聊天记录滚动。`App.vue` 仅在 `f.page==='mentor'` 时给 `main` 加 `mentor` 类（桌面隐藏外层滚动，宽度 ≤800px 时恢复整页滚动）；其他页面的滚动行为不受影响。进入会话时自动定位到最新消息。
- **验证**：`npm test` 22/22、`npm run build`、公网 27/27、登录浏览器验收通过；`verify_mentor_layout.js` 在 1440×900 下确认欢迎页与对话页正常渲染、6 个底部控件全部位于输入框内、主区域无溢出且无横向滚动、推荐问题点击直接发送并渲染回复、测试会话已删除并恢复原始会话列表；`verify_mentor_stop.js` 复测通过；`verify_mentor_fixed.js` 在 1440×900、1366×650、1280×720 三种窗口下确认整页无外层滚动、聊天区可滚动且打开时定位底部、滚动前后输入框位置完全不变并位于视口内，成长驾驶舱仍可正常滚动且测试长对话已清理。证据：`docs/evidence/deploy/mentor-redesign-verification.json`、`mentor-fixed-composer-verification.json`、`devforge-mentor-redesign-welcome.png`、`devforge-mentor-redesign-chat.png`、`devforge-mentor-fixed-composer.png`。

### 2026-12-26 AI 私人导师宽屏布局优化（替代固定左侧历史栏）

- **问题**：原布局固定占用 236px 左侧历史栏，聊天正文限制在 820px、输入框 860px，页面被多个带边框的框子切碎，宽屏下聊天内容视野窄。
- **改动（仅 `src/pages/Mentor.vue`）**：
  - 移除常驻左侧历史栏，改为顶部轻量工具栏（38px 高，无边框块）：标题 + DeepSeek 状态 +「新建对话 / 历史对话(数量) / 删除 / 长期记忆」按钮。点击「历史对话」从左侧滑出 300px 抽屉（带遮罩、Esc 关闭、选择会话后自动收起），不再占用聊天宽度。
  - 阅读区与输入区统一最大宽度 1120px，正文 15px / 1.88 行高；1440×900 下正文宽 1120px、1366×768 下 1053px、1280×720 下 969px，较原 820px 明显加宽。
  - 底部输入区弱化外框和阴影，角色/模式/任务/提示/DeepSeek 改为无边框轻量工具条，输入框与聊天正文同宽且仍固定底部，只滚动消息区。
- **验证**：`npm test` 22/22、`npm run build` 通过；浏览器脚本 `verify_mentor_wide.js` 在 1440×900、1366×768、1280×720 三视口 `ok=true`（无横向/外层滚动、输入框滚动前后位置不变、历史抽屉开关与 Esc、输入控件全部在输入框内、发送按钮禁用/启用正常）；`verify_mentor_stop.js` 回归通过；公网验收 27/27。证据：`docs/evidence/deploy/mentor-wide-verification.json`、`devforge-mentor-wide-chat.png`、`devforge-mentor-wide-welcome.png`、`devforge-mentor-history-drawer.png`、`devforge-mentor-wide-1366.png`。

### 2026-12-26 AI 私人导师角色与指导模式策略升级

- **问题**：原实现只把角色名称拼进 system prompt，教学模式/引导模式/工作模式各只有一句描述，导致切换 8 个角色和 3 个模式后回复风格差别不明显，前端也看不到职责说明。
- **后端（`backend/ai.py`）**：新增 `ROLE_GUIDES`（8 个角色的职责与回答规则，如面试官一次追问 1–2 问、测试工程师按复现/预期/回归输出、高级工程师直接到文件/函数/行级与最小修改）、`MODE_GUIDES`（教学=结论+原理+例子+检查题；引导=苏格拉底式只问 1–2 个问题、等回答后再提示；工作=结论+步骤+产出物+验收证据+回滚）和 5 级 `HINT_GUIDES`；明确优先级：分级提示控制详略，角色习惯与模式冲突时以模式为准；保留防注入、隐私脱敏、不得声称已执行等约束。
- **前端（`src/pages/Mentor.vue`）**：输入框占位提示随角色变化（如「向面试官提问…」）；输入框下方显示「当前角色 · 职责 ｜ 当前模式 · 行为说明」；回复元信息标注「角色 · 模式 · DeepSeek」；对话记录保存并恢复 `mode` 与 `hint`，刷新页面后不丢失。
- **验证**：`pytest -q` 77 passed（新增 `test_role_mode_and_hint_guides_change_system_prompt` 校验 8 角色、3 模式、提示级别生成不同 system prompt；本机测试需先把 `D:\Git\cmd` 加入 PATH）；前端 `npm test` 22/22、`npm run build` 通过；公网真实调用 `verify_mentor_roles.py` `ok=true`（同一问题「列表分页查询变慢，应该怎么排查？」：技术导师/教学 941 字完整讲解；技术导师/引导 203 字仅追问；高级工程师/工作 1743 字含结论、排查步骤、SQL 代码块；测试工程师/工作 2537 字含复现、预期/实际、用例与回归口径）；浏览器 `verify_mentor_controls.js` `ok=true`（选择面试官+引导后占位、底部说明、发送 payload、回复元信息均正确，刷新后角色/模式保留，测试会话已清理）；宽屏布局 `verify_mentor_wide.js` 复跑通过、公网验收 27/27。证据：`mentor-roles-verification.json`、`mentor-controls-verification.json`、`devforge-mentor-controls.png`。
- **部署备份**：前端旧目录备份于 `/opt/devforge/backup/mentor-roles-20261226/web`；旧版 `backend/ai.py` 可用 Git 提交 `b121f1e` 回滚。

### 2026-12-26 AI 私人导师支持图片理解

- **能力来源**：DeepSeek API 的 `deepseek-flash` 支持图像理解（JPEG/PNG/GIF/WebP，`content` 数组 + `image_url` base64 data URL）；当请求含图片时后端固定使用 `deepseek-flash`，即使角色是高级工程师/技术负责人也不走 `deepseek-v4-pro`。
- **前端（`src/pages/Mentor.vue`）**：输入框工具条新增图片按钮，支持选择文件、剪贴板粘贴截图、拖拽图片；最多 4 张，发送前用 canvas 压缩为最长边 1600px 的 JPEG（质量 0.84）并显示缩略图、移除按钮与 `1 / 4` 计数；仅图无文字也可发送（自动补提问文案）。用户气泡展示图片缩略图（点击看大图、Esc 关闭）和「图片 N 张」标记；图片随消息保存，刷新后仍在。图片和文字会带入最近对话上下文（最多保留最近 8 张历史图片）。
- **后端（`backend/ai.py`）**：`Query.images` 接收最多 4 张图片，严格校验必须是 `data:image/(jpeg|png|gif|webp);base64,...` 且解码后单张不超过 6 MB，拒绝外部 URL 与其它 MIME；`context()` 把当前消息和最近用户历史中的图片组装为 OpenAI 兼容多模态内容块，历史图片同样限量清洗。`estimate_input()` 按每张图 1100 tokens 估算（不把 base64 字节算作文本 token），避免带图请求被预算误拦；缓存、计费与 usage 记录沿用原逻辑并记录实际模型 `deepseek-flash`。
- **验证**：`pytest -q` 80 passed（新增图片内容块/历史清洗、非法图片拒绝、图片强制 Flash 与预算估算 3 项测试）；`npm test` 22/22、`npm run build` 通过；公网真实接口 `verify_mentor_vision.py` `ok=true`（上传 82,035 字节截图，data URL 109,402 字符，`pro=true` 时实际模型为 `deepseek-flash`，准确识别出 DevForge「AI 私人导师」页面及面试官/引导模式）；浏览器 `verify_mentor_vision_ui.js` `ok=true`（选择截图→预览 `1 / 4`→仅图也可发送→真实回复识别页面→点击看大图/Esc 关闭→刷新后图片和回复仍在→清理测试会话并恢复原有聊天列表）；宽屏布局、角色模式、停止按钮回归均通过；公网验收 27/27。证据：`mentor-vision-verification.json`、`mentor-vision-ui-verification.json`、`devforge-mentor-vision.png`。
- **部署备份**：旧版 `ai.py` 与前端目录备份在 `/opt/devforge/backup/mentor-vision-20261226/`。

### 2026-12-26 AI 私人导师：输入框草稿自动暂存

- **问题**：AI 私人导师输入框里的未发送文字只存在组件内存中，切换页面、刷新浏览器或切换历史对话就会丢失；刷新后也总是回到第一个历史对话。
- **改动（仅 `src/pages/Mentor.vue`）**：
  - 新增草稿存储 `devforge:mentor:draft:<会话ID>`（新建对话槽位用 `devforge:mentor:draft:new`）与最近会话记录 `devforge:mentor:active`，两者均只保存在当前浏览器 `localStorage`，不上传服务器。
  - 输入变化实时写入当前对话草稿；切换历史对话、点击「新建对话」、切换页面、刷新浏览器后自动恢复对应草稿，并恢复到上次停留的对话或新建对话；各对话草稿互相隔离。
  - 发送时清空当前草稿（包括发送成功后新建会话的草稿键）；发送失败（含停止回复）恢复原文；清空输入框时删除该对话草稿；删除会话时同步删除该会话草稿。图片附件因 base64 体积较大不暂存，仅暂存文字。
- **验证**：`npm test` 22/22、`npm run build` 通过；公网前端更新为 `assets/index-De2rvp6y.js`。`verify_mentor_draft.js`（`mentor-draft-verification.json`）`ok=true`：新建对话输入多行草稿后切到项目中心再返回、刷新浏览器均恢复；切到历史对话 B 输入独立草稿后切页再返回恢复到对话 B，再切换其他对话不会串草稿；回到新建对话草稿仍在；本地模式发送后输入框清空、草稿键删除，刷新后不回流，清理测试会话后恢复原对话列表；控制台/页面/失败请求均为 0。`verify_mentor_wide.js` 宽屏布局回归 `ok=true`。截图 `docs/evidence/deploy/devforge-mentor-draft.png`。
- **部署备份**：改前前端备份 `/opt/devforge/backup/mentor-draft-20261226/web`；仅更新 `/opt/devforge/web`，未改后端与容器。

### 2026-12-26 项目中心：GitHub 源码同步（替代本机桥接）

- **背景**：原方案由用户电脑上的本机桥接（`backend/bridge.py` + Windows 计划任务）读取 `D:\vibe coding\EasyExam`，每次只能在运行桥接的电脑上查看。现改为云服务器直接从 GitHub 拉取源码，任意设备打开公网页面都能访问并手动刷新。
- **方案**：新增 `backend/repos.py` 与 `POST /api/repos/sync`（body `{id,url,branch}`）。仅接受公开 GitHub HTTPS 仓库地址（`https://github.com/<owner>/<repo>`）与合法分支名；`deploy/Dockerfile` 增加 `git ca-certificates`；首次采用部分克隆 + 稀疏检出（`git clone --depth 20 --filter=blob:none --no-checkout`、`core.sparseCheckout=true`、`.git/info/sparse-checkout` 排除图片/压缩包/Office 等大二进制后 `git read-tree -mu HEAD`）到 `/data/repos/<项目ID>`，不写入 `extensions.worktreeConfig` / `config.worktree` 以通过 Git 安全审查；之后 `fetch --depth 20 --filter=blob:none` + `checkout -B` + `reset --hard` + `clean -fdx` 增量刷新，失败自动回退为临时目录重新克隆；同步结果写回项目字段 `path, repo_url, repo_branch, repo_commit, repo_commit_at, repo_message, repo_synced_at`。已有 `/api/projects/{pid}/tree|file|git` 端点直接读取同步后的仓库。
- **前端**：服务器 `/opt/devforge/.env` 配置 `DEVFORGE_CLOUD=1`（替代原 `DEVFORGE_BRIDGE=1`），`/api/state` 返回 `cloud.enabled=true`；项目设置改为「GitHub 仓库地址 + 分支」，保存时自动拉取，项目标题旁显示「GitHub · 分支」「提交短 SHA」与「同步最新代码」按钮；移除本机桥接前端代码、`backend/bridge.py`、桥接测试与启动脚本，Windows 计划任务 `DevForgeBridge` 已停用并删除。
- **边界**：仅支持公开仓库；云端容器只安装 Git 与 Python，Maven/Node/Java 测试仍建议在本地 IDE 运行；本地桌面版未配置 `DEVFORGE_CLOUD` 时保持原有「本地目录」行为。
- **验收**：Python `pytest -q` 76 passed（新增 `tests/test_repos.py` 5 项：GitHub URL/分支校验、克隆与增量刷新、二进制排除、无 `config.worktree`、分支不存在提示）；前端 `npm test` 22/22、`npm run build` 通过；公网浏览器验收 `project-github-verification.json` / 截图 `devforge-project-github.png`（考易通已同步 `924b39a19be2`，目录树、README 预览、`easyexam-server` 识别 `mvn -B test`、Git 提交历史、手动「同步最新代码」约 1.2–1.6 秒、项目设置「保存并拉取」均通过，控制台/页面/失败请求均为 0）；公网验收脚本 27/27 通过，容器重建后 50 个任务与学习进度完整保留。首次克隆约 6 秒（12 MB），增量刷新约 1–3 秒。
- **学习流程边界（已与用户确认）**：采用「本地写代码 + 本地跑测试；公网看代码 / 问 AI 导师 / 记进度」。云端容器只保留 Git 与 Python，不安装 JDK/Maven/MySQL，Maven 测试按钮在云端会提示环境不可用，测试仍在本地 IDE 运行；项目中心安全过滤保持原规则（隐藏 `database` 等目录），不因此放宽。

### 2026-12-26 项目中心：切页与刷新状态记忆

- **问题**：原 `Projects.vue` 把当前项目、标签页、目录、文件等状态放在组件内 `ref`，切到其他页面再返回时组件重建、侧栏链接不带项目 ID，会回到第一个项目根目录并清空已打开文件；刷新浏览器同样丢失。
- **改动（`src/pages/Projects.vue`）**：
  - 用 `localStorage` 记住上次项目（`devforge:projects:last`）和每个项目的视图（`devforge:projects:view:<项目ID>`，包含 `tab/folder/file/part/gitTab/docId/currentRun/preview`）；无 URL 项目参数时优先恢复上次项目，并把地址改为 `#projects/<项目ID>`。
  - 新增 `restoreView()`：先恢复目录树，再按需加载已打开文件（含分页）和 Git 审查面板；原目录失效时自动回退根目录并清空文件。修复了恢复流程与 `inspect()` 共用序号导致加载完目录就提前返回、源码面板空白的问题。
  - `inspect()` 返回是否真正应用，切页/快速操作时不会用旧的恢复任务覆盖新选择；`saveProject` / `syncRepo` 后沿用恢复逻辑。
- **验证**：`npm test` 22/22、`npm run build` 通过；公网前端已更新为 `assets/index-DOw-qtjT.js`。浏览器脚本 `verify_project_memory.js`（`docs/evidence/deploy/project-memory-verification.json`）`ok=true`：打开考易通 `easyexam-server/pom.xml` 后切到 AI 导师再返回、刷新页面，以及切到 Git 审查再切走返回，项目/标签/目录/文件/选中项和 Monaco 源码内容均恢复，控制台/页面/失败请求均为 0；截图 `docs/evidence/deploy/devforge-project-memory.png`。
- **部署备份**：前端改前备份 `/opt/devforge/backup/projects-memory-20261226/web`，中间版本备份 `.../web-r1`；仅更新 `/opt/devforge/web`，未改后端与容器。

### 2026-12-26 项目中心：目录与文件路径可选中、一键复制

- **改动（`src/pages/Projects.vue`）**：
  - 目录面包屑新增复制按钮，复制当前目录相对路径（根目录复制项目显示名，进入目录后如 `easyexam-web`）；源码标题旁新增复制按钮，复制当前打开文件路径。文件列表每一行不再放复制图标（2026-12-26 精简，仅保留上述两个复制入口）。
  - 面包屑路径与文件名设置 `user-select:text`，支持直接拖选文字后 Ctrl+C 复制。
  - 复制逻辑优先 `navigator.clipboard.writeText`；公网纯 HTTP 非安全上下文会降级到隐藏 textarea + `document.execCommand('copy')`。复制成功按钮短暂变为对勾，并弹出 `已复制路径：…` 提示；失败时提示手动选择文字复制。
  - 文件列表每行仅保留「打开」按钮（文件项文字可选中），不显示复制图标；保留原选中高亮与文件打开行为；项目中心记忆功能兼容。
- **验证**：`npm test` 22/22、`npm run build` 通过；公网前端更新为 `assets/index-BhvX5ney.js`。`verify_project_copy_path.js`（`project-copy-path-verification.json`）`ok=true`：HTTP 环境下捕获到目录复制 `easyexam-web`、文件行复制 `easyexam-web/vite.config.js`、源码标题复制同路径，路径文字 `user-select=text`，复制按钮不误触打开文件，Monaco 源码正常显示，控制台/页面/失败请求均为 0；`verify_project_memory.js` 回归 `ok=true`；公网验收 27/27。截图 `docs/evidence/deploy/devforge-project-copy-path.png`。
- **部署备份**：改前前端备份 `/opt/devforge/backup/projects-copy-path-20261226/web`；仅更新 `/opt/devforge/web`，未改后端与容器。

### 2026-12-26 云端测试：Node.js 22 + npm ci + 缓存 + 资源调整

- **范围**：按用户确认的「Node 22 + npm ci + 缓存 + 资源调整」实施；Maven/Java 仍不安装。
- **镜像（`deploy/Dockerfile`，服务器 `/opt/devforge/app/Dockerfile`）**：保持 `python:3.12-slim`，从 npmmirror 下载 Node.js `22.20.0` linux-x64 并做 SHA-256 校验（`00bbd05e...30bc`），解压到 `/usr/local`；实测镜像内 `node v22.20.0`、`npm 10.9.3`。
- **后端（`backend/projects.py`）**：`execute_tests()` 对 `npm` 入口，当临时快照没有从原目录复制的 `node_modules` 时，先执行 `npm ci --no-audit --no-fund`（无 `package-lock.json` 时改用 `npm install --no-audit --no-fund`），安装失败直接返回安装阶段输出与退出码、不执行测试；成功后测试输出前附安装耗时说明。超时：安装 240 秒、测试 180 秒（可由 `DEVFORGE_NPM_INSTALL_TIMEOUT` / `DEVFORGE_NPM_TEST_TIMEOUT` 覆盖）。`restricted_env()` 允许 `npm_config_cache/registry/fetch_retries/fetch_timeout/maxsockets` 等白名单变量，并强制关闭 update-notifier/fund/audit/progress；执行函数支持传入环境。安装和测试均在临时快照目录内，不写入原仓库。
- **缓存与限额（`deploy/compose.yaml`，服务器 `/opt/devforge/compose.yaml`）**：容器环境 `npm_config_cache=/data/test-cache/npm`、`npm_config_registry=https://registry.npmmirror.com`、`npm_config_fetch_retries=2`、`npm_config_fetch_timeout=60000`；宿主机缓存目录 `/opt/devforge/data/test-cache/npm`；`app` 限额从 `256m / 0.75 cpu / 128 pids` 调整为 `1g / 1.5 cpu / 256 pids`。
- **前端（`src/pages/Projects.vue`）**：测试确认弹窗不再宣称「隔离容器」「仅 Git 与 Python」，改为说明云端支持 Python 与 Node.js 22、Node 项目自动安装依赖并复用缓存；运行中提示同步更新。
- **验证**：`pytest -q` 81 passed（新增 npm ci/install 选择、超时、安装失败短路用例）；前端 `npm test -- --run` 22/22、`npm run build` 通过；公网前端入口更新为 `assets/index-B7UwZlLs.js`。真实公网 API 触发考易通 `easyexam-web` 的 `npm test` 两次均 `ok=true`、退出码 0：11 个测试文件 / 91 个测试通过，容器内依赖安装耗时首跑 10.9s、缓存后二跑 8.2s，总耗时 68.8s / 63.6s；缓存目录写入约 62 MB；容器实测限额 `1GiB / 1.5 CPU / 256 pids`，空闲内存约 58 MiB。证据 `docs/evidence/deploy/cloud-npm-run-verification.json`；浏览器 UI 验收 `cloud-npm-run-ui-verification.json` / 截图 `devforge-cloud-npm-test.png`（测试记录页显示「通过」、`easyexam-web · 退出码 0 · 63.6 s`、依赖安装行与 vitest 11 文件 91 通过，控制台/页面/失败请求均为 0）；公网回归 27/27。
- **部署备份**：改前 `/opt/devforge/app/backend/projects.py`、`/opt/devforge/app/Dockerfile`、`/opt/devforge/compose.yaml`、`/opt/devforge/web` 备份于 `/opt/devforge/backup/npm-runner-20261226/`（前端二次更新前备份于 `web-r1/`）；重建镜像 `devforge-app:local` 并 `docker compose up -d app`，未改动其他容器与 Nginx。

### 2026-12-26 项目中心：路径复制按钮精简为两个

- **改动（`src/pages/Projects.vue`）**：按用户要求去掉文件列表每一行的复制图标，只保留两个复制入口——目录面包屑旁的「复制当前路径」（复制当前目录）与源码标题旁的「复制当前文件路径」（复制当前打开文件）；路径文字仍可拖选复制，刷新目录按钮保留。复制逻辑与 HTTP 降级不变。
- **验证**：`npm test` 22/22、`npm run build` 通过；公网前端更新为 `assets/index-Uk1IWgz_.js`。`verify_project_copy_path.js`（`project-copy-path-verification.json`）`ok=true`：文件列表无 `.entry-copy` 按钮，整个工程文件页仅 2 个复制按钮，面包屑复制 `easyexam-web`、源码标题复制 `easyexam-web/vite.config.js`，路径文字可选中，Monaco 源码可见，控制台/页面/失败请求均为 0；截图 `docs/evidence/deploy/devforge-project-copy-path.png`。
- **部署备份**：改前前端备份 `/opt/devforge/backup/projects-copy-two-buttons-20261226/web`；仅更新 `/opt/devforge/web`，未改后端与容器。

### 2026-12-26 项目中心：本机桥接（已停用，由 GitHub 源码同步替代）

- 历史记录：曾新增 `backend/bridge.py` 与 `启动本机桥接.bat`，通过 Windows 计划任务 `DevForgeBridge` 自动启动 `127.0.0.1:8791` 桥接，公网页面直连本机读取目录；已按用户要求整体替换为上一节的 GitHub 源码同步，相关文件、任务与配置均已移除。

## 6. 常用运维命令（在服务器 root 下执行）

```bash
cd /opt/devforge

# 状态 / 资源 / 日志
docker compose ps
docker stats --no-stream --format '{{.Name}} | {{.CPUPerc}} | {{.MemUsage}}'
docker logs -f --tail=100 devforge-app

# 重启 / 停止 / 启动（不影响考易通）
docker compose restart app
docker compose stop
docker compose start
docker compose up -d --force-recreate app   # 修改 .env 后重建

# 备份学习数据
mkdir -p backups
docker exec devforge-app python -c "import sqlite3; s=sqlite3.connect('/data/forge.sqlite3'); d=sqlite3.connect('/data/backup.sqlite3'); s.backup(d); d.close(); s.close()"
docker cp devforge-app:/data/backup.sqlite3 backups/forge_$(date +%Y%m%d_%H%M%S).sqlite3

# Nginx 校验 / 重载
docker exec easyexam-web nginx -t && docker exec easyexam-web nginx -s reload
```

### 更新前端

1. 本地 `npm run build`。
2. 将 `dist/` 内容同步到服务器 `/opt/devforge/web/`（`/app/dist` 为只读挂载，替换后无需重启容器）。
3. 公网验证 `http://134.175.132.41/DevForge/`。

### 更新后端

1. 上传改动后的 `backend/*.py` 到 `/opt/devforge/app/backend/`。
2. 若依赖变化同步 `requirements.txt`；随后 `cd /opt/devforge && docker compose up -d --build app`（镜像本地构建，pip 使用腾讯镜像源）。
3. 验证 `/DevForge/api/health` 与页面。

### 回滚 Nginx（如考易通异常）

```bash
cp /opt/devforge/backup/easyexam-default.conf.20261226-132702.bak /opt/easyexam/nginx/default.conf
docker exec easyexam-web nginx -t && docker exec easyexam-web nginx -s reload
```

## 7. 安全说明与限制（重要）

- **已启用单账号登录鉴权**：未登录只能看到登录页、加载静态资源并访问 `/api/health` 与 `/api/auth/session`，所有业务 API 返回 401。账号名、密码与随机会话密钥只保存在服务器 `/opt/devforge/.env`（600）和本地 `.env`（git 忽略），**不在仓库中**；模板 `deploy/.env.example` 仅含占位符。会话 Cookie 有效期 7 天，修改账号或密码后旧会话立即失效；同一 IP 10 分钟内连续失败 10 次会临时 429。退出登录会清除浏览器 Cookie（无状态签名令牌本身在 7 天到期前仍有效，但不再被浏览器携带）。
- **仍需注意的剩余风险**：密码为单账号静态口令，无二次验证；当前只有 HTTP 明文，账号密码、会话 Cookie 与 AI 对话内容在公网明文传输，容易被链路窃听；面向公网的服务建议尽快上 HTTPS，并定期更换密码与会话密钥（改 `.env` 后 `docker compose up -d --force-recreate app`）。系统默认月预算上限 20 元，超额会停止付费调用（`settings.budget`）。
- 需要更正式的公网服务时：购买并备案域名 → 腾讯云放行 443 → Nginx 配 HTTPS + HSTS → 关闭明文 HTTP，并可将 Cookie 的 `secure` 设为 `True`（当前为兼容纯 HTTP 为 `False`）。
- 服务器 `root` 登录凭据仅保存在本地部署环境，未写入本仓库任何文件。

### 回滚鉴权改动（如需）

```bash
BK=/opt/devforge/backup/pre-auth-20261226-142959
cp -p "$BK/.env.bak" /opt/devforge/.env && chmod 600 /opt/devforge/.env
tar -xzf "$BK/backend.tar.gz" -C /opt/devforge/app
find /opt/devforge/web -mindepth 1 -maxdepth 1 -exec rm -rf {} + && tar -xzf "$BK/web.tar.gz" -C /opt/devforge/web
cd /opt/devforge && docker compose up -d --build app
```

## 8. 2026-12-27 使用引导 C 轮更新（已部署）

- **改动**：新增使用指南（`src/components/GuideContent.vue`、`src/pages/Guide.vue`、首次进入自动弹窗 + 侧栏/顶栏/首页入口）；左侧导航分组副标题；今日工作台步骤条/提示、动手清单说明化、验收标准编号化并进入提交表单、提交前自查与二次确认、专项训练标签与无讲义说明；虚拟公司转训生成事件讲义与文案说明；`backend/assessment.py` 提交时同步完成动手清单。
- **前端产物**：`index-DS4o1Kpw.js` / `index-B5MD4puf.css`（最终以本地 `dist/assets/index-*.js` 为准）。
- **部署前备份**：`/opt/devforge/backup/guide-20261227/`（`web-before.tar.gz` 旧前端、`assessment.py.bak` 旧后端）。
- **公网验证**：`docs/evidence/deploy/guide-workbench-verification.json` 与 3 张截图（`guide-first-run.png`、`workbench-guide-detail.png`、`submit-confirm.png`），在本地隔离数据目录（公开状态副本）用 Playwright 跑通；公网只做只读检查（index 引用新 hash、新资源 200、`/api/health` 200、登录后 `/api/state` 200）。
- **回滚**：

```bash
BK=/opt/devforge/backup/guide-20261227
find /opt/devforge/web -mindepth 1 -maxdepth 1 -exec rm -rf {} + && tar -xzf "$BK/web-before.tar.gz" -C /opt/devforge/web
cp -p "$BK/assessment.py.bak" /opt/devforge/app/backend/assessment.py
cd /opt/devforge && docker compose up -d --build app
```