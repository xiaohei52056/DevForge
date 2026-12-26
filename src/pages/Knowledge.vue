<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ArrowRight, BookMarked, BookOpen, Brain, CalendarCheck, Check, Download, Eye, NotebookPen, Pencil, Plus, Search, Sparkles, Trash2, X } from 'lucide-vue-next'
import { created, duration, markdown, plusDays, today, uid, useForge } from '../store'
import { useDraftMemory } from '../draft'
import { downloadText } from './jobAnalysis'
import './career-common.css'

interface Note {
  id: string; title: string; text: string; category: string; created: string
  due: string; interval: number; reviews?: { date: string; label: string; interval: number }[]
}
const f = useForge(), s = f.s
const tabs = ['知识卡片', '复习队列', '学习报告']
const categories = ['Java 开发', 'Spring Boot', 'MySQL', 'Redis', 'Vue', 'Linux', 'Docker', 'AI 应用', '项目经验', '故障案例', '面试问题', '个人易错点', '学习报告']
const notes = computed<Note[]>(() => s.notes)
const labels = computed(() => [...new Set(notes.value.map(n => n.category))])
const allCategories = computed(() => [...new Set([...categories,...labels.value])])
const selected = ref(''), tab = ref(0), search = ref(''), filter = ref('')
const filterMemory = useDraftMemory<{search:string,filter:string}>({
  key: 'knowledge:filters',
  get: () => ({search:search.value, filter:filter.value}),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    search.value = typeof clean.search === 'string' ? clean.search : ''
    filter.value = typeof clean.filter === 'string' && allCategories.value.includes(clean.filter) ? clean.filter : ''
  },
  isEmpty: value => !value.search && !value.filter,
})
const found = computed(() => notes.value.filter(n =>
  (!filter.value || n.category === filter.value) && [n.title, n.text, n.category].join(' ').toLowerCase().includes(search.value.toLowerCase().trim())
))
const active = computed(() => found.value.find(n => n.id === selected.value) || found.value[0])
const queue = computed<Note[]>(() => f.due)
const due = computed(() => queue.value.find(n => n.id === selected.value) || queue.value[0])
const reveal = ref(false)
const upcoming = computed(() => notes.value.filter(n => n.due && n.due > f.stamp).sort((a,b) => a.due.localeCompare(b.due)))
const editing = ref<Note>()
const preview = ref(false), busy = ref(false), deleting = ref(false)
let noteDraftKey = 'knowledge:note:new'
let lastNoteDraft = { title: '', category: '', due: '', text: '' }
const noteFields = (note?: Note) => ({
  title: note?.title || '', category: note?.category || '', due: note?.due || '', text: note?.text || '',
})
const noteMemory = useDraftMemory<{title:string,category:string,due:string,text:string}>({
  key: () => noteDraftKey,
  get: () => {
    if (editing.value) lastNoteDraft = noteFields(editing.value)
    return lastNoteDraft
  },
  set: value => {
    if (!editing.value) return
    const clean: any = value && typeof value === 'object' ? value : {}
    editing.value = {
      ...editing.value,
      title: typeof clean.title === 'string' ? clean.title : editing.value.title,
      category: typeof clean.category === 'string' ? clean.category : editing.value.category,
      due: typeof clean.due === 'string' ? clean.due : editing.value.due,
      text: typeof clean.text === 'string' ? clean.text : editing.value.text,
    }
  },
  isEmpty: value => !value.title.trim() && !value.text.trim() && !value.due && (!value.category.trim() || value.category === '项目经验'),
  delay: 180,
})
const period = ref(7), until = ref(f.stamp)
const reportMemory = useDraftMemory<{period:number,until:string}>({
  key: 'knowledge:report',
  get: () => ({period:period.value, until:until.value}),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    const p = Number(clean.period)
    if ([1,7,30].includes(p)) period.value = p
    if (typeof clean.until === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(clean.until) && clean.until <= f.stamp) until.value = clean.until
  },
  isEmpty: value => value.period === 7 && value.until === f.stamp,
})
reportMemory.load()
const from = computed(() => {
  const day = new Date((until.value || f.stamp) + 'T12:00')
  day.setDate(day.getDate() - period.value + 1)
  return today(day)
})
const inRange = (value?: string) => !!value && value.slice(0,10) >= from.value && value.slice(0,10) <= (until.value || f.stamp)
const report = computed(() => {
  const seconds = Object.entries(s.time as Record<string, number>).filter(([d]) => inRange(d)).reduce((sum,[,sec]) => sum + sec, 0)
  const attempts = s.submissions.filter((sub: any) => inRange(sub.created))
  const graded = s.submissions.filter((sub: any) => inRange(sub.graded))
  const passed = graded.filter((sub: any) => sub.status === 'done')
  const revisions = graded.filter((sub: any) => sub.status === 'revise')
  const evidence = s.evidence.filter((e: any) => inRange(e.created))
  const skills = [...new Set(evidence.map((e: any) => e.skill))]
  const reviews = notes.value.flatMap(n => n.reviews || []).filter(r => inRange(r.date))
  const sessions = s.interviews.filter((item: any) => inRange(item.created) && !item.question)
  const newNotes = notes.value.filter(n => inRange(n.created))
  const runs = s.runs.filter((r: any) => inRange(r.created))
  const count = new Set(passed.map((item:any) => item.taskId)).size
  const taskName = (id: string) => f.tasks.find(t => t.id === id)?.title || id
  const title = (period.value === 1 ? '每日学习总结' : period.value === 7 ? '每周技术报告' : '月度能力分析') + ' · ' + (until.value || f.stamp)
  const lines = [
    '统计区间　' + from.value + ' 至 ' + (until.value || f.stamp),
    '## 学习投入',
    '活跃时长 ' + duration(seconds) + '，提交 ' + attempts.length + ' 次，通过 ' + count + ' 项任务，收到 ' + revisions.length + ' 次修改意见。',
    '新增知识卡片 ' + newNotes.length + ' 张，完成复习 ' + reviews.length + ' 次。期间开始且已结束的模拟面试共 ' + sessions.length + ' 场。',
    '## 任务与验证',
    graded.length ? graded.map((sub:any) => '- ' + sub.graded.slice(0,10) + ' · ' + taskName(sub.taskId) + ' · ' + (sub.status === 'done' ? '通过' : '待改进') + ' · ' + (sub.aiGraded ? 'AI 辅助验收' : '本地规则检查')).join('\n') : '本时段没有完成答辩的任务。',
    '本机工具执行 ' + runs.length + ' 次，成功 ' + runs.filter((r:any) => r.ok).length + ' 次。仅统计项目中心的执行记录。',
    '## 能力证据',
    skills.length ? skills.map(key => {
      const history = evidence.filter((e:any) => e.skill === key).sort((a:any,b:any) => a.created.localeCompare(b.created))
      return '- ' + key + ' · ' + history.map((e:any) => e.status).join(' → ')
    }).join('\n') : '还没有可用于评估的训练证据。',
    '## 下一步',
    revisions.length ? '复查本期退回记录，核对后续是否已解决：' + [...new Set(revisions.map((r:any) => taskName(r.taskId)))].join('、') + '。' : '',
    '当前待复习 ' + queue.value.length + ' 张卡片。' + (f.next[0] ? '优先训练「' + f.next[0].title + '」。' : '主线已完成，可根据目标岗位补充训练。'),
  ]
  return { title, seconds, attempts: attempts.length, count, reviews: reviews.length, text: lines.filter(Boolean).join('\n\n') }
})
const aiAdvice = ref('')
const fullReport = computed(() => report.value.text + (aiAdvice.value ? '\n\n## AI 导师建议\n\n' + aiAdvice.value : ''))
const dueChoices = computed(() => {
  const interval = Math.max(due.value?.interval || 1, 1)
  return [
    { label: '忘记了', days: 1 },
    { label: '有点模糊', days: Math.max(2, Math.ceil(interval / 2)) },
    { label: '可以讲清', days: Math.min(90, Math.max(3, Math.round(interval * 2.5))) },
  ]
})
watch([period, until], () => { aiAdvice.value = '' })
watch(() => due.value?.id, () => { reveal.value = false })
watch(() => f.param, id => {
  tab.value = id === 'report' ? 2 : id === 'review' ? 1 : 0
  selected.value = id; search.value = ''; filter.value = ''; reveal.value = false
}, { immediate: true })
filterMemory.load()
if (f.param) { search.value = ''; filter.value = '' }

function edit(n?: Note, keyOverride?: string) {
  noteMemory.flush()
  noteDraftKey = keyOverride || (n ? 'knowledge:note:' + n.id : 'knowledge:note:new')
  const fallback: Note = n ? { ...n } : { id: '', title: '', text: '', category: filter.value || '项目经验', created: created(), interval: 1, due: plusDays(1) }
  noteMemory.load(noteDraftKey, () => { editing.value = fallback })
  preview.value = false
}
function closeEditor() {
  noteMemory.flush()
  editing.value = undefined
}
function saveReport() {
  edit(undefined, 'knowledge:note:report')
  Object.assign(editing.value!, { title: report.value.title, text: fullReport.value, category: '学习报告', due: '' })
}
async function persist(items: Note[]) {
  busy.value = true
  try { await f.save({ notes: items }) } finally { busy.value = false }
}
async function saveNote(n: Note) {
  if (!n.title.trim() || !n.category.trim() || !n.text.trim()) return f.toast('请补全标题、分类和正文', 'error')
  const copy = { ...n, id: n.id || uid(), category: n.category.trim(), title: n.title.trim() }
  await persist([copy, ...notes.value.filter(item => item.id !== n.id)])
  noteMemory.clear()
  selected.value = copy.id; search.value = ''; filter.value = ''
  editing.value = undefined; tab.value = 0
  f.toast('已保存知识卡片', 'success')
}
async function remove(n: Note) {
  await persist(notes.value.filter(i => i.id !== n.id))
  noteMemory.clear('knowledge:note:' + n.id)
  deleting.value = false
}
function review(n: Note) {
  selected.value = n.id
  tab.value = 1
  reveal.value = false
}
async function grade(n: Note, label: string, interval: number) {
  const updated = { ...n, interval, due: plusDays(interval), reviews: [...(n.reviews || []), { date: f.stamp, label, interval }] }
  await persist(notes.value.map(item => item.id === n.id ? updated : item))
  reveal.value = false
  f.toast('已安排 ' + updated.due + ' 复习', 'success')
}
function toMarkdown(n: Note) { return '# ' + n.title + '\n\n' + n.category + ' · ' + n.created.slice(0,10) + '\n\n' + n.text }
function handbook() {
  const list = tab.value === 0 ? found.value : notes.value
  downloadText('DevForge · ' + (filter.value && tab.value === 0 ? filter.value : '个人技术手册'), [...list].sort((a,b) => a.category.localeCompare(b.category)).map(toMarkdown).join('\n\n---\n\n'))
}
async function consult() {
  busy.value = true
  try {
    aiAdvice.value = await f.ai('请根据本地统计总结学习进展与风险，并安排三项具体练习。仅依据报告事实，严格区分材料检查和实际运行。\n' + report.value.text.slice(0,6000), '职业导师')
  } finally { busy.value = false }
}
</script>
<template>
  <section class="page practice library">
    <header class="page-head">
      <div><h1>技术知识库</h1><p>沉淀答辩复盘、故障案例和个人笔记</p></div>
      <div class="row wrap">
        <button class="btn" :disabled="tab===0 ? !found.length : !notes.length" @click="handbook"><Download/>{{tab===0 && (search || filter) ? '导出筛选结果' : '导出技术手册'}}</button>
        <button class="btn primary" @click="edit()"><Plus/>新建卡片</button>
      </div>
    </header>
    <div class="subnav">
      <button v-for="(name,n) in tabs" :key="name" :aria-pressed="n===tab" @click="f.go('knowledge',['','review','report'][n]);tab=n;reveal=false">
        {{name}} <span v-if="n!==2" class="mono">{{n===0?notes.length:queue.length}}</span>
      </button>
    </div>
    <div v-if="tab===0 && notes.length" class="split">
      <aside class="panel stack">
        <input type="search" v-model="search" placeholder="搜索标题、分类、正文" aria-label="搜索知识卡片"/>
        <select v-model="filter" aria-label="筛选分类"><option value="">全部分类</option><option v-for="label in labels" :key="label">{{label}}</option></select>
        <div class="list-compact limit">
          <button v-for="n in found" :key="n.id" class="pick" :class="{chosen:n.id===active?.id}" @click="selected=n.id">
            <span class="row between wrap small"><span class="purple">{{n.category}}</span><span v-if="n.due && n.due<=f.stamp" class="tag amber">待复习</span></span>
            <b>{{n.title}}</b><span class="mono muted small">{{n.created.slice(0,10)}}</span>
          </button>
        </div>
      </aside>
      <article v-if="active" class="panel stack">
        <div class="row between wrap">
          <div class="row wrap"><span class="tag purple">{{active.category}}</span><span class="small muted">{{active.created.slice(0,10)}}</span></div>
          <div class="row wrap">
            <button class="btn sm" @click="edit(active)"><Pencil/>编辑</button>
            <button class="icon-btn" title="导出 Markdown" aria-label="导出卡片" @click="downloadText(active.title,toMarkdown(active))"><Download/></button>
            <button class="icon-btn" title="删除卡片" aria-label="删除卡片" @click="deleting=true"><Trash2/></button>
          </div>
        </div>
        <h2>{{active.title}}</h2>
        <div class="slab row between wrap">
          <span class="small row"><CalendarCheck class="purple"/>{{active.due ? '复习日期 · ' + active.due : '未安排复习'}}　已复习 {{active.reviews?.length || 0}} 次</span>
          <button v-if="active.due && active.due<=f.stamp" class="btn primary sm" @click="review(active)">开始复习<ArrowRight/></button>
          <button v-else class="btn sm" @click="persist(notes.map(n=>n.id===active?.id?{...n,due:f.stamp}:n))" :disabled="busy">加入今日复习</button>
        </div>
        <div class="prose" v-html="markdown(active.text)"></div>
        <div class="rule row wrap between">
          <button class="btn" @click="f.ask('请根据这张笔记先向我提一道应用题。\n' + toMarkdown(active), '技术导师')"><Brain/>请导师出题</button>
          <span class="muted small">{{ active.text.length }} 字符</span>
        </div>
        <details v-if="active.reviews?.length">
          <summary class="muted small">复习记录</summary>
          <p v-for="(r,i) in active.reviews" :key="i" class="small muted">{{r.date}} · {{r.label}} · 间隔 {{r.interval}} 天</p>
        </details>
      </article>
      <div v-else class="panel space stack"><span class="led"><Search/></span><h3>没有匹配的卡片</h3><button class="btn" @click="search='';filter=''">清除筛选</button></div>
    </div>
    <div v-else-if="tab===0" class="panel space stack">
      <span class="led"><BookMarked/></span><h2>留下第一张知识卡片</h2>
      <p class="muted">每次完成任务答辩后，这里会自动保存你的分析、证据与评审意见。也可以自己记下今天遇到的问题。</p>
      <div class="row wrap"><button class="btn" @click="edit()"><NotebookPen/>手动记录</button><button class="btn" @click="f.go('workbench')">进入工作台<ArrowRight/></button></div>
    </div>

    <template v-if="tab===1">
      <div v-if="due" class="panel stack">
        <div class="row between wrap"><span class="tag purple">{{due.category}}</span><span class="small muted">今天还需复习 {{queue.length}} 张</span></div>
        <h2>{{due.title}}</h2>
        <div v-if="!reveal" class="slab stack space">
          <span class="led"><Brain/></span><h3>先试着独立复述</h3><p class="muted">当时遇到了什么问题？你如何定位原因、选择方案，最后又是怎样验证的？</p>
          <button class="btn primary" @click="reveal=true"><Eye/>查看笔记并自评</button>
        </div>
        <template v-else>
          <div class="prose" v-html="markdown(due.text)"/>
          <div class="rule stack">
            <h3>这次能回忆起多少？</h3>
            <div class="row wrap"><button v-for="(choice,index) in dueChoices" :key="choice.label" class="btn" :class="{primary:index===2}" :disabled="busy" @click="grade(due,choice.label,choice.days)">{{choice.label}} · {{choice.days}} 天后</button></div>
            <p class="small muted">自评只调整下次复习日期，不会修改项目验收结果。</p>
          </div>
        </template>
      </div>
      <div v-else class="panel stack space">
        <span class="led"><CalendarCheck/></span><h2>今天没有待复习的卡片</h2>
        <p class="muted">{{upcoming[0] ? '下次复习 · ' + upcoming[0].due + '　' + upcoming[0].title : '保存卡片时设置复习日期，即可加入队列。'}}</p>
        <button class="btn" @click="tab=0">查看知识卡片</button>
      </div>
      <div class="panel stack" v-if="queue.length>1">
        <h3>待复习队列</h3>
        <button v-for="n in queue" :key="n.id" class="pick" :class="{chosen:n.id===due?.id}" @click="review(n)">
          <div class="row between wrap"><b>{{n.title}}</b><span class="small muted">{{n.due}}</span></div>
        </button>
      </div>
    </template>
    <template v-if="tab===2">
      <div class="panel line-input">
        <label class="field">报告周期<select v-model.number="period" :disabled="busy"><option :value="1">日报 · 1 天</option><option :value="7">周报 · 7 天</option><option :value="30">月报 · 30 天</option></select></label>
        <label class="field">截止日期<input v-model="until" type="date" :max="f.stamp" :disabled="busy" @change="until = until && until <= f.stamp ? until : f.stamp"/></label>
        <button class="btn" @click="saveReport"><BookOpen/>存为卡片</button>
        <button class="btn primary" @click="downloadText(report.title,'# ' + report.title + '\n\n' + fullReport)"><Download/>导出报告</button>
      </div>
      <section class="panel measure-list">
        <div><span class="small muted">学习时长</span><b>{{duration(report.seconds)}}</b></div>
        <div><span class="small muted">任务提交</span><b>{{report.attempts}}</b></div>
        <div><span class="small muted">通过任务</span><b class="green">{{report.count}}</b></div>
        <div><span class="small muted">复习次数</span><b>{{report.reviews}}</b></div>
      </section>
      <article class="panel stack">
        <h2>{{report.title}}</h2>
        <div class="prose" v-html="markdown(fullReport)"/>
        <div class="rule row between wrap">
          <p class="small muted">{{s.configured ? '生成建议会将统计摘要和任务名称提交至 DeepSeek。' : '本地报告根据实际记录生成，配置 DeepSeek 后可补充导师建议。'}}</p>
          <button class="btn" :disabled="busy" @click="s.configured ? consult() : f.go('settings','api')"><Sparkles/>{{s.configured ? busy ? '正在生成…' : '生成导师建议' : '配置 DeepSeek'}}</button>
        </div>
      </article>
    </template>
    <div class="overlay" v-if="editing" @keydown.esc="closeEditor">
      <form class="modal stack" role="dialog" aria-modal="true" aria-label="知识卡片" @submit.prevent="saveNote(editing)">
        <div class="row between"><h2>{{editing.id ? '编辑卡片' : '新建卡片'}}</h2><button class="icon-btn" type="button" aria-label="关闭" @click="closeEditor"><X/></button></div>
        <label class="field">标题<input v-model="editing.title" required maxlength="200" placeholder="例如，事务没有回滚的原因"/></label>
        <div class="pair">
          <label class="field">分类<input v-model="editing.category" required maxlength="80" list="note-categories" placeholder="输入或选择分类"/></label>
          <datalist id="note-categories"><option v-for="c in allCategories" :key="c" :value="c"/></datalist>
          <label class="field">下次复习（可留空）<input type="date" v-model="editing.due"/></label>
        </div>
        <div class="row between">
          <b>Markdown 正文</b>
          <button class="btn sm" type="button" @click="preview=!preview">{{preview ? '继续编辑' : '预览'}}</button>
        </div>
        <textarea v-if="!preview" v-model="editing.text" required rows="11" maxlength="90000" aria-label="笔记正文" placeholder="问题、关键代码、根因、修复步骤和验证结果…"/>
        <div v-else class="slab prose" v-html="markdown(editing.text || '还没有正文。')"/>
        <div class="row between"><button class="btn ghost" type="button" @click="closeEditor">取消</button><button class="btn primary" :disabled="busy"><Check/>保存卡片</button></div>
      </form>
    </div>
    <div class="overlay" v-if="deleting && active" @keydown.esc="deleting=false">
      <div class="modal stack" role="alertdialog" aria-modal="true"><h2>删除「{{active.title}}」？</h2><p>这张卡片及复习记录将被移除，任务提交和答辩记录会保留。</p>
        <div class="row between"><button class="btn" @click="deleting=false">取消</button><button class="btn danger" :disabled="busy" @click="remove(active)">确认删除</button></div>
      </div>
    </div>
  </section>
</template>
<style scoped>
.library .prose { line-height: 1.9; overflow-x:auto }
.library .measure-list b { font-size: clamp(19px,2vw,25px) }
</style>
