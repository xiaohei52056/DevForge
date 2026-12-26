<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { ArrowLeft, ArrowRight, Bot, Boxes, Braces, BriefcaseBusiness, Check, ChevronRight, ClipboardList, Copy, ExternalLink, FileCode2,
  FileText, Folder, FolderGit2, GitBranch, GraduationCap, Leaf, Library, Link2, LoaderCircle, Pencil, Play, Plus, RefreshCw,
  ScrollText, Terminal, Trash2, X } from 'lucide-vue-next'
import { api, markdown, uid, useForge } from '../store'
import { useDraftMemory } from '../draft'

const SourcePane = defineAsyncComponent(() => import('../components/SourcePane.vue'))
const f = useForge(), s = f.s
const tabs = [
  ['files', '工程文件', FolderGit2], ['git', 'Git 审查', GitBranch], ['tests', '测试记录', Terminal],
  ['docs', '项目资料', Library], ['tasks', '关联任务', ClipboardList],
] as const
const meta: Record<string,any> = { exam:[GraduationCap,'--accent'], food:[Leaf,'--green'], oss:[Braces,'--blue'], capstone:[BriefcaseBusiness,'--amber'] }
const LAST_PROJECT='devforge:projects:last'
function readLastProject(){ try{ return localStorage.getItem(LAST_PROJECT)||'' }catch{ return '' } }
const lastProject=readLastProject()
const project = computed<any>(() => s.projects.find((item:any) => item.id === f.param) || s.projects.find((item:any) => item.id === lastProject) || s.projects[0])
const id = computed(() => project.value?.id || '')
const tasks = computed(() => f.tasks.filter(t => t.project === id.value))
const runs = computed(() => s.runs.filter((r:any) => r.project === id.value))
const currentRun = ref('')
const run = computed(() => runs.value.find((r:any) => r.id === currentRun.value) || runs.value[0])
const repo = computed(() => '/api/projects/' + encodeURIComponent(id.value))
const tab = ref('files'), folder = ref(''), tree = ref<any>({ items:[], commands:{} })
const file = ref(''), source = ref<any>({}), selected = ref(''), part = ref(0), preview = ref(false)
const git = ref<any>(), gitTab = ref('status')
const modal = ref(''), busy = ref(false), error = ref(''), loading = ref(false), saving = ref(false), pendingTest = ref('')
const draft = ref<any>({}), doc = ref<any>({}), docId = ref('')
type FormKind = 'project' | 'doc' | 'task'
let formKind: FormKind = 'project', formNew = true, formTarget = ''
const projectFormKey = (isNew: boolean, target = '') => 'projects:project:' + (isNew ? 'new' : (target || id.value || 'new'))
const docFormKey = (target = '') => 'projects:doc:' + (target || 'new')
const taskFormKey = () => 'projects:task:' + (id.value || 'new')
const pickedProject = (value:any) => ({
  id: value?.id || '', name: value?.name || '', description: value?.description || '',
  path: value?.path || '', repo_url: value?.repo_url || '', repo_branch: value?.repo_branch || 'main',
})
const formMemory = useDraftMemory<any>({
  key: () => formKind === 'doc' ? docFormKey(formTarget) : formKind === 'task' ? taskFormKey() : projectFormKey(formNew, formTarget),
  get: () => formKind === 'doc'
    ? doc.value
    : formKind === 'task'
      ? {name: draft.value?.name || '', description: draft.value?.description || ''}
      : pickedProject(draft.value),
  set: value => {
    const clean: any = value && typeof value === 'object' ? value : {}
    if (formKind === 'doc') doc.value = clean
    else if (formKind === 'task') draft.value = {...draft.value, name: clean.name || '', description: clean.description || ''}
    else draft.value = {...draft.value, ...pickedProject(clean)}
  },
  isEmpty: value => {
    if (!value || typeof value !== 'object') return true
    if (formKind === 'doc') return !String(value.title || '').trim() && !String(value.text || '').trim()
    if (formKind === 'task') return !String(value.name || '').trim() && !String(value.description || '').trim()
    return !String(value.name || '').trim() && !String(value.description || '').trim()
      && !String(value.repo_url || '').trim() && !String(value.path || '').trim()
      && (!value.repo_branch || String(value.repo_branch).trim() === 'main')
  },
  delay: 180,
})
function closeModal() {
  formMemory.flush()
  modal.value = ''
}
function openTaskModal() {
  formMemory.flush()
  formKind = 'task'
  formMemory.load(taskFormKey(), () => { draft.value = {name:'', description:''} })
  modal.value = 'task'
}
const copiedPath = ref('')
let copiedTimer: any
async function copyPath(path: string) {
  const text = path || rootLabel.value
  let ok = false
  try {
    if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(text); ok = true }
  } catch {}
  if (!ok) {
    const ta = document.createElement('textarea')
    ta.value = text
    ta.setAttribute('readonly', '')
    ta.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0'
    document.body.appendChild(ta)
    ta.select()
    ta.setSelectionRange(0, text.length)
    try { ok = document.execCommand('copy') } catch {}
    ta.remove()
  }
  if (ok) {
    copiedPath.value = text
    clearTimeout(copiedTimer)
    copiedTimer = setTimeout(() => { if (copiedPath.value === text) copiedPath.value = '' }, 1600)
    f.toast('已复制路径：' + text, 'success')
  } else {
    f.toast('复制失败，请手动选择路径文字复制', 'error')
  }
}
const cloud = computed(() => !!s.cloud?.enabled)
const hasSource = computed(() => cloud.value ? !!project.value?.repo_url : !!project.value?.path)
const displayRepo = computed(() => {
  const p = project.value
  if (!p) return ''
  if (!cloud.value) return p.path || ''
  return (p.repo_url || '').replace(/^https?:\/\/(www\.)?github\.com\//, '').replace(/\/+$/, '').replace(/\.git$/, '')
})
const syncing = ref(false)
const activeDoc = computed(() => project.value?.docs?.find((d:any) => d.id === docId.value) || project.value?.docs?.[0])
const currentDocs = computed(() => project.value?.docs || [])
const commands = computed<string[]>(() => Object.keys(tree.value.commands))
const rootLabel = computed(() => project.value?.name || '根目录')
const task = computed(() => tasks.value.find(t => t.id === f.task?.id && !done(t.id)) || tasks.value.find(t => !done(t.id)))
let seq = 0

function done(taskId:string) { return s.progress[taskId]?.status === 'done' }
function down(name:string) { return folder.value ? folder.value + '/' + name : name }
function linked(p:any) { return cloud.value ? !!p.repo_url : !!p.path }
function linkLabel(p:any) { return cloud.value ? (p.repo_url ? (p.repo_branch || 'main') : '未关联') : (p.path ? '已关联' : '未关联') }
function editProject(isNew=false) {
  formMemory.flush()
  formKind = 'project'
  formNew = isNew
  formTarget = isNew ? '' : (project.value?.id || '')
  const fallback = isNew
    ? {name:'', id:'', path:'', repo_url:'', repo_branch:'main', description:'', docs:[]}
    : {...project.value, repo_url:(project.value?.repo_url || '').replace(/\.git$/, ''), repo_branch:project.value?.repo_branch || 'main'}
  formMemory.load(projectFormKey(isNew, formTarget), () => { draft.value = fallback })
  modal.value = 'project'
}
function editDoc(item?:any) {
  formMemory.flush()
  formKind = 'doc'
  formTarget = item?.id || ''
  formMemory.load(docFormKey(formTarget), () => { doc.value = item ? {...item} : {title:'', text:''} })
  modal.value = 'doc'
}
async function saveProject() {
  if (saving.value) return
  saving.value = true
  try {
    let list = [...s.projects]
    let item = {...project.value}
    const action = modal.value
    if (action === 'project') {
      item = {...draft.value, name:draft.value.name.trim(), id:draft.value.id || uid()}
      if (!item.name) throw new Error('请填写项目名称')
      if (cloud.value) {
        const url = (item.repo_url || '').trim()
        const branch = (item.repo_branch || 'main').trim() || 'main'
        item.repo_branch = branch
        if (url) {
          syncing.value = true
          f.toast('正在从 GitHub 拉取代码，请稍候…', 'info')
          const result = await api('/api/repos/sync', {id:item.id, url, branch})
          Object.assign(item, result)
          item.repo_url = url.replace(/\/+$/, '')
        } else {
          Object.assign(item, {path:'', repo_url:'', repo_branch:branch, repo_commit:'', repo_commit_at:'', repo_synced_at:'', repo_name:'', repo_message:''})
        }
      } else {
        delete item.repo_url
        delete item.repo_branch
        if (item.path.trim()) item.path = (await api('/api/projects/check', {path:item.path})).path
        else item.path = ''
      }
    } else if (action === 'doc') {
      const d = {...doc.value, id:doc.value.id || uid(), title:doc.value.title.trim(), text:doc.value.text.trim()}
      if (!d.title || !d.text) throw new Error('请填写资料标题和内容')
      item.docs = [d, ...currentDocs.value.filter((v:any) => v.id !== d.id)]
      docId.value = d.id
    } else if (action === 'remove-doc') {
      item.docs = currentDocs.value.filter((v:any) => v.id !== activeDoc.value.id)
    }
    const existing = list.findIndex(p => p.id === item.id)
    if (existing < 0) list.push(item)
    else if (action === 'remove-project') {
      if (tasks.value.length) throw new Error('还有关联任务，请先处理任务')
      list.splice(existing, 1)
    } else list[existing] = item
    await f.save({projects:list})
    if (action === 'project' || action === 'doc') formMemory.clear()
    if (action === 'remove-doc' && activeDoc.value?.id) formMemory.clear(docFormKey(activeDoc.value.id))
    if (action === 'remove-project' && project.value?.id) {
      formMemory.clear(projectFormKey(false, project.value.id))
      formMemory.clear('projects:task:' + project.value.id)
    }
    modal.value = ''
    if (action === 'project') {
      if (id.value === item.id) await restoreView()
      else f.go('projects', item.id)
    } else if (action === 'remove-project') f.go('projects', list[0]?.id)
    f.toast(cloud.value && action === 'project' && item.repo_url ? '已保存并从 GitHub 同步最新代码' : '已更新项目资料','success')
  } catch (e:any) { f.toast(e.message,'error') }
  finally { saving.value = false; syncing.value = false }
}
async function inspect(kind:'tree'|'file'|'git', path='', piece=0, keepFile=false): Promise<boolean> {
  const token = ++seq
  error.value = ''
  loading.value = true
  try {
    const value:any = await api(repo.value + '/' + kind + '?path=' + encodeURIComponent(path) + '&part=' + piece)
    if (seq !== token) return false
    if (kind === 'tree') {
      tree.value = value
      folder.value = path
      if (!keepFile) file.value = ''
    } else if (kind === 'file') {
      if (file.value !== path) preview.value = path.toLowerCase().endsWith('.md')
      source.value = value
      file.value = path
      part.value = piece
      selected.value = ''
    } else git.value = value
    return true
  } catch(e:any) {
    if (token === seq) error.value = e.message
    return token === seq
  } finally { if (token === seq) loading.value = false }
}
type SavedView = { tab?:string; folder?:string; file?:string; part?:number; gitTab?:string; docId?:string; currentRun?:string; preview?:boolean }
const viewKey=(pid:string)=>'devforge:projects:view:'+pid
function readView(pid:string):SavedView {
  try { return JSON.parse(localStorage.getItem(viewKey(pid))||'{}')||{} } catch { return {} }
}
let restoring=false, restoreRun=0
function persistView(){
  if(restoring||!id.value)return
  try {
    localStorage.setItem(LAST_PROJECT,id.value)
    localStorage.setItem(viewKey(id.value),JSON.stringify({
      tab:tab.value,folder:folder.value,file:file.value,part:part.value,gitTab:gitTab.value,
      docId:docId.value,currentRun:currentRun.value,preview:preview.value
    }))
  } catch {}
}
async function restoreView(){
  const run=++restoreRun, pid=id.value, saved=readView(pid)
  restoring=true
  error.value='';loading.value=false
  tab.value=tabs.some(t=>t[0]===saved.tab)?saved.tab!:'files'
  gitTab.value=saved.gitTab&&Object.prototype.hasOwnProperty.call(gitLabels,saved.gitTab)?saved.gitTab:'status'
  docId.value=saved.docId||''
  currentRun.value=saved.currentRun||''
  folder.value=saved.folder||''
  file.value='';source.value={}
  part.value=Math.max(0,Number(saved.part)||0)
  preview.value=saved.preview ?? /\.md$/i.test(saved.file||'')
  modal.value='';git.value=null
  tree.value={items:[],commands:{}}
  const still=()=>run===restoreRun&&id.value===pid
  const stop=()=>{ if(still())restoring=false }
  if(!pid){restoring=false;return}
  try { localStorage.setItem(LAST_PROJECT,pid) } catch {}
  if(!f.param) history.replaceState(null,'','#projects/'+encodeURIComponent(pid))
  if(!hasSource.value){restoring=false;persistView();return}
  const wantTab=tab.value,wantPart=part.value,wantFolder=folder.value
  let wantFile=saved.file||''
  if(!(await inspect('tree',wantFolder,0,true))||!still())return stop()
  if(error.value&&wantFolder){
    error.value=''
    if(!(await inspect('tree','',0,true))||!still())return stop()
    if(!error.value){folder.value='';file.value='';wantFile=''}
  }
  if(wantFile&&(!(await inspect('file',wantFile,wantPart))||!still()))return stop()
  if(wantTab==='git'&&hasSource.value&&(!(await inspect('git'))||!still()))return stop()
  preview.value=saved.preview ?? /\.md$/i.test(file.value)
  restoring=false
  persistView()
}
watch(id,()=>{ void restoreView() })
onMounted(()=>{ void restoreView() })
watch([tab,folder,file,part,preview,gitTab,docId,currentRun],persistView,{flush:'post'})
async function syncRepo() {
  if (syncing.value || !project.value?.repo_url) return
  syncing.value = true
  error.value = ''
  try {
    const raw = displayRepo.value
    const result = await api('/api/repos/sync', {id:id.value, url:'https://github.com/' + raw, branch:project.value.repo_branch || 'main'})
    await f.refresh()
    await restoreView()
    f.toast('已同步最新代码：' + result.repo_commit + ' · ' + result.repo_branch)
  } catch (e:any) {
    error.value = e.message
    f.toast(e.message,'error')
  } finally { syncing.value = false }
}
function changeTab(key:string) {
  tab.value = key
  error.value = ''
  if (key === 'git' && hasSource.value && !git.value) void inspect('git')
}
function trust(key:string) {
  pendingTest.value = key
  modal.value = 'test'
}
async function runTest() {
  const pid = id.value
  const params = {key:pendingTest.value, path:folder.value, trust:true}
  modal.value = ''
  busy.value = true
  tab.value = 'tests'
  try {
    const result:any = await api(repo.value + '/run', params)
    await f.refresh()
    if (pid === id.value) currentRun.value = result.id
    f.toast(result.ok ? '进程与测试计数均通过' : '测试未通过，请查看输出',result.ok ? 'success' : 'error')
  } catch(e:any) { f.toast(e.message,'error') }
  finally { busy.value = false }
}
function attach(label:string, text:string, proof=false) {
  if (!text?.trim()) return f.toast('没有可引用的内容', 'info')
  const excerpt = text.slice(0, 10000)
  if (text.length > excerpt.length) f.toast('仅引用开头 10000 字，请检查内容', 'info')
  if (proof) {
    if (!task.value) return
    sessionStorage.setItem('devforge:pendingProof', JSON.stringify({path:label,text:excerpt,project:id.value}))
    f.go('workbench', task.value.id)
    return
  }
  f.ask('请审查' + project.value.name + '的「' + label + '」，指出需要验证的假设、风险和下一步检查方法。以下是待审查材料。\n\n' + excerpt, '高级工程师')
}
async function addTask() {
  if (!draft.value.name.trim() || !draft.value.description.trim()) return f.toast('请填写任务名称和要求','error')
  try {
    const key = await f.addTask({title:draft.value.name.trim(), brief:draft.value.description.trim(), skills:['工程实践'], project:id.value, minutes:90})
    formMemory.clear()
    modal.value=''
    f.go('workbench', key)
  } catch(e:any) { f.toast(e.message,'error') }
}
const gitLabels: Record<string,string> = { status:'工作区',diff:'代码变更',log:'提交历史' }
</script>

<template>
  <div class="page projects">
    <div class="page-head">
      <h1>项目中心</h1>
      <button class="btn primary" @click="editProject(true)"><Plus :size="17"/>新建项目</button>
    </div>
    <div class="cards">
      <button v-for="p in s.projects" :key="p.id" :class="['project-card',{chosen:p.id===id}]" @click="f.go('projects',p.id)">
        <div class="row between">
          <span class="glyph" :style="{color:'var('+(meta[p.id]?.[1] || '--blue')+')'}"><component :is="meta[p.id]?.[0] || Boxes" :size="20"/></span>
          <span class="small row muted"><span :class="['signal',{connected:linked(p)}]"></span>{{linkLabel(p)}}</span>
        </div>
        <strong>{{p.name}}</strong>
        <span class="small muted tagline">{{p.description || (cloud ? 'GitHub 实战项目' : '本地实战项目')}}</span>
      </button>
    </div>
    <section class="panel stack" v-if="project">
      <div class="row between wrap">
        <div class="row grow">
          <h2>{{project.name}}</h2>
          <span class="mono small muted ellipsis" :title="displayRepo">{{displayRepo || (cloud ? '尚未关联 GitHub 仓库' : '尚未关联本地工程')}}</span>
          <span v-if="cloud && project.repo_url" class="tag green">GitHub · {{project.repo_branch || 'main'}}</span>
          <span v-if="cloud && project.repo_url && project.repo_commit" class="tag mono" :title="'最近同步 '+(project.repo_synced_at||'')">{{project.repo_commit.slice(0,7)}}</span>
        </div>
        <div class="row wrap">
          <button v-if="cloud && project.repo_url" class="btn sm" :disabled="syncing" @click="syncRepo"><component :is="syncing ? LoaderCircle : RefreshCw" :size="14"/>{{syncing?'同步中…':'同步最新代码'}}</button>
          <button class="btn sm" @click="editProject()"><component :is="hasSource ? Pencil : Link2" :size="14"/>{{hasSource?'项目设置':(cloud?'关联 GitHub 仓库':'关联本地工程')}}</button>
        </div>
      </div>
      <div class="tabrow">
        <button v-for="t in tabs" :key="t[0]" :class="['row',{active:tab===t[0]}]" @click="changeTab(t[0])">
          <component :is="t[2]" :size="16"/>{{t[1]}}
        </button>
      </div>
      <div v-if="error" class="row small issue">{{error}}</div>
      <div v-if="!hasSource && ['files','git'].includes(tab)" class="placeholder stack">
        <FolderGit2 :size="34" style="color:var(--accent)"/>
        <h3>{{cloud ? '从 GitHub 获取项目源码' : '把已有工程带进训练'}}</h3>
        <p class="muted small" v-if="cloud">关联公开的 GitHub 仓库后，云端会拉取源码，让你在任何设备上浏览代码、查看提交历史，并随时手动同步最新代码。</p>
        <p class="muted small" v-else>关联后可浏览源码、审查 Git 变更，在副本中手动运行测试。</p>
        <button class="btn primary" @click="editProject()"><Link2 :size="16"/>{{cloud ? '填写 GitHub 仓库' : '选择工程路径'}}</button>
      </div>
      <template v-else-if="tab==='files'">
        <div class="row between wrap">
          <div class="row breadcrumbs">
            <button class="path-link" @click="inspect('tree')">{{rootLabel}}</button>
            <template v-for="(name,idx) in folder ? folder.split('/') : []" :key="idx">
              <ChevronRight :size="13"/><button class="path-link" @click="inspect('tree',folder.split('/').slice(0,idx+1).join('/'))">{{name}}</button>
            </template>
            <button class="icon-btn" title="刷新目录" @click="inspect('tree',folder)"><component :is="loading ? LoaderCircle : RefreshCw" :size="15"/></button>
            <button class="icon-btn" :title="'复制当前路径：' + (folder || rootLabel)" :aria-label="'复制当前路径：' + (folder || rootLabel)" @click="copyPath(folder || rootLabel)"><component :is="copiedPath === (folder || rootLabel) ? Check : Copy" :size="14"/></button>
          </div>
          <button v-for="key in commands" class="btn sm" :key="key" :disabled="busy" @click="trust(key)"><Play :size="13"/>运行 {{tree.commands[key]}}</button>
        </div>
        <div class="browser">
          <aside class="files">
            <button v-if="folder" class="entry entry-btn" @click="inspect('tree',folder.split('/').slice(0,-1).join('/'))"><ArrowLeft :size="14"/>上一级</button>
            <div v-for="entry in tree.items" :key="entry.name" :class="['entry',{selected:file===down(entry.name)}]" :title="down(entry.name)">
              <button class="entry-open" @click="inspect(entry.folder?'tree':'file',down(entry.name))">
                <component :is="entry.folder ? Folder : FileCode2" :size="16" :style="{color:entry.folder?'var(--blue)':'var(--muted)'}"/>
                <span class="ellipsis entry-name">{{entry.name}}</span>
              </button>
            </div>
            <div class="empty small" v-if="!tree.items.length">{{loading?'正在读取…':'没有可查看的文件'}}</div>
          </aside>
          <div class="source stack" v-if="file">
            <div class="row between wrap pad">
              <div class="row grow">
                <span class="mono small ellipsis file-name" :title="file">{{file.split('/').pop()}}</span>
                <button class="icon-btn" :title="'复制文件路径：' + file" :aria-label="'复制文件路径：' + file" @click="copyPath(file)"><component :is="copiedPath === file ? Check : Copy" :size="13"/></button>
                <span class="tag amber" v-if="source.redacted">已脱敏</span>
              </div>
              <div class="row wrap">
                <button v-if="file.endsWith('.md')" class="btn sm" @click="preview=!preview;selected=''">{{preview?'源码':'预览'}}</button>
                <button class="btn sm" @click="attach(file,selected||source.text)"><Bot :size="14"/>请导师审查</button>
                <button v-if="task" class="btn sm" @click="attach(file,selected||source.text,true)"><ClipboardList :size="14"/>引用到 {{task.id}}</button>
              </div>
            </div>
            <article v-if="preview" class="prose md" v-html="markdown(source.text)"></article>
            <SourcePane v-else :text="source.text" :path="file" :light="s.settings.theme==='light'" @select="selected=$event"/>
            <div class="row between pad bottom small muted wrap">
              <span>{{selected?'引用选中的 '+selected.length+' 字':'只读 · 可选中片段引用，发送前请检查隐私'}}</span>
              <div v-if="source.parts>1" class="row">
                <button class="icon-btn" :disabled="!part" @click="inspect('file',file,part-1)"><ArrowLeft :size="14"/></button>
                {{part+1}} / {{source.parts}}
                <button class="icon-btn" :disabled="part+1>=source.parts" @click="inspect('file',file,part+1)"><ArrowRight :size="14"/></button>
              </div>
            </div>
          </div>
          <div v-else class="placeholder stack">
            <FileCode2 :size="36" class="muted"/><h3>从左侧选择文件</h3>
            <p class="muted small">只读查看代码或文档，选中关键片段交给导师。</p>
            <p class="muted small">打开包含 pom.xml 或 package.json 的模块可检测测试命令。</p>
          </div>
        </div>
        <p class="small muted">仅列出不超过 2 MB 的源码和文档，自动跳过隐藏项、链接、备份、构建目录及部分敏感文件。</p>
      </template>
      <template v-else-if="tab==='git'">
        <div class="row between wrap">
          <div class="row wrap"><button v-for="(label,key) in gitLabels" :key="key" :class="['btn sm',{primary:gitTab===key}]" @click="gitTab=key">{{label}}</button></div>
          <button class="btn sm" @click="inspect('git')"><RefreshCw :size="14"/>重新读取</button>
        </div>
        <template v-if="git">
          <div class="row between wrap">
            <span class="small muted">仅显示可读取的现有源码。变更对比 HEAD，最多 20 个跟踪文件。</span>
            <div class="row wrap" v-if="git[gitTab]">
              <button class="btn sm" @click="attach(gitLabels[gitTab]!,git[gitTab])"><Bot :size="14"/>导师审查</button>
              <button v-if="task" class="btn sm" @click="attach(gitLabels[gitTab]!,git[gitTab],true)">引用到 {{task.id}}</button>
            </div>
          </div>
          <pre class="console" v-if="git[gitTab]"><span v-for="(line,i) in (git[gitTab] as string).split('\n')" :key="i" :style="{color:line.startsWith('+')?'var(--green)':line.startsWith('-')?'var(--red)':''}">{{line+'\n'}}</span></pre>
          <div v-else class="empty">当前没有可显示的变更</div>
        </template>
        <div v-else-if="loading" class="empty">正在读取仓库状态…</div>
      </template>
      <template v-else-if="tab==='tests'">
        <div class="row between wrap">
          <div class="row wrap"><Terminal :size="17"/><span class="small">当前模块 · {{folder||rootLabel}}</span></div>
          <div class="row wrap">
            <button v-for="key in commands" class="btn sm" :key="key" :disabled="busy" @click="trust(key)"><Play :size="13"/>运行 {{tree.commands[key]}}</button>
            <button class="btn sm" @click="changeTab('files')">切换模块 <ArrowRight :size="14"/></button>
          </div>
        </div>
        <div v-if="busy" class="row muted small"><LoaderCircle :size="16"/>准备副本并执行测试中，npm 首次安装依赖与测试可能需要 1–2 分钟…</div>
        <div v-if="!runs.length" class="placeholder stack">
          <Terminal :size="30"/><h3>还没有真实测试记录</h3>
          <p class="muted small">在工程文件中进入测试模块，可识别 Maven、npm、Node 和 Python unittest。</p>
        </div>
        <div class="browser" v-else>
          <aside class="files">
            <button v-for="r in runs" :key="r.id" :class="['entry',{selected:run.id===r.id}]" @click="currentRun=r.id">
              <span class="signal" :class="{connected:r.ok}"></span>
              <span class="ellipsis">{{r.command}}<br><small class="muted">{{r.created.replace('T',' ')}}</small></span>
            </button>
          </aside>
          <div class="source stack pad">
            <div class="row between wrap"><div class="row wrap"><span class="tag" :class="run.ok?'green':'red'">{{run.ok?'通过':'未通过'}}</span><span class="small muted">{{run.path||rootLabel}} · 退出码 {{run.code}} · {{(run.durationMs/1000).toFixed(1)}} s</span></div><button class="btn sm" @click="attach(run.command,run.output)">分析日志</button></div>
            <pre class="console">{{run.output || '无输出'}}</pre>
            <p class="small muted"><span class="mono" v-if="run.sha" :title="run.sha">源码副本 SHA-256 {{run.sha.slice(0,12)}} · </span>提交任务时可在验收区选择这次测试凭据。</p>
          </div>
        </div>
      </template>
      <template v-else-if="tab==='docs'">
        <div class="row between"><span class="small muted">共 {{currentDocs.length}} 份 · 保存在 DevForge 中</span><button class="btn sm" @click="editDoc()"><Plus :size="15"/>新增资料</button></div>
        <div class="browser" v-if="activeDoc">
          <aside class="files"><button v-for="d in currentDocs" :key="d.id" :class="['entry',{selected:d.id===activeDoc.id}]" @click="docId=d.id"><FileText :size="16"/><span class="ellipsis">{{d.title}}</span></button></aside>
          <div class="source stack pad">
            <div class="row between wrap">
              <h3>{{activeDoc.title}}</h3>
              <div class="row">
                <button class="btn sm" @click="attach(activeDoc.title,activeDoc.text)"><Bot :size="15"/>请教导师</button>
                <button class="icon-btn" title="编辑资料" @click="editDoc(activeDoc)"><Pencil :size="15"/></button>
                <button class="icon-btn" title="删除资料" @click="formMemory.flush();modal='remove-doc'"><Trash2 :size="15"/></button>
              </div>
            </div>
            <article class="prose md" v-html="markdown(activeDoc.text)"></article>
          </div>
        </div>
        <div v-else class="placeholder stack"><ScrollText :size="32"/><h3>整理项目资料</h3><p class="small muted">保存启动流程、架构图说明或接口约定，供后续训练使用。</p></div>
      </template>
      <template v-else>
        <div class="row between"><span class="small muted">已完成 {{tasks.filter(t=>done(t.id)).length}} / {{tasks.length}}</span><button class="btn sm" @click="openTaskModal"><Plus :size="15"/>新增训练</button></div>
        <button class="row between item" v-for="t in tasks" :key="t.id" @click="f.go('workbench', t.id)">
          <span class="row"><span class="mono muted small">{{t.id}}</span>{{t.title}}</span>
          <Check v-if="done(t.id)" :size="16" style="color:var(--green)"/><ExternalLink v-else :size="14" class="muted"/>
        </button>
        <div class="empty" v-if="!tasks.length">还没有关联训练，添加一个真实需求开始实践。</div>
      </template>
    </section>
    <div class="overlay" v-if="modal" @click.self="closeModal">
      <form class="modal stack" @submit.prevent="modal==='test'?runTest():modal==='task'?addTask():saveProject()">
        <div class="row between">
          <h2>{{({project:draft.id?'项目设置':'新建项目', test:'确认运行本地测试', doc:doc.id?'编辑资料':'新增资料', 'remove-doc':'删除资料', 'remove-project':'移除项目',task:'新增训练'})[modal]}}</h2>
          <button type="button" class="icon-btn" aria-label="关闭" @click="closeModal"><X :size="18"/></button>
        </div>
        <template v-if="modal==='project' || modal==='task'">
          <label class="field">{{modal==='task'?'任务标题':'项目名称'}}<input v-model="draft.name" maxlength="64" required /></label>
          <label class="field">{{modal==='task'?'训练要求':'项目简介'}}<textarea v-model="draft.description" rows="3" :maxlength="modal==='task'?1500:150" :required="modal==='task'"></textarea></label>
          <label class="field" v-if="modal==='project' && cloud">GitHub 仓库地址（公开仓库）<input v-model="draft.repo_url" placeholder="https://github.com/xiaohei52056/EasyExam" maxlength="500"/><span class="muted small">保存时云端会从 GitHub 拉取代码，之后可用「同步最新代码」手动刷新；留空即解除关联。目前仅支持公开仓库。</span></label>
          <label class="field" v-if="modal==='project' && cloud">分支<input v-model="draft.repo_branch" placeholder="main" maxlength="100"/></label>
          <label class="field" v-if="modal==='project' && !cloud">本地目录（选填）<input v-model="draft.path" placeholder="D:\projects\my-app" maxlength="1000"/><span class="muted small">粘贴本机工程的绝对路径，留空即解除关联。不会自动运行程序或发送代码。</span></label>
          <button v-if="modal==='project' && draft.id && !meta[draft.id] && !tasks.length" type="button" class="btn sm danger" style="align-self:flex-start" @click="formMemory.flush();modal='remove-project'">移除项目</button>
        </template>
        <template v-else-if="modal==='test'">
          <div class="mono small console">{{folder||rootLabel}} &gt; {{tree.commands[pendingTest]}}</div>
          <p>{{cloud ? '仅运行你信任的工程。将复制可读取的文件到临时目录，并在云服务器的远程测试环境中执行项目脚本。' : '仅运行你信任的工程。将复制可读取的文件到临时目录，并在你的本机权限下执行项目脚本。'}}</p>
          <p class="small muted">{{cloud ? '当前云端支持 Python 与 Node.js 22：Node 项目会在临时副本中自动安装依赖（有 package-lock.json 用 npm ci，否则 npm install）并复用缓存，首次安装可能需要 1–2 分钟；Maven/Java 尚未安装。' : '临时副本没有安全隔离。脚本仍可读写系统文件、访问网络或外部数据库。Node 项目在缺少 node_modules 时会自动安装依赖，Maven 可能下载依赖。'}}测试输出经基础脱敏后会存入项目记录。</p>
        </template>
        <template v-else-if="modal==='doc'">
          <label class="field">资料标题<input v-model="doc.title" maxlength="80" required/></label>
          <label class="field">正文 · Markdown<textarea v-model="doc.text" rows="11" maxlength="50000" required></textarea></label>
        </template>
        <p v-else>{{modal==='remove-doc'?'确定删除这份资料？':'移除后会同时删除在 DevForge 中保存的项目资料，不会删除本地工程。'}}</p>
        <div class="row" style="justify-content:flex-end">
          <button type="button" class="btn" @click="closeModal">取消</button>
          <button type="submit" class="btn" :class="modal.startsWith('remove')?'danger':'primary'" :disabled="saving">{{modal==='test'?'信任并运行':modal.startsWith('remove')?'确认删除':(modal==='project' && cloud ? '保存并拉取' : '保存')}}</button>
        </div>
      </form>
    </div>
  </div>
</template>

<style scoped>
.projects { min-width:0 }
.wrap,.breadcrumbs { flex-wrap:wrap }
.grow { min-width:0; flex:1 }
.ellipsis { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0 }
.grow h2 { flex:none; max-width:60%; overflow-wrap:anywhere }
.cards { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:14px }
.project-card,.item { color:var(--text); background:var(--panel); border:1px solid var(--line); text-align:left; padding:17px; border-radius:14px; cursor:pointer }
.project-card { display:flex; flex-direction:column; gap:8px }
.project-card>div { width:100% }
.project-card strong { margin-top:5px; font-size:16px; overflow-wrap:anywhere }
.project-card:hover,.entry:hover,.item:hover { background:var(--raised) }
.project-card.chosen { border-color:var(--accent);background:color-mix(in srgb,var(--accent) 8%,var(--panel)) }
.glyph { width:36px; height:36px; border-radius:11px; background:color-mix(in srgb,currentColor 13%,transparent); display:inline-grid; place-items:center }
.signal { width:6px;height:6px;border-radius:50%;background:var(--muted);flex:none }
.connected { background:var(--green) }
.tagline { line-height:1.6; overflow-wrap:anywhere }
.tabrow { display:flex;gap:24px;border-bottom:1px solid var(--line); overflow-x:auto }
.tabrow button,.path-link,.entry-btn,.entry-open { border:none; background:none; color:var(--muted); cursor:pointer }
.tabrow button { white-space:nowrap; padding:10px 1px 14px; border-bottom:2px solid transparent; gap:7px }
.tabrow button.active { color:var(--accent); border-color:var(--accent) }
.path-link { padding:2px 0; max-width:200px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; user-select:text; -webkit-user-select:text }
.path-link:hover,.tabrow button:hover,.entry.selected { color:var(--accent) }
.placeholder { align-items:center; justify-content:center; text-align:center; padding:36px 18px; min-height:210px; gap:12px }
.placeholder .btn { margin-top:8px }
.browser { display:grid; grid-template-columns: 238px minmax(0,1fr); border:1px solid var(--line); border-radius:12px;overflow:hidden; min-height:300px }
.files { overflow:auto; max-height:584px; padding:8px; border-right:1px solid var(--line); background:color-mix(in srgb,var(--bg) 50%,var(--panel)) }
.entry { display:flex; align-items:center; width:100%; color:var(--text); font-size:13px; border-radius:7px; line-height:1.5 }
.entry-btn { padding:10px; text-align:left }
.entry-open { display:flex; align-items:center; gap:9px; flex:1; min-width:0; padding:10px; text-align:left; color:inherit; font-size:13px; line-height:1.5; user-select:text; -webkit-user-select:text }
.entry-name,.file-name { user-select:text; -webkit-user-select:text }
.entry.selected { background:color-mix(in srgb,var(--accent) 12%,transparent); color:var(--accent) }
.entry svg { flex:none }
.pad { padding:14px 15px }
.bottom { padding-top:0 }
.source { min-width:0; overflow:hidden; gap:0 }
.source h3,.item,.md { overflow-wrap:anywhere }
.md { padding:8px 18px; max-height:500px; overflow:auto }
.console { font:13px/1.75 var(--mono); background:var(--bg); white-space:pre-wrap; word-break:break-word; max-height:450px; overflow:auto; padding:16px; border-radius:10px; margin:10px 0 }
.issue { color:var(--red) }
@media (max-width:1060px) {
  .cards { grid-template-columns:repeat(2,minmax(0,1fr)) }
  .browser { grid-template-columns:185px minmax(0,1fr) }
}
@media (max-width:760px) {
  .browser { grid-template-columns:minmax(0,1fr) }
  .files { border-right:none; border-bottom:1px solid var(--line); max-height:200px }
  .cards { gap:8px }
  .project-card { padding:12px }
  .tagline { display:none }
  .tabrow { gap:16px }
  .grow h2 { max-width:100% }
  .grow .ellipsis { display:none }
}
</style>
