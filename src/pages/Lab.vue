<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ArrowRight, Bot, Bug, Check, CircleCheckBig, CircleX, History, Play, RotateCcw, Save, Search, ShieldCheck, Terminal } from 'lucide-vue-next'
import { api, useForge } from '../store'
import { useDraftMemory } from '../draft'

type Experiment = { id:string; title:string; domain:string; level:number; issue:string; source:string; options:string[] }
type Result = { ok:boolean; explanation:string; checks:{label:string; ok:boolean; actual:string; expected:string}[] }
const f = useForge(), s = f.s
const cases = ref<Experiment[]>([])
const query = ref(''), level = ref(0), loadError = ref('')
const current = computed(() => cases.value.find(c => c.id===f.param) || cases.value[0])
const index = computed(() => cases.value.findIndex(c => c.id===current.value?.id))
const results = computed<any[]>(() => s.evidence.filter((v:any) => v.taskId===current.value?.id))
const previous = computed(() => results.value[0])
const completed = computed(() => new Set<string>(s.evidence.filter((v:any) => v.taskId?.startsWith('BUG-')).map((v:any) => v.taskId)))
const visible = computed(() => cases.value.filter(c => (!level.value || level.value===c.level)
  && [c.id, c.title,c.domain].join(' ').toLowerCase().includes(query.value.toLowerCase().trim())))
const labels = ['全部难度','入门','进阶','挑战','高阶']
const filterMemory = useDraftMemory<{query:string,level:number}>({
  key: 'lab:filters',
  get: () => ({query:query.value, level:level.value}),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    query.value = typeof clean.query === 'string' ? clean.query : ''
    const n = Number(clean.level)
    level.value = Number.isInteger(n) && n >= 0 && n < labels.length ? n : 0
  },
  isEmpty: value => !value.query && value.level === 0,
})
filterMemory.load()
const initial = ref<Result>(), regression = ref<Result>(), chosen = ref(0)
const reasoning = ref(''), cause = ref(''), summary = ref(''), busy = ref(false)
const draftMemory = useDraftMemory<{choice:number,reasoning:string,cause:string,summary:string}>({
  key: () => 'lab:draft:' + (current.value?.id || ''),
  get: () => ({choice:chosen.value, reasoning:reasoning.value, cause:cause.value, summary:summary.value}),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    chosen.value = Number.isInteger(Number(clean.choice)) ? Number(clean.choice) : 0
    reasoning.value = typeof clean.reasoning === 'string' ? clean.reasoning : ''
    cause.value = typeof clean.cause === 'string' ? clean.cause : ''
    summary.value = typeof clean.summary === 'string' ? clean.summary : ''
  },
  isEmpty: value => !value.choice && !value.reasoning.trim() && !value.cause.trim() && !value.summary.trim(),
  delay: 150,
})
const showHistory = ref(false)

async function fetchData() {
  try {
    loadError.value = ''
    cases.value = await api('/api/projects/labs')
  } catch (e:any) { loadError.value = e.message }
}
function reset(restore=false) {
  initial.value = regression.value = undefined
  if (!restore) {
    draftMemory.clear()
    reasoning.value = ''
    cause.value = ''
    summary.value = ''
    chosen.value = 0
    showHistory.value = false
    return
  }
  const key = current.value?.id || ''
  draftMemory.flush()
  const serverDraft = s.labs[key]
  const restoredLocal = draftMemory.load('lab:draft:' + key, () => {
    reasoning.value = serverDraft?.reasoning || ''
    cause.value = serverDraft?.cause || ''
    summary.value = serverDraft?.summary || ''
    chosen.value = serverDraft?.choice ?? 0
    showHistory.value = !!(previous.value && !serverDraft)
  })
  if (restoredLocal) showHistory.value = false
}
function clearCurrentDraft() {
  const key = current.value?.id
  reset(false)
  if (!key || !s.labs[key]) return
  const labs = {...s.labs}
  delete labs[key]
  void f.save({labs}).catch(() => {})
}
onMounted(fetchData)
watch(current, () => reset(true))
function values() { return { choice:chosen.value, reasoning:reasoning.value, cause:cause.value, summary:summary.value } }
async function execute(action:'initial'|'fix'|'draft'|'submit') {
  if (busy.value || !current.value) return
  const key = current.value.id
  const url = '/api/projects/labs/' + (index.value + 1)
  busy.value = true
  try {
    if (action==='draft') {
      draftMemory.flush()
      await f.save({labs:{...s.labs,[key]:values()}})
      f.toast('已保存排查草稿，继续时请重新验证', 'success')
    } else if (action==='submit') {
      const response = await api(url+'/report', values())
      await f.refresh()
      if (key===current.value?.id) {
        draftMemory.clear('lab:draft:'+key)
        reset(true)
      }
      f.toast('已写入练习证据 · 本地评分 ' + response.score, 'success')
    } else {
      const result = await api(url+'/run', {choice:action==='fix'?chosen.value:0})
      if (key!==current.value?.id) return
      if (action==='fix') regression.value = result
      else { initial.value = result; regression.value = undefined }
    }
  } catch (e:any) { f.toast(e.message,'error') }
  finally { busy.value = false }
}
const outputs = computed(() => [
  {name:'原始行为',value:initial.value}, {name:'回归结果',value:regression.value}
].filter(r => r.value))
function consult() {
  const c = current.value
  if (!c) return
  const evidence = outputs.value.map(r=>r.name + '\n' + r.value?.checks.map(item=>item.label + ' 实际 ' + item.actual + '，期望 ' + item.expected).join('\n')).join('\n')
  f.ask(['请针对这次故障实验给我排查提示。先指出下一步应验证的假设，不要直接给答案。', c.title, c.issue, c.source, evidence, reasoning.value, cause.value].join('\n'), '运维工程师')
}
</script>

<template>
  <div class="page lab">
    <div class="page-head">
      <div><h1>故障实验室</h1><p>在本地复现问题、选择修复方案，再用回归结果解释根因。</p></div>
      <div class="row counter"><ShieldCheck class="green"/><span class="small muted">已完成</span><strong class="mono">{{completed.size}} / {{cases.length}}</strong></div>
    </div>
    <div v-if="loadError" class="panel row between"><p class="red">{{loadError}}</p><button class="btn" @click="fetchData">重试</button></div>
    <div class="grid" v-else-if="current">
      <aside class="panel cases">
        <div class="row filters">
          <div class="search">
            <Search class="muted"/><input aria-label="搜索故障" placeholder="搜索故障" v-model="query"/>
          </div>
          <select aria-label="难度" v-model="level"><option v-for="(text,i) in labels" :key="i" :value="i">{{text}}</option></select>
        </div>
        <div class="scroll">
          <button v-for="c in visible" :key="c.id" :disabled="busy" :class="['case',{active:current.id===c.id}]" @click="f.go('lab',c.id)">
            <div class="row between small">
              <span class="row muted mono">{{c.id}}<Check v-if="completed.has(c.id)" class="green"/><span v-else-if="s.labs[c.id]" class="blue">草稿</span></span>
              <span :class="['muted','green','blue','amber','red'][c.level]">{{labels[c.level]}}</span>
            </div>
            <span>{{c.title}}</span>
          </button>
          <div v-if="!visible.length" class="empty">没有匹配的故障</div>
        </div>
      </aside>
      <div class="stack">
        <section class="panel stack">
          <div class="row between wrap">
            <div class="row wrap"><span class="tag purple mono"><Bug/>{{current.id}}</span><span class="tag">{{current.domain}}</span><span class="small muted">{{labels[current.level]}}</span></div>
            <button class="btn ghost sm" @click="consult"><Bot/>请教导师</button>
          </div>
          <h2>{{current.title}}</h2>
          <p>{{current.issue}}</p>
          <div class="snippet">
            <div class="row between small muted"><span class="row"><Terminal/>故障片段</span><span>只读示例</span></div>
            <pre>{{current.source}}</pre>
          </div>
          <div class="row between wrap">
            <p class="muted small note">{{[6,7,8,10].includes(index+1)?'使用 SQLite 内存库执行本地用例。':'使用内置行为模型运行断言，不启动真实服务。'}}不会改动你的项目。</p>
            <div class="row wrap">
              <button class="btn sm" v-if="previous" @click="showHistory=!showHistory"><History/>{{showHistory?'返回实验':'查看复盘'}}</button>
              <button v-if="!showHistory" class="btn primary" :disabled="busy" @click="execute('initial')"><Play/>{{initial?'再次复现':'复现故障'}}</button>
            </div>
          </div>
          <template v-if="!showHistory">
            <template v-for="out in outputs" :key="out.name">
              <div class="results stack" v-if="out.value">
                <h3 class="row" :class="out.value.ok?'green':'red'">
                  <component :is="out.value.ok ? CircleCheckBig : CircleX"/>{{out.name}} · {{out.value.ok?'全部通过':'存在失败断言'}}
                </h3>
                <div v-for="item in out.value.checks" :key="item.label" class="assert small">
                  <span>{{item.label}}</span>
                  <span class="mono" :class="item.ok?'green':'red'">实际 {{item.actual}}</span>
                  <span class="mono muted">期望 {{item.expected}}</span>
                </div>
                <p v-if="out.value.explanation" class="small muted">{{out.value.explanation}}</p>
              </div>
            </template>
          </template>
        </section>
        <section class="panel stack" v-if="showHistory && previous">
          <div class="row between wrap">
            <h2>复盘记录</h2>
            <button class="btn sm" @click="reset()"><RotateCcw/>重新挑战</button>
          </div>
          <article v-for="(result,i) in results" :key="result.id">
            <details :open="i===0">
              <summary>{{result.created.replace('T',' ')}} · {{result.score}} 分</summary>
              <div class="stack report">
                <p v-for="row in result.dimensions" :key="row[0]" class="small grade"><span>{{row[0]}}</span><b class="mono" :class="row[1]===row[2]?'green':'amber'">{{row[1]}} / {{row[2]}}</b><span class="muted">{{row[3]}}</span></p>
                <pre>{{result.detail}}</pre>
              </div>
            </details>
          </article>
          <div class="row between wrap">
            <button class="btn" @click="f.go('skills')">查看能力档案</button>
            <button class="btn primary" v-if="cases[index+1]" @click="f.go('lab',cases[index+1]!.id)">下一项实验<ArrowRight/></button>
          </div>
        </section>
        <template v-else>
          <section class="panel stack">
            <div class="row between wrap">
              <h2>排查与修复</h2>
              <button class="btn sm" :disabled="busy" @click="execute('draft')"><Save/>保存草稿</button>
            </div>
            <p v-if="!initial" class="muted small">先复现故障，检查每个断言的实际值和期望值，再验证你的判断。</p>
            <label class="field">排查思路 <textarea v-model="reasoning" rows="2" maxlength="3000" placeholder="先查看什么？如何排除其他原因？"></textarea></label>
            <label class="field">根因定位 <textarea v-model="cause" rows="2" maxlength="3000" placeholder="什么条件触发了错误？证据在哪里？"></textarea></label>
            <h3>选择修复方案</h3>
            <label v-for="(opt,i) in current.options" :key="i" :class="['row option',{picked:chosen===i+1}]">
              <input type="radio" name="patch" :value="i+1" v-model="chosen" :disabled="busy" @change="regression=undefined" />{{opt}}
            </label>
            <div class="row between wrap">
              <button class="btn ghost sm" @click="clearCurrentDraft" :disabled="busy"><RotateCcw/>重置本次输入</button>
              <button class="btn" :disabled="busy||!initial||!chosen" @click="execute('fix')"><Play/>运行回归验证</button>
            </div>
            <p v-if="regression" :class="['small',regression.ok?'green':'red']">{{regression.ok?'回归通过，可以提交复盘。':'断言仍有失败，请查看上方实际输出，调整方案。'}}</p>
          </section>
          <section class="panel stack">
            <h2>故障复盘</h2>
            <label class="field">技术表达<textarea v-model="summary" rows="2" maxlength="3000" placeholder="如果向团队讲解这次故障，你会如何描述影响、修复与剩余风险？"></textarea></label>
            <div class="weights small muted"><span v-for="w in ['问题复现 15','排查思路 20','根因定位 25','解决方案 20','回归验证 15','技术表达 5']" :key="w">{{w}}</span></div>
            <p class="small muted">每项文字至少 8 字。本地评分依据断言结果、文字长度和关键词，仅作为练习记录。</p>
            <div class="row between wrap">
              <span class="small muted">{{regression?.ok?'已完成回归验证':'回归通过后可提交'}}</span>
              <button class="btn primary" :disabled="busy||!regression?.ok" @click="execute('submit')"><Check/>提交复盘</button>
            </div>
          </section>
        </template>
      </div>
    </div>
  </div>
</template>

<style scoped>
.counter { padding:9px 15px; border:1px solid var(--line); background:var(--panel); border-radius:10px }
.grid { display:grid; grid-template-columns:278px minmax(0,1fr); align-items:start; gap:18px }
.cases { padding:10px; position:sticky; top:12px }
.scroll { max-height:min(73vh,1030px); overflow:auto; padding-right:3px }
.filters { padding:4px 2px 12px; gap:7px }
.search { flex:1; min-width:0; position:relative }
.filters input,.filters select { font-size:12px; padding:8px 7px; width:96px }
.filters input:not([type=checkbox]) { width:100%; padding-left:31px }
.filters svg { position:absolute; left:9px; top:11px; width:14px; height:14px }
.case { display:flex; flex-direction:column; gap:5px; padding:13px 12px; width:100%; text-align:left; border-radius:10px; border:1px solid transparent; font-size:13px }
.case>div { width:100% }
.case:hover,.option:hover { background:var(--raised) }
.case.active,.picked { background:color-mix(in srgb,var(--accent) 10%,var(--panel)); border-color:color-mix(in srgb,var(--accent) 32%,var(--line)) }
.case.active .mono { color:var(--lilac) }
.wrap { flex-wrap:wrap }
.snippet { background:var(--bg); border:1px solid var(--line); border-radius:11px }
.snippet>div { border-bottom:1px solid var(--line);padding:10px 15px }
.snippet pre { border:none; color:var(--text); line-height:1.8 }
pre { margin:0 }
.note { flex:1; min-width:190px }
.results { border-top:1px solid var(--line); padding-top:16px; gap:9px }
.assert,.grade { display:grid; grid-template-columns:1.2fr 1fr 1fr; gap:7px; overflow-wrap:anywhere; padding:5px 0 }
.grade { grid-template-columns:72px 72px 1fr }
.option { border:1px solid var(--line); cursor:pointer; padding:12px; border-radius:10px; margin-top:-5px }
.picked { border-color:var(--accent) }
.weights { display:flex; flex-wrap:wrap; gap:8px }
.weights span { background:var(--raised); padding:5px 9px; border-radius:6px }
summary { cursor:pointer; color:var(--lilac) }
.report { margin-top:16px; gap:6px }
@media(max-width:1080px) { .grid { grid-template-columns:236px minmax(0,1fr); gap:12px } }
@media(max-width:820px) {
  .grid { grid-template-columns:minmax(0,1fr) }
  .cases { position:static }
  .scroll { display:flex; max-height:130px }
  .case { flex:0 0 190px }
}
@media(max-width:500px) {
  .assert,.grade { grid-template-columns:1fr 1fr }
  .assert>span:first-child,.grade>span:last-child { grid-column:1/-1 }
}
</style>
