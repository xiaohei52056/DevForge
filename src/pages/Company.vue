<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Bell, BellOff, BriefcaseBusiness, CheckCheck, CodeXml, GraduationCap, ListPlus, MailOpen, MessagesSquare, Radio, Send, Server, ShieldCheck, Users, Waypoints, Workflow } from 'lucide-vue-next'
import { uid, useForge } from '../store'
import { useDraftMemory } from '../draft'
import { createIncident, roles, type Incident } from './incidents'
import './career-common.css'

const f = useForge(), s = f.s
const inbox = computed<Incident[]>(() => s.incidents)
const currentId = ref(f.param)
const active = computed(() => inbox.value.find(i => i.id === currentId.value) || inbox.value[0])
const unread = computed(() => inbox.value.filter(i => !i.read).length)
const openCount = computed(() => inbox.value.filter(i => !i.reply).length)
const dept = [Workflow, Waypoints, CodeXml, ShieldCheck, Server, Users, BriefcaseBusiness, GraduationCap]
const roleIcon = (name: string) => dept[roles.findIndex(r => r.name === name)] || Users
const priority = ref('先评估再排期')
const draft = ref('')
const busy = ref(false)
const contextTask = computed(() => f.tasks.find((t: any) => t.id === active.value?.taskId) || f.task)
const pendingOnly = ref(false)
const shown = computed(() => inbox.value.filter(i => !pendingOnly.value || !i.reply))
const advice = computed(() => active.value?.checks || ['标记可启动的前端与后端入口', '记录一条请求涉及的控制器、服务和数据库访问层', '附上可验证的调用路径，不确定处单独标注'])

const replyMemory = useDraftMemory<{priority:string,draft:string}>({
  key: () => 'company:reply:' + (active.value?.id || ''),
  get: () => ({priority:priority.value, draft:draft.value}),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    priority.value = typeof clean.priority === 'string' ? clean.priority : '先评估再排期'
    draft.value = typeof clean.draft === 'string' ? clean.draft : ''
  },
  isEmpty: value => value.priority === '先评估再排期' && !value.draft.trim(),
  delay: 180,
})
watch(() => f.param, id => {
  currentId.value = id
  pendingOnly.value = false
})
watch(() => active.value?.id, () => {
  replyMemory.load('company:reply:' + (active.value?.id || ''), () => {
    draft.value = ''
    priority.value = '先评估再排期'
  })
}, { immediate: true })

async function persist(update: any) {
  busy.value = true
  try { await f.save(update) } finally { busy.value = false }
}
function modify(i: Incident, changes: Partial<Incident>) {
  return persist({ incidents: inbox.value.map(item => item.id === i.id ? { ...item, ...changes } : item) })
}
async function openMessage(i: Incident) {
  currentId.value = i.id
  if (!i.read) await modify(i, { read: true })
}
async function toggle() {
  await persist({ settings: { ...s.settings, events: !s.settings.events } })
}
async function simulate() {
  const event = createIncident(s, f.task, inbox.value.filter(i => i.id !== 'intro').length, uid())
  await persist({ incidents: [event, ...inbox.value] })
  currentId.value = event.id
  pendingOnly.value = false
}
function filterOpen() {
  pendingOnly.value = !pendingOnly.value
  if (pendingOnly.value && active.value?.reply) currentId.value = shown.value[0]?.id || ''
}
function consult(role: string, message?: Incident) {
  f.ask(message
    ? '请以' + role + '身份和我讨论这条模拟工作消息：' + message.title + '。' + message.text +
      (message.reply || draft.value ? '\n请评审我的回复，指出缺少的证据：' + (message.reply || draft.value) : '\n先追问我打算如何回应。')
    : '我目前正在进行「' + (f.task?.title || '工程训练') + '」。请从' + role + '的角度提出一个需要我做决定的问题。', role)
}
async function respond(i: Incident) {
  if (!draft.value.trim()) return
  const parts = []
  if (i.severity === 'P1' && priority.value !== '立即处理') parts.push('高优先级问题需要先明确影响与止损安排，再解释为什么可以延后。')
  if (!/分钟|小时|[0-9点时]:?\d*分|点前|今日|今天|明[日天]|同步|汇报|反馈/.test(draft.value)) parts.push('补充下一次同步的时间和方式。')
  if (!/测试|验证|检查|排查|确认|复现|比较|核对|查看|分析|日志/.test(draft.value)) parts.push('给出一项可执行的排查或验证动作。')
  await modify(i, { read: true, priority: priority.value, reply: draft.value.trim(), review: parts.join('') || '回复包含行动和时间线索，继续对照下方要点自查。' })
  replyMemory.clear()
  if (pendingOnly.value) pendingOnly.value = false
  f.toast('模拟回复已保存', 'success')
}
function eventLesson(i: Incident) {
  const checks = (i.checks?.length ? i.checks : advice.value).map((c, n) => `${n + 1}. ${c}`).join('\n')
  return [
    '### 事件背景', '', i.text, '',
    '### 怎么处理', '',
    '这是一条来自「' + i.role + '」的模拟工作消息。把它当成真实任务：先判断优先级和影响范围，再说明你的排查步骤和需要的证据，最后写清什么时候、用什么方式向对方同步结果。', '',
    '### 动手清单', '', checks, '',
    '### 交付方式', '',
    '按上面的清单实际走一遍后，到「提交验收」写下处理思路与验证证据，再独立完成答辩。',
  ].join('\n')
}
async function assign(i: Incident) {
  if (i.trainingId) return f.go('workbench', i.trainingId)
  busy.value = true
  try {
    const id = await f.addTask({
      title: '事件处置 · ' + i.title, brief: i.text, project: contextTask.value?.project,
      lesson: eventLesson(i), steps: advice.value, criteria: ['说明优先级和影响范围', '提交处理证据与回归验证记录', '说明如何与报告人同步结果'],
      question: '哪些信号能证明问题已解决？如果方案无效，你会如何调整？',
      minutes: 60, skills: ['需求分析', i.category === '沟通' ? '技术表达' : '故障排查'],
      keywords: ['影响','优先','验证','排查','复现','测试','问题','同步','回滚','风险','反馈'],
    })
    await modify(i, { trainingId: id, read: true })
    f.toast('已生成专项训练，点「查看训练」进入今日工作台', 'success')
  } finally { busy.value = false }
}
</script>

<template>
  <section class="page practice company">
    <header class="page-head">
      <div><h1>虚拟公司</h1><p class="muted">研发部 · Java 开发实习生　/　直属上级 · 技术负责人</p></div>
      <div class="row wrap">
        <button class="btn" :aria-pressed="s.settings.events" :disabled="busy" @click="toggle">
          <component :is="s.settings.events ? Bell : BellOff" :size="15"/>突发事件{{ s.settings.events ? '已开启' : '已关闭' }}
        </button>
        <button class="btn primary" :disabled="busy" @click="simulate"><Radio :size="16"/>模拟新事件</button>
      </div>
    </header>
    <div class="split">
      <div class="panel stack">
        <div class="row between wrap">
          <h2>工作消息 <span v-if="unread" class="tag purple">{{ unread }} 未读</span></h2>
          <button class="btn sm" :class="{ghost: !pendingOnly}" :aria-pressed="pendingOnly" @click="filterOpen">{{ pendingOnly ? '全部消息' : '待回复 ' + openCount }}</button>
        </div>
        <div v-if="shown.length" class="limit list-compact">
          <button v-for="i in shown" :key="i.id" class="pick" :class="{chosen: i.id === active?.id}" @click="openMessage(i)">
            <div class="row between"><span class="small muted">{{ i.role }}</span><span class="small muted mono">{{ i.created?.slice(5, 10) }}</span></div>
            <div class="row"><span v-if="!i.read" class="stage-mark"/><b>{{ i.title }}</b></div>
            <div class="row wrap">
              <span class="tag" :class="i.severity === 'P1' ? 'red' : 'blue'">{{ i.category || '入职' }}</span>
              <span class="small" :class="i.reply ? 'highlight' : 'muted'">{{ i.reply ? '已回复' : '待回复' }}</span>
            </div>
          </button>
        </div>
        <p v-else class="small muted">暂无待处理消息。</p>
        <p class="small muted rule">{{ s.settings.events ? '通过首项任务后，每再通过 3 项训练，团队会发来一次突发事件。' : '自动事件已暂停，仍可手动模拟。' }} 这里的回复仅保存在本地。</p>
      </div>
      <article v-if="active && shown.length" class="panel stack">
        <div class="row between wrap">
          <div class="row">
            <span class="led"><component :is="roleIcon(active.role)"/></span>
            <div><h3>{{ active.role }}</h3><span class="small muted">{{active.project || '研发部'}} · {{ active.created?.slice(0,16).replace('T',' ') }}</span></div>
          </div>
          <span class="tag" :class="active.severity === 'P1' ? 'red' : 'amber'">模拟消息 {{ active.severity }}</span>
        </div>
        <h2>{{ active.title }}</h2>
        <p class="multi">{{ active.text }}</p>
        <div class="row wrap">
          <button class="btn sm" @click="consult(active.role, active)"><MessagesSquare :size="14"/>和{{ active.role }}沟通</button>
          <button class="btn sm" :disabled="busy" @click="assign(active)"><ListPlus :size="15"/>{{ active.trainingId ? '查看训练' : '转为专项训练' }}</button>
          <button v-if="!active.read" class="btn sm ghost" :disabled="busy" @click="openMessage(active)"><CheckCheck :size="15"/>标为已读</button>
        </div>
        <p class="small muted flow-note">「和{{ active.role }}沟通」= 请 AI 以该角色和你讨论这条消息；「转为专项训练」= 把它生成一个可验收的任务，进入今日工作台完成「看课 → 提交 → 答辩」。下方只提交回复则仅做沟通复盘，不进入任务流程。</p>
        <div v-if="active.reply" class="rule stack">
          <div class="row between wrap"><h3>我的回复</h3><span class="tag green">{{ active.priority }}</span></div>
          <p class="multi">{{ active.reply }}</p>
          <div class="slab stack">
            <h3>沟通复盘 <span class="small muted">· 本地规则</span></h3>
            <p>{{ active.review }}</p>
            <p v-for="(item, n) in advice" :key="item" class="small muted">{{ n+1 }}. {{ item }}</p>
          </div>
        </div>
        <form v-else class="stack rule" @submit.prevent="respond(active)">
          <div class="row between wrap">
            <h3>如何安排？</h3>
            <select v-model="priority" class="priority" aria-label="处理优先级">
              <option>立即处理</option><option>先评估再排期</option><option>完成当前任务后处理</option><option>升级给负责人</option>
            </select>
          </div>
          <textarea v-model="draft" aria-label="模拟回复" placeholder="向同事说明判断依据、下一步行动和预计反馈时间…" rows="4" maxlength="5000"/>
          <div class="row between wrap">
            <span class="small muted">回复后对照处置要点复盘</span>
            <button class="btn primary" :disabled="busy || !draft.trim()"><Send :size="15"/>提交模拟回复</button>
          </div>
        </form>
      </article>
      <div v-else class="panel stack space">
        <span class="led"><MailOpen/></span><h2>消息已处理完毕</h2>
        <button class="btn" @click="f.go('workbench')">回到今日工作台</button>
      </div>
    </div>
    <section class="panel stack">
      <div class="row between wrap"><h2>团队通讯录</h2><span class="small muted">选择一位同事，带着当前任务发起讨论</span></div>
      <div class="directory">
        <button v-for="(role, n) in roles" :key="role.name" class="pick" @click="consult(role.name)">
          <span class="row"><span class="led"><component :is="dept[n]"/></span><b>{{ role.name }}</b></span>
          <span class="small muted">{{ role.duty }}</span>
        </button>
      </div>
    </section>
  </section>
</template>

<style scoped>
.priority { width: auto }
.flow-note { line-height: 1.7 }
.directory { display: grid; gap: 12px; grid-template-columns: repeat(4,minmax(0,1fr)) }
.directory > :nth-child(3n) .led { color: var(--green) }
.directory > :nth-child(3n + 2) .led { color: var(--blue) }
@media(max-width: 1020px) { .directory { grid-template-columns: repeat(2,minmax(0,1fr)) } }
@media(max-width: 430px) { .directory { grid-template-columns: 1fr } }
</style>
