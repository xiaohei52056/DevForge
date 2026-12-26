<script setup lang="ts">
import {computed,ref,nextTick,watch} from 'vue'
import {Plus,Send,Trash2,Bookmark,Square,Brain,BookOpen,Settings2} from 'lucide-vue-next'
import {roles} from './incidents'
import {useForge,markdown,uid,created,plusDays,api,apiUrl,base} from '../store'
const f=useForge(),s=f.s
const selected=ref(f.param||(!f.prompt?s.chats[0]?.id:'')||'')
const chat=computed(()=>s.chats.find((c:any)=>c.id===selected.value))
const role=ref(f.prompt?f.role:chat.value?.role||'技术导师'),mode=ref('教学'),hint=ref(0)
const taskId=ref(chat.value?.taskId||f.task.id)
const task=computed(()=>f.tasks.find(t=>t.id===taskId.value)||f.task)
const draft=ref(f.prompt),busy=ref(false),live=ref(''),feed=ref<HTMLElement>(),cloud=ref(s.configured)
f.prompt=''
let controller:AbortController|null=null
function stop(){controller?.abort()}
function scroll(){nextTick(()=>{if(feed.value)feed.value.scrollTop=feed.value.scrollHeight})}
function open(id=''){
 if(busy.value)return
 selected.value=id;role.value=chat.value?.role||'技术导师';taskId.value=chat.value?.taskId||f.task.id;draft.value='';hint.value=0;scroll()
}
watch(()=>f.param,id=>open(id))
function local(q:string){
 const t=task.value
 const match=f.tasks.find(x=>q.includes(x.id)||q.includes(x.title))||f.tasks.find(x=>x.skills.some((k:string)=>k.length>2&&q.includes(k)))||t
 const steps=match.steps.map((x:string,i:number)=>(i+1)+'. '+x).join('\n')
 const prompt='**'+match.title+'**\n\n'
 if(hint.value===1||(!hint.value&&mode.value==='引导'))return prompt+match.steps[0]+'。\n\n先想一想，'+match.question
 if(hint.value===2)return prompt+match.lesson.split('### 关键流程')[0]
 if(hint.value===3)return prompt+(match.lesson.split('### 参考片段')[1]||steps)
 if(!hint.value&&mode.value==='工作')return prompt+match.brief+'\n\n'+steps+'\n\n验收时请提供以下证据\n\n- '+match.criteria.join('\n- ')
 return prompt+match.lesson+'\n\n### 实操步骤\n'+steps+'\n\n'+match.question
}
async function send(){
 const text=draft.value.trim()
 if(!text||busy.value)return
 busy.value=true;live.value='';draft.value=''
 const ctrl=new AbortController();controller=ctrl
 let id='',history:any[]=[],c:any=null
 const persist=()=>f.save({chats:[c,...s.chats.filter((x:any)=>x.id!==id)]})
 try{
  id=selected.value||uid()
  history=chat.value?.messages||[]
  c={id,role:role.value,taskId:task.value.id,title:chat.value?.title||text.slice(0,28),created:created(),messages:[...history,{role:'user',content:text,hint:hint.value}]}
  await persist();selected.value=id;scroll()
  if(cloud.value){
   const res=await fetch(apiUrl('/api/chat'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt:text,role:role.value,taskId:task.value.id,mode:mode.value,hint:hint.value,history:history.slice(-12),pro:['高级工程师','技术负责人'].includes(role.value)}),signal:ctrl.signal})
   if(!res.ok||!res.body)throw Error('请求失败，请检查输入长度或本地服务。')
   const reader=res.body.pipeThrough(new TextDecoderStream()).getReader()
   let buffer='',done=false
   while(true){
    const part=await reader.read();if(part.done)break
    const rows=(buffer+part.value).split('\n');buffer=rows.pop()||''
    for(const row of rows){
     if(!row.startsWith('data: '))continue
     const data=JSON.parse(row.slice(6))
     if(data.error)throw Error(data.error)
     if(data.done)done=true
     live.value+=data.text||'';scroll()
    }
   }
   if(!done)throw Error('回复中断，请重试')
  }else live.value=local(text)
  c.messages.push({role:'assistant',content:live.value,source:cloud.value?role.value+' · DeepSeek':'本地课程检索'})
  await persist()
  if(cloud.value)s.usage=(await api('/api/state')).usage
 }catch(e:any){
  draft.value=text;f.toast(e.name==='AbortError'?'已停止回复':e.message,'error')
  if(c)await f.save({chats:history.length?[{...c,messages:history},...s.chats.filter((x:any)=>x.id!==id)]:s.chats.filter((x:any)=>x.id!==id)})
  if(!history.length)selected.value=''
 }finally{if(controller===ctrl)controller=null;busy.value=false;live.value='';scroll()}
}
async function keep(content:string,note=false){
 if(note)await f.save({notes:[{id:uid(),title:chat.value.title,created:created(),category:'项目经验',due:plusDays(1),interval:1,text:content},...s.notes]})
 else await f.save({memories:[{id:uid(),text:content,created:created()},...s.memories]})
 f.toast(note?'已加入知识库':'已加入长期记忆')
}
async function remove(){
 if(!confirm('删除当前会话及其消息？'))return
 await f.save({chats:s.chats.filter((c:any)=>c.id!==selected.value)});open()
}
</script>
<template>
<div class="page">
 <div class="page-head"><h1>AI 私人导师</h1><button class="btn" @click="f.go('settings',s.configured?'memory':'api')"><Settings2/>{{s.configured?'长期记忆':'配置 DeepSeek'}}</button></div>
 <div class="layout">
  <section class="panel stack history">
   <button class="btn primary" :disabled="busy" @click="open()"><Plus/>新建对话</button>
   <div class="small muted">历史会话</div>
   <button v-for="c in s.chats" :key="c.id" class="entry" :class="{active:selected===c.id}" @click="open(c.id)">{{c.title}}</button>
   <p class="small muted" v-if="!s.chats.length">发送第一条消息后自动保存。</p>
  </section>
  <section class="panel stack chat">
   <div class="row wrap">
    <select v-model="role" :disabled="busy||!cloud" aria-label="导师角色"><option v-for="r in roles" :key="r.name">{{r.name}}</option></select>
    <select v-model="mode" aria-label="指导模式"><option v-for="m in ['教学','引导','工作']" :key="m" :value="m">{{m}}模式</option></select>
    <select v-model="taskId" class="task" aria-label="任务上下文"><option v-for="t in f.tasks" :key="t.id" :value="t.id">{{t.id}} · {{t.title}}</option></select>
    <button v-if="chat" class="icon-btn" :disabled="busy" @click="remove" title="删除会话"><Trash2/></button>
   </div>
   <div ref="feed" class="feed stack">
    <div v-if="!chat" class="intro stack"><img :src="base+'mentor.svg'" width="72"><h2>{{cloud?role:'课程助手'}} · {{task.title}}</h2><p class="muted">{{task.brief}}</p>
      <button class="btn" v-for="p in ['我该从哪里开始？','讲解核心原理和常见错误','需要提交哪些验收证据？']" :key="p" @click="draft=p;mode=p.includes('证据')?'工作':p.includes('开始')?'引导':'教学'">{{p}}</button>
    </div>
    <article v-for="(m,i) in chat?.messages" :key="i" :class="m.role">
     <div class="small muted">{{m.source||s.profile.name}} {{m.hint?'· 提示 '+m.hint+' 级':''}}</div>
     <div class="prose" v-html="markdown(m.content)"></div>
     <div class="row" v-if="m.role==='assistant'"><button class="link" @click="keep(m.content,true)"><Bookmark/>保存笔记</button><button class="link" @click="keep(m.content)"><Brain/>加入记忆</button></div>
    </article>
    <div v-if="busy" class="prose" v-html="markdown(live||'正在整理回复…')"></div>
   </div>
   <div class="stack composer">
    <textarea v-model="draft" :disabled="busy" @keydown.enter.exact="e=>{if(!e.isComposing){e.preventDefault();send()}}" placeholder="输入问题或粘贴已脱敏的代码、日志，Shift + Enter 换行"></textarea>
    <div class="between wrap"><div class="row wrap"><select v-model="hint" aria-label="分级提示"><option v-for="(v,i) in ['自动指导','1 · 方向','2 · 原理','3 · 关键代码','4 · 完整讲解']" :key="v" :value="i">{{v}}</option></select>
     <label><input type="checkbox" :disabled="!s.configured||busy" v-model="cloud">DeepSeek</label></div>
     <button v-if="busy" class="btn" @click="stop"><Square/>停止</button><button v-else class="btn primary" :disabled="!draft.trim()" @click="send"><Send/>{{cloud?'发送':'查找课程'}}</button>
    </div>
    <p class="small muted">{{cloud?'将提问、近期对话、课程和已启用的记忆发送至 DeepSeek，请先移除敏感信息。':'离线模式按任务和关键词展示内置讲义，配置 DeepSeek 后可进行自由问答。'}}</p>
   </div>
  </section>
 </div>
</div>
</template>
<style scoped>
.layout{display:grid;grid-template-columns:210px minmax(0,1fr);gap:18px;height:max(585px,calc(100dvh - 185px))}.history,.feed{overflow:auto}.history{padding:16px}.entry{white-space:nowrap;text-overflow:ellipsis;overflow:hidden;padding:8px;border-radius:7px;text-align:left;flex-shrink:0}.entry:hover,.active,.user{background:var(--raised)}.chat{min-height:0}.feed{flex:1;padding:12px 5px}.wrap{flex-wrap:wrap}.task{flex:1;max-width:340px;min-width:115px}select{padding:7px 9px;font-size:13px}.intro{align-items:center;max-width:550px;text-align:center;margin:auto}.intro p{margin-bottom:8px}.user{align-self:flex-end;padding:10px 15px;border-radius:12px;max-width:90%}.assistant{border-bottom:1px solid var(--line);padding-bottom:12px}.prose{margin:6px 0 12px}.composer{gap:9px}.composer textarea{min-height:72px}.history .btn{flex-shrink:0}
@media(max-width:850px){.layout{display:flex;flex-direction:column;height:auto}.history{flex-direction:row;align-items:center;padding:10px}.history>*{white-space:nowrap}.entry{max-width:155px}.chat{height:720px}.task{max-width:100%}}
</style>
