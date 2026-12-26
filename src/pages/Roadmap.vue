<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, BookOpen, BriefcaseBusiness, Check, CheckCircle2, ChevronDown, ChevronRight, Circle, CircleDot, Clock3, FileCode2, GitBranch, Layers3, ListChecks, ListPlus, LoaderCircle, Network, Plus, Search, Sparkles, Target, Trophy, X } from 'lucide-vue-next'
import { useForge } from '../store'
import { useDraftMemory } from '../draft'

const f = useForge(), s = f.s
const chosen = ref<number>(Number(f.param) || f.task.stage || 1)
const query = ref(''), filter = ref('all'), editor = ref(false)
const tree = ref(false)
const loading = ref(false), generating = ref(false), message = ref('')
const customTopic = ref(s.capstone || '')
const labels:Record<string,string> = {ready:'未开始',active:'进行中',defense:'待答辩',revise:'待改进',done:'已完成'}
const icons = [FileCode2,Layers3,GitBranch,Trophy,BriefcaseBusiness]
const status = (t:any):string => s.progress[t.id]?.status || 'ready'
const projectName = (id:string) => s.projects.find((p:any) => p.id === id)?.name || '求职训练'
const demand = computed<string[]>(() => s.jobs.flatMap((j:any) => j.skills || []))
const weak = computed<string[]>(() => {
  const latest = new Map<string,number>()
  for (const row of s.evidence) if (!latest.has(row.skill)) latest.set(row.skill,row.score)
  return [...latest].filter(([,score]) => score < 70).map(([name]) => name)
})
const stages = computed<any[]>(() => s.stages.map((stage:any) => {
  const tasks = f.tasks.filter((t:any) => t.stage === stage.id)
  const done = tasks.filter(t => status(t) === 'done').length
  return {...stage,tasks,done,total:tasks.length,percent:Math.round(done/Math.max(1,tasks.length)*100)}
}))
const stage = computed(() => stages.value.find(x => x.id === chosen.value) || stages.value[0])
const open = computed(() => f.next[0])
const rows = computed<any[]>(() => {
  const needle = query.value.trim().toLowerCase()
  return stage.value.tasks.filter((t:any) =>
    (filter.value==='all' || status(t)===filter.value || (filter.value==='open' && status(t)!=='done')) &&
    [t.id,t.title,t.brief,...t.skills].join(' ').toLowerCase().includes(needle))
})
// Keep the project milestones explicit. Extra tasks are grouped separately.
const paths:Record<number, [number,string][]> = {
  1:[[3,'接手与理解'],[6,'业务与一致性'],[9,'数据与性能'],[12,'交付与答辩']],
  2:[[4,'需求到接口'],[7,'家庭协作与多端'],[10,'多模态录入'],[14,'提醒与 AI 应用'],[16,'发布与复盘']],
  3:[[1,'环境基线'],[2,'阅读与定位'],[3,'修复与回归'],[4,'协作交付']],
  4:[[2,'场景与指标'],[4,'业务与接入'],[7,'并发与可靠性'],[10,'优化与实证'],[12,'交付与答辩']],
  5:[[2,'岗位与简历'],[4,'投递与笔试'],[6,'面试与选择']],
}
const branches = computed(() => {
  const groups = new Map<string,any[]>()
  for (const t of stage.value.tasks) {
    const name = /^[A-E]\d{2}$/.test(t.id) ? paths[stage.value.id]?.find(([limit]) => Number(t.id.slice(1))<=limit)?.[1] : ''
    const group = name || '专项补强'
    if (!groups.has(group)) groups.set(group,[])
    groups.get(group)!.push(t)
  }
  return Array.from(groups, ([name,tasks]) => {
    const nodes = [...new Set<string>(tasks.flatMap(t=>t.skills))].map(skill => {
      const records = s.evidence.filter((e:any) => e.skill===skill && tasks.some(t=>t.id===e.taskId))
      return { skill, state:records[0]?.status || '待评估', count:records.length }
    })
    return {name,tasks,nodes,done:tasks.filter(t=>status(t)==='done').length}
  })
})
function showSkill(value:string) {
  query.value = value
  filter.value = 'all'
  tree.value = false
}
const matchJob = (skill:string,job:string) => skill.toLowerCase().includes(job.toLowerCase()) || job.toLowerCase().includes(skill.toLowerCase())
const reason = computed(() => {
  if (!open.value) return '目前所有任务都已完成，可以为下个目标添加专项训练。'
  const t = open.value
  if (status(t) === 'defense') return '材料已经提交，完成独立答辩后将保留本次能力证据。'
  if (status(t) === 'revise') return '上次验收有待改进项，建议先对照反馈补充材料。'
  if (status(t) === 'active') return '继续上次的进度，核对任务清单和未完成的验收项。'
  const skills = t.skills.filter((k:string) => weak.value.includes(k) || demand.value.some(j => matchJob(k,j)))
  if (skills.length) return '结合待补强项与已收集的岗位要求，优先练习'+skills.join('、')+'。'
  return t.id==='A01' ? '从已有工程开始，理清模块、入口和启动依赖。' : t.brief
})
const directions = computed(() => {
  const jobs = s.jobs.filter((j:any) => !s.profile.city || (j.city || '').includes(s.profile.city))
  return s.capstones.map((entry:any) => {
    const gap = entry.skills.filter((k:string) => !s.evidence.some((e:any) => e.skill===k && e.score>=70))
    const matches = jobs.filter((j:any) => j.skills?.some((k:string) => entry.skills.some((p:string) => matchJob(k,p)))).length
    return {...entry,gap,matches,count:jobs.length}
  }).sort((a:any,b:any) => b.matches-a.matches)
})
const directionMemory = useDraftMemory<{query:string,filter:string}>({
  key: 'roadmap:filters',
  get: () => ({query:query.value, filter:filter.value}),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    query.value = typeof clean.query === 'string' ? clean.query : ''
    filter.value = typeof clean.filter === 'string' && ['all','open',...Object.keys(labels)].includes(clean.filter) ? clean.filter : 'all'
  },
  isEmpty: value => !value.query && value.filter === 'all',
})
directionMemory.load()
const topicMemory = useDraftMemory<string>({
  key: 'roadmap:topic',
  get: () => customTopic.value,
  set: value => { customTopic.value = typeof value === 'string' ? value : (s.capstone || '') },
  isEmpty: value => !value.trim() || value.trim() === (s.capstone || '').trim(),
})
topicMemory.load()
function choose(id:number) {
  chosen.value = id
  query.value = ''
  filter.value = 'all'
}
async function topic(name:string) {
  if (loading.value) return
  loading.value = true
  try {
    await f.save({capstone:name.trim()})
    customTopic.value = s.capstone
    topicMemory.clear()
    f.toast(s.capstone ? '选题已保存，可随时调整' : '已清除选题')
  } catch (e:any) { f.toast(e.message,'error') }
  finally { loading.value = false }
}
function blank() {
  return {stage:stage.value.id, title:'',brief:'',minutes:90,skills:'',lesson:'',steps:'',criteria:'',question:''}
}
const form = ref(blank())
function normalizeTaskForm(value:any, base:any) {
  const clean: any = value && typeof value === 'object' ? value : {}
  const stageId = Number(clean.stage)
  const minutes = Number(clean.minutes)
  return {
    stage: stages.value.some(g => g.id === stageId) ? stageId : base.stage,
    title: typeof clean.title === 'string' ? clean.title : base.title,
    brief: typeof clean.brief === 'string' ? clean.brief : base.brief,
    minutes: Number.isFinite(minutes) ? minutes : base.minutes,
    skills: typeof clean.skills === 'string' ? clean.skills : base.skills,
    lesson: typeof clean.lesson === 'string' ? clean.lesson : base.lesson,
    steps: typeof clean.steps === 'string' ? clean.steps : base.steps,
    criteria: typeof clean.criteria === 'string' ? clean.criteria : base.criteria,
    question: typeof clean.question === 'string' ? clean.question : base.question,
  }
}
const taskMemory = useDraftMemory<any>({
  key: 'roadmap:task-form',
  get: () => form.value,
  set: value => { form.value = normalizeTaskForm(value, form.value) },
  delay: 180,
})
function create() {
  taskMemory.flush()
  const fallback = blank()
  taskMemory.load('roadmap:task-form', () => { form.value = fallback })
  message.value = ''
  editor.value = true
}
function closeEditor() {
  taskMemory.flush()
  editor.value = false
}
function lines(value:string) {
  return value.split(/\n/).map(x => x.trim()).filter(Boolean)
}
function skillsList(value:string) {
  return [...new Set(value.split(/[,，、|\n]/).map(x => x.trim()).filter(Boolean))]
}
async function add() {
  const item = form.value
  const title = item.title.trim(), brief = item.brief.trim(), skills = skillsList(item.skills)
  if (!title || !brief || !skills.length || item.minutes < 10 || item.minutes > 1440) {
    message.value = '请填写标题、业务背景、训练技能和 10–1440 分钟的预计时长。'
    return
  }
  const parent = stages.value.find(x => x.id === item.stage)
  const steps = lines(item.steps), criteria = lines(item.criteria)
  loading.value = true
  try {
    await f.addTask({
      stage:item.stage, project:parent.project, title, brief, minutes:item.minutes, skills,
      ...(item.lesson.trim() ? {lesson:item.lesson.trim()} : {}),
      ...(steps.length ? {steps} : {}), ...(criteria.length ? {criteria} : {}),
      ...(item.question.trim() ? {question:item.question.trim()} : {}),
    })
    taskMemory.clear()
    choose(item.stage)
    tree.value = false
    editor.value = false
    f.toast('已加入'+parent.title+'，可从任务列表开始')
  } catch (e:any) { message.value = e.message }
  finally { loading.value = false }
}
async function generate() {
  const d = form.value
  generating.value = true
  message.value = ''
  try {
    const prompt = [
      '根据以下学习资料，为当前阶段拟定一个可在本地验证的中文专项训练。不要声称已运行任何测试。',
      '只返回一个 JSON 对象，字段为 title、brief、minutes（10 到 240 的整数）、skills（1 至 3 项）、lesson（Markdown 教学，含原理、案例、常见错误）、steps（3 项）、criteria（3 项）、question（答辩追问）。skills、steps、criteria 均为字符串数组。',
      '阶段 '+stages.value.find(x => x.id === d.stage)?.title,
      '职业目标 '+s.profile.goal+' '+s.profile.city, '岗位技能 '+[...new Set(demand.value)].slice(0,24).join('、'),
      '待补强 '+weak.value.join('、'), '项目选题 '+s.capstone,
      '训练偏好 '+[d.title,d.brief,d.skills].filter(Boolean).join('，'),
    ].join('\n')
    const text = await f.ai(prompt,'技术负责人')
    let result:any
    try { result = JSON.parse(text.slice(text.indexOf('{'),text.lastIndexOf('}')+1)) } catch {}
    if (!result || !['title','brief','lesson','question'].every(k => typeof result[k] === 'string' && result[k].trim())
      || !['skills','criteria','steps'].every(k => Array.isArray(result[k]) && result[k].length && result[k].every((s:any) => typeof s === 'string'))) {
      throw new Error('模型未生成完整的训练草稿，请重试或手动填写。')
    }
    form.value = {stage:d.stage,title:result.title.slice(0,100),brief:result.brief,lesson:result.lesson,
      minutes:Math.min(240,Math.max(10,Math.round(Number(result.minutes)||90))),question:result.question,
      skills:result.skills.join('、'),steps:result.steps.join('\n'),criteria:result.criteria.join('\n')}
    message.value = ''
    f.toast('已生成草稿，请核对训练目标与验收条件')
  } catch (e:any) { message.value = e.message }
  finally { generating.value = false }
}
</script>

<template>
  <div class="page roadmap">
    <div class="page-head">
      <div><h1>培训路线</h1><p>三大实战项目 · 开源协作 · 全程求职训练</p></div>
      <button class="btn primary" @click="create"><Plus/>添加任务</button>
    </div>
    <section class="panel recommendation" v-if="open">
      <div class="row purple"><Sparkles/>建议优先完成</div>
      <div class="between">
        <div class="stack">
          <h2><span class="mono">{{ open.id }}</span>{{ open.title }}</h2>
          <p class="muted">{{ reason }}</p>
        </div>
        <button class="btn" @click="f.select(open.id)">{{status(open)==='ready'?'开始任务':'继续任务'}}<ArrowRight/></button>
      </div>
    </section>
    <section v-else class="panel row green"><Trophy/>{{ reason }}</section>
    <div class="layout">
      <aside class="stack">
        <section class="panel stages">
          <div class="between total">
            <h3>全部阶段</h3><span class="mono muted small">{{ f.completed.length }} / {{ f.tasks.length }}</span>
          </div>
          <button v-for="g of stages" :key="g.id" class="stage" :class="{active:g.id===stage.id}" :aria-pressed="g.id===stage.id" @click="choose(g.id)">
            <span class="icon"><component :is="icons[g.id-1]"/></span>
            <span class="info">
              <span class="stage-title">{{g.title}}</span>
              <span class="between muted small">{{g.weeks}}<span class="mono">{{g.done}} / {{g.total}}</span></span>
              <span class="bar"><span :style="{width:g.percent+'%'}"/></span>
            </span>
            <ChevronRight class="muted"/>
          </button>
        </section>
        <section class="panel stack planning">
          <h3 class="row"><Target class="purple"/>调整训练重点</h3>
          <p class="small muted">推荐顺序会参考进行中的任务、验收记录和岗位要求。点开任意任务，都可以调整今天的安排。</p>
          <button class="link" @click="f.go('career')">分析岗位需求<ArrowRight/></button>
          <button class="link" @click="f.ask('请结合已完成的实战证据、薄弱项和目标岗位要求，为我安排一周的训练。给出每天的任务、建议时长和验收标准。','职业导师')">让导师规划本周<ArrowRight/></button>
        </section>
      </aside>
      <section class="panel syllabus">
        <div class="stack summary">
          <div class="row between">
            <div class="row wrap"><span class="tag purple">{{stage.id===5?'同步训练':'阶段 0'+stage.id}}</span><h2>{{stage.title}}</h2></div>
            <span class="muted small row"><Clock3/>{{stage.weeks}}</span>
          </div>
          <p class="muted">{{stage.description}}</p>
          <details class="topic" v-if="stage.id===4">
            <summary class="row between"><span>{{ s.capstone ? '当前选题 · '+s.capstone : '比较五个方向，确定项目选题' }}</span><ChevronDown/></summary>
            <div class="stack options">
              <p class="small muted">按{{s.profile.city || '全部城市'}}岗位的技能匹配数排序。能力缺口按已有验收记录估算，可在完成前两项实战后再做决定。</p>
              <div v-for="opt in directions" :key="opt.name" class="stack option">
                <div class="between wrap"><h3>{{opt.name}}</h3>
                  <button class="btn sm" :disabled="loading || s.capstone===opt.name" @click="topic(opt.name)">
                    <Check v-if="s.capstone===opt.name"/>{{s.capstone===opt.name?'当前选题':'选择'}}
                  </button>
                </div>
                <p>{{opt.brief}}</p>
                <div class="row wrap"><span class="tag blue">{{opt.count?'匹配 '+opt.matches+' / '+opt.count+' 个岗位':'暂无本地岗位样本'}}</span>
                  <span class="muted small">{{ opt.gap.length ? '待验证 · '+opt.gap.join('、') : '相关技能已有验收记录' }}</span></div>
              </div>
              <form class="row wrap" @submit.prevent="topic(customTopic)">
                <input v-model="customTopic" aria-label="自定义选题" maxlength="80" placeholder="填写其他项目方向"/>
                <button class="btn sm" :disabled="!customTopic.trim() || loading">保存选题</button>
                <button type="button" class="btn sm ghost" v-if="s.capstone" :disabled="loading" @click="topic('')">暂不决定</button>
              </form>
            </div>
          </details>
          <div class="switch row">
            <button :aria-pressed="!tree" @click="tree=false"><ListChecks/>任务清单</button>
            <button :aria-pressed="tree" @click="tree=true"><Network/>技能树</button>
          </div>
          <div class="filters row" v-if="!tree">
            <label class="search row"><Search class="muted"/><input aria-label="搜索本阶段的任务" placeholder="搜索任务或技能" v-model="query" type="search"/></label>
            <select aria-label="任务状态" v-model="filter">
              <option value="all">全部状态</option><option value="open">未完成</option>
              <option v-for="(label,key) in labels" :key="key" :value="key">{{label}}</option>
            </select>
          </div>
        </div>
        <div v-if="tree" class="tree">
          <p class="small muted">节点状态来自本组任务的最新验收证据。选择技能可找到对应练习。</p>
          <article v-for="(b,i) in branches" :key="b.name">
            <span class="branch-id mono" :class="{passed:b.done===b.tasks.length}"><Check v-if="b.done===b.tasks.length"/><template v-else>0{{i+1}}</template></span>
            <div class="stack">
              <div class="between"><h3>{{ b.name }}</h3><span class="mono muted small">{{b.done}} / {{b.tasks.length}}</span></div>
              <div class="row wrap">
                <button v-for="node in b.nodes" :key="node.skill" class="node" @click="showSkill(node.skill)">
                  <span>{{node.skill}}</span>
                  <small :class="!node.count ? 'muted' : node.state==='已练习' ? 'amber' : 'green'">{{node.state}}</small>
                </button>
              </div>
              <div class="row wrap">
                <button v-for="t in b.tasks" :key="t.id" class="link mono" :title="t.title" @click="f.go('workbench',t.id)">{{t.id}}<ChevronRight/></button>
              </div>
            </div>
          </article>
        </div>
        <div v-else-if="!rows.length" class="empty stack">
          <p>没有符合条件的任务。</p>
          <div><button class="btn sm" @click="choose(stage.id)">清空筛选</button></div>
        </div>
        <div v-for="t in tree ? [] : rows" :key="t.id" class="task" :class="{today:t.id===s.current}">
          <button class="preview" @click="f.go('workbench',t.id)" :aria-label="'查看 '+t.id+' '+t.title">
            <CheckCircle2 v-if="status(t)==='done'" class="green"/>
            <Circle v-else-if="status(t)==='ready' && t.id!==s.current" class="muted"/>
            <CircleDot v-else class="purple"/>
            <span class="info">
              <span class="row wrap">
                <span class="mono muted">{{ t.id }}</span><strong>{{ t.title }}</strong>
                <span class="tag purple" v-if="t.id===s.current && status(t)!=='done'">今日</span>
                <span class="tag" v-if="status(t)!=='ready'" :class="status(t)==='done'?'green':status(t)==='active'?'blue':'amber'">{{labels[status(t)]}}</span>
              </span>
              <span class="row wrap muted small"><span>{{t.minutes}} 分钟</span><span class="divider"/>{{t.skills.join(' · ')}}</span>
            </span>
          </button>
          <button class="btn sm ghost" v-if="status(t)==='done'" @click="f.go('workbench',t.id)"><BookOpen/>回顾</button>
          <button class="btn sm" v-else :class="t.id===s.current?'primary':'ghost'" @click="f.select(t.id)">{{status(t)==='ready'?'开始':'继续'}}<ArrowRight/></button>
        </div>
        <button class="append" @click="create"><ListPlus/>为本阶段添加任务</button>
      </section>
    </div>

    <div class="overlay" v-if="editor" @keydown.esc="!generating && !loading && closeEditor()">
      <form class="modal stack" role="dialog" aria-modal="true" aria-label="添加训练任务" @submit.prevent="add">
        <div class="between"><h2>添加训练任务</h2><button type="button" class="icon-btn" aria-label="关闭" @click="closeEditor" :disabled="loading || generating"><X/></button></div>
        <fieldset class="stack" :disabled="loading || generating">
          <div class="form-row">
            <label class="field">培训阶段<select v-model.number="form.stage"><option v-for="g of stages" :value="g.id" :key="g.id">{{g.title}} · {{projectName(g.project)}}</option></select></label>
            <label class="field">预计分钟<input type="number" min="10" max="1440" v-model.number="form.minutes" required/></label>
          </div>
          <label class="field">任务名称<input v-model="form.title" required maxlength="100" placeholder="例如：验证交卷接口的并发边界" autofocus/></label>
          <label class="field">训练技能<input v-model="form.skills" required placeholder="多个技能用逗号分隔"/></label>
          <label class="field">业务背景<textarea v-model="form.brief" required rows="3" placeholder="提供用户场景、实际问题与期望结果"/></label>
          <div v-if="s.configured" class="row wrap">
            <button type="button" class="btn sm" @click="generate"><LoaderCircle v-if="generating" class="spin"/><Sparkles v-else/>{{generating?'正在生成…':'用 DeepSeek 生成草稿'}}</button>
            <span class="muted small">会发送目标、技能、选题和上方输入，替换表单内容。</span>
          </div>
          <details :open="!!form.lesson">
            <summary class="purple">教学内容与验收要求（可选）</summary>
            <div class="stack extra">
              <label class="field">教学内容<textarea v-model="form.lesson" rows="4" placeholder="支持 Markdown"/></label>
              <label class="field">任务步骤<textarea v-model="form.steps" rows="3" placeholder="每行一步"/></label>
              <label class="field">验收标准<textarea v-model="form.criteria" rows="3" placeholder="每行一项"/></label>
              <label class="field">答辩追问<input v-model="form.question" placeholder="留空使用默认问题"/></label>
            </div>
          </details>
          <p v-if="message" class="small red">{{message}}</p>
          <div class="row actions"><button type="button" class="btn" @click="closeEditor">取消</button><button class="btn primary"><Plus/>加入培训路线</button></div>
        </fieldset>
      </form>
    </div>
  </div>
</template>

<style scoped>
.roadmap{overflow-wrap:anywhere}
.wrap{flex-wrap:wrap}
.recommendation{display:flex;flex-direction:column;gap:13px;background:linear-gradient(105deg,color-mix(in srgb,var(--accent) 12%,var(--panel)),var(--panel) 85%)}
.recommendation>.row{font-size:13px;font-weight:500}
.recommendation .stack{gap:7px}
.recommendation h2 .mono{font-size:.9em;color:var(--lilac);margin-right:10px}
.recommendation .muted{line-height:1.7}
.layout{display:grid;grid-template-columns:282px minmax(0,1fr);gap:18px;align-items:start}
.stages{padding:12px}
.total{padding:8px 10px 15px}
.stage,.preview{display:flex;align-items:center;gap:13px;text-align:left;min-width:0}
.stage{width:100%;padding:16px 10px;border-radius:11px;border:1px solid transparent}
.stage.active{background:color-mix(in srgb,var(--accent) 9%,var(--panel));border-color:color-mix(in srgb,var(--accent) 27%,var(--line))}
.stage.active .stage-title,.stage.active>svg{color:var(--lilac)}
.stage:not(.active):hover,.append:hover{background:var(--raised)}
.icon{background:var(--raised);color:var(--muted);width:36px;height:36px;display:grid;place-items:center;border-radius:10px}
.active .icon{color:var(--lilac);background:color-mix(in srgb,var(--accent) 16%,var(--panel))}
.info{display:flex;flex-direction:column;gap:6px;flex:1;min-width:0}
.stage-title{font-weight:500}
.bar{background:var(--line);height:4px;display:block;border-radius:5px;overflow:hidden}
.bar span{height:100%;background:var(--green);display:block}
.planning p{line-height:1.75}
.syllabus{padding:0;overflow:hidden}
.summary{padding:23px}
.summary>div>.row.small{flex-shrink:0}
.switch{background:var(--bg);border-radius:9px;padding:4px;align-self:start;gap:4px}
.switch button{display:flex;align-items:center;gap:7px;color:var(--muted);font-size:13px;padding:6px 11px;border-radius:7px}
.switch svg{width:16px;height:16px}
.switch [aria-pressed="true"]{color:var(--lilac);background:var(--raised)}
.tree{padding:0 23px 8px}
.tree>p{margin-bottom:20px}
.tree article{display:grid;grid-template-columns:34px minmax(0,1fr);gap:14px;padding-bottom:25px;position:relative}
.tree article:not(:last-child)::before{content:'';position:absolute;top:30px;bottom:0;left:15px;width:1px;background:var(--line)}
.tree article>.stack{padding-top:5px;gap:12px}
.branch-id{display:grid;place-items:center;border-radius:50%;border:1px solid color-mix(in srgb,var(--accent) 50%,var(--line));width:31px;height:31px;color:var(--lilac);font-size:12px;background:var(--raised)}
.branch-id.passed{color:var(--green);border-color:var(--green)}
.node{display:flex;flex-direction:column;align-items:start;gap:4px;text-align:left;border-radius:9px;border:1px solid var(--line);padding:8px 12px;min-width:90px;background:var(--raised);font-size:13px}
.node:hover{border-color:var(--accent)}
.node small{font-size:11px}
.filters{margin-top:4px}
.search{flex:1;position:relative;min-width:0}
.search svg{position:absolute;left:12px;width:16px;height:16px}
.filters .search input{padding:9px 10px 9px 36px;width:100%;font-size:13px}
.filters select{font-size:13px;padding:9px 12px}
.topic,.option{padding:13px 16px;background:var(--bg);border-radius:10px}
.topic>summary{cursor:pointer;color:var(--lilac)}
.options,.extra{margin-top:14px}
.option{gap:8px;background:var(--panel)}
.options input{flex:1;min-width:160px}
.task{border-top:1px solid var(--line);display:flex;align-items:center;gap:12px;padding:17px 22px}
.task.today{background:color-mix(in srgb,var(--accent) 5%,var(--panel))}
.preview{flex:1}
.preview .row{gap:8px}
.preview:hover strong{color:var(--lilac)}
.preview strong{font-size:15px;font-weight:500}
.preview .mono{font-size:13px}
.divider{height:11px;width:1px;background:var(--line)}
.append{display:flex;gap:10px;align-items:center;justify-content:center;color:var(--lilac);padding:19px;width:100%;border-top:1px dashed var(--line)}
fieldset{padding:0;margin:0;border:0}
.form-row{display:grid;grid-template-columns:minmax(0,1fr) 105px;gap:12px}
summary{cursor:pointer}
.actions{justify-content:flex-end}
.spin{animation:rotate 1.3s linear infinite}
@keyframes rotate{to{transform:rotate(360deg)}}
@media(max-width:1080px){.layout{grid-template-columns:240px minmax(0,1fr)}.stage{gap:8px;padding:12px 7px}.stage>svg{display:none}.task{padding:16px}.summary{padding:18px}}
@media(max-width:900px){.layout{grid-template-columns:1fr}.stages{display:flex;overflow-x:auto;padding:8px;gap:6px}.total,.planning{display:none}.stage{width:auto;flex:0 0 auto;padding:12px}.stage-title{white-space:nowrap}.icon{width:30px;height:30px}.stage .info{min-width:110px}}
@media(max-width:620px){.recommendation>.between{flex-wrap:wrap}.summary .between{flex-wrap:wrap}.preview{gap:8px}.preview>svg{display:none}.task{gap:5px;padding:15px 12px}.task .btn svg{display:none}.summary{padding:14px}.filters select{padding:9px}.filters .search input{padding-left:30px}.search svg{left:8px}.stage .icon{display:none}}
</style>
