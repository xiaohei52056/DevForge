export interface Incident {
  id: string
  title: string
  role: string
  created: string
  read: boolean
  text: string
  severity?: string
  taskId?: string
  project?: string
  category?: string
  checks?: string[]
  reply?: string
  priority?: string
  review?: string
  trainingId?: string
}

export const roles = [
  { name: '技术负责人', duty: '拆解任务 · 方案评审' },
  { name: '产品经理', duty: '需求澄清 · 变更协调' },
  { name: '高级工程师', duty: '结对编程 · 代码审查' },
  { name: '测试工程师', duty: '缺陷复现 · 回归验证' },
  { name: '运维工程师', duty: '部署上线 · 故障响应' },
  { name: '面试官', duty: '项目答辩 · 招聘面试' },
  { name: '职业导师', duty: '职业规划 · 岗位匹配' },
  { name: '技术导师', duty: '原理讲解 · 专项辅导' },
]

type Scenario = [string, string, string, string, string[]]
const scenarios: Scenario[] = [
  ['测试工程师', '部分用户看不到自己的数据', '紧急', '灰度测试发现，管理员能查到记录，但部分普通账号看到空列表。切换账号后偶尔恢复。请说明影响范围、复现步骤和下一次同步时间。', ['比较正常与异常账号的角色和数据范围', '检查请求参数、权限过滤条件和缓存键', '保留跨账号隔离的回归用例']],
  ['产品经理', '本周发布临时增加导出', '变更', '明天演示时需要一键导出全部业务数据。运营同学希望看到每个字段。你会接受这个范围吗？请给出今天可交付的方案。', ['确认使用者及必需字段', '校验权限并脱敏', '为大批量任务或延期提供替代方案']],
  ['高级工程师', '接手同事遗留的提交', '协作', '原负责人已离组，需求单只写了“偶发重复”。他有一个未合并的修复分支。你会如何确认原意并接手验证？', ['核对需求与提交记录', '准备可重复触发的测试', '审查变更并说明回滚方案']],
  ['运维工程师', '新版本健康检查未通过', '紧急', '测试环境刚发布完，网关持续返回 502，容器仍显示运行中。请先提出恢复方式，再安排根因调查。', ['确认最近一次正常版本', '检查健康检查地址、端口和启动日志', '回滚后验证核心链路']],
  ['测试工程师', '列表页的第 50 页突然变慢', '性能', '数据量增加后，第一页约 90 ms，第 50 页接近 4 秒。请给出调查方案和可以证明优化有效的指标。', ['固定查询条件并复测耗时分位数', '对比执行计划、扫描行数与索引', '验证翻页一致性和响应时间']],
  ['高级工程师', '合并请求出现 Git 冲突', '协作', '两个人都调整了同一处校验逻辑。你负责合并，怎样避免覆盖对方刚修复的边界条件？', ['核对共同基线和两边的业务意图', '在独立分支处理冲突并共同审查', '分别验证两组业务案例']],
  ['产品经理', '上游将在周五调整接口', '变更', '第三方将把响应中的单个对象改为数组，老版本客户端仍在使用旧格式。请评估影响和迁移节奏。', ['列出调用方和版本', '兼容空数组、多条和旧结构', '用契约测试与灰度数据决定下线时间']],
  ['运维工程师', '模型服务超时导致请求排队', '紧急', '外部 AI 服务间歇性超时，用户重复提交，普通查询也开始变慢。现在先做什么？怎样保护核心操作？', ['隔离资源池并设置超时', '提供明确的降级提示和人工路径', '限制重试并跟踪恢复后的积压']],
  ['产品经理', '收到一句“偶尔保存不了”', '沟通', '客服只留下一句反馈，当前没有错误截图。请直接拟一段回复，帮助用户补充可排查的信息。', ['询问设备、时间与操作路径', '确认预期和实际结果', '提醒隐去敏感信息并约定回访时间']],
  ['技术负责人', '交付时间提前两天', '排期', '评审临时提前，你手上还有主流程、异常分支、报表和动效。请排出范围，说明风险及需要的支持。', ['优先可用的主流程与关键异常处理', '明确延期项及影响', '留下验证窗口并约定下一次同步']],
]

export function createIncident(s: any, task: any, index: number, id: string): Incident {
  const [role, title, category, text, checks] = scenarios[index % scenarios.length]!
  const project = s.projects.find((p: any) => p.id === task?.project)
  const now = new Date()
  return {
    id, title, role, category, checks, text, taskId: task?.id, project: project?.name,
    created: new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0,19),
    read: false, severity: category === '紧急' ? 'P1' : 'P2',
  }
}

export function pendingIncident(s: any, task: any): Incident | null {
  if (!s.settings?.events) return null
  const count = Object.values(s.progress || {}).filter((p: any) => p.status === 'done').length
  if (count < 1) return null
  const index = Math.floor((count - 1) / 3)
  const id = 'auto-' + index
  if (s.incidents.some((i: Incident) => i.id === id)) return null
  return createIncident(s, task, index, id)
}
