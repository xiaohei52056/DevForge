<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount, nextTick } from 'vue'
import { ArrowRight, ArrowUpRight, BookOpen, Check, CircleCheck, CircleDot, Clock3, FileCode2, FileText, FolderGit2, History, Info, ListChecks, Maximize2, MessageSquareText, Minimize2, Paperclip, Route, Save, Send, Sparkles, Target, X } from 'lucide-vue-next'
import { api, created, markdown, useForge } from '../store'
import { useDraftMemory } from '../draft'

const f = useForge(), s = f.s
const task = computed(() => f.tasks.find((t:any) => t.id === f.param) || f.task)
const progress = computed(() => s.progress[task.value.id] || {})
const status = computed(() => progress.value.status || 'ready')
const current = computed(() => task.value.id === s.current && status.value !== 'ready')
const project = computed(() => s.projects.find((p:any) => p.id === task.value.project))
const direction = computed(() => task.value.project === 'capstone' && s.capstones.find((x:any) => x.name === s.capstone))
const history = computed(() => s.submissions.filter((r:any) => r.taskId === task.value.id))
const last = computed(() => history.value[0])
const runs = computed(() => s.runs.filter((r:any) => r.project === task.value.project))
const recommended = computed(() => f.next.find((t:any) => t.id !== task.value.id))
const titles:Record<string,string> = { ready:'未开始', active:'进行中', defense:'待答辩', done:'已完成', revise:'待改进' }
const tabs = [
  {name:'任务课堂', icon:BookOpen}, {name:'提交验收',icon:Send},
  {name:'项目答辩',icon:MessageSquareText}, {name:'提交记录',icon:History},
]
const dimensions = ['需求理解','方案设计','编码执行','问题解决','结果验证']
const tab = ref(0), busy = ref(false), reading = ref(false), deep = ref(false)
const deepMemory = useDraftMemory<boolean>({
  key: () => 'workbench:deep:' + task.value.id,
  get: () => deep.value,
  set: value => { deep.value = value === true },
  isEmpty: value => !value,
})
const stepIds = ref<number[]>([])
const form = ref(blank())
const pending = ref<{project:string,path:string,text:string}|null>(null)
const unsaved = ref(false), saved = ref(''), error = ref(''), saving = ref(false)
const stepConfirm = ref(false)
const tabhead = ref<HTMLElement>()
const isCustom = computed(() => /^T[0-9A-F]{6}$/i.test(task.value.id))
const hasLesson = computed(() => {
  const text = (task.value.lesson || '').trim()
  return !!text && text !== f.OLD_DEFAULT_LESSON
})
const analysisLen = computed(() => form.value.analysis.trim().length)
const proofLen = computed(() => form.value.proof.trim().length)
const answerLen = computed(() => form.value.answer.trim().length)
const evidenceOk = computed(() => proofLen.value >= 15 || form.value.files.length > 0 || !!form.value.runId)
const flowHint = computed(() => {
  if (status.value === 'done') return '这项任务已通过验收：复盘卡片已进入技术知识库，能力证据已记入能力档案。'
  if (status.value === 'defense') return '第 3 步 · 项目答辩：回答技术负责人的追问（至少 20 字）。70 分及以上通过，通过后自动生成复习卡片和能力证据。'
  if (status.value === 'revise') return '上次评审有缺项：先对照反馈补充材料，重新提交后再完成答辩。'
  if (tab.value === 1) return '第 2 步 · 提交验收：对照下方验收标准，写下分析与验证证据；提交后进入项目答辩。'
  if (tab.value === 2) return '还没有提交材料。先到「提交验收」提交，再回到这里回答追问。'
  if (tab.value === 3) return '这里保存每一次提交的材料、评分和反馈。'
  return '第 1 步 · 任务课堂：读业务背景和讲义，按右栏「动手清单」实际完成任务，然后点下方「准备提交」。'
})
function tabState(i:number) {
  if (i === tab.value) return 'current'
  if (status.value === 'done') return 'done'
  if (status.value === 'defense' && i < 2) return 'done'
  if (status.value === 'revise' && i < 1) return 'done'
  return ''
}
type ProofFile = {name:string, content:string}
function blank() {
  return {analysis:'', proof:'', ai:[0,0,0,0,0], files:[] as ProofFile[], runId:'', answer:''}
}
const valid = computed(() => form.value.analysis.trim().length >= 30
  && (form.value.proof.trim().length >= 15 || form.value.files.length || form.value.runId))
const bytes = (files:ProofFile[]) => files.reduce((sum,x) => sum + new TextEncoder().encode(x.content).length,0)
const when = (value:string) => value?.replace('T',' ').slice(0,16)
const image = (file:ProofFile) => /^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/.test(file.content)
function switchTab(n:number) {
  tab.value = n
  stepConfirm.value = false
  error.value = ''
  nextTick(() => {
    if ((tabhead.value?.getBoundingClientRect().top ?? 0) < 50)
      tabhead.value?.scrollIntoView({block:'start'})
  })
}
let draftId = ''
function load() {
  draftId = task.value.id
  const draft = progress.value.draft
  const old = status.value === 'revise' ? last.value : null
  const source = draft || old
  form.value = source ? {
    analysis:source.analysis || '', proof:source.proof || '', ai:[...source.ai],
    files:source.files.slice(), runId:source.runId || '', answer:draft?.answer || '',
  } : blank()
  stepIds.value = [...(progress.value.steps || [])]
  tab.value = status.value === 'defense' ? 2 : status.value === 'done' ? 3 : (status.value === 'revise' || draft?.analysis || draft?.proof || draft?.files?.length) ? 1 : 0
  deepMemory.flush()
  deep.value = false
  deepMemory.load()
  saved.value = draft ? '已恢复草稿' : ''
  unsaved.value = false
  error.value = ''
  stepConfirm.value = false
  try {
    const raw = sessionStorage.getItem('devforge:pendingProof')
    pending.value = raw ? JSON.parse(raw) : null
    if (pending.value?.project === task.value.project && !['done','defense'].includes(status.value)) tab.value = 1
  } catch { pending.value = null }
}
let timer:number|undefined, generation = 0
let queue = Promise.resolve()
function change() {
  generation++
  stepConfirm.value = false
  unsaved.value = true
  error.value = ''
  saved.value = ''
  window.clearTimeout(timer)
  timer = window.setTimeout(save, 850)
}
function save() {
  window.clearTimeout(timer)
  if (!unsaved.value) return queue
  // Hash navigation can switch f.param before Vue calls onBeforeUnmount.
  const id = draftId, revision = generation
  const draft = JSON.parse(JSON.stringify(form.value))
  const steps = [...stepIds.value]
  unsaved.value = false
  saving.value = true
  queue = queue.then(async () => {
    const p = s.progress[id] || {status:'active',started:created()}
    if (p.status === 'done') return
    await f.save({progress:{...s.progress,[id]:{...p,steps,draft}}})
    if (task.value.id === id && revision === generation) saved.value = '草稿已保存'
  }).catch((e:Error) => {
    if (task.value.id === id) { unsaved.value = true; error.value = e.message }
    f.toast('草稿保存失败，请重试','error')
  }).finally(() => { saving.value = false })
  return queue
}
watch(() => task.value.id, () => {
  if (unsaved.value) void save()
  load()
}, {immediate:true})
onBeforeUnmount(() => { void save(); f.focus = false })
function appendProof() {
  if (!pending.value) return
  const value = [form.value.proof,pending.value.path,pending.value.text].filter(Boolean).join('\n')
  if (value.length > 100000) { f.toast('内容超出 10 万字，请先缩短片段','error'); return }
  form.value.proof = value
  removePending()
  change()
}
function removePending() {
  pending.value = null
  sessionStorage.removeItem('devforge:pendingProof')
}
function dataURL(file:File):Promise<string> {
  return new Promise((resolve,reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(new Error('图片读取失败'))
    reader.readAsDataURL(file)
  })
}
async function upload(event:Event) {
  const input = event.target as HTMLInputElement, id = task.value.id
  const files = Array.from(input.files || [])
  input.value = ''
  reading.value = true
  try {
    const next = form.value.files.slice()
    if (files.length + next.length > 20) throw new Error('每次最多 20 个附件')
    for (const file of files) {
      if (file.size > 2097152) throw new Error('附件过大，请缩小图片或仅附关键片段')
      const isPicture = /^image\/(png|jpeg|webp)$/.test(file.type)
      if (!isPicture && !/\.(txt|log|json|xml|md|csv|java|sql|py|vue|ts|js|html|css|yaml|yml|diff|patch|kt|properties)$/i.test(file.name))
        throw new Error('请添加文本、代码、日志或 PNG、JPG、WebP 图片')
      const content = isPicture ? await dataURL(file) : await file.text()
      if (!content.trim() || content.includes('\u0000')) throw new Error('附件为空或无法作为文本读取')
      next.push({name:file.name,content})
      if (bytes(next) > 2097152) throw new Error('附件编码后合计最多 2 MB，请减少附件')
    }
    if (id === task.value.id) { form.value.files = next; change() }
  } catch (e:any) { f.toast(e.message,'error') }
  finally { reading.value = false }
}
async function send(defense=false) {
  if (busy.value || reading.value) return
  const id = task.value.id
  if (!defense && stepIds.value.length < task.value.steps.length && !stepConfirm.value) {
    stepConfirm.value = true
    return
  }
  busy.value = true
  error.value = ''
  try {
    await save()
    if (unsaved.value || task.value.id !== id) return
    const {analysis, proof, files, runId, ai, answer} = form.value
    const useAI = deep.value && s.configured
    const result = defense
      ? await api('/api/defend',{id:last.value.id,answer,deep:useAI})
      : await api('/api/submit',{taskId:id,analysis,proof,files,runId,ai,deep:useAI})
    if (!defense) stepIds.value = task.value.steps.map((_:string, i:number) => i)
    await f.refresh()
    if (task.value.id === id) { load(); switchTab(defense ? 3 : 2) }
    f.toast(defense ? (result.status === 'done' ? '答辩通过，已记录能力证据' : '请根据反馈改进') : '材料已提交，请独立完成答辩')
  } catch (e:any) { error.value = e.message; f.toast(e.message,'error') }
  finally { busy.value = false }
}
function guidance() {
  const topic = task.value.project === 'capstone' && s.capstone ? '项目方向是'+s.capstone+'。' : ''
  f.ask('我正在学习「'+task.value.title+'」。'+topic+(stepIds.value.length ? '目前正在做 '+(task.value.steps.find((_:string,i:number) => !stepIds.value.includes(i)) || '验收准备')+'。' : '')+'请先给一个排查方向，再问我一个能验证理解的问题。','技术导师')
}
</script>

<template>
  <div class="page bench">
    <div class="page-head">
      <h1>今日工作台</h1>
      <div class="row wrap">
        <button class="btn ghost" @click="f.go('roadmap')"><Route :size="16"/>切换任务</button>
        <button class="btn" @click="f.focus=!f.focus"><component :is="f.focus ? Minimize2 : Maximize2" :size="16"/>{{ f.focus ? '退出专注' : '专注模式' }}</button>
      </div>
    </div>
    <header class="panel task-head">
      <div class="stack">
        <div class="row wrap">
          <span v-if="isCustom" class="tag purple">专项训练</span><span v-else class="mono code">{{ task.id }}</span><span class="muted">{{ project?.name || '求职训练' }}</span>
          <span v-if="task.project === 'capstone' && s.capstone" class="tag topic">{{ s.capstone }}</span>
          <span class="tag" :class="status==='done'?'green':status==='revise'?'amber':'purple'">{{ titles[status] }}</span>
          <span class="small muted row"><Clock3 :size="14"/>{{ task.minutes }} 分钟</span>
        </div>
        <h2>{{ task.title }}</h2>
        <div class="row wrap"><span v-for="x of task.skills" :key="x" class="tag">{{ x }}</span></div>
      </div>
      <button v-if="status === 'done' && recommended" class="btn primary" @click="f.select(recommended.id)">下一项训练<ArrowRight :size="16"/></button>
      <button v-else-if="status !== 'done' && !current" class="btn primary" @click="f.select(task.id)">{{ status==='ready'?'开始任务':'设为今日任务' }}<ArrowRight :size="16"/></button>
      <button v-else class="btn" @click="guidance"><Sparkles :size="16"/>请教导师</button>
    </header>
    <div class="columns" :class="{focus:f.focus}">
      <section class="panel content">
        <nav class="tabs" ref="tabhead" aria-label="任务流程">
          <button v-for="(t,i) in tabs" :key="t.name" :class="{selected:tab===i}" :aria-pressed="tab===i" @click="switchTab(i)">
            <span class="step-no" :class="tabState(i)" aria-hidden="true"><Check v-if="tabState(i)==='done'" :size="12"/><template v-else>{{ i+1 }}</template></span>
            <component :is="t.icon" :size="16"/>{{ t.name }}<i v-if="i===2 && status==='defense'" />
          </button>
        </nav>
        <p class="flow-hint"><Info :size="14"/><span>{{ flowHint }}</span></p>
        <div v-if="tab===0" class="inside">
          <div class="brief"><h3 class="row"><Target :size="17"/>业务背景</h3><p>{{ task.brief }}</p></div>
          <div v-if="direction" class="brief">
            <h3>{{ direction.name }}</h3>
            <p>{{ direction.practice?.[task.id] || direction.brief }}</p>
          </div>
          <div v-if="task.project==='capstone'" class="row">
            <button class="link" @click="f.go('roadmap','4')">{{s.capstone?'调整项目方向':'查看五个候选方向'}}<ArrowUpRight/></button>
          </div>
          <div class="prose teaching" v-if="hasLesson" v-html="markdown(task.lesson)" />
          <div v-else class="brief plain">
            <h3 class="row"><BookOpen :size="15"/>本任务没有配套讲义</h3>
            <p>{{ isCustom ? '这是从「虚拟公司」工作消息或手动添加生成的专项训练：先读上面的业务背景，再按右侧「动手清单」逐项完成实际工作，然后到「提交验收」提交材料。' : '先读上面的业务背景，再按右侧「动手清单」逐项完成实际工作，然后到「提交验收」提交材料。' }}</p>
          </div>
          <div class="row between wrap">
            <button class="btn" @click="guidance"><Sparkles :size="16"/>申请提示</button>
            <button class="btn primary" @click="switchTab(status==='done'?3:status==='defense'?2:1)">{{status==='done'?'查看记录':status==='defense'?'继续答辩':'准备提交'}}<ArrowRight :size="16"/></button>
          </div>
        </div>
        <div class="inside" v-else-if="(tab===1 && status==='done') || (tab===2 && status!=='defense')">
          <div class="empty stack">
            <CircleCheck :size="28"/>
            <p>{{status==='done'?'这项任务已通过验收。':status==='revise'?'请先按评审反馈补充材料。':'提交材料后，你将在这里收到技术追问。'}}</p>
            <div><button class="btn" @click="switchTab(status==='done'?3:1)">{{status==='done'?'查看答辩记录':'提交验收'}}</button></div>
          </div>
        </div>
        <div v-else-if="tab===1 && status==='defense'" class="inside">
          <h3>材料已提交</h3><p>{{ last.feedback }}</p>
          <div><button class="btn primary" @click="switchTab(2)">继续答辩<ArrowRight :size="16"/></button></div>
        </div>
        <form class="inside" v-else-if="tab===1 || tab===2" @submit.prevent="send(tab===2)">
          <fieldset :disabled="busy" class="stack">
            <template v-if="tab===1">
              <div v-if="status==='revise'" class="brief warning"><h3>上次评审建议</h3><p>{{ last.feedback }}</p></div>
              <div v-if="task.criteria?.length" class="criteria-box">
                <h3><Target :size="15"/>验收标准 · 写材料时逐条对照</h3>
                <ol><li v-for="line in task.criteria" :key="line">{{ line }}</li></ol>
              </div>
              <label class="field"><span class="row between"><span>分析与实现</span><span class="small muted">至少 30 字 · 当前 {{ analysisLen }} 字</span></span>
                <textarea v-model="form.analysis" rows="6" maxlength="30000" placeholder="说明你理解的需求、具体做法、关键取舍和遇到的问题，至少 30 字。" @input="change"/>
              </label>
              <div v-if="pending?.project === task.project" class="row wrap">
                <button type="button" class="btn sm" @click="appendProof"><FileCode2 :size="15"/>附上项目片段</button>
                <span class="small muted">{{ pending?.path }}</span><button type="button" class="icon-btn" aria-label="忽略片段" @click="removePending"><X :size="16"/></button>
              </div>
              <label class="field"><span class="row between"><span>验证证据</span><span class="small muted">至少 15 字或附件 · 当前 {{ proofLen }} 字</span></span>
                <textarea class="mono" v-model="form.proof" rows="5" maxlength="100000" placeholder="粘贴脱敏的代码差异、文件路径、测试输出、观察记录等，至少 15 字。也可提供附件或关联运行记录。" @input="change"/>
              </label>
              <div class="row between wrap">
                <label class="btn sm pick"><Paperclip :size="15"/>添加材料<input type="file" multiple accept=".txt,.log,.json,.xml,.md,.csv,.java,.sql,.py,.vue,.ts,.js,.html,.css,.yaml,.yml,.diff,.patch,.kt,.properties,image/png,image/jpeg,image/webp" @change="upload"/></label>
                <span class="small muted">{{ reading?'读取中…':'代码、日志或截图 · 编码后共 2 MB 以内' }}</span>
              </div>
              <div v-for="(file,i) of form.files" :key="i" class="attachment row">
                <FileText :size="16"/><span>{{ file.name }}</span>
                <button type="button" class="icon-btn" :aria-label="'移除 '+file.name" @click="form.files.splice(i,1);change()"><X :size="15"/></button>
              </div>
              <div v-if="project" class="field">
                <div class="row between wrap">关联工具实测<button type="button" class="btn ghost sm" @click="f.go('projects',project.id)">项目中心<ArrowUpRight :size="14"/></button></div>
                <select v-model="form.runId" aria-label="关联工具实测" @change="change">
                  <option value="">不关联运行记录</option>
                  <option v-for="r of runs" :key="r.id" :value="r.id">{{ when(r.created) }} · {{r.ok?'成功':'失败'}} · {{ r.command }}</option>
                </select>
              </div>
              <h3>AI 协作占比</h3>
              <p class="muted small">按实际情况调整。0% 代表独立完成，100% 代表这部分由 AI 完成。</p>
              <label class="fraction" v-for="(name,i) in dimensions" :key="i">
                <span>{{ name }}</span><input type="range" :aria-label="name+' AI 占比'" min="0" max="100" step="5" v-model.number="form.ai[i]" @input="change"/>
                <output class="mono">{{ form.ai[i] }}%</output>
              </label>
            </template>
            <template v-else>
              <div v-if="last.review" class="brief"><h3>DeepSeek 初审</h3><p>{{ last.review }}</p></div>
              <div class="brief"><h3>技术负责人 · 追问</h3><p>{{ last.question }}</p></div>
              <label class="field">独立答辩
                <textarea v-model="form.answer" rows="8" maxlength="20000" placeholder="结合具体实现解释你的判断依据，至少 20 字。" @input="change"/>
              </label>
              <p class="small" :class="answerLen>=20?'green':'muted'">至少 20 字 · 当前 {{ answerLen }} 字</p>
              <details><summary>回看我的提交</summary><p class="pre">{{last.analysis}}</p><p class="pre">{{last.proof}}</p></details>
            </template>
            <div class="notice">
              <label class="row"><input type="checkbox" v-model="deep" :disabled="!s.configured"/>启用 DeepSeek 评审</label>
              <p class="small muted">{{deep && s.configured ? '本次将发送任务、提交文本、附件文字与运行记录节选，答辩时也会发送回答。请先脱敏，图片仅存本地。' : '本地规则只检查材料完整性和答辩结构，不能判断代码正确性。'}}
                <button v-if="!s.configured" type="button" class="link" @click="f.go('settings')">配置 API</button>
              </p>
            </div>
            <ul v-if="tab===1" class="req-list" aria-label="提交前自查">
              <li :class="{ok: analysisLen>=30}"><component :is="analysisLen>=30?CircleCheck:CircleDot" :size="14"/>分析与实现 ≥ 30 字（{{ analysisLen }}/30 字）</li>
              <li :class="{ok: evidenceOk}"><component :is="evidenceOk?CircleCheck:CircleDot" :size="14"/>验证证据 ≥ 15 字（{{ proofLen }}/15 字），或添加附件 / 关联运行记录</li>
              <li v-if="task.steps?.length && stepIds.length<task.steps.length" class="warn"><Info :size="14"/>动手清单还有 {{ task.steps.length-stepIds.length }} 步未勾选（不影响提交，提交后自动视为完成）</li>
            </ul>
            <p v-if="stepConfirm" class="step-confirm">再点一次「仍要提交」确认：提交后动手清单会自动全部打勾，并进入项目答辩。</p>
            <p class="alert small" v-if="error">{{error}}</p>
            <div class="row between wrap">
              <button type="button" class="btn ghost sm" :disabled="!unsaved || saving" @click="save"><Save :size="15"/>{{ saving?'保存中':unsaved?'保存草稿':saved||'保存草稿' }}</button>
              <button class="btn primary" type="submit" :disabled="reading || (tab===1 ? !valid : answerLen<20)"><Send :size="16"/>{{busy?'评审中…':tab===1?(stepConfirm?'仍要提交':'提交验收'):'提交答辩'}}</button>
            </div>
          </fieldset>
        </form>
        <div class="inside" v-else>
          <div class="empty" v-if="!history.length">尚未提交材料。首份验收报告会保留在这里。</div>
          <div v-for="(item,i) in history" :key="item.id" class="record stack">
            <div class="row between wrap">
              <h3 class="row">第 {{history.length-Number(i)}} 次提交<span class="tag" :class="item.status==='done'?'green':'amber'">{{ titles[item.status] }}</span></h3>
              <span class="mono muted small">{{when(item.created)}}</span>
            </div>
            <div class="brief">
              <h3 v-if="item.graded">{{item.aiGraded?'综合评审':'本地材料检查'}} · {{ item.score }} 分</h3>
              <p>{{ item.feedback }}</p>
            </div>
            <button v-if="i===0 && item.status!=='done'" class="btn" @click="switchTab(item.status==='defense'?2:1)">{{item.status==='defense'?'前往答辩':'修改后重提'}}<ArrowRight :size="16"/></button>
            <details>
              <summary>材料与答辩详情</summary>
              <div class="stack details">
                <h3>分析与实现</h3><p class="pre">{{item.analysis}}</p>
                <h3>验证证据</h3><p class="pre" v-if="item.proof">{{item.proof}}</p>
                <details v-for="file in item.files" :key="file.name"><summary>{{file.name}}</summary>
                  <img v-if="image(file)" :src="file.content" :alt="file.name"/>
                  <pre v-else>{{file.content}}</pre>
                </details>
                <template v-for="r in runs" :key="r.id">
                  <details v-if="r.id===item.runId"><summary>实测 · {{r.command}} · {{r.ok?'成功':'失败'}}</summary><pre>{{r.output}}</pre></details>
                </template>
                <h3>AI 协作占比</h3><div class="row wrap"><span class="tag" v-for="(d,j) of dimensions" :key="d">{{d}} {{item.ai[j]}}%</span></div>
                <template v-if="item.review"><h3>DeepSeek 初审</h3><p class="pre">{{item.review}}</p></template>
                <h3>{{item.question}}</h3><p class="pre">{{item.answer || '尚未回答'}}</p>
              </div>
            </details>
          </div>
        </div>
      </section>
      <aside class="stack">
        <section class="panel stack">
          <div class="row between"><h3 class="row"><ListChecks :size="18"/>动手清单</h3><span class="small muted">已勾 {{ stepIds.length }} / {{ task.steps.length }}</span></div>
          <p class="small muted hint">做完一步勾一步，只用于自己追踪：不影响提交，也不参与评分；答辩通过后会自动全部打勾。</p>
          <label class="step" v-for="(line,i) in task.steps" :key="i" :class="{finished:stepIds.includes(Number(i))}">
            <input type="checkbox" v-model="stepIds" :value="Number(i)" :disabled="status==='done' || busy" @change="change"/><span>{{ line }}</span>
          </label>
          <div v-if="unsaved || saving" class="muted small">{{error || '正在保存…'}}</div>
        </section>
        <section class="panel stack">
          <h3 class="row"><Target :size="17"/>验收标准</h3>
          <p class="small muted hint">提交材料和答辩时逐条对照，不是“已通过”标记。</p>
          <div class="criterion" v-for="(line,i) in task.criteria" :key="line"><span class="crit-no">{{ Number(i)+1 }}</span><span>{{line}}</span></div>
        </section>
        <button class="panel row project-link" v-if="project && !f.focus" @click="f.go('projects',project.id)">
          <FolderGit2 :size="20"/><span><small class="p-kicker">关联项目 · 去项目中心</small><strong>{{ project.name }}</strong><small>{{ project.path ? '查看源码、提交历史与运行记录' : '尚未关联仓库或目录，点这里去设置' }}</small></span><ArrowUpRight :size="16"/>
        </button>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.bench{overflow-wrap:anywhere}
.wrap{flex-wrap:wrap}
.topic,.task-head .tag{white-space:normal}
.task-head{display:flex;align-items:center;justify-content:space-between;gap:22px;background:linear-gradient(110deg,color-mix(in srgb,var(--accent) 8%,var(--panel)),var(--panel) 75%)}
.task-head h2{font-size:22px;line-height:1.45}
.task-head .btn{flex-shrink:0}
.code,.brief h3 svg,.project-link svg:first-child{color:var(--accent)}
.code{font-weight:600}
.columns{display:grid;grid-template-columns:minmax(0,1fr) minmax(290px,29%);align-items:start;gap:18px}
.columns.focus{max-width:1120px;width:100%;margin:auto}
.content{overflow:hidden;padding:0;min-width:0}
.tabs{border-bottom:1px solid var(--line);display:flex;gap:20px;padding:0 22px;overflow-x:auto;scroll-margin-top:80px}
.tabs button,.link{background:none;border:0;cursor:pointer;padding:0;color:var(--muted)}
.tabs button{height:56px;display:flex;align-items:center;white-space:nowrap;gap:7px;border-bottom:2px solid transparent;font-weight:500;font-size:14px}
.tabs button.selected,.tabs button:hover,.link{color:var(--accent)}
.tabs button.selected{border-color:currentColor}
.tabs i{background:var(--amber);width:6px;height:6px;border-radius:50%}
.step-no{display:inline-flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;border:1px solid var(--line);font-size:11px;font-weight:600;color:var(--muted);flex-shrink:0;line-height:1}
.step-no.current{border-color:var(--accent);background:color-mix(in srgb,var(--accent) 18%,transparent);color:var(--lilac)}
.step-no.done{border-color:color-mix(in srgb,var(--green) 55%,transparent);background:color-mix(in srgb,var(--green) 14%,transparent);color:var(--green)}
.flow-hint{margin:0;padding:10px 22px;border-bottom:1px solid var(--line);font-size:12px;line-height:1.7;color:var(--muted);display:flex;align-items:flex-start;gap:8px;background:color-mix(in srgb,var(--accent) 4%,transparent)}
.flow-hint svg{color:var(--lilac);margin-top:3px}
.inside{padding:22px;display:flex;flex-direction:column;gap:20px;min-width:0}
.brief,.notice{background:color-mix(in srgb,var(--blue) 7%,var(--panel));border:1px solid color-mix(in srgb,var(--blue) 15%,var(--line));padding:16px 18px;border-radius:12px}
.brief h3{color:var(--blue);font-size:14px}
.brief p,.pre{white-space:pre-wrap;line-height:1.8}
.brief h3+p,.notice p{margin-top:8px}
.brief.plain{background:var(--raised);border-color:var(--line)}
.brief.plain h3{color:var(--text)}
.warning h3{color:var(--amber)}
.teaching :deep(h3:first-child){margin-top:0}
.teaching :deep(pre){overflow:auto;max-width:100%}
.teaching :deep(code){overflow-wrap:anywhere}
fieldset{border:0;margin:0;padding:0;min-width:0}
textarea{resize:vertical;line-height:1.65}
.field select{width:100%;min-width:0}
.pick{position:relative;cursor:pointer;overflow:hidden}
.pick input{position:absolute;inset:0;opacity:0;cursor:pointer}
.attachment{font-size:13px;background:var(--raised);border-radius:8px;padding:5px 8px}
.attachment span,.project-link span{flex:1}
.fraction{display:grid;grid-template-columns:66px minmax(0,1fr) 48px;gap:10px;align-items:center}
.fraction input{padding:0;min-height:0;height:16px;cursor:pointer;accent-color:var(--accent)}
.fraction output{color:var(--accent);text-align:right}
.notice{background:var(--raised);border-color:var(--line)}
.alert{color:var(--red)}
summary{cursor:pointer;color:var(--blue)}
.details,.record+.record{padding-top:16px}
.record+.record{border-top:1px solid var(--line)}
.record pre{max-height:330px;overflow:auto;padding:12px;background:var(--bg);border-radius:8px;font-size:12px}
.record img{max-width:100%;margin-top:10px}
.criteria-box{background:color-mix(in srgb,var(--blue) 6%,var(--panel));border:1px solid color-mix(in srgb,var(--blue) 15%,var(--line));border-radius:12px;padding:14px 18px}
.criteria-box h3{color:var(--blue);font-size:13px;display:flex;align-items:center;gap:7px}
.criteria-box ol{margin:8px 0 0;padding-left:22px;line-height:1.9;font-size:13px}
.req-list{display:flex;flex-direction:column;gap:6px;font-size:12px;color:var(--muted);list-style:none;padding:0;margin:0}
.req-list li{display:flex;align-items:center;gap:7px;line-height:1.6}
.req-list li.ok{color:var(--green)}
.req-list li.warn{color:var(--amber)}
.step-confirm{font-size:12px;color:var(--amber)}
.step,.criterion{display:flex;align-items:start;gap:10px;line-height:1.7;font-size:14px;font-weight:400}
.step{cursor:pointer}
.step input,.notice input{width:16px;height:16px;flex-shrink:0;accent-color:var(--accent);margin:4px 0 0;cursor:pointer}
.notice input{margin:0}
.step.finished{color:var(--muted);text-decoration:line-through}
.hint{line-height:1.7}
.crit-no{flex:none;width:20px;height:20px;border-radius:50%;border:1px solid var(--line);display:inline-flex;align-items:center;justify-content:center;font-size:11px;font-weight:600;color:var(--muted);margin-top:2px}
.project-link{cursor:pointer;text-align:left;color:var(--text);width:100%}
.project-link:hover{border-color:var(--accent)}
.project-link small{display:block;margin-top:5px;color:var(--muted)}
.project-link .p-kicker{margin:0 0 3px;font-size:11px;color:var(--lilac)}
.project-link strong{font-size:15px}
@media(max-width:1120px){.columns{grid-template-columns:minmax(0,1fr) 274px;gap:14px}.tabs{gap:18px}.tabs button svg{display:none}}
@media(max-width:950px){.columns{grid-template-columns:1fr}.tabs button svg{display:block}}
@media(max-width:640px){.task-head{align-items:start;flex-direction:column;gap:15px}.tabs{gap:14px;padding:0 14px}.tabs button{font-size:13px}.tabs button svg{display:none}.flow-hint{padding:10px 15px}.inside{padding:15px}.brief{padding:14px}.page-head{flex-wrap:wrap;gap:10px}}
</style>
