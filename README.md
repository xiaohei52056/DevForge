# DevForge · 铸码计划

个人本地培训系统。Windows 双击「启动 DevForge.bat」，或访问 http://127.0.0.1:8790 。重复启动会打开已有服务。启动脚本打开的终端按 Ctrl+C 停止。首次在其他机器运行需 Python 3.12、Node 22.12+ 与 npm，脚本自动安装依赖和构建。

## 第一堂课

1. 在成长驾驶舱点击「开始学习」。A01 先接手考易通，读入口、依赖与只读请求路径。项目中心可重新关联目录、读取代码、查看 Git 变更。
2. 按课堂检查单完成实际工作，提交分析、证据与五项 AI 协作比例。答辩后会更新技能、记忆和复习卡片。培训路线可切换任务、新增训练或调整简历项目选题。
3. 通过虚拟公司练习协作，在故障实验室完成本地模型实验。求职中心录入岗位需求并跟踪投递，在模拟面试中针对真实项目练习表达。
4. 系统设置可修改昵称、目标城市、求职日期、预算和学习目标。默认离线可用。要使用在线评审和自由问答，在设置中输入自己的 DeepSeek API Key，或在启动前设置 DEEPSEEK_API_KEY。价格为估算，模型及单价可调整。

## 数据与边界

- 仅供可信的单人电脑使用，不要对外开放端口。学习数据位于 data/forge.sqlite3。设置中可导出或恢复 JSON，恢复会覆盖现有记录，请只用自己的备份。导出包含源码附件和对话，妥善保管。密钥不导出，本地加密文件和解密材料同在 data 下，不能防止拥有本机文件访问权限的人读取。
- 模型调用会发送问题和相关上下文。提交给模型前请自行检查脱敏，过滤器不能识别所有敏感内容。截图保留在本地。离线检索与材料检查不能判断业务实现正确性。能力分数仅供训练参考。
- 项目浏览默认只读。测试在筛选后的副本里运行，可能缺少构建依赖。副本不是安全沙箱，仍有本机用户权限，只运行你信任的项目，确认测试不会连接生产服务。15 个故障练习是本地行为模型，无需真实部署故障。
- 学习计时按活跃页面每 30 秒更新，隐藏页面或超过 5 分钟无操作暂停。

## 开发与验证

前端 Vue 3、TypeScript、Pinia、Vite，后端 FastAPI 与 SQLite。源码修改后执行 npm run build 并重启服务。开发模式用 .venv\Scripts\python -m uvicorn backend.main:app --port 8787 与 npm run dev。可用 DEVFORGE_DATA 指定独立数据目录。

运行 .venv\Scripts\python -m pytest -q 和 npm test。模型测试使用模拟响应，无需 API Key。

## 云端部署

公网入口：<http://134.175.132.41/DevForge/>（腾讯云 Docker 部署，架构、配置、更新与回滚见 `docs/DEPLOY_TENCENT_CLOUD.md`）。本地根路径 `http://127.0.0.1:8790` 仍可继续使用；前端构建基址为 `/DevForge/`，后端同时兼容根路径与前缀。

### 公网版绑定本机工程（本机桥接）

云端服务器无法读取你电脑上的磁盘。要在公网版使用项目中心的「工程文件 / Git 审查 / 运行测试」，请在**这台 Windows 电脑**上运行本机桥接：`启动本机桥接.bat`（前台可见窗口）或 `启动本机桥接-后台.vbs`（隐藏后台）。本机已通过 Windows 计划任务 `DevForgeBridge` 配置**登录后自动启动**，正常开机后无需再手动打开；打开公网项目中心 → 项目设置 → 粘贴本机工程绝对路径保存，标题旁显示绿色「本机桥接已连接」即生效。仅在运行桥接的这台电脑的浏览器可用（桥接只监听 `127.0.0.1:8791`，只接受本系统页面请求）。查看/停用计划任务：`Get-ScheduledTask -TaskName DevForgeBridge`、`Disable-ScheduledTask -TaskName DevForgeBridge`；删除任务：`Unregister-ScheduledTask -TaskName DevForgeBridge -Confirm:$false`。

### 登录鉴权

- 系统支持单账号登录。后端从环境变量或本地/服务器 `.env` 读取 `DEVFORGE_USERNAME`、`DEVFORGE_PASSWORD`、`DEVFORGE_SECRET`；同时配置了账号和密码时启用登录，未配置时保持原有的本机免登录行为（离线单元测试即走此模式）。
- 公网服务器 `/opt/devforge/.env` 已配置真实账号、密码与随机会话密钥（权限 600，**不入库**）；模板见 `deploy/.env.example`，请勿把真实 `.env` 提交到 Git。
- 未登录时除 `/api/health`、`/api/auth/session`、`/api/auth/login`、`/api/auth/logout` 外的全部 `/api/*` 返回 401；静态资源保持公开以加载登录页。
- 登录成功后签发 HMAC 签名 Cookie `devforge_session`（HttpOnly、SameSite=Lax、Path=/、有效期 7 天）；修改密码会使旧会话立即失效。同一 IP 10 分钟内最多失败 10 次登录（429）。侧栏与设置页均提供「退出登录」。
- 公网仅 HTTP 明文，无域名证书；账号与 AI 对话内容在公网明文传输，地址仍请勿公开传播。

