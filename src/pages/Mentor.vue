<script setup lang="ts">
import {computed,ref,nextTick,watch,onMounted,onBeforeUnmount} from 'vue'
import {Plus,Send,Trash2,Bookmark,Square,Brain,Settings2,History,X} from 'lucide-vue-next'
import {roles} from './incidents'
import {useForge,markdown,uid,created,plusDays,api,apiUrl,base} from '../store'
const f=useForge(),s=f.s
const selected=ref(f.param||(!f.prompt?s.chats[0]?.id:'')||'')
const chat=computed(()=>s.chats.find((c:any)=>c.id===selected.value))
const modeNotes:any={教学:'原理讲解、例子与检查题',引导:'先提问定位卡点，每次只推进一小步',工作:'结论、步骤、验收标准与证据'}
const roleDuty=computed(()=>roles.find(r=>r.name===role.value)?.duty||'')
const role=ref(f.prompt?f.role:chat.value?.role||'技术导师'),mode=ref(chat.value?.mode||'教学'),hint=ref(chat.value?.hint||0)
const taskId=ref(chat.value?.taskId||f.task.id)
const task=computed(()=>f.tasks.find(t=>t.id===taskId.value)||f.task)
const draft=ref(f.prompt),busy=ref(false),live=ref(''),feed=ref<HTMLElement>(),cloud=ref(s.configured),historyOpen=ref(false)
f.prompt=''
let controller:AbortController|null=null
function stop(){controller?.abort()}
function scroll(){nextTick(()=>{if(feed.value)feed.value.scrollTop=feed.value.scrollHeight})}
function open(id=''){
 if(busy.value)return
 selected.value=id;role.value=chat.value?.role||'技术导师';taskId.value=chat.value?.taskId||f.task.id;mode.value=chat.value?.mode||'教学';hint.value=chat.value?.hint||0;draft.value='';historyOpen.value=false;scroll()
}
function newChat(){open()}
function onKey(e:KeyboardEvent){if(e.key==='Escape')historyOpen.value=false}
watch(()=>f.param,id=>open(id))
onMounted(()=>{scroll();window.addEventListener('keydown',onKey)})
onBeforeUnmount(()=>window.removeEventListener('keydown',onKey))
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
  c={id,role:role.value,taskId:task.value.id,mode:mode.value,hint:hint.value,title:chat.value?.title||text.slice(0,28),created:created(),messages:[...history,{role:'user',content:text,hint:hint.value}]}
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
  c.messages.push({role:'assistant',content:live.value,source:cloud.value?role.value+' · '+mode.value+'模式 · DeepSeek':'本地课程检索'})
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
 <header class="mentor-top">
  <div class="top-title">
   <h1>AI 私人导师</h1>
   <span class="status"><span class="dot" :class="{live:s.configured}"></span>{{s.configured?'DeepSeek 已连接':'本地课程模式'}}</span>
  </div>
  <div class="top-actions">
   <button class="btn sm top-btn primary-soft" :disabled="busy" @click="newChat"><Plus :size="15"/><span>新建对话</span></button>
   <button class="btn sm top-btn" :class="{active:historyOpen}" aria-label="历史对话" @click="historyOpen=!historyOpen"><History :size="15"/><span>历史对话</span><i class="count" v-if="s.chats.length">{{s.chats.length}}</i></button>
   <button v-if="chat" class="icon-btn" :disabled="busy" title="删除当前会话" aria-label="删除当前会话" @click="remove"><Trash2 :size="16"/></button>
   <button class="btn sm top-btn" @click="f.go('settings',s.configured?'memory':'api')"><Settings2 :size="15"/><span>{{s.configured?'长期记忆':'配置 DeepSeek'}}</span></button>
  </div>
 </header>
 <div class="layout">
  <transition name="drawer">
   <div v-if="historyOpen" class="history-layer">
    <div class="history-scrim" @click="historyOpen=false"></div>
    <aside class="history" role="dialog" aria-label="历史对话">
     <div class="history-head">
      <div><strong>历史对话</strong><span class="muted small"> · {{s.chats.length}} 个</span></div>
      <button class="icon-btn" aria-label="关闭历史对话" @click="historyOpen=false"><X :size="17"/></button>
     </div>
     <button class="new-chat" :disabled="busy" @click="newChat"><Plus/><span>新建对话</span></button>
     <div class="history-list">
      <button v-for="c in s.chats" :key="c.id" class="entry" :class="{active:selected===c.id}" :title="c.title" @click="open(c.id)"><span>{{c.title}}</span></button>
      <p class="history-empty muted" v-if="!s.chats.length">还没有对话<br>发送第一条消息后自动保存</p>
     </div>
     <div class="history-foot muted"><span class="dot" :class="{live:s.configured}"></span>{{s.configured?'DeepSeek 已连接':'本地课程模式'}}</div>
    </aside>
   </div>
  </transition>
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
      <div class="msg-meta">{{cloud?role+' · '+mode+'模式 · DeepSeek':'课程助手'}}</div>
      <div class="prose" v-html="markdown(live||'正在整理回复…')"></div>
     </article>
    </div>
   </div>
   <div class="composer-wrap">
    <div class="composer">
     <textarea v-model="draft" :disabled="busy" @keydown.enter.exact="e=>{if(!e.isComposing){e.preventDefault();send()}}" :placeholder="cloud?'向'+role+'提问…（Shift + Enter 换行）':'发消息…（Shift + Enter 换行）'" aria-label="发送消息"></textarea>
     <div class="composer-bar">
      <div class="chips">
       <select v-model="role" :disabled="busy||!cloud" aria-label="导师角色" :title="role+'：'+roleDuty"><option v-for="r in roles" :key="r.name">{{r.name}}</option></select>
       <select v-model="mode" aria-label="指导模式" :title="'当前模式：'+mode+'模式 - '+modeNotes[mode]"><option v-for="m in ['教学','引导','工作']" :key="m" :value="m">{{m}}模式</option></select>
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
    <p class="composer-foot muted">{{cloud?role+' · '+roleDuty+' ｜ '+mode+'模式 · '+modeNotes[mode]+' ｜ 对话将发送至 DeepSeek，请先移除敏感信息。':'离线模式按任务和关键词展示内置讲义，配置 DeepSeek 后可进行自由问答。'}}</p>
   </div>
  </section>
 </div>
</div>
</template>
<style scoped>
.mentor-page{position:relative;height:100%;min-height:0;overflow:hidden;gap:10px}
.mentor-top{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-shrink:0;min-height:38px;padding:0 2px}
.top-title{display:flex;align-items:center;gap:12px;min-width:0}
.top-title h1{font-size:19px;font-weight:650;letter-spacing:-.3px;line-height:1.3;white-space:nowrap}
.status{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted);white-space:nowrap}
.top-actions{display:flex;align-items:center;gap:4px;flex-wrap:wrap;justify-content:flex-end}
.top-btn{border-color:transparent;background:transparent;color:var(--muted);min-height:32px;padding:6px 9px}
.top-btn:hover{background:var(--raised);color:var(--text)}
.top-btn.active{background:color-mix(in srgb,var(--accent) 14%,transparent);color:var(--lilac)}
.top-btn.primary-soft{color:var(--lilac);background:color-mix(in srgb,var(--accent) 12%,transparent)}
.top-btn.primary-soft:hover{background:color-mix(in srgb,var(--accent) 20%,transparent);color:var(--lilac)}
.count{font-style:normal;font-size:11px;line-height:1.4;padding:0 6px;border-radius:999px;background:color-mix(in srgb,var(--accent) 18%,transparent);color:var(--lilac)}
.layout{display:flex;flex:1;min-height:0;min-width:0;overflow:hidden}
.chat{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0}
.feed{flex:1;min-height:0;overflow-y:auto;padding:6px clamp(4px,1.2vw,18px) 16px;scroll-padding-bottom:20px}
.history-layer{position:absolute;inset:0;z-index:40;display:flex}
.history-scrim{position:absolute;inset:0;background:#02030a99;backdrop-filter:blur(2px)}
.history{position:relative;display:flex;flex-direction:column;width:min(300px,86vw);height:100%;min-width:0;min-height:0;overflow:hidden;background:var(--panel);border-right:1px solid var(--line);border-radius:0 18px 18px 0;padding:14px 12px 12px;box-shadow:18px 0 50px #0006}
.history-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:2px 4px 10px 8px;flex-shrink:0}
.history-head strong{font-size:14px;font-weight:600}
.new-chat{display:flex;align-items:center;gap:10px;width:100%;height:40px;padding:0 12px;border-radius:10px;background:var(--raised);border:1px solid transparent;font-size:13px;font-weight:500;text-align:left;flex-shrink:0}
.new-chat svg{width:17px;height:17px;color:var(--lilac)}
.new-chat:not(:disabled):hover{border-color:color-mix(in srgb,var(--accent) 45%,var(--line));color:var(--lilac)}
.history-list{flex:1;min-height:0;overflow-y:auto;display:flex;flex-direction:column;gap:3px;padding-top:8px}
.entry{display:flex;align-items:center;width:100%;padding:10px 11px;border-radius:10px;text-align:left;color:color-mix(in srgb,var(--text) 80%,var(--muted));font-size:13px;line-height:1.45}
.entry span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.entry:hover{background:var(--raised);color:var(--text)}
.entry.active{background:color-mix(in srgb,var(--accent) 15%,transparent);color:var(--lilac);font-weight:600}
.history-empty{font-size:12px;line-height:1.8;padding:8px 10px}
.history-foot{display:flex;align-items:center;gap:7px;font-size:11px;padding:10px 8px 2px;border-top:1px solid var(--line);margin-top:8px;flex-shrink:0}
.dot{width:6px;height:6px;border-radius:50%;background:var(--muted);flex-shrink:0}.dot.live{background:var(--green)}
.drawer-enter-active,.drawer-leave-active{transition:opacity .16s ease}
.drawer-enter-active .history,.drawer-leave-active .history{transition:transform .2s ease}
.drawer-enter-from,.drawer-leave-to{opacity:0}
.drawer-enter-from .history,.drawer-leave-to .history{transform:translateX(-24px)}
.welcome{max-width:760px;min-height:100%;margin:0 auto;padding:24px 0 30px;display:flex;flex-direction:column;justify-content:center;text-align:center}
.welcome-logo img{filter:drop-shadow(0 0 22px #7455ed55)}
.hero-title{font-size:clamp(28px,2.7vw,38px);font-weight:700;letter-spacing:-.8px;line-height:1.25;margin-top:14px}
.welcome-context{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:8px;font-size:13px;color:var(--muted);margin-top:12px}
.welcome-brief{font-size:13px;line-height:1.8;max-width:620px;margin:12px auto 0}
.recommend{display:flex;flex-direction:column;align-items:flex-start;gap:10px;margin-top:32px;text-align:left}
.recommend-label{font-size:12px;color:var(--muted);padding-left:2px}
.suggest{border:1px solid var(--line);background:color-mix(in srgb,var(--panel) 55%,transparent);border-radius:12px;padding:11px 16px;font-size:13px;line-height:1.5;color:color-mix(in srgb,var(--text) 88%,var(--muted));text-align:left;max-width:100%}
.suggest:not(:disabled):hover{border-color:color-mix(in srgb,var(--accent) 55%,var(--line));background:color-mix(in srgb,var(--accent) 8%,var(--panel));color:var(--lilac);transform:translateX(2px)}
.thread{width:100%;max-width:1120px;margin:0 auto;display:flex;flex-direction:column;gap:28px;padding:14px 0 22px}
.msg{display:flex;flex-direction:column;min-width:0}
.msg.user{align-items:flex-end}
.user-bubble{max-width:min(72%,720px);background:var(--raised);border:1px solid var(--line);border-radius:16px 16px 4px 16px;padding:9px 14px 11px}
.msg-meta{font-size:12px;color:var(--muted);margin-bottom:5px;line-height:1.4}
.user-text{white-space:pre-wrap;overflow-wrap:anywhere;line-height:1.78;font-size:14.5px}
.msg.assistant{padding:0}
.msg.assistant .prose{font-size:15px;line-height:1.88}
.msg-actions{display:flex;align-items:center;gap:14px;margin-top:8px}
.streaming .prose{color:color-mix(in srgb,var(--text) 86%,var(--muted))}
.composer-wrap{flex-shrink:0;width:100%;max-width:1120px;margin:0 auto;padding:8px 0 0}
.composer{background:color-mix(in srgb,var(--panel) 88%,transparent);border:1px solid color-mix(in srgb,var(--line) 82%,transparent);border-radius:18px;padding:12px 13px 9px 16px;box-shadow:0 8px 26px #0000002e;transition:border-color .18s,box-shadow .18s;backdrop-filter:blur(8px)}
.composer:focus-within{border-color:color-mix(in srgb,var(--accent) 48%,var(--line));box-shadow:0 8px 26px #00000030,0 0 0 3px color-mix(in srgb,var(--accent) 9%,transparent)}
.composer textarea{display:block;width:100%;min-height:46px;max-height:170px;padding:2px 2px 8px;border:0!important;background:transparent;font-size:14.5px;line-height:1.72;resize:none;outline:none}
.composer textarea:disabled{opacity:.7}
.composer-bar{display:flex;align-items:center;justify-content:space-between;gap:6px 10px;flex-wrap:wrap}
.chips{display:flex;align-items:center;gap:2px;flex-wrap:wrap;min-width:0}
.chips select{height:30px;padding:0 6px;border-radius:8px;border:1px solid transparent;background:transparent;font-size:12px;color:color-mix(in srgb,var(--text) 78%,var(--muted));max-width:150px;cursor:pointer}
.chips select option{background:var(--panel);color:var(--text)}
.chips select:hover{background:var(--raised)}
.chips select:focus-visible{outline:1px solid color-mix(in srgb,var(--accent) 50%,transparent);outline-offset:1px}
.chips select.task{max-width:260px;color:var(--lilac);background:color-mix(in srgb,var(--accent) 9%,transparent);padding:0 8px}
.chips select:disabled{opacity:.55;cursor:not-allowed}
.toggle-chip{display:inline-flex;align-items:center;gap:6px;height:30px;padding:0 8px;border:1px solid transparent;border-radius:8px;font-size:12px;color:var(--muted);cursor:pointer;user-select:none;white-space:nowrap}
.toggle-chip:hover{background:var(--raised)}
.toggle-chip input{width:13px;height:13px;margin:0;accent-color:var(--accent)}
.toggle-chip.on{color:var(--lilac);background:color-mix(in srgb,var(--accent) 11%,transparent)}
.send-area{display:flex;align-items:center;gap:8px;margin-left:auto;flex-shrink:0}
.send-btn{height:36px;min-height:36px;padding:0 18px;border-radius:999px;gap:6px;font-size:13px}
.stop-btn{height:36px;min-height:36px;padding:0 14px;border-radius:999px;font-size:13px;color:var(--text)}
.stop-btn:hover{border-color:color-mix(in srgb,var(--red) 55%,var(--line));color:var(--red)}
.composer-foot{font-size:11px;text-align:center;margin-top:7px;line-height:1.55;color:color-mix(in srgb,var(--muted) 86%,transparent)}
@media(max-width:1050px){.chips select.task{max-width:200px}}
@media(max-width:800px){
 .mentor-page{height:auto;min-height:100%;overflow:visible;gap:8px}
 .mentor-top{padding:0}
 .layout{display:flex;flex-direction:column;height:auto;flex:none;overflow:visible}
 .history-layer{position:fixed;inset:0;z-index:60}
 .history{height:100dvh}
 .chat{height:min(740px,calc(100dvh - 170px));min-height:520px}
 .welcome{padding:18px 0}
}
@media(max-width:640px){
 .mentor-top{align-items:flex-start;flex-wrap:wrap}
 .top-title h1{font-size:17px}
 .top-btn{padding:6px 7px}
}
@media(max-width:560px){
 .thread{gap:22px;padding:8px 0 16px}
 .user-bubble{max-width:90%}
 .composer{padding:11px 11px 9px}
 .chips select{max-width:120px}
 .chips select.task{max-width:160px}
 .hero-title{font-size:27px}
 .composer-foot{font-size:10px}
}
</style>