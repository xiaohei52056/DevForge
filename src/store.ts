import { computed, reactive, ref } from 'vue'
import { defineStore } from 'pinia'
import MarkdownIt from 'markdown-it'
import { pendingIncident } from './pages/incidents'

const md=new MarkdownIt({html:false,breaks:true,linkify:false})
md.disable('image')
md.renderer.rules.link_open=(tokens,i,opts,_,self)=>{
  tokens[i]!.attrSet('target','_blank')
  tokens[i]!.attrSet('rel','noopener noreferrer')
  return self.renderToken(tokens,i,opts)
}
export const markdown=(text:string)=>md.render(text||'')
export const uid=()=>{
  const c=globalThis.crypto
  if(c&&typeof c.randomUUID==='function')return c.randomUUID()
  const b=new Uint8Array(16)
  if(c&&typeof c.getRandomValues==='function')c.getRandomValues(b)
  else for(let i=0;i<16;i++)b[i]=Math.floor(Math.random()*256)
  b[6]=(b[6]!&0x0f)|0x40;b[8]=(b[8]!&0x3f)|0x80
  const h=Array.from(b,x=>x.toString(16).padStart(2,'0')).join('')
  return h.slice(0,8)+'-'+h.slice(8,12)+'-'+h.slice(12,16)+'-'+h.slice(16,20)+'-'+h.slice(20)
}
export const today=(d=new Date())=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')
export const plusDays=(n:number)=>{const d=new Date();d.setDate(d.getDate()+n);return today(d)}
export const created=()=>today()+'T'+new Date().toTimeString().slice(0,8)
export const duration=(seconds:number)=>Math.floor(seconds/3600)+'h '+Math.floor(seconds%3600/60)+'m'
export function download(name:string,value:string){
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([value],{type:'text/plain;charset=utf-8'}))
  a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
export const base=import.meta.env.BASE_URL
export const apiUrl=(path:string)=>base+path.replace(/^\//,'')
export const session=reactive({checked:false,enabled:false,authed:false,user:''})
export const bridgeBase=(s:any)=>`http://127.0.0.1:${s.bridge?.port||8791}`
export async function bridgeApi(s:any,path:string,data?:any,timeout=15000):Promise<any>{
  const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),timeout)
  let res:Response
  try{
    res=await fetch(bridgeBase(s)+path,data===undefined
      ?{headers:{'X-DevForge-Bridge':'1'},signal:ctrl.signal}
      :{method:'POST',headers:{'Content-Type':'application/json','X-DevForge-Bridge':'1'},body:JSON.stringify(data),signal:ctrl.signal})
  }catch(e:any){
    throw new Error(e?.name==='AbortError'?'本机桥接响应超时，请查看桥接状态后重试。':'连接不到本机桥接程序，请稍后重试；若仍失败，请在电脑上双击 DevForge 目录里的「启动本机桥接.bat」临时启动。')
  }finally{clearTimeout(timer)}
  const result=await res.json().catch(()=>({detail:'本机桥接响应异常（'+res.status+'）'}))
  if(!res.ok)throw new Error(result.detail||'本机桥接操作失败。')
  return result
}
export async function api(path:string,data?:any):Promise<any>{
  let res:Response
  try{res=await fetch(apiUrl(path),data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})}
  catch{throw new Error('本地服务无法连接，请检查 DevForge 是否在运行。')}
  const result=await res.json().catch(()=>({detail:'服务响应异常（'+res.status+'）'}))
  if(res.status===401){session.authed=false;session.checked=true;throw new Error(result.detail||'请先登录。')}
  if(!res.ok)throw new Error(result.detail||'操作失败，请稍后重试。')
  return result
}
export async function logout(){
  try{const res=await fetch(apiUrl('/api/auth/logout'),{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});await res.text()}catch{}
  session.authed=false
  location.reload()
}

export const useForge=defineStore('forge',()=>{
  const s=reactive<any>({})
  const ready=ref(false), focus=ref(false), page=ref('home'),param=ref(''),stamp=ref(today())
  const prompt=ref(''),role=ref('技术导师')
  const message=ref(''),kind=ref('success')
  let timeout:number
  function toast(text:string,type:'error'|'success'|'info'='success'){
    message.value=text;kind.value=type;clearTimeout(timeout)
    timeout=window.setTimeout(()=>message.value='',type=='error'?5600:2700)
  }
  function readUrl(){
    const [p,id]=location.hash.slice(1).split('/')
    page.value=p||'home';param.value=id?decodeURIComponent(id):''
    if(page.value!=='workbench')focus.value=false
    document.querySelector('main')?.scrollTo(0,0)
  }
  readUrl()
  window.addEventListener('hashchange',readUrl)
  function go(p:string,id=''){
    location.hash=p+(id?'/'+encodeURIComponent(id):'')
    readUrl()
  }
  function ask(text:string,who='技术导师'){prompt.value=text;role.value=who;go('mentor')}
  async function ai(text:string,who='技术导师'):Promise<string>{
    if(!s.configured)throw new Error('请先配置 DeepSeek 密钥。')
    const result=await api('/api/ai',{prompt:text,role:who,pro:['技术负责人','高级工程师','面试官'].includes(who),cache:who!=='面试官'})
    s.usage=(await api('/api/state')).usage
    return result.text
  }
  async function save(patch:Record<string,any>){
    await api('/api/state',patch)
    Object.assign(s,patch)
  }
  const tasks=computed<any[]>(()=>[...(s.tasks||[]),...(s.custom||[])])
  const completed=computed(()=>tasks.value.filter(t=>s.progress[t.id]?.status==='done'))
  const next=computed<any[]>(()=>{
    const open=tasks.value.filter(t=>s.progress[t.id]?.status!=='done')
    const weak=s.evidence?.filter((r:any)=>r.score<70).map((r:any)=>r.skill)||[]
    const demand=s.jobs?.flatMap((j:any)=>j.skills||[])||[]
    const priority=(t:any)=>{
      const status=s.progress[t.id]?.status
      if(status==='defense'||status==='revise')return 1000
      if(status==='active')return 500
      if(s.custom.includes(t))return 250
      const fit=t.skills.reduce((n:number,k:string)=>n+(weak.includes(k)?4:0)+Math.min(2,demand.filter((d:string)=>k.includes(d)||d.includes(k)).length),0)
      if(t.stage===5)return completed.value.length>0?fit+2:0
      return (6-t.stage)*25+fit+(t.id==='A01'?50:0)
    }
    return open.sort((a,b)=>priority(b)-priority(a))
  })
  const task=computed(()=>tasks.value.find(t=>t.id===s.current)||next.value[0]||tasks.value[0])
  async function refresh(){
    Object.assign(s,await api('/api/state'))
    const event=pendingIncident(s,task.value)
    if(event)await save({incidents:[event,...s.incidents]})
    ready.value=true
  }
  async function select(id:string){
    if(!tasks.value.some(t=>t.id===id))throw new Error('没有找到该任务')
    const patch:any={current:id}
    if(!s.progress[id])patch.progress={...s.progress,[id]:{status:'active',steps:[],started:created()}}
    await save(patch)
    go('workbench',id)
  }
  async function addTask(item:any):Promise<string>{
    const id='T'+uid().slice(0,6).toUpperCase(),project=item.project||'career'
    const task={stage:s.stages.find((t:any)=>t.project===project)?.id||5,minutes:90,
      lesson:'分析真实场景，记录现状与目标。先做最小可复现验证，再实施改动并保存前后对照。',steps:['整理需求与约束','执行方案','记录验证结果'],criteria:['可复现的步骤','提供实际结果与改进说明'],question:'为什么选择当前方案？你会如何排除其他原因并验证结果？',keywords:item.skills||[],...item,project,id}
    await save({custom:[task,...s.custom]})
    return id
  }
  const due=computed<any[]>(()=>s.notes.filter((n:any)=>n.due && n.due<=stamp.value).sort((a:any,b:any)=>a.due.localeCompare(b.due)))
  const cost=computed<number>(()=>s.usage.filter((u:any)=>u.created.startsWith(stamp.value)).reduce((sum:number,u:any)=>sum+u.cost,0))
  return {s,ready,page,param,focus,stamp,message,kind,toast,prompt,role,readUrl,go,ask,ai,save,tasks,completed,next,task,refresh,select,addTask,due,cost}
})

