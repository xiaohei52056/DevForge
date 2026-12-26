/** Explicit dictionary and clause-level matching keep JD analysis inspectable and usable offline. */
const vocabulary: Record<string, RegExp> = {
  'Java': /(?:^|[^a-z])java(?:\s*(?:se|ee|[0-9]+))?(?![a-z])|jdk|jvm/i,
  'Spring Boot': /spring[\s.-]*boot/i,
  'Spring Cloud': /spring[\s.-]*cloud/i,
  'Spring': /spring(?![\s.-]*(?:boot|cloud))/i,
  'MyBatis': /my[\s-]*batis/i,
  'MySQL': /my[\s-]*sql/i,
  'PostgreSQL': /postgres(?:ql)?|\bpgsql\b/i,
  'Oracle': /oracle/i,
  'SQL': /(?:^|[^a-z])sql(?![a-z])|结构化查询/i,
  '数据库设计': /数据库(?:建模|设计)|数据建模|表设计/i,
  'Redis': /redis/i,
  'MongoDB': /mongo(?:db)?/i,
  'Elasticsearch': /elastic[\s-]*search|\bes\b/i,
  'Kafka': /kafka/i,
  'RabbitMQ': /rabbit[\s-]*mq/i,
  'RocketMQ': /rocket[\s-]*mq/i,
  '消息队列': /消息队列|(?:^|[^a-z])mq(?![a-z])/i,
  'Docker': /docker|容器化/i,
  'Kubernetes': /kubernetes|k8s/i,
  'Linux': /linux|ubuntu|centos/i,
  'Nginx': /nginx/i,
  'Git': /(?:^|[^a-z])git(?![a-z])/i,
  'CI/CD': /ci[\s/-]*cd|持续集成/i,
  'Maven': /maven/i,
  'Python': /python/i,
  'FastAPI': /fast[\s-]*api/i,
  'Go': /(?:^|[^a-z])go(?:lang)?(?![a-z])/i,
  'C++': /c\+\+/i,
  'Vue': /vue(?:\.js)?/i,
  'React': /react(?:\.js)?(?![a-z])/i,
  'JavaScript': /java[\s-]*script|(?:^|[^a-z.])js(?![a-z])/i,
  'TypeScript': /typescript|(?:^|[^a-z])ts(?![a-z])/i,
  'Node.js': /node\.?js/i,
  '微信小程序': /小程序/,
  'HTTP': /https?/i,
  'REST API': /rest(?:ful)?(?:\s*api)?(?![a-z])|接口设计/i,
  '计算机网络': /计算机网络|tcp|udp|网络协议/i,
  '算法与数据结构': /算法|数据结构/,
  '自动化测试': /自动化测试|单元测试|junit|pytest|mockito/i,
  '故障排查': /问题定位|故障(?:定位|排查|分析)|排障|debug/i,
  '并发控制': /多线程|并发/,
  '数据库事务': /事务/,
  '性能优化': /性能(?:分析|优化|调优)|慢查询|sql\s*(?:调优|优化)/i,
  '分布式系统': /分布式/,
  '微服务': /微服务/,
  '可观测性': /可观测|链路追踪|prometheus|grafana|opentelemetry/i,
  'LLM': /大模型|大语言模型|llm|deepseek|生成式\s*ai/i,
  'RAG': /(?:^|[^a-z])rag(?![a-z])|检索增强/i,
  'Agent': /agent(?![a-z])|智能体/i,
  'LangChain': /langchain/i,
}

export function findSkills(text: string): string[] {
  const normalized = (text || '').normalize('NFKC')
  return Object.keys(vocabulary).filter(key => vocabulary[key]!.test(normalized))
}

export type Requirement = '必备' | '加分' | '提及'
export interface SkillNeed { name: string; level: Requirement; source: string }
export const jobStages = ['收藏', '已投递', '笔试', '面试', 'Offer', '已入职', '未通过', '已放弃']

export interface CareerLog { date: string; status: string; text: string }
export interface Job {
  id: string; title: string; company: string; city: string; jd: string; source: string
  skills: string[]; feedback: string; created: string
  date: string; status: string; notes: string; resume: string; schedule: string; event: string
  salary: number | ''; months: number | ''; bonus: number | ''; offer: string
  history: CareerLog[]
}
export interface Resume { id: string; name: string; text: string; date: string }
export function localDay(date = new Date()) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join('-')
}
export function blankJob(): Job {
  return {
    id: '', title: '', company: '', city: '', source: '', jd: '', date: localDay(),
    skills: [], feedback: '', created: '',
    status: '收藏', notes: '', resume: '', schedule: '', event: '面试', salary: '',
    months: 12, bonus: '', offer: '', history: [],
  }
}

const heading = /^(?:[一二三四五六\d][.、)）]\s*)?(加分(?:项|条件|要求)?|优先(?:项|条件)?|附加要求|任职(?:要求|资格|条件)|技能要求|岗位要求|基本要求|必备(?:技能|条件)?|职位要求|工作内容|(?:工作|岗位|职位)职责|职责描述|工作描述|职位描述|福利待遇|任职资格要求|requirements?|qualifications?|nice to have|responsibilities|preferred|must have)\s*[:：]?/i
const preferred = /加分|优先|更佳|最好|额外|preferred|nice to have|bonus|plus\b/i
const required = /必备|必须|至少|要求|熟练|熟悉|需要|精通|掌握|必需|必选|must|requir|qualifications?/i
const optional = /无需|不要求|不需要|无须|不限|非必|无需具备|not required/i
const priority = { 必备: 3, 加分: 2, 提及: 1 }

export function parseJob(text: string) {
  const rows = text.normalize('NFKC').split(/[\n\r;。]+/).map(s => s.trim().replace(/^[•·#*\-【\[]+|\s*[\]】]$/g, '').trim()).filter(Boolean)
  const needs = new Map<string, SkillNeed>()
  const responsibilities: string[] = []
  let context: Requirement = '提及'
  let describing = false
  for (const row of rows) {
    const label = row.match(heading)?.[1]
    if (label) {
      context = preferred.test(label) ? '加分' : required.test(label) ? '必备' : '提及'
      describing = /职责|工作内容|工作描述|职位描述|responsibilities/i.test(label)
    }
    const content = row.replace(heading, '').replace(/^[】\]:\s]+/, '')
    if (!content) continue
    if (describing || /^(?:[\d.、)]+\s*)?(负责|参与|协助|独立完成|维护|配合)/.test(content)) responsibilities.push(content)
    for (const phrase of content.split(/[,，]|(?:但是|其中)/)) {
      if (optional.test(phrase) && !preferred.test(phrase)) continue
      const level: Requirement = preferred.test(phrase) ? '加分'
        : context === '加分' ? '加分' : required.test(phrase) ? '必备' : context
      for (const name of findSkills(phrase)) {
        const previous = needs.get(name)
        if (!previous || priority[level] > priority[previous.level]) needs.set(name, { name, level, source: row })
      }
    }
  }
  const fields = rows.flatMap(s => s.replace(heading, '').split(/[,，]/)).map(p => p.trim())
  const first = (pattern: RegExp) => fields.find(s => pattern.test(s)) || ''
  return {
    skills: [...needs.values()].sort((a,b) => priority[b.level] - priority[a.level]),
    degree: first(/专科|大专|本科|硕士|研究生|博士|学历不限|不限学历|bachelor|master/i),
    experience: first(/(?:[0-9一二三四五六七八九十两]+[+以\-到至~上 ]*)+年(?:以上|以内|及以上)?(?:的)?[^,]{0,16}(?:经验|开发|工作)|经验不限|不限经验|应届|无经验|实习生|years? of experience/i),
    graduation: first(/\d{2,4}\s*[年届级]|应届|毕业时间|在校生|校招/),
    responsibilities,
  }
}

export function skillStats(jobs: Job[]) {
  const stats = new Map<string, { name: string; count: number; required: number; plus: number }>()
  for (const job of jobs) {
    for (const {name, level} of parseJob(job.jd).skills) {
      const item = stats.get(name) || { name, count: 0, required: 0, plus: 0 }
      item.count++
      if (level === '必备') item.required++
      if (level === '加分') item.plus++
      stats.set(name, item)
    }
  }
  return [...stats.values()].sort((a,b) => b.required - a.required || b.count - a.count)
}

export function downloadText(name: string, text: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([text], { type: 'text/markdown;charset=utf-8' }))
  a.download = name.replace(/[\\/:*?"<>|]/g, '_') + '.md'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
