<script setup lang="ts">
import {computed,defineAsyncComponent,onMounted,onErrorCaptured,reactive,ref,watch,nextTick} from 'vue'
import {LayoutDashboard,PanelsTopLeft,Route,MessagesSquare,Building2,FolderGit2,FlaskConical,BookOpen,ChartNoAxesCombined,Mic,BriefcaseBusiness,Settings2,PanelLeft,CalendarDays,Search,Timer,Coins,Bell,X,Maximize,ArrowUpRight,ChevronsUpDown,CheckCircle2,TriangleAlert,ChevronRight,LogIn,LogOut,LoaderCircle,CircleHelp} from 'lucide-vue-next'
import {useForge,api,apiUrl,today,duration,base,session,logout} from './store'
import Home from './pages/Home.vue'
import GuideContent from './components/GuideContent.vue'
const f=useForge(),s=f.s
const components:Record<string,any>={home:Home}
for(const [path,loader] of Object.entries(import.meta.glob('./pages/*.vue'))){
  const name=path.split('/').pop()!.split('.')[0]!.toLowerCase()
  if(name!=='home')components[name]=defineAsyncComponent(loader as any)
}
const groups=[
  {name:'主线 · 每天用',items:[['home','成长驾驶舱',LayoutDashboard],['workbench','今日工作台',PanelsTopLeft],['roadmap','培训路线',Route],['mentor','AI 私人导师',MessagesSquare]]},
  {name:'配套 · 按需用',items:[['projects','项目中心',FolderGit2],['company','虚拟公司',Building2],['lab','故障实验室',FlaskConical],['knowledge','技术知识库',BookOpen]]},
  {name:'成长与求职 · 后期用',items:[['skills','能力档案',ChartNoAxesCombined],['interview','模拟面试',Mic],['career','求职中心',BriefcaseBusiness]]}
] as {name:string,items:[string,string,any][]}[]
const links:[string,string,any][]=[...groups.flatMap(g=>g.items),['settings','系统设置',Settings2]]
const collapsed=ref(localStorage.getItem('compact')==='1'),mobile=ref(false),dialog=ref(''),q=ref(''),input=ref<HTMLInputElement>()
const unread=computed(()=>s.incidents.filter((i:any)=>!i.read))
const error=ref('')
const guideOpen=ref(false)
function closeGuide(){localStorage.setItem('devforge:guide:seen','1');guideOpen.value=false}
function guideGo(page:string){closeGuide();navigate(page)}
function finishGuide(){closeGuide();navigate('home')}
watch(()=>f.ready,v=>{if(v && localStorage.getItem('devforge:guide:seen')!=='1')guideOpen.value=true},{immediate:true})
const results=computed(()=>{
  const data=links.map(l=>({title:l[1],page:l[0],id:'',type:'页面'}))
  for(const [key,page,type] of [['tasks','workbench','任务'],['notes','knowledge','知识卡片'],['projects','projects','项目'],['jobs','career','岗位'],['chats','mentor','对话']]){
    for(const item of (key==='tasks'?f.tasks:s[key]))data.push({title:item.title||item.name,page,id:item.id,type})
  }
  return data.filter(d=>(d.title+' '+d.id).toLowerCase().includes(q.value.trim().toLowerCase())).slice(0,14)
})
function openSearch(){
  dialog.value='search';q.value='';nextTick(()=>input.value?.focus())
}
function navigate(page:string,id=''){dialog.value='';mobile.value=false;f.go(page,id)}
function toggle(){
  if(innerWidth<900){mobile.value=!mobile.value;return}
  collapsed.value=!collapsed.value;localStorage.setItem('compact',collapsed.value?'1':'0')
}
function fail(e:any){f.toast(e.message||String(e),'error')}
onErrorCaptured((e)=>{fail(e);return false})
watch(()=>s.settings?.theme,v=>document.documentElement.dataset.theme=v)
watch(()=>f.page,()=>{mobile.value=false;dialog.value='';document.title=(links.find(l=>l[0]===f.page)?.[1]||'铸码计划')+' · DevForge'},{immediate:true})
const dateText=computed(()=>new Intl.DateTimeFormat('zh-CN',{year:'numeric',month:'long',day:'numeric',weekday:'long'}).format(new Date(f.stamp+'T12:00')))
const login=reactive({username:'',password:''}),showPassword=ref(false),loginError=ref(''),loggingIn=ref(false)
async function init(){error.value='';try{
  const info=await api('/api/auth/session')
  session.checked=true;session.enabled=!!info.enabled;session.authed=!!info.authenticated;session.user=info.user||''
  if(session.authed)await f.refresh();else f.ready=false
}catch(e:any){session.checked=true;error.value=e.message}}
async function submitLogin(){
  if(loggingIn.value)return
  loginError.value='';loggingIn.value=true
  try{
    const res=await fetch(apiUrl('/api/auth/login'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:login.username.trim(),password:login.password})})
    const data=await res.json().catch(()=>({detail:'登录响应异常，请重试。'}))
    if(!res.ok)throw new Error(data.detail||'登录失败，请重试。')
    session.checked=true;session.enabled=true;session.authed=true;session.user=data.user||login.username.trim();login.password='';loginError.value=''
    await f.refresh()
  }catch(e:any){loginError.value=e.message}finally{loggingIn.value=false}
}
async function signOut(){await logout()}
onMounted(()=>{
  if(location.hash==='#login')history.replaceState(null,'',location.pathname+location.search)
  init()
  window.addEventListener('unhandledrejection',e=>fail(e.reason))
  window.addEventListener('keydown',e=>{
    if(e.key==='Escape'){if(guideOpen.value)closeGuide();mobile.value=false;dialog.value='';f.focus=false}
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openSearch()}
  })
  let last=Date.now(),seen=last
  for(const e of ['keydown','pointerdown','wheel','pointermove'])window.addEventListener(e,()=>seen=Date.now(),{passive:true})
  async function tick(){
    const seconds=Math.floor((Date.now()-last)/1000)
    last=Date.now();f.stamp=today()
    if(f.ready && document.visibilityState==='visible' && Date.now()-seen<300000 && seconds>0 && seconds<90 && ['workbench','mentor','interview','lab','projects','knowledge'].includes(f.page)){
      try{s.time=await api('/api/time',{seconds})}catch{}
    }
  }
  setInterval(tick,30000)
  document.addEventListener('visibilitychange',()=>last=Date.now())
})
</script>
<template>
<div v-if="!session.checked" class="boot stack"><img :src="base+'forge.svg'" width="46"><b>{{error||'正在打开 DevForge'}}</b><button v-if="error" class="btn" @click="init">重新连接</button></div>
<div v-else-if="!session.authed" class="login">
  <form class="login-card stack" @submit.prevent="submitLogin">
    <div class="login-brand"><img :src="base+'forge.svg'" width="48" alt=""><div><h1>DevForge</h1><p>铸码计划 · 个人实战培训系统</p></div></div>
    <p class="muted small">请使用个人账号登录，登录后才能访问学习数据、项目资料与 AI 导师。</p>
    <label class="field">账号<input v-model="login.username" name="username" autocomplete="username" placeholder="请输入账号" maxlength="64" autofocus></label>
    <label class="field">密码<span class="pw"><input v-model="login.password" name="password" :type="showPassword?'text':'password'" autocomplete="current-password" placeholder="请输入密码" maxlength="256"><button type="button" class="icon-btn" :title="showPassword?'隐藏密码':'显示密码'" @click="showPassword=!showPassword">{{showPassword?'隐藏':'显示'}}</button></span></label>
    <p v-if="loginError" class="login-error" role="alert">{{loginError}}</p>
    <button class="btn primary login-btn" type="submit" :disabled="loggingIn||!login.username.trim()||!login.password"><LoaderCircle v-if="loggingIn" class="spin"/><LogIn v-else/>{{loggingIn?'正在登录…':'登 录'}}</button>
  </form>
  <p class="login-foot muted">DevForge · 仅限个人使用</p>
</div>
<div v-else-if="!f.ready" class="boot stack"><img :src="base+'forge.svg'" width="46"><b>{{error||'正在打开 DevForge'}}</b><button v-if="error" class="btn" @click="init">重新连接</button></div>
<div v-else class="shell" :class="{compact:collapsed,mobile,focus:f.focus}">
  <div v-if="mobile" class="scrim" @click="mobile=false"></div>
  <aside class="side">
    <button class="brand" @click="navigate('home')"><img :src="base+'forge.svg'" width="33"><strong>DevForge</strong></button>
    <nav>
      <section v-for="g in groups" :key="g.name">
        <div class="group-name">{{g.name}}</div>
        <button v-for="[route,label,icon] in g.items" :key="route" :class="{active:f.page===route}" :title="label" @click="navigate(route)">
         <component :is="icon"/><span>{{label}}</span><i class="badge" v-if="route==='company' && unread.length">{{unread.length}}</i>
        </button>
      </section>
    </nav>
    <footer>
      <button :class="{active:f.page==='guide'}" title="使用指南" @click="navigate('guide')"><CircleHelp/><span>使用指南</span></button>
      <button :class="{active:f.page==='settings'}" title="系统设置" @click="navigate('settings')"><Settings2/><span>系统设置</span></button>
      <button class="logout" title="退出登录" @click="signOut"><LogOut/><span>退出登录</span></button>
      <button class="account" @click="navigate('settings','profile')"><img :src="base+'avatar.svg'" alt=""><span><b>{{s.profile.name}}</b><small>{{s.profile.goal}}</small></span><ChevronsUpDown/></button>
    </footer>
  </aside>
  <div class="workspace">
   <header v-show="!f.focus" class="top">
    <div class="row"><button class="icon-btn" title="折叠导航" @click="toggle"><PanelLeft/></button><div class="date row"><CalendarDays/>{{dateText}}</div></div>
    <div class="row tools">
     <button class="search-trigger" @click="openSearch"><Search/><span>搜索任务、项目、笔记</span><kbd>Ctrl K</kbd></button>
     <button class="row time" title="今日活跃学习时间" @click="navigate('knowledge','report')"><Timer/>{{duration(s.time[f.stamp]||0)}}</button>
     <button class="row time coin" title="今日 API 费用估算" @click="navigate('settings','api')"><Coins/>¥ {{f.cost.toFixed(2)}}</button>
     <button class="icon-btn" title="使用指南" aria-label="使用指南" @click="navigate('guide')"><CircleHelp/></button>
     <button class="icon-btn bell" aria-label="消息通知" @click="dialog='notifications'"><Bell/><i v-if="unread.length||f.due.length"></i></button>
    </div>
   </header>
   <main :class="{mentor:f.page==='mentor'}"><div class="view"><component :is="components[f.page]||Home" :key="f.page"/></div></main>
  </div>
  <button v-if="f.focus" class="exit btn" @click="f.focus=false"><Maximize/>退出专注</button>
  <button v-if="!f.focus&&f.page!=='mentor'" class="floating" title="询问 AI 私人导师" @click="navigate('mentor')"><MessagesSquare/></button>
  <div v-if="dialog" class="overlay" @click.self="dialog=''"><section class="modal stack">
    <div class="between"><h2>{{dialog==='search'?'全局搜索':'消息通知'}}</h2><button class="icon-btn" @click="dialog=''"><X/></button></div>
    <template v-if="dialog==='search'">
     <input ref="input" v-model="q" placeholder="输入关键词或任务编号…" @keydown.enter="results[0]&&navigate(results[0].page,results[0].id)">
     <div class="results"><button v-for="r in results" :key="r.page+r.id" @click="navigate(r.page,r.id)"><span class="tag">{{r.type}}</span><span>{{r.title}}</span><ArrowUpRight/></button><p v-if="!results.length" class="empty">没有找到相关内容</p></div>
    </template>
    <div v-else class="results">
     <button v-for="i in unread" :key="i.id" @click="navigate('company',i.id)"><span class="tag purple">{{i.role}}</span><span>{{i.title}}</span><ChevronRight/></button>
     <button v-for="n in f.due" :key="n.id" @click="navigate('knowledge',n.id)"><span class="tag amber">待复习</span><span>{{n.title}}</span><ChevronRight/></button>
     <p v-if="!unread.length&&!f.due.length" class="empty">暂时没有新消息</p>
    </div>
  </section></div>
  <div v-if="guideOpen" class="overlay" @click.self="closeGuide"><section class="modal guide-modal stack" role="dialog" aria-modal="true" aria-label="使用指南">
    <div class="between"><h2>3 分钟看懂 DevForge 怎么用</h2><button class="icon-btn" aria-label="关闭引导" @click="closeGuide"><X/></button></div>
    <GuideContent @navigate="guideGo"/>
    <div class="row between wrap">
      <button class="btn ghost" @click="closeGuide">先自己逛逛</button>
      <button class="btn primary" @click="finishGuide">知道了，去成长驾驶舱开始</button>
    </div>
  </section></div>
</div>
<div class="notice row" role="status" v-if="f.message"><TriangleAlert v-if="f.kind==='error'" class="red"/><CheckCircle2 v-else class="green"/>{{f.message}}</div>
</template>
<style scoped>
.boot{height:100dvh;justify-content:center;align-items:center}
.login{height:100dvh;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;padding:24px;background:radial-gradient(900px 520px at 50% -10%,#7c6dff2e,transparent 65%),var(--bg);overflow:auto}
.login-card{width:min(400px,100%);background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:32px 30px 28px;gap:16px;box-shadow:0 24px 80px #0008}
.login-brand{display:flex;align-items:center;gap:14px;margin-bottom:2px}.login-brand img{filter:drop-shadow(0 0 16px #7d6bff66)}.login-brand h1{font-size:25px;letter-spacing:-.4px}.login-brand p{color:var(--muted);font-size:12px;margin-top:2px}
.login-card .field{color:var(--muted);font-size:12px;gap:8px}.login-card input{color:var(--text);width:100%;height:42px;padding:0 12px;font-size:14px}
.pw{position:relative;display:block}.pw input{padding-right:64px}.pw .icon-btn{position:absolute;right:5px;top:5px;width:auto;height:32px;padding:0 9px;font-size:12px;color:var(--muted)}
.login-error{color:var(--red);font-size:12px;background:color-mix(in srgb,var(--red) 9%,transparent);border:1px solid color-mix(in srgb,var(--red) 25%,transparent);border-radius:8px;padding:8px 11px;overflow-wrap:anywhere}
.login-btn{width:100%;min-height:43px;font-size:14px;margin-top:2px}.login-foot{font-size:11px;letter-spacing:.3px}
.spin{animation:spin 1s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}
.shell{display:flex;height:100dvh}.side{width:218px;display:flex;flex-direction:column;border-right:1px solid var(--line);background:var(--sidebar);flex-shrink:0;transition:width .2s;z-index:25}.brand{height:78px;flex-shrink:0;display:flex;align-items:center;padding:0 24px;gap:10px;font-size:23px;letter-spacing:-.9px}.brand strong{font-weight:700}.side nav{overflow-y:auto;flex:1;padding:0 14px;scrollbar-width:none}.side section+section{margin-top:22px}.group-name{font-size:12px;color:var(--muted);padding:6px 14px 9px}.side nav button,.side footer button{display:flex;align-items:center;width:100%;gap:13px;height:43px;padding:0 14px;border-radius:9px;color:color-mix(in srgb,var(--text) 73%,var(--muted));margin-bottom:3px;white-space:nowrap}.side nav button svg,.side footer button svg{color:var(--muted);width:19px;height:19px}.side button:hover{background:var(--raised)}.brand:hover{background:none!important}.side button.active{background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--lilac);font-weight:600}.side button.active svg{color:var(--lilac)}.badge{margin-left:auto;background:#8978ff33;color:var(--lilac);border-radius:6px;font-size:11px;min-width:20px;font-style:normal}.side footer{padding:14px 14px 0}.side footer .account{border-radius:0;border-top:1px solid var(--line);height:76px;text-align:left;gap:10px;padding:0 6px;margin-top:12px;margin-bottom:0}.account img{width:36px;border-radius:50%}.account span{flex:1;min-width:0}.account small,.account b{display:block;text-overflow:ellipsis;overflow:hidden}.account small{color:var(--muted);font-size:11px}.account b{color:var(--text);font-weight:500}
.workspace{flex:1;min-width:0;display:flex;flex-direction:column}.top{height:66px;border-bottom:1px solid var(--line);padding:0 30px 0 23px;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-shrink:0;color:var(--muted);font-size:13px}.date{border-left:1px solid var(--line);padding-left:20px;gap:9px;white-space:nowrap}.date svg,.time svg{width:16px;height:16px}.search-trigger{display:flex;align-items:center;gap:9px;background:var(--panel);border:1px solid var(--line);border-radius:9px;color:var(--muted);padding:7px 10px;width:clamp(220px,20vw,320px);font-size:12px}.search-trigger svg{width:16px}.search-trigger kbd{margin-left:auto;border:1px solid var(--line);border-radius:4px;font:11px/17px var(--mono);padding:0 5px}.tools{gap:22px}.time{gap:7px;white-space:nowrap;font-family:var(--mono);color:var(--text)}.time svg{color:var(--lilac)}.time.coin svg{color:var(--amber)}.bell{position:relative}.bell i{position:absolute;top:5px;right:6px;width:8px;height:8px;background:var(--red);border:1.5px solid var(--bg);border-radius:50%}
main{flex:1;overflow:auto;min-width:0}.view{padding:27px 31px 80px;max-width:1640px;margin:auto}
main.mentor{overflow:hidden}main.mentor .view{height:100%;padding-bottom:20px}
.focus .side{display:none}.focus .view{max-width:1280px}.exit,.floating,.notice{position:fixed;z-index:20;bottom:25px;right:26px}.floating{width:49px;height:49px;border-radius:50%;background:linear-gradient(120deg,#9984ff,#6554e9);border:1px solid #b5abff80;color:white;box-shadow:0 5px 22px #4c3caa55}.floating svg{width:23px;height:23px}.floating:hover{transform:translateY(-2px)}.notice{right:auto;left:50%;transform:translateX(-50%);background:var(--raised);box-shadow:0 4px 24px #0005;padding:13px 20px;border-radius:12px;z-index:500;max-width:90vw;overflow-wrap:anywhere;border:1px solid var(--line)}.results button{border-radius:9px;padding:12px 8px;display:flex;align-items:center;width:100%;text-align:left;gap:10px}.results button:hover{background:var(--raised)}.results button svg{margin-left:auto;color:var(--muted)}
@media(min-width:900px){.compact .side{width:76px}.compact .brand{justify-content:center;padding:0}.compact .side :is(strong,span,.group-name,.badge,.account svg){display:none}.compact .account{justify-content:center}}
@media(max-height:855px){.side nav button,.side footer button{height:37px;margin-bottom:1px}.side section+section{margin-top:13px}.side footer{padding-top:6px}.brand{height:66px}.side footer .account{height:63px;margin-top:6px}}
@media(max-height:760px){.side nav button{height:34px}.side section+section{margin-top:8px}.group-name{padding:4px 14px 6px}}
@media(max-width:1130px){.side{width:186px}.view{padding:22px 22px 78px}.tools{gap:13px}.top{padding:0 18px}.date svg{display:none}}
@media(max-width:990px){.search-trigger{width:auto}.search-trigger span,.search-trigger kbd{display:none}}
@media(max-width:899px){.side{display:none}.mobile .side{display:flex;position:fixed;inset:0 auto 0 0;width:222px}.scrim{position:fixed;inset:0;background:#03040ba8;z-index:24}.top{height:57px}}
@media(max-width:800px){main.mentor{overflow:auto}main.mentor .view{height:auto}}
@media(max-width:640px){.view{padding:18px 14px 82px}.top{gap:5px;padding:0 10px}.tools{gap:10px}.date{font-size:12px;padding:0;border:0}.coin{display:none}.top>div{gap:6px}.time{font-size:11px}.search-trigger{padding:6px;background:none;border:none}.floating{bottom:18px;right:16px}main.mentor .view{padding:18px 14px 14px}}
@media(max-width:385px){.time{display:none}}
.guide-modal{width:min(880px,94vw)}
</style>

