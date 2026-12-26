<script setup lang="ts">
import {computed,ref} from 'vue'
import {Search,ChevronRight,Download,Award,X} from 'lucide-vue-next'
import Radar from '../Radar.vue'
import {useForge,download,today} from '../store'
import {useDraftMemory} from '../draft'
const f=useForge(),s=f.s
const query=ref(''),chosen=ref(''),filter=ref('全部状态')
const levels=['全部状态','未接触','已学习','已练习','AI辅助完成','独立完成','实战验证','待复习']
const filterMemory=useDraftMemory<{query:string,filter:string}>({
 key:'skills:filters',
 get:()=>({query:query.value,filter:filter.value}),
 set:value=>{
  const clean: any=value&&typeof value==='object'?value:{}
  query.value=typeof clean.query==='string'?clean.query:''
  filter.value=typeof clean.filter==='string'&&levels.includes(clean.filter)?clean.filter:'全部状态'
 },
 isEmpty:value=>!value.query&&value.filter==='全部状态',
})
filterMemory.load()
const records=(name:string)=>s.evidence.filter((r:any)=>r.skill===name)
const skills=computed(()=>Array.from(new Set<string>([...s.evidence.map((e:any)=>e.skill),...f.tasks.flatMap(t=>t.skills)])).map(name=>{
 const rows=records(name)
 const tasks=f.tasks.filter(t=>t.skills.includes(name))
 const state=f.due.some(n=>n.category===name)?'待复习':rows[0]?.status||(tasks.some(t=>s.progress[t.id]?.steps?.length)?'已学习':'未接触')
 return {name,state,rows,tasks}
}))
const shown=computed(()=>skills.value.filter(x=>(filter.value===levels[0]||x.state===filter.value)&&x.name.toLowerCase().includes(query.value.toLowerCase())))
const passed=computed(()=>s.submissions.filter((r:any)=>r.status==='done'))
const dims=['需求理解','方案设计','编码执行','问题解决','结果验证']
const average=(i:number)=>Math.round(passed.value.reduce((n:number,r:any)=>n+r.ai[i],0)/passed.value.length)
const active=computed(()=>skills.value.find(x=>x.name===chosen.value))
function exportFile(){
 download('能力档案-'+today()+'.md','# '+s.profile.name+' · 能力档案\n\n'+s.evidence.map((r:any)=>'## '+r.skill+' · '+r.status+'\n\n'+r.taskId+' / '+r.created+' / '+r.score+' 分\n\n'+r.detail).join('\n\n'))
}
</script>
<template>
<div class="page">
 <div class="page-head"><div><h1>能力档案</h1><p>已完成 {{f.completed.length}} 项训练，积累 {{s.evidence.length}} 条能力证据</p></div><button class="btn" @click="exportFile"><Download/>导出证据</button></div>
 <div class="grid">
  <section class="panel"><h2>工程能力</h2><Radar/></section>
  <section class="panel stack"><h2>独立完成与 AI 协作</h2>
   <p class="muted small">按通过答辩时填写的工作占比统计，左侧为个人，右侧为 AI。占比不代表技术得分。</p>
   <div class="row meter" v-for="(d,i) in dims" :key="d"><span>{{d}}</span><b>{{passed.length?100-average(i)+'%':'—'}}</b><div><i v-if="passed.length" :style="{width:100-average(i)+'%'}"></i></div><span class="purple">{{passed.length?average(i)+'%':'待评估'}}</span></div>
   <p class="small muted">已使用 {{s.chats.flatMap((c:any)=>c.messages).filter((m:any)=>m.hint).length}} 次分级提示 · {{s.evidence.filter((r:any)=>r.status==='实战验证').length}} 条实战验证记录</p>
  </section>
 </div>
 <section class="panel stack">
  <div class="page-head"><h2>技能与证据</h2><div class="row"><input placeholder="搜索技能" v-model="query"><select v-model="filter"><option v-for="level in levels" :key="level">{{level}}</option></select></div></div>
  <p class="small muted">雷达图展示相关评审均分。独立完成与 AI 辅助来自自报，实战验证需要关联测试成功并通过模型答辩。</p>
  <div class="cards"><button v-for="item in shown" :key="item.name" class="between" @click="chosen=item.name"><span>{{item.name}}</span><span class="tag" :class="item.state==='未接触'?'muted':item.state==='待复习'?'amber':'green'">{{item.state}}</span></button></div>
  <p v-if="!shown.length" class="empty">没有匹配的技能</p>
 </section>
 <div v-if="active" class="overlay" @click.self="chosen=''"><section class="modal stack">
  <div class="between"><h2>{{active.name}} · {{active.state}}</h2><button class="icon-btn" @click="chosen=''"><X/></button></div>
  <p v-if="!active.rows.length" class="muted">尚无验收记录，可从关联任务开始。</p>
  <article v-for="r in active.rows" :key="r.id"><h3><Award/> {{r.status}} · {{r.score}} 分</h3><p class="small muted">{{r.taskId}} · {{r.created}}</p><p style="white-space:pre-wrap">{{r.detail}}</p>
  <button class="link" @click="r.taskId.startsWith('BUG')?f.go('lab'):f.go('workbench',r.taskId)">查看训练记录<ChevronRight/></button></article>
  <h3>关联任务</h3><button class="btn" v-for="t in active.tasks" :key="t.id" @click="f.go('workbench',t.id)">{{t.id}} · {{t.title}}</button>
 </section></div>
</div>
</template>
<style scoped>
.grid{display:grid;grid-template-columns:2fr 3fr;gap:18px}.meter span{width:70px}.meter b{color:var(--green);min-width:44px;text-align:right}.meter div{flex:1;height:8px;border-radius:10px;overflow:hidden;background:var(--line)}.meter div:has(i){background:var(--accent)}.meter i{display:block;background:var(--green);height:100%}.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(195px,1fr));gap:10px}.cards button{border:1px solid var(--line);border-radius:10px;padding:13px}.cards button:hover{background:var(--raised)}article{padding:12px;background:var(--raised);border-radius:10px}.row input{width:155px}@media(max-width:780px){.grid{grid-template-columns:1fr}.row input{width:130px}}
</style>
