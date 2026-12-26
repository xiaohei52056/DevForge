<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, BadgeCheck, BookOpen, Bot, BriefcaseBusiness, Check, CodeXml, Download, Gauge, History, ListPlus, MessageSquareText, Network, Play, Search, Send, UserRound, Volume2 } from 'lucide-vue-next'
import { created, uid, useForge } from '../store'
import { useDraftMemory } from '../draft'
import { downloadText, parseJob, type Job } from './jobAnalysis'
import { localReview, modelPrompt, modes, parseAssessment, questionFor, reportText, summarize, type Reply, type Session } from './interviewModel'
import './career-common.css'

const f = useForge(), s = f.s
const icons = [BookOpen, CodeXml, Network, Search, Bot, Gauge, UserRound, BriefcaseBusiness]
const sessions = computed<Session[]>(() => s.interviews)
const jobs = computed<Job[]>(() => s.jobs)
const completed = computed(() => sessions.value.filter(i => !i.question).length)
const chosenJob = ref(jobs.value.find(j => j.id === f.param)?.id || jobs.value[0]?.id || '')
const mode = ref(f.param && chosenJob.value ? 7 : 0)
const entry = ref<Session>()
const resumeId = ref('')
const answering = ref('')
const answerMemory = useDraftMemory<string>({
  key: () => 'interview:answer:' + (entry.value?.id || ''),
  get: () => answering.value,
  set: value => { answering.value = typeof value === 'string' ? value : '' },
  isEmpty: value => !value.trim(),
  delay: 150,
})
const total = ref(3)
const deep = ref(false)
const busy = ref(false)
const failed = ref('')
const historyOpen = ref(false)
const job = computed(() => jobs.value.find(j => j.id === chosenJob.value))
const choices = computed(() => {
  const ids = Array.from(new Set<string>([...f.completed.map((t: any) => t.id), f.task.id, ...s.submissions.map((sub: any) => sub.taskId)]))
  return ids.map(id => f.tasks.find(t => t.id === id)).filter(Boolean)
})
const selectedTask = ref(choices.value[0]?.id || '')
const task = computed(() => f.tasks.find(t => t.id === selectedTask.value) || f.task)
const setupMemory = useDraftMemory<any>({
  key: 'interview:setup',
  get: () => ({mode:mode.value, chosenJob:chosenJob.value, selectedTask:selectedTask.value, total:total.value, deep:deep.value}),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    const m = Number(clean.mode)
    if (Number.isInteger(m) && m >= 0 && m <= 7) mode.value = m
    if (typeof clean.chosenJob === 'string' && jobs.value.some(j => j.id === clean.chosenJob)) chosenJob.value = clean.chosenJob
    if (typeof clean.selectedTask === 'string' && choices.value.some((t:any) => t.id === clean.selectedTask)) selectedTask.value = clean.selectedTask
    const len = Number(clean.total)
    if (len === 3 || len === 5) total.value = len
    if (typeof clean.deep === 'boolean') deep.value = s.configured ? clean.deep : false
  },
  isEmpty: value => value.mode === 0 && value.total === 3 && !value.deep
    && (!jobs.value.length || value.chosenJob === jobs.value[0].id)
    && value.selectedTask === (choices.value[0]?.id || ''),
})
setupMemory.load()
if (f.param && jobs.value.some(j => j.id === f.param)) { mode.value = 7; chosenJob.value = f.param }
const jobSkills = computed(() => parseJob(job.value?.jd || '').skills.map(i => i.name))
const profile = computed(() => s.projects.find((p: any) => p.id === task.value.project)?.name || '当前项目')
const report = computed(() => entry.value ? [true, false].map(ai => ({
  label: ai ? 'DeepSeek 参考评分' : '本地表达线索覆盖率', ai, points: summarize(entry.value!, ai),
})).filter(block => block.points.length) : [])
const weakest = computed(() => {
  const answered = entry.value?.rounds || []
  return answered.map((r,n) => {
    const vals = r.scores.filter(i => i >= 0)
    return { num: n + 1, ...r, avg: vals.length ? vals.reduce((a,b) => a+b,0) / vals.length : 0 }
  }).sort((a,b) => a.avg - b.avg)[0]
})
const role = computed(() => mode.value === 7 && job.value ? job.value.title : s.profile.goal)
const voice = ref<SpeechSynthesisVoice>()
const synth = window.speechSynthesis
const voices = () => { voice.value = synth?.getVoices().find(v => v.localService && /^zh/i.test(v.lang)) }
voices()
synth?.addEventListener('voiceschanged', voices)
onBeforeUnmount(() => { synth?.cancel(); synth?.removeEventListener('voiceschanged', voices) })
function read(text: string) {
  if (!voice.value) return
  synth.cancel()
  const utterance = new SpeechSynthesisUtterance(text)
  utterance.lang = voice.value.lang; utterance.voice = voice.value; utterance.rate = 1
  synth.speak(utterance)
}
watch(() => f.param, (id) => {
  if (jobs.value.some(j => j.id === id)) {
    mode.value = 7; chosenJob.value = id
    entry.value = undefined
  }
})
async function record(updated: Session) {
  await f.save({ interviews: [updated, ...sessions.value.filter(item => item.id !== updated.id)] })
  entry.value = updated
}
async function begin() {
  if (mode.value === 7 && !job.value) return f.go('career')
  const basedOnJob = mode.value === 7 && job.value
  const run: Session = {
    id: uid(), created: created(), mode: mode.value, total: total.value,
    title: modes[mode.value]![0]! + ' · ' + (basedOnJob ? basedOnJob.company : profile.value),
    project: profile.value, taskId: task.value.id, topic: task.value.title, focus: role.value,
    skills: basedOnJob ? jobSkills.value : task.value.skills, jobId: basedOnJob ? basedOnJob.id : '',
    rounds: [], question: '',
  }
  run.question = questionFor(run)
  busy.value = true
  try {
    await record(run)
    historyOpen.value = false
    answerMemory.load('interview:answer:' + run.id, () => { answering.value = '' })
    failed.value = ''
  } finally { busy.value = false }
}
function load(item: Session) {
  entry.value = item; historyOpen.value = false
  answerMemory.load('interview:answer:' + item.id, () => { answering.value = item.draft || '' })
  failed.value = ''
}
async function leave() {
  synth?.cancel()
  const id = entry.value?.id
  if (entry.value?.question && answering.value !== (entry.value.draft || '')) {
    busy.value = true
    try {
      await record({ ...entry.value, draft: answering.value })
      if (id) answerMemory.clear('interview:answer:' + id)
    } finally { busy.value = false }
  } else if (id) answerMemory.clear('interview:answer:' + id)
  entry.value = undefined; answering.value = ''
}
async function respond() {
  if (!entry.value || !answering.value.trim() || busy.value) return
  const item = entry.value
  const answer = answering.value.trim()
  busy.value = true; failed.value = ''
  synth?.cancel()
  try {
    let next = ''
    let result: Reply
    if (deep.value) {
      try {
        const ai = parseAssessment(await f.ai(modelPrompt(item,answer), '面试官'))
        next = ai.next
        result = { question: item.question, answer, scores: ai.scores, feedback: ai.feedback, source: 'DeepSeek' }
      } catch (error) {
        failed.value = (error as Error).message + ' 回答已保留，可重试或关闭 AI 后提交。'
        return
      }
    } else result = localReview(item, answer)
    const updated = { ...item, draft: '', rounds: [...item.rounds, result] }
    updated.question = updated.rounds.length >= item.total ? '' : (next || questionFor(updated))
    await record(updated)
    answering.value = ''
    answerMemory.clear('interview:answer:' + item.id)
  } finally { busy.value = false }
}
async function followup() {
  if (!entry.value || !weakest.value) return
  if (entry.value.followup) return f.go('workbench', entry.value.followup)
  busy.value = true
  try {
    const item = entry.value
    const r = weakest.value
    const followup = await f.addTask({
      title: '面试补强 · ' + item.title, project: 'career', minutes: 45,
      brief: '复盘这道题：' + r.question + '\n原反馈：' + r.feedback,
      skills: ['面试表达', ...item.skills.slice(0,2)],
      keywords: ['结论','原因','场景','案例','证据','验证','面试','项目','反例','问题', ...item.skills],
      steps: ['写出简短结论与适用条件', '补充项目中可以验证的证据', '回答一个反例或追问'],
      criteria: ['解释核心原理及边界条件', '提供可追溯的项目证据', '清晰区分个人贡献和 AI 协作'], question: r.question,
    })
    await record({ ...item, followup })
    f.toast('已加入培训路线', 'success')
  } finally { busy.value = false }
}
async function remove(id: string) {
  busy.value = true
  try {
    await f.save({ interviews: sessions.value.filter(i => i.id !== id) })
    answerMemory.clear('interview:answer:' + id)
    resumeId.value = ''
  } finally { busy.value = false }
}
</script>

<template>
  <section class="page practice interviews">
    <header class="page-head">
      <div><h1>模拟面试</h1><p class="muted">{{ entry ? entry.title : s.profile.goal + ' · 已完成 ' + completed + ' 场' }}</p></div>
      <button v-if="entry" class="btn" :disabled="busy" @click="leave"><ArrowLeft :size="16"/>{{entry.question ? '保存并退出' : '返回面试中心'}}</button>
      <button v-else class="btn" :aria-pressed="historyOpen" @click="historyOpen=!historyOpen"><History :size="16"/>{{historyOpen ? '新建面试' : '面试记录 · ' + sessions.length}}</button>
    </header>

    <section v-if="!entry && historyOpen" class="panel stack">
      <h2>面试记录</h2>
      <div v-if="!sessions.length" class="stack space"><span class="led"><History/></span><h3>还没有面试记录</h3><button class="btn" @click="historyOpen=false">开始一次练习</button></div>
      <div v-for="item in sessions" :key="item.id" class="row between wrap rule">
        <div><h3>{{item.title}}</h3><p class="small muted">{{item.created.slice(0,16).replace('T',' ')}} · {{item.rounds.length}} / {{item.total}} 题 · {{item.focus}}</p></div>
        <div class="row wrap">
          <template v-if="resumeId === item.id">
            <button class="btn sm" @click="resumeId=''">取消</button>
            <button class="btn sm danger" :disabled="busy" @click="remove(item.id)">确认删除记录</button>
          </template>
          <template v-else>
            <button class="btn sm ghost" @click="resumeId=item.id">删除</button>
            <button class="btn" @click="load(item)">{{item.question ? '继续面试' : '查看报告'}}<ArrowRight :size="16"/></button>
          </template>
        </div>
      </div>
    </section>

    <template v-else-if="!entry">
      <div v-if="sessions.some(i=>i.question)" class="panel row between wrap">
        <div class="row"><span class="led"><History/></span><div><h3>继续未完成的练习</h3><span class="small muted">{{sessions.find(i=>i.question)?.title}}</span></div></div>
        <button class="btn" @click="load(sessions.find(i=>i.question)!)">继续面试<ArrowRight :size="15"/></button>
      </div>
      <div class="setup">
        <section class="panel stack">
          <h2>选择面试方向</h2>
          <div class="pair">
            <button v-for="(item,n) in modes" :key="item[0]" class="pick" :class="{chosen: mode === n}" :aria-pressed="mode === n" @click="mode=n">
              <span class="row"><span class="led"><component :is="icons[n]"/></span><b>{{item[0]}}</b><Check v-if="mode===n" class="purple checked" :size="16"/></span>
              <span class="small muted">{{item[1]}}</span>
            </button>
          </div>
        </section>
        <section class="panel stack">
          <h2>本场设置</h2>
          <label class="field" v-if="mode===7 && jobs.length">目标岗位<select v-model="chosenJob"><option v-for="j in jobs" :key="j.id" :value="j.id">{{j.company}} · {{j.title}}</option></select></label>
          <div v-else-if="mode===7" class="slab">先在求职中心添加真实职位描述，再开始指定岗位练习。</div>
          <div v-else><span class="muted small">目标岗位</span><h3>{{role}}</h3></div>
          <label class="field">关联的训练任务
            <select v-model="selectedTask"><option v-for="t in choices" :key="t.id" :value="t.id">{{s.progress[t.id]?.status==='done' ? '已完成' : '练习中'}} · {{ t.title }}</option></select>
          </label>
          <div class="row wrap"><span class="tag blue" v-for="skill in (mode===7 ? jobSkills : task.skills).slice(0,7)" :key="skill">{{skill}}</span></div>
          <label class="field">面试长度<select v-model.number="total"><option :value="3">3 题 · 快速练习</option><option :value="5">5 题 · 完整练习</option></select></label>
          <div class="rule stack">
            <label class="row"><input v-model="deep" type="checkbox" :disabled="!s.configured"/>DeepSeek 逐题点评与追问</label>
            <p v-if="deep" class="small muted">提交时将问题、回答、关联任务、目标职位与技能发送至 DeepSeek，并按设置使用学习上下文。请先移除敏感信息。</p>
            <p v-else class="small muted">本地模式按题库追问，仅检查表达线索，无 API 消耗。<button v-if="!s.configured" class="link" @click="f.go('settings')">配置 DeepSeek</button></p>
          </div>
          <button class="btn primary begin" :disabled="busy" @click="begin"><Play :size="16"/>{{mode===7 && !job ? '前往求职中心' : '开始面试'}}</button>
        </section>
      </div>
    </template>

    <template v-else-if="entry.question">
      <section class="panel stack">
        <div class="row between wrap">
          <div class="row"><span class="led"><UserRound/></span><div><h3>面试官</h3><span class="small muted">{{ entry.focus }}</span></div></div>
          <span class="mono muted">{{entry.rounds.length + 1}} / {{entry.total}}</span>
        </div>
        <div class="skill-meter"><i :style="{width: entry.rounds.length * 100 / entry.total + '%'}"/></div>
        <div class="question"><h2>{{entry.question}}</h2><button v-if="voice" class="icon-btn" title="本机朗读问题" aria-label="朗读问题" @click="read(entry.question)"><Volume2 :size="18"/></button></div>
        <form class="stack" @submit.prevent="respond">
          <textarea v-model="answering" aria-label="面试回答" maxlength="3000" :disabled="busy" rows="7" placeholder="先说结论，再用自己的项目细节、验证方法和取舍支撑回答…" @keydown.ctrl.enter.prevent="respond"/>
          <div class="row between wrap">
            <label class="row"><input type="checkbox" v-model="deep" :disabled="!s.configured || busy"/>DeepSeek 逐题点评与追问</label>
            <button class="btn primary" :disabled="!answering.trim() || busy"><Send :size="16"/>{{busy ? '正在处理…' : entry.rounds.length + 1 === entry.total ? '完成并查看报告' : '提交回答'}}</button>
          </div>
          <p class="small muted">{{deep ? '提交将发送问答、目标职位、技能及任务上下文到 DeepSeek。' : '本地自查不判断技术正误。'}} 完成一题后自动保存，可用 Ctrl + Enter 提交。</p>
          <p v-if="failed" role="alert" class="gold">{{failed}}</p>
        </form>
      </section>
      <section v-if="entry.rounds.length" class="panel stack">
        <h2>已答问题</h2>
        <details v-for="(r,n) in entry.rounds" :key="n" class="rule">
          <summary>{{n+1}}. {{r.question}}</summary>
          <p class="multi">{{r.answer}}</p><div class="slab">{{r.source}} · {{r.feedback}}</div>
        </details>
      </section>
    </template>

    <template v-else>
      <section class="panel stack">
        <div class="row between wrap">
          <h2 class="row"><BadgeCheck class="green"/>面试复盘</h2>
          <div class="row wrap">
            <button class="btn" @click="downloadText(entry.title,reportText(entry))"><Download :size="16"/>导出报告</button>
            <button class="btn primary" :disabled="busy" @click="followup"><ListPlus :size="16"/>{{entry.followup ? '查看补强任务' : '加入补强训练'}}</button>
          </div>
        </div>
        <div class="stack rule" v-for="block in report" :key="block.label">
          <h3>{{block.label}}</h3>
          <div class="breakdown">
            <div v-for="point in block.points" :key="point.name" class="list-compact">
              <span class="small muted">{{point.name}}</span><b class="mono">{{point.score<0 ? '—' : point.score + (block.ai ? '' : '%')}}</b>
              <div class="skill-meter"><i :style="{width: Math.max(0,point.score) + '%'}"/></div>
            </div>
          </div>
          <p class="small muted">{{block.ai ? '模型反馈仅供练习参考，未评估项以横线标记。' : '按主题关键词、个人职责、验证动作、因果结构与承接词计算命中比例，首题不计追问衔接。此指标无法验证技术正误。'}}</p>
        </div>
        <div v-if="weakest" class="slab"><h3>建议再练第 {{weakest.num}} 题</h3><p>{{ weakest.feedback }}</p></div>
      </section>
      <section class="panel stack">
        <h2>逐题复盘</h2>
        <div v-for="(r,n) in entry.rounds" :key="n" class="stack rule">
          <h3>{{n+1}}. {{r.question}}</h3>
          <p class="multi muted">{{r.answer}}</p>
          <div class="slab"><span class="tag purple">{{r.source}}</span> {{r.feedback}}</div>
          <button class="btn sm discuss" @click="f.ask('请复盘这道模拟面试题，给出答题框架并追问。题目：' + r.question + '\n我的回答：' + r.answer, '面试官')"><MessageSquareText :size="15"/>追问面试官</button>
        </div>
      </section>
    </template>
  </section>
</template>

<style scoped>
.setup { display: grid; grid-template-columns: minmax(0,1fr) minmax(296px,35%); gap: 18px; align-items: start }
.begin { min-height: 44px }
.checked { margin-left: auto }
.setup .pick:nth-child(3n + 2) .led { color: var(--blue) }
.setup .pick:nth-child(3n) .led { color: var(--green) }
.question { display: flex; align-items: center; justify-content: space-between; padding: 15px 0; gap: 12px }
.question h2 { line-height: 1.8; font-size: 20px }
.breakdown { display: grid; grid-template-columns: repeat(5,minmax(0,1fr)); gap: 20px }
.breakdown b { font-size: 22px; font-weight: 500 }
.discuss { align-self:flex-start }
@media(max-width: 1040px) { .setup { grid-template-columns: 1fr } }
@media(max-width: 680px) { .breakdown { grid-template-columns: repeat(2,minmax(0,1fr)) } }
</style>
