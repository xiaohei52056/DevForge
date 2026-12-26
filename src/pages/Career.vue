<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRight, BriefcaseBusiness, CalendarDays, Check, CirclePlus, Copy, Download, FileText, ListPlus, Pencil, Plus, Send, Sparkles, Target, Trash2, Trophy, X } from 'lucide-vue-next'
import { created, uid, useForge } from '../store'
import { useDraftMemory } from '../draft'
import { blankJob, downloadText, findSkills, jobStages, localDay, parseJob, skillStats, type Job, type Resume } from './jobAnalysis'
import './career-common.css'

const f = useForge(), s = f.s
const tabs = ['目标岗位', '能力缺口', '简历版本', 'Offer 对比']
const tab = ref(0)
const selected = ref(f.param || '')
const jobs = computed<Job[]>(() => s.jobs)
const resumes = computed<Resume[]>(() => s.resumes)
const offers = computed(() => jobs.value.filter(j => ['Offer', '已入职'].includes(j.status) || j.salary))
const schedules = computed(() => jobs.value.filter(j => j.schedule && !['已放弃', '未通过', '已入职'].includes(j.status)).sort((a,b) => a.schedule.localeCompare(b.schedule)))
const search = ref(''), filterStage = ref('')
const filtered = computed(() => jobs.value.filter(j =>
  (!filterStage.value || j.status === filterStage.value) &&
  [j.title, j.company, j.city, j.jd].join(' ').toLowerCase().includes(search.value.toLowerCase().trim())
))
const job = computed(() => filtered.value.find(j => j.id === selected.value) || filtered.value[0])
const report = computed(() => parseJob(job.value?.jd || ''))
const feedback = ref(''), createTask = ref(true), pickedStatus = ref('')
const city = ref('')
const statistics = computed(() => skillStats(jobs.value.filter(j => !city.value || j.city === city.value)))
const cities = computed(() => Array.from(new Set(jobs.value.map(j => j.city).filter(Boolean))))
const filterMemory = useDraftMemory<{search:string,filterStage:string,city:string}>({
  key: 'career:filters',
  get: () => ({search:search.value, filterStage:filterStage.value, city:city.value}),
  set: value => {
    if (!value || typeof value !== 'object') return
    if (typeof value.search === 'string') search.value = value.search
    if (typeof value.filterStage === 'string' && (!value.filterStage || jobStages.includes(value.filterStage))) filterStage.value = value.filterStage
    if (typeof value.city === 'string') city.value = value.city
  },
  isEmpty: value => !value.search && !value.filterStage && !value.city,
})
filterMemory.load()
if (f.param) { search.value = ''; filterStage.value = '' }
const draft = ref(blankJob())
const preview = computed(() => parseJob(draft.value.jd))
const editing = ref<'job' | 'resume' | 'remove' | ''>('')
const inProgress = ref(false)
const resume = ref<Resume>({ id: '', name: '', text: '', date: '' })
let jobDraftKey = 'career:job:new', resumeDraftKey = 'career:resume:new'
const pickedJobForm = (value:any) => ({
  title: value?.title || '', company: value?.company || '', city: value?.city || '', source: value?.source || '',
  date: value?.date || '', status: value?.status || '收藏', jd: value?.jd || '', resume: value?.resume || '',
  notes: value?.notes || '', salary: value?.salary ?? '', months: value?.months ?? 12, bonus: value?.bonus ?? '',
  offer: value?.offer || '',
})
const pickedResumeForm = (value:any) => ({ name: value?.name || '', text: value?.text || '', date: value?.date || '' })
const jobMemory = useDraftMemory<any>({
  key: () => jobDraftKey,
  get: () => pickedJobForm(draft.value),
  set: value => { if (value && typeof value === 'object') draft.value = {...draft.value, ...pickedJobForm(value)} },
  isEmpty: value => jobDraftKey.endsWith(':new') && !value.title.trim() && !value.company.trim() && !value.jd.trim() && !value.notes.trim() && !value.source.trim(),
  delay: 180,
})
const resumeMemory = useDraftMemory<any>({
  key: () => resumeDraftKey,
  get: () => pickedResumeForm(resume.value),
  set: value => { if (value && typeof value === 'object') resume.value = {...resume.value, ...pickedResumeForm(value)} },
  isEmpty: value => resumeDraftKey.endsWith(':new') && !value.name.trim() && !value.text.trim(),
  delay: 180,
})
const submitted = computed(() => jobs.value.filter(j => j.status !== '收藏' && (j.status !== '已放弃' || j.history?.some(h => !['收藏', '已放弃'].includes(h.status)))))
const schedule = ref(''), event = ref('面试')
const followupMemory = useDraftMemory<any>({
  key: () => 'career:followup:' + (job.value?.id || ''),
  get: () => ({pickedStatus:pickedStatus.value, event:event.value, schedule:schedule.value, feedback:feedback.value, createTask:createTask.value}),
  set: value => {
    const j = job.value
    const clean: any = value && typeof value === 'object' ? value : {}
    pickedStatus.value = typeof clean.pickedStatus === 'string' ? clean.pickedStatus : (j?.status || '收藏')
    event.value = typeof clean.event === 'string' ? clean.event : '面试'
    schedule.value = typeof clean.schedule === 'string' ? clean.schedule : ''
    feedback.value = typeof clean.feedback === 'string' ? clean.feedback : ''
    createTask.value = typeof clean.createTask === 'boolean' ? clean.createTask : true
  },
  isEmpty: value => {
    const j = job.value
    return value.pickedStatus === (j?.status || '收藏') && value.event === '面试' && !value.schedule && !value.feedback.trim() && value.createTask === true
  },
  delay: 180,
})
function loadFollowup(j?: Job) {
  followupMemory.load('career:followup:' + (j?.id || ''), () => {
    pickedStatus.value = j?.status || '收藏'
    schedule.value = j?.schedule || ''
    event.value = j?.event || '面试'
    feedback.value = ''
    createTask.value = true
  })
}
watch(() => job.value?.id, () => loadFollowup(job.value), { immediate: true })
const reviewed = computed(() => {
  const map = new Map<string, { status: string; taskId: string }>()
  for (const e of s.evidence) {
    for (const name of new Set([e.skill, ...findSkills(e.skill)])) {
      const old = map.get(name)
      if (!old || e.status === '实战验证' || old.status !== '实战验证' && e.status === '独立完成') map.set(name, e)
    }
  }
  return map
})
const verified = (name: string) => reviewed.value.get(name)?.status === '实战验证'
const gaps = computed(() => statistics.value.filter(row => !verified(row.name)))
const unverified = computed(() => report.value.skills.filter(row => !verified(row.name)))
const salaryText = (j: Job) => j.salary && j.months ? '¥' + (j.salary * j.months + Number(j.bonus)).toLocaleString('zh-CN') : '待补充'
const existing = (name: string) => f.tasks.find((t: any) => t.title === '岗位补强 · ' + name)
const latestResume = (j: Job) => resumes.value.find(r => r.id === j.resume)
const stageColor = (status: string) => ['Offer', '已入职'].includes(status) ? 'green' : ['面试','笔试'].includes(status) ? 'blue' : 'purple'

watch(() => f.param, (id) => { if (id) pick(id) })

function pick(id: string) {
  selected.value = id
  search.value = ''; filterStage.value = ''; tab.value = 0
}
function closeEditor() {
  jobMemory.flush()
  resumeMemory.flush()
  editing.value = ''
}
function editJob(j?: Job) {
  jobMemory.flush(); resumeMemory.flush()
  jobDraftKey = 'career:job:' + (j?.id || 'new')
  const fallback = { ...blankJob(), ...j, city: j?.city ?? s.profile.city }
  jobMemory.load(jobDraftKey, () => { draft.value = fallback })
  editing.value = 'job'
}
async function persist(data: any) {
  inProgress.value = true
  try { await f.save(data) } finally { inProgress.value = false }
}
async function upsert(j: Job, remark: string) {
  const item: Job = {
    ...j, id: j.id || uid(), created: j.created || created(),
    skills: parseJob(j.jd).skills.map(x => x.name),
    history: [{ date: localDay(), status: j.status, text: remark }, ...(j.history || [])],
  }
  await persist({ jobs: [item, ...jobs.value.filter(other => other.id !== j.id)] })
  pick(item.id)
}
async function saveJob() {
  const j = draft.value
  if (!j.company.trim() || !j.title.trim() || !j.jd.trim()) return f.toast('请填写公司、岗位和职位描述', 'error')
  await upsert(j, j.id ? '更新岗位资料' : '收录岗位')
  jobMemory.clear()
  editing.value = ''
  f.toast('已保存岗位与技能分析', 'success')
}
async function progress(j: Job) {
  const appointment = schedule.value ? event.value + ' ' + schedule.value.replace('T', ' ') : ''
  const text = [pickedStatus.value !== j.status ? '更新投递状态' : '', appointment || (j.schedule ? '清除日程' : ''), feedback.value.trim()].filter(Boolean).join(' · ')
  if (!text) return f.toast('请更新进度或填写复盘', 'info')
  const reflection = feedback.value.trim()
  const skills = findSkills(reflection)
  await upsert({ ...j, status: pickedStatus.value, event: event.value, schedule: schedule.value, feedback: reflection || j.feedback }, text)
  feedback.value = ''
  followupMemory.clear()
  if (reflection && createTask.value) {
    try {
      await practice(skills[0] || unverified.value[0]?.name || '面试表达', reflection)
      f.toast('进度与复盘已保存，补强任务已加入路线', 'success')
    } catch { f.toast('复盘已保存，生成任务失败，请从能力缺口手动添加', 'error') }
  } else f.toast('已记录求职进度', 'success')
}
async function practice(name: string, reflection = '') {
  const prior = existing(name)
  if (prior && !reflection) return f.go('workbench', prior.id)
  const title = reflection ? '面试复盘 · ' + job.value?.company + ' · ' + name : '岗位补强 · ' + name
  const learned = f.tasks.find((t: any) => t.skills?.some((key: string) => findSkills(key).includes(name) || key === name) && t.project !== 'career')
  const project = learned?.project || f.task?.project || 'exam'
  inProgress.value = true
  try {
    await f.addTask({
      title, project, minutes: 90, skills: [name],
      brief: (reflection ? '实际反馈：' + reflection + '\n' : '目标岗位涉及 ' + name + '。') +
        '从' + (learned?.title || '当前项目的一条业务链路') + '出发，准备一个可以演示的 ' + name + ' 案例，说明你做过的取舍。',
      steps: ['梳理业务背景和成功条件', '复现问题并记录对照结果', '整理 90 秒项目回答'],
      criteria: ['提供实现片段或过程记录', '附上可复核的测试步骤和结果', '说明一种替代方案及其代价'],
      question: '如何证明 ' + name + ' 相关改动有效？出现什么情况时需要调整方案？',
    })
    if (!reflection) f.toast('补强任务已加入培训路线', 'success')
  } finally { inProgress.value = false }
}
function newResume(r?: Resume, copy = false) {
  jobMemory.flush(); resumeMemory.flush()
  resumeDraftKey = copy ? 'career:resume:copy:' + (r?.id || 'new') : r ? 'career:resume:' + r.id : 'career:resume:new'
  const fallback = { id: copy ? '' : r?.id || '', name: (r?.name || '') + (copy ? ' · 新版' : ''), date: localDay(), text: r?.text || '' }
  resumeMemory.load(resumeDraftKey, () => { resume.value = fallback })
  editing.value = 'resume'
}
function fromEvidence() {
  const rows = s.evidence.filter((e: any) => ['实战验证', '独立完成'].includes(e.status))
  if (!rows.length) return f.toast('还没有独立完成或实战验证的记录', 'info')
  const lines = rows.map((e: any) => '- ' + (f.tasks.find((t: any) => t.id === e.taskId)?.title || e.taskId) + ' · ' + e.skill + '（' + e.status + '）')
  resume.value.text += '\n\n## 项目经历 · 待整理\n' + [...new Set(lines)].join('\n')
}
async function saveResume() {
  if (!resume.value.name.trim() || !resume.value.text.trim()) return f.toast('请填写简历版本和内容', 'error')
  const r = { ...resume.value, id: resume.value.id || uid() }
  await persist({ resumes: [r, ...resumes.value.filter(item => item.id !== r.id)] })
  resumeMemory.clear()
  editing.value = ''
  f.toast('简历已保存至本地', 'success')
}
const removeTarget = ref<Job | Resume>()
function confirmRemove(item: Job | Resume) {
  jobMemory.flush(); resumeMemory.flush()
  removeTarget.value = item; editing.value = 'remove'
}
async function remove(item: Job | Resume) {
  if ('company' in item) {
    await persist({ jobs: jobs.value.filter(j => j.id !== item.id) })
    if (!cities.value.includes(city.value)) city.value = ''
    jobMemory.clear('career:job:' + item.id)
    followupMemory.clear('career:followup:' + item.id)
  } else {
    await persist({ resumes: resumes.value.filter(r => r.id !== item.id), jobs: jobs.value.map(j => j.resume === item.id ? { ...j, resume: '' } : j) })
    resumeMemory.clear('career:resume:' + item.id)
    resumeMemory.clear('career:resume:copy:' + item.id)
  }
  editing.value = ''
}
</script>

<template>
  <section class="page practice career">
    <header class="page-head">
      <div><h1>求职中心</h1><p class="muted">{{ s.profile.goal }} · {{ s.profile.city || '城市不限' }}</p></div>
      <div class="row wrap"><button class="btn" @click="f.go('interview')"><Send :size="15"/>模拟面试</button>
        <button class="btn primary" @click="editJob()"><Plus :size="16"/>添加岗位</button>
      </div>
    </header>
    <section class="panel measure-list">
      <div><span class="row muted small"><BriefcaseBusiness :size="16"/>收录岗位</span><b>{{jobs.length}}</b></div>
      <div><span class="row muted small"><Send :size="16"/>累计投递</span><b>{{submitted.length}}</b></div>
      <div><span class="row muted small"><CalendarDays :size="16"/>待跟进日程</span><b>{{schedules.length}}</b></div>
      <div><span class="row muted small"><Trophy :size="16"/>收到 Offer</span><b class="highlight">{{offers.length}}</b></div>
    </section>
    <div class="subnav"><button v-for="(t,n) in tabs" :key="t" :aria-pressed="tab === n" @click="tab=n">{{t}}</button></div>

    <template v-if="tab === 0 && jobs.length">
      <details v-if="schedules.length" class="panel">
        <summary><b>求职日程</b>　<span class="small muted">{{schedules[0]?.schedule.replace('T',' ')}} · {{ schedules[0]?.company }} · {{ schedules[0]?.event }}</span></summary>
        <div class="list-compact">
          <button v-for="j in schedules" :key="j.id" class="pick" @click="pick(j.id)">
            <div class="row between wrap"><b>{{ j.company }} · {{ j.title }}</b><span :class="new Date(j.schedule).getTime() < Date.now() ? 'gold' : 'muted'">{{j.event}} · {{j.schedule.replace('T',' ')}}</span></div>
          </button>
        </div>
      </details>
      <div class="split">
        <aside class="panel stack">
          <input v-model="search" type="search" placeholder="搜索公司、岗位、技能" aria-label="搜索岗位"/>
          <select v-model="filterStage" aria-label="按求职进度筛选"><option value="">全部进度 · {{ jobs.length }}</option><option v-for="status in jobStages" :key="status">{{status}}</option></select>
          <div class="limit list-compact">
            <button v-for="j in filtered" :key="j.id" class="pick" :class="{chosen: j.id === job?.id}" @click="selected = j.id">
              <div class="row between"><b>{{j.title}}</b><span class="tag" :class="stageColor(j.status)">{{ j.status }}</span></div>
              <span>{{j.company}} · {{j.city || '城市不限'}}</span>
              <span class="small muted">{{j.source || '自录'}} · {{j.date}}</span>
            </button>
          </div>
        </aside>
        <section v-if="job" class="panel stack">
          <div class="row between wrap">
            <div><h2>{{job.title}}</h2><p class="muted">{{job.company}} · {{job.city || '城市不限'}}</p></div>
            <div class="row wrap">
              <button class="btn" @click="editJob(job)"><Pencil :size="15"/>编辑</button>
              <button class="btn primary" @click="f.go('interview',job.id)"><Target :size="15"/>岗位面试</button>
              <button class="icon-btn" aria-label="删除岗位" title="删除岗位" @click="confirmRemove(job)"><Trash2 :size="16"/></button>
            </div>
          </div>
          <div class="row wrap"><span class="tag">{{report.degree || '未识别学历要求'}}</span><span class="tag">{{report.experience || '未识别经验要求'}}</span>
            <span v-if="report.graduation && report.graduation !== report.experience" class="tag">{{report.graduation}}</span>
            <span v-if="latestResume(job)" class="tag blue">{{latestResume(job)?.name}}</span>
          </div>
          <details class="slab"><summary>岗位描述与备注 · {{job.source || '自录'}} · {{job.date}}</summary>
            <p v-if="report.responsibilities.length" class="muted">职责摘要 · {{ report.responsibilities.join('。') }}</p>
            <p class="multi">{{job.jd}}</p><p v-if="job.notes" class="multi muted">{{job.notes}}</p>
          </details>
          <div class="row between wrap"><h3>技能对照</h3><span class="small muted">实战验证 {{report.skills.length - unverified.length}} / {{report.skills.length}}</span></div>
          <div v-if="report.skills.length" class="list-compact">
            <div v-for="item in report.skills" :key="item.name" class="row between wrap need">
              <div class="row"><span class="tag" :class="item.level === '必备' ? 'purple' : item.level === '加分' ? 'blue' : ''" :title="item.source">{{item.level}}</span>{{item.name}}</div>
              <div class="row">
                <span class="small" :class="verified(item.name) ? 'highlight' : 'muted'">{{reviewed.get(item.name)?.status || '待评估'}}</span>
                <button v-if="!verified(item.name)" class="btn sm" :disabled="inProgress" @click="practice(item.name)"><ListPlus :size="14"/>{{existing(item.name) ? '查看训练' : '加入训练'}}</button>
                <button v-else class="btn sm ghost" @click="f.go('workbench', reviewed.get(item.name)?.taskId)">查看证据</button>
              </div>
            </div>
          </div>
          <p class="small muted">基于本地词表匹配 JD 与训练证据，未识别的要求请核对原文。提及技能不代表已通过验证。</p>
          <form class="stack rule" @submit.prevent="progress(job)">
            <h3>跟进与复盘</h3>
            <div class="line-input">
              <label class="field">投递状态<select v-model="pickedStatus"><option v-for="item in jobStages" :key="item">{{item}}</option></select></label>
              <label class="field">日程类型<select v-model="event"><option>笔试</option><option>面试</option><option>跟进</option><option>回复 Offer</option></select></label>
              <label class="field">下次安排<input v-model="schedule" type="datetime-local"/></label>
            </div>
            <p v-if="pickedStatus === 'Offer'" class="small muted">在「编辑」中可录入薪资、福利和入职条件。</p>
            <textarea v-model="feedback" rows="3" maxlength="2400" aria-label="复盘记录" placeholder="记录笔试题、实际面试反馈或下一步安排…"/>
            <div class="row between wrap">
              <label class="row small muted"><input type="checkbox" v-model="createTask"/>根据新复盘生成补强任务</label>
              <button class="btn primary" :disabled="inProgress"><Check :size="15"/>记录进度</button>
            </div>
          </form>
          <div class="list-compact rule">
            <h3>投递记录</h3>
            <div v-for="(log,i) in job.history" :key="i" class="row wrap small"><span class="muted mono">{{log.date}}</span><span class="tag">{{log.status}}</span><span class="multi">{{log.text}}</span></div>
          </div>
        </section>
        <div v-else class="panel space stack"><span class="led"><Target/></span>没有匹配的岗位<button class="btn" @click="pick('')">清除筛选</button></div>
      </div>
    </template>
    <section v-else-if="tab === 1 && jobs.length" class="panel stack">
      <div class="row between wrap">
        <div><h2>岗位技能分布</h2><p class="small muted">同一份 JD 中每项技能只统计一次，按必备岗位数优先排列。</p></div>
        <select class="cities" v-model="city" aria-label="目标城市"><option value="">所有城市</option><option v-for="c in cities" :key="c">{{ c }}</option></select>
      </div>
      <p v-if="gaps.length" class="slab">下周优先验证　<b>{{ gaps.slice(0,3).map(g => g.name).join(' · ') }}</b></p>
      <div v-for="row in statistics" :key="row.name" class="match rule">
        <div class="list-compact">
          <div class="row between wrap"><b>{{row.name}}</b><span class="small muted">{{row.count}} 个岗位 · 必备 {{row.required}} · 加分 {{row.plus}}</span></div>
          <div class="skill-meter"><i :style="{ width: row.count * 100 / jobs.filter(j => !city || j.city === city).length + '%' }"/></div>
        </div>
        <div class="row between wrap">
          <span class="small" :class="verified(row.name) ? 'highlight' : 'muted'">{{reviewed.get(row.name)?.status || '待评估'}}</span>
          <button v-if="!verified(row.name)" :disabled="inProgress" class="btn sm" @click="practice(row.name)"><ListPlus :size="14"/>{{existing(row.name) ? '查看训练' : '加入训练'}}</button>
          <button v-else class="btn sm" @click="f.go('workbench', reviewed.get(row.name)?.taskId)">查看证据</button>
        </div>
      </div>
      <p v-if="!statistics.length" class="muted">未从岗位原文识别出词表内的技能。</p>
    </section>
    <section v-else-if="tab === 2" class="panel stack">
      <div class="row between wrap"><h2>简历版本</h2><button class="btn primary" @click="newResume()"><Plus :size="16"/>新建版本</button></div>
      <div v-if="!resumes.length" class="stack space">
        <span class="led"><FileText/></span><h3>为不同岗位准备不同的简历</h3><p class="muted">新建简历时可引入项目训练证据，逐条核实后再用于投递。在岗位资料里选择对应的版本。</p>
      </div>
      <div v-for="r in resumes" :key="r.id" class="rule stack">
        <div class="row between wrap"><div><h3>{{r.name}}</h3><p class="small muted">{{r.date}} · 已关联 {{jobs.filter(j => j.resume === r.id).length}} 个岗位</p></div>
          <div class="row wrap">
            <button class="btn sm" @click="newResume(r)"><Pencil :size="14"/>编辑</button>
            <button class="btn sm" @click="newResume(r,true)"><Copy :size="14"/>另存为</button>
            <button class="btn sm" @click="downloadText(r.name,r.text)"><Download :size="14"/>导出</button>
            <button class="icon-btn" title="删除简历" aria-label="删除简历" @click="confirmRemove(r)"><Trash2 :size="15"/></button>
          </div>
        </div>
        <details><summary class="small muted">查看内容</summary><p class="multi">{{r.text}}</p></details>
      </div>
    </section>
    <section v-else-if="tab === 3" class="panel stack">
      <h2>Offer 对比</h2>
      <div v-if="!offers.length" class="stack space"><span class="led"><Trophy/></span><h3>还没有录入 Offer</h3><p class="muted">收到录用通知后，在岗位资料中将状态设为 Offer，填写薪资结构与入职条件。</p><button class="btn" @click="tab=0">管理岗位 <ArrowRight :size="14"/></button></div>
      <div v-else class="pair">
        <div v-for="j in offers" :key="j.id" class="slab stack">
          <div class="row between wrap"><h3>{{j.company}}</h3><span class="tag green">{{ j.status }}</span></div><p>{{j.title}} · {{j.city || '未填城市'}}</p>
          <h2 class="mono">{{salaryText(j)}}</h2>
          <p class="small muted">约定税前年薪（元） · 月薪 {{j.salary || '—'}} × {{j.months || '—'}} ＋ 奖金 {{j.bonus || 0}}</p>
          <p class="multi">{{j.offer || '未填入职条件'}}</p>
          <button class="btn sm" @click="editJob(j)">更新详情</button>
        </div>
      </div>
    </section>
    <div v-else class="panel stack space">
      <span class="led"><BriefcaseBusiness/></span>
      <h2>从一个目标岗位开始</h2>
      <p class="muted">粘贴真实职位描述，提取必备技能和加分项。结合你的项目证据找出差距，再安排针对性训练。</p>
      <button class="btn" @click="editJob()"><CirclePlus :size="16"/>录入第一份 JD</button>
    </div>

    <div v-if="editing" class="overlay" @keydown.esc="closeEditor">
      <form v-if="editing === 'job'" class="modal stack" role="dialog" aria-modal="true" aria-label="岗位资料" @submit.prevent="saveJob">
        <div class="row between"><h2>{{draft.id ? '编辑岗位' : '添加岗位'}}</h2><button type="button" class="icon-btn" aria-label="关闭" @click="closeEditor"><X :size="18"/></button></div>
        <div class="pair">
          <label class="field">岗位名称<input required v-model.trim="draft.title" maxlength="90" placeholder="Java 后端工程师"/></label>
          <label class="field">公司<input required v-model.trim="draft.company" maxlength="90" placeholder="公司全称或简称"/></label>
          <label class="field">工作城市<input v-model.trim="draft.city" placeholder="不限" maxlength="50"/></label>
          <label class="field">岗位来源<input v-model.trim="draft.source" placeholder="招聘平台或原始链接" maxlength="500"/></label>
          <label class="field">采集日期<input required type="date" v-model="draft.date" :max="localDay()"/></label>
          <label class="field">状态<select v-model="draft.status"><option v-for="item in jobStages" :key="item">{{item}}</option></select></label>
        </div>
        <label class="field">职位描述（JD）<textarea required v-model="draft.jd" rows="5" maxlength="30000" placeholder="粘贴岗位职责、任职要求、加分项…"/></label>
        <div class="row wrap" v-if="draft.jd"><span class="small muted">本地识别 {{preview.skills.length}} 项</span><span v-for="item in preview.skills" :key="item.name" class="tag" :class="item.level === '必备' ? 'purple' : ''">{{item.name}} · {{item.level}}</span></div>
        <div class="pair">
          <label class="field">关联简历<select v-model="draft.resume"><option value="">未关联</option><option v-for="r in resumes" :key="r.id" :value="r.id">{{r.name}}</option></select></label>
          <label class="field">备注<input v-model.trim="draft.notes" maxlength="1500"/></label>
        </div>
        <template v-if="['Offer','已入职'].includes(draft.status) || draft.salary">
          <div class="line-input rule">
            <label class="field">税前月薪（元）<input v-model.number="draft.salary" type="number" min="1" max="9999999"/></label>
            <label class="field">发薪月数<input v-model.number="draft.months" type="number" min="1" step="0.5" max="50"/></label>
            <label class="field">另计奖金（元）<input v-model.number="draft.bonus" type="number" min="0" max="99999999"/></label>
          </div>
          <label class="field">入职条件与考虑因素<textarea v-model="draft.offer" rows="2" maxlength="2000" placeholder="福利、通勤、团队、截止时间…"/></label>
        </template>
        <div class="row between"><button type="button" class="btn ghost" @click="closeEditor">取消</button><button class="btn primary" :disabled="inProgress">保存并分析</button></div>
      </form>
      <form v-else-if="editing === 'resume'" class="modal stack" role="dialog" aria-modal="true" aria-label="简历版本" @submit.prevent="saveResume">
        <div class="row between"><h2>{{resume.id ? '编辑简历' : '新建简历版本'}}</h2><button type="button" class="icon-btn" aria-label="关闭" @click="closeEditor"><X :size="18"/></button></div>
        <label class="field">版本名称<input v-model.trim="resume.name" required maxlength="100" placeholder="Java 校招 · 第一版"/></label>
        <label class="field">简历正文<textarea v-model="resume.text" required rows="13" maxlength="50000" placeholder="在此粘贴或编辑 Markdown 简历…"/></label>
        <div class="row between wrap"><button type="button" class="btn" @click="fromEvidence"><Sparkles :size="15"/>引入训练证据</button>
          <button class="btn primary" :disabled="inProgress">保存版本</button></div>
      </form>
      <div v-else-if="removeTarget" class="modal stack" role="alertdialog" aria-modal="true">
        <h2>确认删除{{ 'company' in removeTarget ? '岗位及其投递记录' : '简历并解除岗位关联' }}？</h2>
        <p>{{'company' in removeTarget ? removeTarget.company + ' · ' + removeTarget.title : removeTarget.name}}　此操作无法撤销。</p>
        <div class="row between"><button class="btn" @click="closeEditor">取消</button><button class="btn danger" :disabled="inProgress" @click="remove(removeTarget)">确认删除</button></div>
      </div>
    </div>
  </section>
</template>
<style scoped>
.match { display:grid; grid-template-columns: minmax(0,1fr) 205px; gap: 26px }
.cities { width: auto }
.need { min-height: 32px }
.practice input[type=checkbox] { width: auto }
@media(max-width: 620px) { .match { grid-template-columns: 1fr; gap: 10px } }
</style>
