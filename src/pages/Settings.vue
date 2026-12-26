<script setup lang="ts">
import {ref,computed,watch} from 'vue'
import {useForge,api,uid,created,download,today,logout} from '../store'
import {Save,Trash2,Download,Plus,Check,LogOut} from 'lucide-vue-next'
import {DEEPSEEK_MODELS} from '../models'
import {useDraftMemory} from '../draft'
const f=useForge(),s=f.s
const tabs:Record<string,string>={profile:'个人档案',api:'DeepSeek 与预算',memory:'长期记忆',data:'数据管理'}
const tab=ref(f.param||'profile'),profile=ref({...s.profile}),settings=ref({...s.settings}),key=ref(''),memo=ref(''),reset=ref(''),busy=ref(false)
const memories=ref<any[]>(structuredClone(JSON.parse(JSON.stringify(s.memories))))
const settingsMemory=useDraftMemory<any>({
 key:'settings:draft',
 get:()=>({profile:profile.value,settings:settings.value,memories:memories.value}),
 set:value=>{
  const clean: any=value&&typeof value==='object'?value:{}
  if(clean.profile&&typeof clean.profile==='object')profile.value={...profile.value,...clean.profile}
  if(clean.settings&&typeof clean.settings==='object')settings.value={...settings.value,...clean.settings}
  if(Array.isArray(clean.memories))memories.value=clean.memories
 },
 delay:180,
})
settingsMemory.load()
const memoMemory=useDraftMemory<string>({
 key:'settings:memo',get:()=>memo.value,set:value=>{memo.value=typeof value==='string'?value:''},
 isEmpty:value=>!value.trim(),delay:150,
})
memoMemory.load()
function addMemo(){
 const text=memo.value.trim()
 if(!text)return
 memories.value.unshift({id:uid(),created:created(),text})
 memo.value=''
 memoMemory.clear()
}
const month=computed(()=>s.usage.filter((r:any)=>r.created.startsWith(today().slice(0,7))).reduce((a:number,r:any)=>a+r.cost,0))
watch(()=>f.param,id=>tab.value=id||'profile')
async function save(){
 busy.value=true
 try{
 await f.save({profile:profile.value,settings:settings.value,memories:memories.value})
 if(key.value){await api('/api/key',{key:key.value});key.value='';s.configured=true}
 settingsMemory.clear()
 f.toast('已保存设置')
 }finally{busy.value=false}
}
async function removeKey(){
 if(!confirm('移除本地保存的 DeepSeek 密钥？'))return
 await api('/api/key',{remove:true});s.configured=false;key.value=''
}
async function backup(){download('DevForge-'+today()+'.json',JSON.stringify(await api('/api/export')))}
async function restore(e:Event){
 const node=e.target as HTMLInputElement,file=node.files?.[0];node.value=''
 if(file&&confirm('仅导入自己的可信备份。将覆盖当前学习数据、项目路径和设置，继续吗？')){
  await api('/api/restore',JSON.parse(await file.text()));settingsMemory.clear();memoMemory.clear();location.reload()
 }
}
async function clear(){
 if(confirm('永久清空学习档案与历史？项目源文件、API 设置和用量将保留。')){
 await api('/api/reset',{confirm:reset.value});settingsMemory.clear();memoMemory.clear();location.reload()
 }
}
</script>
<template>
<div class="page">
 <div class="page-head"><h1>系统设置</h1><div class="row"><button v-if="tab!=='data'" class="btn primary" :disabled="busy" @click="save"><Save/>保存设置</button><button class="btn" @click="logout"><LogOut/>退出登录</button></div></div>
 <div class="row tabs"><button v-for="(label,id) in tabs" :key="id" class="btn" :class="{primary:tab===id}" @click="f.go('settings',String(id))">{{label}}</button></div>
 <section v-if="tab==='profile'" class="panel stack">
  <h2>学习档案</h2>
  <div class="grid"><label v-for="[k,title,type] in [['name','昵称','text'],['goal','职业目标','text'],['city','目标城市','text'],['date','目标签约日期','date']]" :key="k" class="field">{{title}}<input v-model="profile[k]" :type="type"></label>
   <label class="field">每日学习目标（小时）<input type="number" min=".5" max="24" step=".5" v-model.number="profile.hours"></label>
   <label class="field">界面主题<select v-model="settings.theme"><option value="dark">深空黑</option><option value="light">浅色</option></select></label>
  </div>
  <label class="field">技术基础与学习偏好<textarea v-model="profile.bio"></textarea></label>
  <label><input type="checkbox" v-model="settings.events"> 自动安排模拟工作事件</label>
  <label><input type="checkbox" v-model="settings.memory"> 允许导师参考职业目标、个人背景、近期记忆和相关笔记</label>
 </section>
 <template v-if="tab==='api'">
  <section class="panel stack">
   <div class="between"><h2>DeepSeek API</h2><span class="tag" :class="s.configured?'green':'amber'">{{s.envKey?'环境变量管理':s.configured?'已配置':'未配置'}}</span></div>
   <label v-if="!s.envKey" class="field">API Key<input type="password" v-model="key" autocomplete="off" :placeholder="s.configured?'已保存，留空保持不变':'sk-…'"></label>
   <div class="between"><p class="muted small">密钥仅由本机后端保管，不包含在备份里。调用时会向 DeepSeek 发送问题和相关上下文。</p><button v-if="s.configured&&!s.envKey" class="btn danger sm" @click="removeKey">移除密钥</button></div>
   <div class="grid">
    <label class="field">教学模型<select v-model="settings.model"><option v-for="m in DEEPSEEK_MODELS" :key="m.id" :value="m.id">{{m.name}} · {{m.note}}</option></select></label>
    <label class="field">评审与面试模型<select v-model="settings.pro"><option v-for="m in DEEPSEEK_MODELS" :key="m.id" :value="m.id">{{m.name}} · {{m.note}}</option></select></label>
    <label v-for="[field,label] of [['budget','月预算（元，0 暂停付费调用）'],['limit','上下文上限（2,000 ~ 100,000 字符）'],['tokens','单次输出上限（128 ~ 16,000 tokens）'],['inPrice','DeepSeek-V4.1-Flash 输入单价'],['outPrice','DeepSeek-V4.1-Flash 输出单价'],['proIn','DeepSeek-V4-Pro 输入单价'],['proOut','DeepSeek-V4-Pro 输出单价']]" :key="field" class="field">{{label}}<input type="number" v-model.number="settings[field]" min="0" step="any"></label>
   </div>
   <label><input type="checkbox" v-model="settings.cache"> 缓存相同上下文的重复问题</label>
   <p class="muted small">单价按每百万 tokens 人民币计，默认按高峰价保守估算，不抵扣供应商缓存折扣。实际扣款以 <a href="https://api-docs.deepseek.com/zh-cn/quick_start/pricing/" target="_blank" rel="noopener">DeepSeek 账单</a> 为准。</p>
  </section>
  <section class="panel stack"><h2>本月估算 ¥ {{month.toFixed(4)}} / {{s.settings.budget}}</h2><p v-if="!s.usage.length" class="muted">暂无模型调用记录</p>
   <div class="between" v-for="u in s.usage.slice(0,50)" :key="u.created"><span>{{u.created.replace('T',' ')}} · {{u.role}}</span><span>{{u.model}} · ¥ {{u.cost.toFixed(5)}}</span></div></section>
 </template>
 <section v-if="tab==='memory'" class="panel stack"><h2>导师记忆</h2><p class="muted">每次答辩后自动记录。修改或删除后，点击保存设置。</p>
  <div class="row"><input v-model="memo" placeholder="想让导师记住什么？"><button class="btn" :disabled="!memo.trim()" @click="addMemo"><Plus/>添加</button></div>
  <div v-for="(m,i) in memories" :key="m.id" class="row"><textarea v-model="m.text"></textarea><button class="icon-btn" title="删除记忆" @click="memories.splice(i,1)"><Trash2/></button></div>
 </section>
 <template v-if="tab==='data'">
  <section class="panel stack"><h2>本地备份与恢复</h2><p class="muted">备份包含个人资料、项目路径、对话和提交附件。请妥善保管。恢复将替换当前学习数据。</p>
   <div class="row tabs"><button class="btn primary" @click="backup"><Download/>导出 JSON 备份</button><label class="btn">从备份恢复<input type="file" hidden accept=".json" @change="restore"></label></div></section>
  <section class="panel stack"><h2 class="red">重置训练</h2><p>输入“清空学习数据”以重建个人档案，移除所有训练记录、会话与项目关联。原工程文件不受影响。</p>
  <div class="row"><input v-model="reset"><button class="btn danger" :disabled="reset!=='清空学习数据'" @click="clear">清空学习数据</button></div></section>
 </template>
</div>
</template>
<style scoped>
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}.tabs{flex-wrap:wrap}.row input,.row textarea{flex:1}.panel{gap:20px;max-width:1060px}.field{color:var(--muted)}.field :is(input,select,textarea){color:var(--text)}@media(max-width:600px){.grid{grid-template-columns:1fr}}
</style>
