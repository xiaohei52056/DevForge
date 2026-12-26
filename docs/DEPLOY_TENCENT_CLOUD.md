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

### 2026-12-26 项目中心：本机桥接（公网版绑定本机工程目录）

- **原因**：原「本地目录」由后端直接读取磁盘。DevForge 迁到腾讯云 Linux 容器后没有 `D:` 盘，Windows 路径 `D:\vibe coding\EasyExam` 无法通过绝对路径校验，也无法读取源码/Git/运行测试。
- **方案**：新增 `backend/bridge.py` 与根目录 `启动本机桥接.bat`。桥接程序运行在用户自己的 Windows 电脑上，仅监听 `127.0.0.1:8791`；公网页面在 `state.bridge.enabled=true`（服务器 `/opt/devforge/.env` 配置 `DEVFORGE_BRIDGE=1`）时，直接通过本机桥接完成目录校验、工程文件浏览、Git 审查与测试执行，云端只保存项目记录与测试记录（`POST /api/projects/{pid}/runs`）。本地桌面版未配置该开关时保持原有行为不变。
- **安全边界**：桥接只绑定回环地址；拒绝非本机 Host；仅接受 `http://134.175.132.41` 与本地桌面来源，并通过 `X-DevForge-Bridge: 1` 自定义请求头触发 CORS 预检；复用 `backend/projects.py` 的目录限制、敏感信息脱敏和快照测试逻辑。
- **使用方法**：在运行浏览器的那台 Windows 电脑上保持本机桥接运行即可（已配置 Windows 计划任务 `DevForgeBridge`：用户登录后隐藏运行 `启动本机桥接-后台.vbs` → `.venv\Scripts\python.exe -m backend.bridge`，异常退出 1 分钟后自动重试，最多 3 次；无需手动打开窗口，也没有可见窗口）。打开公网项目中心 → 项目设置 → 粘贴本机工程绝对路径（例如 `D:\vibe coding\EasyExam`）→ 保存；项目标题旁显示绿色「本机桥接已连接」。也可随时双击 `启动本机桥接.bat` 临时前台启动。仅在运行桥接的这台电脑的浏览器可用；换设备或桥接被停止会提示未启动。若浏览器询问是否允许访问本地网络/设备，请选择允许。管理计划任务：`Get-ScheduledTask -TaskName DevForgeBridge`、`Start-ScheduledTask -TaskName DevForgeBridge`、`Stop-ScheduledTask -TaskName DevForgeBridge`、`Disable-ScheduledTask -TaskName DevForgeBridge`、`Unregister-ScheduledTask -TaskName DevForgeBridge -Confirm:$false`。
- **测试与验收**：Python `pytest -q` 75 passed（新增 `tests/test_bridge.py`，覆盖预检/CORS、目录校验、文件读取与脱敏、路径越界、Git、临时副本运行测试、云端测试记录保存）；前端 `npm test` 22/22、`npm run build` 通过；真实公网页面 + 本机桥接浏览器验收 `project-bridge-verification.json` / 截图 `devforge-project-bridge.png`（考易通目录树、README 预览、`easyexam-server` 识别 `mvn -B test`、Git 提交历史、项目设置保存均通过，控制台/页面/失败请求均为 0）；公网验收 27/27、登录浏览器验收通过。
- **回滚**：从 `/opt/devforge/.env` 删除 `DEVFORGE_BRIDGE=1` 并 `docker compose up -d --force-recreate app`；后端/前端文件可从 `/opt/devforge/backup/bridge-20261226` 与 `/opt/devforge/backup/web-before-bridge-20261226` 恢复。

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