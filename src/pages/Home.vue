<script setup lang="ts">
import { computed,ref } from 'vue'
import { Sun,Sunset,Moon,ArrowRight,Clock3,BookOpen,ChevronRight,GraduationCap,Box,Layers,Braces,SendHorizontal,FolderGit2,ChartNoAxesCombined,CalendarClock,Target,Sparkles,Flame,Activity,ArrowUpRight,CheckCircle2,CircleHelp } from 'lucide-vue-next'
import { useForge,plusDays,duration,base } from '../store'
import { useDraftMemory } from '../draft'
import Radar from '../Radar.vue'
const f=useForge(),s=f.s,hour=new Date().getHours(),question=ref('')
const questionMemory=useDraftMemory<string>({
 key:'home:question',get:()=>question.value,set:value=>{question.value=typeof value==='string'?value:''},
 isEmpty:value=>!value.trim(),
})
questionMemory.load()
const greeting=hour<6?'夜深了':hour<12?'早上好':hour<14?'中午好':hour<18?'下午好':'晚上好'
const current=computed(()=>s.progress[f.task.id]?.status==='done'&&f.next.length?f.next[0]:f.task)
const stage=computed(()=>s.stages.find((g:any)=>g.id===current.value.stage)||s.stages[0])
const project=computed(()=>s.projects.find((p:any)=>p.id===current.value.project)?.name||stage.value.title)
const days=Math.max(1,Math.round((Date.parse(f.stamp)-Date.parse(s.created.slice(0,10)))/86400000)+1)
const remaining=Math.ceil((Date.parse(s.profile.date)-Date.parse(f.stamp))/86400000)
const week=ref(7)
const weekMemory=useDraftMemory<number>({
 key:'home:week',get:()=>week.value,set:value=>{const n=Number(value);if([7,14,30].includes(n))week.value=n},
 isEmpty:value=>value===7,
})
weekMemory.load()
const dates=computed(()=>Array.from({length:week.value},(_,i)=>plusDays(i+1-week.value)))
const sum=computed(()=>dates.value.reduce((n,x)=>n+(s.time[x]||0),0))
const state=computed(()=>s.progress[current.value.id])
const status=computed(()=>({defense:'继续答辩',revise:'修改提交',active:'继续学习',done:'回顾任务'} as any)[state.value?.status]||'开始学习')
const plan=computed(()=>f.tasks.filter(t=>t.stage===stage.value.id))
const done=computed(()=>plan.value.filter(t=>s.progress[t.id]?.status==='done').length)
const meta:Record<string,any>={exam:[GraduationCap,'purple'],food:[Box,'green'],capstone:[Layers,'blue'],oss:[Braces,'amber']}
const projects=computed(()=>s.projects.filter((p:any)=>p.id!=='oss'||current.value.project==='oss').slice(0,3).map((p:any)=>{
  const tasks=f.tasks.filter(t=>t.project===p.id)
  const complete=tasks.filter(t=>s.progress[t.id]?.status==='done').length
  const active=tasks.some(t=>s.progress[t.id])||current.value.project===p.id
  return {...p,total:tasks.length,complete,active,meta:meta[p.id]||[Box,'blue']}
}))
const tip=computed(()=>{
  if(state.value?.status==='defense')return '提交材料已收到。试着不看代码，用自己的话解释实现原理和验证方式，再完成答辩。'
  if(state.value?.status==='revise')return '上次评审发现了一些需要补充的证据。先看反馈，再补上验证记录，最后独立说明改进原因。'
  if(current.value.id==='A01')return '今天先别急着改代码。找到前端和后端的入口文件，试着画出一条请求从浏览器到数据库的完整路径。'
  return '建议先完成这一步：'+(current.value.steps[state.value?.steps?.length||0]||current.value.criteria[0])+'。记得保留验证过程，答辩时会用到。'
})
function send(){
 const q=question.value.trim()
 question.value=''
 questionMemory.clear()
 f.ask(q||'我想了解「'+current.value.title+'」的第一步，请结合项目给我一点提示。')
}
const top=Math.max(s.profile.hours,...Array.from({length:30},(_,i)=>(s.time[plusDays(-i)]||0)/3600))
</script>
<template>
<div class="page dashboard">
 <div class="between welcome">
  <div>
   <h1 class="row">{{greeting}}，{{s.profile.name}}<component :is="hour<6||hour>=18?Moon:hour<16?Sun:Sunset" class="sun"/></h1>
   <p class="muted">今天是你加入 DevForge 的第 <strong class="mono">{{days}}</strong> 天，{{f.next.length?'继续向'+s.profile.goal+'迈进。':'所有任务已完成，可以回顾训练成果了。'}}</p>
  </div>
  <div class="row wrap welcome-actions">
   <button class="route-link btn" @click="f.go('roadmap')"><Target/>{{remaining>=0?'距离求职目标 '+remaining+' 天':'查看培训路线'}}<ChevronRight/></button>
   <button class="route-link btn" @click="f.go('guide')"><CircleHelp/>使用指南<ChevronRight/></button>
  </div>
 </div>
 <div class="grid">
  <section class="panel main-card">
    <img :src="base+'core.svg'" class="core" alt="">
    <div class="mission">
     <div class="row mission-label"><span><Flame/>今日主线任务</span><span class="id mono">{{current.id}}</span></div>
     <h2>{{current.title}}</h2>
     <div class="row facts"><span><FolderGit2/>{{project}}</span><i></i><span><Clock3/>预计 {{current.minutes%60===0?current.minutes/60+' 小时':current.minutes+' 分钟'}}</span></div>
     <div class="row skills"><span v-for="k in current.skills.slice(0,3)" :key="k">{{k}}</span></div>
     <button class="btn primary start" @click="f.select(current.id)">{{status}}<ArrowRight/></button>
    </div>
    <button class="stage" @click="f.go('roadmap')"><span>阶段 {{String(stage.id).padStart(2,'0')}}<i></i>{{stage.title}}</span><div class="track"><em :style="{width:100*done/(plan.length||1)+'%'}"></em></div><span class="mono">{{done}} / {{plan.length}}</span></button>
  </section>
  <section class="panel guide">
   <div class="between">
    <div class="row"><img :src="base+'mentor.svg'" width="49" alt=""><div><h2>AI 私人导师</h2><small class="muted"><i :class="{live:s.configured}"></i>{{s.configured?'DeepSeek 已配置':'本地课程指导'}}</small></div></div>
    <button class="icon-btn" title="打开导师会话" @click="f.go('mentor')"><ArrowUpRight/></button>
   </div>
   <div class="advice"><h3 class="row"><Sparkles/>今日建议</h3><p>{{tip}}</p></div>
   <form class="ask" @submit.prevent="send"><input placeholder="向导师提问…" v-model="question"><button title="提问"><SendHorizontal/></button></form>
  </section>
  <section class="panel recent">
   <div class="between"><h2>实战项目</h2><button class="link" @click="f.go('projects')">全部项目<ChevronRight/></button></div>
   <button class="project" v-for="p in projects" :key="p.id" @click="f.go('projects',p.id)">
    <span class="tag" :class="p.meta[1]"><component :is="p.meta[0]"/></span>
    <div class="identity"><h3>{{p.id==='capstone'&&s.capstone?s.capstone:p.name}}</h3><p class="muted">{{p.description}}</p></div>
    <span class="tag status" :class="p.complete&&p.complete===p.total?'blue':p.active?'green':''">{{p.complete&&p.complete===p.total?'已完成':p.active?(p.complete||state?'进行中':'当前项目'):p.id==='capstone'&&!s.capstone?'待选题':'未开始'}}</span>
    <div class="progress"><div class="mono">{{p.complete}}<span class="muted"> / {{p.total}}</span></div><div class="track"><em :style="{width:100*p.complete/(p.total||1)+'%'}"></em></div></div>
    <ChevronRight class="muted"/>
   </button>
  </section>
  <section class="panel radar-card"><div class="between"><h2>能力雷达</h2><button class="link" @click="f.go('skills')">能力档案<ChevronRight/></button></div><Radar/></section>
  <section class="panel trends">
    <div class="between"><h2>学习趋势 <span class="muted small">共 {{duration(sum)}}</span></h2><select v-model="week" aria-label="统计周期"><option :value="7">近 7 天</option><option :value="14">近 14 天</option><option :value="30">近 30 天</option></select></div>
    <div class="plot"><div class="labels muted"><span>{{Math.ceil(top)}}h</span><span>{{Math.ceil(top)/2}}h</span><span>0h</span></div><div v-for="(d,i) in dates" :key="d" class="bar" :title="d+' · '+duration(s.time[d]||0)"><em :style="{height:((s.time[d]||0)/3600/Math.ceil(top))*100+'%'}"></em><small v-if="week===7||i%Math.ceil(week/7)===0">{{d===f.stamp?'今天':d.slice(5).replace('-','/')}}</small></div></div>
  </section>
  <section class="panel">
   <div class="between"><h2>待复习 <span class="tag purple mono">{{f.due.length}}</span></h2><button class="link" @click="f.go('knowledge')">知识库<ChevronRight/></button></div>
   <button v-for="n in f.due.slice(0,3)" class="review" :key="n.id" @click="f.go('knowledge',n.id)"><BookOpen/>{{n.title}}<ChevronRight/></button>
   <div v-if="!f.due.length" class="empty stack"><CheckCircle2/><div>暂无到期的复习卡片<br><span class="small">完成答辩后自动安排复习</span></div></div>
  </section>
 </div>
</div>
</template>
<style scoped>
.welcome{margin:0 1px 3px}.welcome h1{font-size:27px;letter-spacing:.3px}.welcome p{margin-top:6px;font-size:13px}.welcome strong{color:var(--lilac)}.welcome .sun{width:26px;height:26px;color:#f9c65d;fill:#f6b64222;stroke-width:2}.welcome-actions{justify-content:flex-end}.route-link{background:var(--panel);color:var(--text);gap:9px}.route-link svg:first-child{color:var(--lilac)}.route-link svg:last-child{color:var(--muted);width:14px}
.grid{display:grid;grid-template-columns:minmax(0,1.94fr) minmax(290px,1fr);gap:19px}.panel h2{font-size:17px;letter-spacing:.2px}
.main-card{overflow:hidden;position:relative;padding:0;display:flex;flex-direction:column;justify-content:space-between;background:linear-gradient(108deg,#1d1c39 0%,#1d1d40 48%,#202159 100%);border:1px solid #48417b;color:#f4f3ff}.main-card:before{content:'';position:absolute;inset:0;background:radial-gradient(circle at 70% 62%,#5c42e453,transparent 44%),radial-gradient(#9994ff39 .75px,transparent .8px);background-size:auto,14px 14px;mask-image:linear-gradient(90deg,transparent 5%,black)}.core{position:absolute;right:-1%;top:0;height:calc(100% - 47px);width:53%;object-fit:contain;pointer-events:none}
.mission{position:relative;padding:25px 27px 23px;max-width:65%}.mission-label{color:#b8aeff;font-size:13px;font-weight:600}.mission-label span,.facts span,.stage span{display:inline-flex;align-items:center;gap:7px}.mission-label svg{fill:#9987ff30;stroke-width:2}.mission-label .id{padding:0 7px;border:1px solid #a499ff45;border-radius:5px;background:#9384ff14;font-size:11px;line-height:18px}.mission h2{font-size:clamp(22px,1.85vw,30px);margin:14px 0 10px}.facts{font-size:13px;color:#c2c4dc;gap:13px}.facts svg{width:16px}.facts i,.stage i{width:1px;background:#a79aff55;height:12px}.skills{margin:16px 0 23px;gap:8px;flex-wrap:wrap}.skills span{background:#aaa6fd15;border:1px solid #a399ff25;border-radius:6px;padding:2px 10px;color:#cbc7f5;font-size:12px}.start{padding:11px 21px;gap:15px;font-size:14px;font-weight:600}.stage{background:#0d0f213b;border-top:1px solid #9c93f72b;display:flex;align-items:center;padding:15px 27px;gap:17px;position:relative;font-size:12px;color:#c8c8e0}.stage:hover{background:#18162b98}.stage span{gap:10px}.track{height:5px;flex:1;background:var(--line);border-radius:7px;overflow:hidden}.main-card .track{background:#484565}.track em{height:100%;display:block;background:linear-gradient(90deg,#6b5aee,#9b8dff);border-radius:7px}
.guide,.radar-card{display:flex;flex-direction:column}.guide{justify-content:space-between;gap:17px}.guide small i{display:inline-block;height:6px;width:6px;border-radius:50%;background:var(--accent);margin:0 6px 2px 0}.guide small i.live{background:var(--green)}.guide h2{margin-bottom:2px}.guide .between img{width:49px;filter:drop-shadow(0 0 11px #7455ed45)}.advice{background:color-mix(in srgb,var(--accent) 7%,var(--panel));border:1px solid color-mix(in srgb,var(--accent) 17%,var(--panel));border-radius:12px;padding:14px 16px;flex:1}.advice h3{font-size:13px;color:var(--lilac);gap:6px}.advice h3 svg{width:15px}.advice p{margin-top:7px;line-height:1.9;font-size:13px;color:color-mix(in srgb,var(--text) 84%,var(--muted))}.ask{position:relative}.ask input{width:100%;padding:11px 50px 11px 13px;font-size:13px;background:var(--sidebar)}.ask button{position:absolute;right:8px;top:7px;width:30px;height:30px;background:#8473ff24;border-radius:7px;color:var(--lilac)}.ask button:hover{background:var(--accent);color:white}
.recent{display:flex;flex-direction:column;padding-bottom:9px}.recent>.between{margin-bottom:9px}.project{flex:1;display:flex;text-align:left;align-items:center;gap:15px;padding:14px 0}.project+.project{border-top:1px solid var(--line)}.project:hover h3{color:var(--lilac)}.project>.tag:first-child{width:45px;height:45px;border-radius:12px;flex-shrink:0}.project>.tag svg{width:24px;height:24px}.identity{min-width:0;flex:1}.identity h3,.identity p{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.identity p{font-size:12px;margin-top:5px}.progress{width:17%;max-width:139px;font-size:12px;margin-left:3%}.progress .track{margin-top:6px}.project .status{font-size:11px;min-width:58px;color:var(--muted)}.project .green{color:var(--green)}.project .blue{color:var(--blue)}.project>svg{width:15px}.trends select{font-size:12px;padding:4px 9px;background:var(--panel)}.trends h2 span{margin-left:10px;font-weight:400}.plot{height:118px;margin:26px 2px 26px 33px;border-top:1px dashed var(--line);border-bottom:1px solid var(--line);display:flex;position:relative}.plot:after{content:'';position:absolute;left:0;top:50%;right:0;border-top:1px dashed var(--line)}.labels{position:absolute;left:-34px;top:-9px;bottom:-9px;display:flex;flex-direction:column;justify-content:space-between;font-size:11px}.bar{flex:1;display:flex;align-items:flex-end;position:relative;justify-content:center}.bar em{background:linear-gradient(#8979ff,#7867ff88);border-radius:5px 5px 0 0;width:50%;max-width:36px;min-height:2px;z-index:1}.bar small{position:absolute;bottom:-26px;color:var(--muted);font-size:11px;white-space:nowrap}.bar:last-child small{color:var(--lilac)}.review{display:flex;align-items:center;gap:10px;width:100%;padding:12px 0;text-align:left}.review svg:last-child{margin-left:auto}.empty{align-items:center}.empty svg{width:30px;height:30px;color:var(--green)}
@media(min-width:1500px){.mission{padding:30px 33px}.stage{padding:18px 33px}.guide{padding:26px}.advice p{font-size:14px}.grid{gap:22px}}
@media(max-width:1170px){.grid{gap:15px;grid-template-columns:minmax(0,1.7fr) minmax(278px,1fr)}.project{gap:11px}.progress{margin:0}.mission{padding:21px;max-width:72%}.stage{padding:14px 20px}.core{right:-5%}.guide{padding:17px}}
@media(max-width:1010px){.grid{grid-template-columns:1fr 280px}.mission h2{font-size:20px}.project .progress{display:none}.main-card .core{top:9%;width:48%;right:-5%}.project{gap:8px}}
@media(max-width:785px){.grid{grid-template-columns:minmax(0,1fr)}.route-link{display:none}.welcome h1{font-size:23px}.mission{padding:21px;max-width:72%}.mission h2{font-size:21px}.welcome p{font-size:12px}.main-card .core{top:0;width:50%}}
@media(max-width:515px){.main-card .core{width:47%;top:12%;right:-7%}.main-card .mission{max-width:100%;padding:19px}.mission h2{font-size:19px}.mission-label{font-size:12px}.facts{font-size:11px}.skills{gap:4px;max-width:65%}.skills span{padding:2px 5px;font-size:10px}.stage{padding:12px 16px;gap:10px;font-size:11px}.project .status{min-width:auto}.start{padding:10px 15px;font-size:13px}.identity h3{font-size:14px}}
</style>
