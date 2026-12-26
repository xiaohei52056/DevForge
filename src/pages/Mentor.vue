<script setup lang="ts">
import {computed,ref,nextTick,watch,onMounted} from 'vue'
import {Plus,Send,Trash2,Bookmark,Square,Brain,Settings2} from 'lucide-vue-next'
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
onMounted(scroll)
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
function useSuggestion(p:string){
 if(busy.value)return
 draft.value=p;mode.value=p.includes('证据')?'工作':p.includes('开始')?'引导':'教学'
 send()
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
<div class="page mentor-page">
 <div class="page-head">
  <h1>AI 私人导师</h1>
  <div class="row">
   <button v-if="chat" class="icon-btn" :disabled="busy" title="删除当前会话" @click="remove"><Trash2/></button>
   <button class="btn ghost" @click="f.go('settings',s.configured?'memory':'api')"><Settings2/>{{s.configured?'长期记忆':'配置 DeepSeek'}}</button>
  </div>
 </div>
 <div class="layout">
  <aside class="history">
   <button class="new-chat" :disabled="busy" @click="open()"><Plus/><span>新建对话</span></button>
   <div class="history-label">历史会话</div>
   <div class="history-list">
    <button v-for="c in s.chats" :key="c.id" class="entry" :class="{active:selected===c.id}" :title="c.title" @click="open(c.id)"><span>{{c.title}}</span></button>
    <p class="history-empty muted" v-if="!s.chats.length">还没有对话<br>发送第一条消息后自动保存</p>
   </div>
   <div class="history-foot muted"><span class="dot" :class="{live:s.configured}"></span>{{s.configured?'DeepSeek 已连接':'本地课程模式'}}</div>
  </aside>
  <section class="chat">
   <div ref="feed" class="feed">
    <div v-if="!chat && !busy" class="welcome">
     <div class="welcome-logo"><img :src="base+'mentor.svg'" width="76" alt=""></div>
     <h2 class="hero-title">有什么我能帮你的吗？</h2>
     <p class="welcome-context"><span class="tag purple">{{cloud?role:'课程助手'}}</span><span>{{task.id}} · {{task.title}}</span></p>
     <p class="welcome-brief muted">{{task.brief}}</p>
     <div class="recommend">
      <div class="recommend-label">为你推荐</div>
      <button class="suggest" v-for="p in ['我该从哪里开始？','讲解核心原理和常见错误','需要提交哪些验收证据？']" :key="p" :disabled="busy" @click="useSuggestion(p)">{{p}}</button>
     </div>
    </div>
    <div v-else class="thread">
     <template v-for="(m,i) in chat?.messages" :key="i">
      <article v-if="m.role==='user'" class="msg user">
       <div class="user-bubble">
        <div class="msg-meta">{{s.profile.name}}<span v-if="m.hint"> · 提示 {{m.hint}} 级</span></div>
        <div class="user-text">{{m.content}}</div>
       </div>
      </article>
      <article v-else class="msg assistant">
       <div class="msg-meta">{{m.source||s.profile.name}}<span v-if="m.hint"> · 提示 {{m.hint}} 级</span></div>
       <div class="prose" v-html="markdown(m.content)"></div>
       <div class="msg-actions"><button class="link" @click="keep(m.content,true)"><Bookmark/>保存笔记</button><button class="link" @click="keep(m.content)"><Brain/>加入记忆</button></div>
      </article>
     </template>
     <article v-if="busy" class="msg assistant streaming">
      <div class="msg-meta">{{cloud?role+' · DeepSeek':'课程助手'}}</div>
      <div class="prose" v-html="markdown(live||'正在整理回复…')"></div>
     </article>
    </div>
   </div>
   <div class="composer-wrap">
    <div class="composer">
     <textarea v-model="draft" :disabled="busy" @keydown.enter.exact="e=>{if(!e.isComposing){e.preventDefault();send()}}" placeholder="发消息…（Shift + Enter 换行）" aria-label="发送消息"></textarea>
     <div class="composer-bar">
      <div class="chips">
       <select v-model="role" :disabled="busy||!cloud" aria-label="导师角色" title="导师角色"><option v-for="r in roles" :key="r.name">{{r.name}}</option></select>
       <select v-model="mode" aria-label="指导模式" title="指导模式"><option v-for="m in ['教学','引导','工作']" :key="m" :value="m">{{m}}模式</option></select>
       <select v-model="taskId" class="task" aria-label="任务上下文" title="任务上下文"><option v-for="t in f.tasks" :key="t.id" :value="t.id">{{t.id}} · {{t.title}}</option></select>
       <select v-model="hint" aria-label="分级提示" title="分级提示"><option v-for="(v,i) in ['自动指导','1 · 方向','2 · 原理','3 · 关键代码','4 · 完整讲解']" :key="v" :value="i">{{v}}</option></select>
       <label class="toggle-chip" :class="{on:cloud}" title="使用 DeepSeek 在线回答"><input type="checkbox" :disabled="!s.configured||busy" v-model="cloud"><span>DeepSeek</span></label>
      </div>
      <div class="send-area">
       <button v-if="busy" class="btn stop-btn" @click="stop"><Square/>停止</button>
       <button v-else class="btn primary send-btn" :disabled="!draft.trim()" @click="send"><Send/>{{cloud?'发送':'查找课程'}}</button>
      </div>
     </div>
    </div>
    <p class="composer-foot muted">{{cloud?'将提问、近期对话、课程和已启用的记忆发送至 DeepSeek，请先移除敏感信息。':'离线模式按任务和关键词展示内置讲义，配置 DeepSeek 后可进行自由问答。'}}</p>
   </div>
  </section>
 </div>
</div>
</template>
<style scoped>
.mentor-page{height:100%;min-height:0;overflow:hidden}
.mentor-page .page-head{flex-shrink:0}
.layout{display:grid;grid-template-columns:236px minmax(0,1fr);gap:16px;flex:1;min-height:0;overflow:hidden}
.history{display:flex;flex-direction:column;min-width:0;min-height:0;background:color-mix(in srgb,var(--panel) 72%,transparent);border:1px solid var(--line);border-radius:18px;padding:14px 12px 12px}
.new-chat{display:flex;align-items:center;gap:10px;width:100%;height:42px;padding:0 12px;border-radius:11px;background:var(--raised);border:1px solid transparent;font-size:13px;font-weight:500;text-align:left;flex-shrink:0}
.new-chat svg{width:17px;height:17px;color:var(--lilac)}
.new-chat:not(:disabled):hover{border-color:color-mix(in srgb,var(--accent) 45%,var(--line));color:var(--lilac)}
.history-label{font-size:12px;color:var(--muted);padding:18px 8px 8px;flex-shrink:0}
.history-list{flex:1;min-height:0;overflow-y:auto;display:flex;flex-direction:column;gap:3px}
.entry{display:flex;align-items:center;width:100%;padding:10px 11px;border-radius:10px;text-align:left;color:color-mix(in srgb,var(--text) 80%,var(--muted));font-size:13px;line-height:1.45}
.entry span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.entry:hover{background:var(--raised);color:var(--text)}
.entry.active{background:color-mix(in srgb,var(--accent) 15%,transparent);color:var(--lilac);font-weight:600}
.history-empty{font-size:12px;line-height:1.8;padding:8px 10px}
.history-foot{display:flex;align-items:center;gap:7px;font-size:11px;padding:10px 8px 2px;border-top:1px solid var(--line);margin-top:8px;flex-shrink:0}
.dot{width:6px;height:6px;border-radius:50%;background:var(--muted);flex-shrink:0}.dot.live{background:var(--green)}
.chat{display:flex;flex-direction:column;min-width:0;min-height:0}
.feed{flex:1;min-height:0;overflow-y:auto;padding:4px 6px 12px}
.welcome{max-width:660px;min-height:100%;margin:0 auto;padding:24px 0 30px;display:flex;flex-direction:column;justify-content:center;text-align:center}
.welcome-logo img{filter:drop-shadow(0 0 22px #7455ed55)}
.hero-title{font-size:clamp(28px,2.7vw,38px);font-weight:700;letter-spacing:-.8px;line-height:1.25;margin-top:14px}
.welcome-context{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:8px;font-size:13px;color:var(--muted);margin-top:12px}
.welcome-brief{font-size:13px;line-height:1.8;max-width:560px;margin:12px auto 0}
.recommend{display:flex;flex-direction:column;align-items:flex-start;gap:10px;margin-top:32px;text-align:left}
.recommend-label{font-size:12px;color:var(--muted);padding-left:2px}
.suggest{border:1px solid var(--line);background:color-mix(in srgb,var(--panel) 55%,transparent);border-radius:12px;padding:11px 16px;font-size:13px;line-height:1.5;color:color-mix(in srgb,var(--text) 88%,var(--muted));text-align:left;max-width:100%}
.suggest:not(:disabled):hover{border-color:color-mix(in srgb,var(--accent) 55%,var(--line));background:color-mix(in srgb,var(--accent) 8%,var(--panel));color:var(--lilac);transform:translateX(2px)}
.thread{max-width:820px;margin:0 auto;display:flex;flex-direction:column;gap:26px;padding:10px 4px 18px}
.msg{display:flex;flex-direction:column;min-width:0}
.msg.user{align-items:flex-end}
.user-bubble{max-width:min(78%,640px);background:var(--raised);border:1px solid var(--line);border-radius:16px 16px 4px 16px;padding:9px 14px 11px}
.msg-meta{font-size:12px;color:var(--muted);margin-bottom:5px;line-height:1.4}
.user-text{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.75;font-size:14px}
.msg.assistant{padding:0 2px}
.msg-actions{display:flex;align-items:center;gap:14px;margin-top:8px}
.streaming .prose{color:color-mix(in srgb,var(--text) 86%,var(--muted))}
.composer-wrap{flex-shrink:0;max-width:860px;width:100%;margin:0 auto;padding-top:8px}
.composer{background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:13px 14px 10px 16px;box-shadow:0 12px 34px #00000038;transition:border-color .18s,box-shadow .18s}
.composer:focus-within{border-color:color-mix(in srgb,var(--accent) 50%,var(--line));box-shadow:0 12px 34px #00000038,0 0 0 3px color-mix(in srgb,var(--accent) 10%,transparent)}
.composer textarea{display:block;width:100%;min-height:48px;max-height:180px;padding:2px 2px 8px;border:0!important;background:transparent;font-size:14px;line-height:1.7;resize:none;outline:none}
.composer textarea:disabled{opacity:.7}
.composer-bar{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.chips{display:flex;align-items:center;gap:7px;flex-wrap:wrap;min-width:0}
.chips select{height:32px;padding:0 10px;border-radius:999px;border:1px solid var(--line);background:var(--bg);font-size:12px;color:color-mix(in srgb,var(--text) 82%,var(--muted));max-width:150px;cursor:pointer}
.chips select.task{max-width:230px}
.chips select:not(:disabled):hover{border-color:color-mix(in srgb,var(--accent) 45%,var(--line))}
.chips select:disabled{opacity:.55;cursor:not-allowed}
.toggle-chip{display:inline-flex;align-items:center;gap:6px;height:32px;padding:0 11px;border:1px solid var(--line);border-radius:999px;font-size:12px;color:var(--muted);cursor:pointer;user-select:none;white-space:nowrap}
.toggle-chip input{width:13px;height:13px;margin:0}
.toggle-chip.on{border-color:color-mix(in srgb,var(--accent) 55%,var(--line));color:var(--lilac);background:color-mix(in srgb,var(--accent) 9%,transparent)}
.send-area{display:flex;align-items:center;gap:8px;margin-left:auto;flex-shrink:0}
.send-btn{height:36px;min-height:36px;padding:0 16px;border-radius:999px;gap:6px;font-size:13px}
.stop-btn{height:36px;min-height:36px;padding:0 14px;border-radius:999px;font-size:13px;color:var(--text)}
.stop-btn:hover{border-color:color-mix(in srgb,var(--red) 55%,var(--line));color:var(--red)}
.composer-foot{font-size:11px;text-align:center;margin-top:9px;line-height:1.6}
@media(max-width:1050px){.layout{grid-template-columns:200px minmax(0,1fr)}.chips select.task{max-width:190px}}
@media(max-width:800px){.mentor-page{height:auto;overflow:visible}.layout{display:flex;flex-direction:column;height:auto;flex:none;overflow:visible}.history{flex-direction:row;align-items:center;padding:9px;gap:8px;overflow:hidden}.new-chat{width:auto;height:36px;flex-shrink:0}.history-label,.history-foot,.history-empty{display:none}.history-list{flex-direction:row;gap:6px;overflow-x:auto;flex:1;min-width:0}.entry{width:auto;max-width:160px;flex-shrink:0;white-space:nowrap;padding:8px 11px}.chat{height:min(720px,calc(100dvh - 190px));min-height:520px}.welcome{padding:18px 0}}
@media(max-width:560px){.thread{padding:6px 0 14px}.user-bubble{max-width:90%}.composer{padding:11px 11px 9px}.chips select{max-width:130px}.chips select.task{max-width:150px}.hero-title{font-size:27px}.composer-foot{font-size:10px}}
</style>