<script setup lang="ts">
import { computed } from 'vue'
import { axes,chartEvidence } from './metrics'
import {useForge} from './store'
const f=useForge()
const data=computed(()=>chartEvidence(f.s.evidence))
function pt(i:number,pct:number){
  const a=Math.PI*i/3
  return [160+Math.sin(a)*pct*.86,117-Math.cos(a)*pct*.86]
}
const shape=(values:number[])=>values.map((v,i)=>pt(i,v).join(',')).join(' ')
const grid=(n:number)=>shape(Array(6).fill(n))
</script>
<template>
 <div class="radar">
  <svg viewBox="0 0 320 234" role="img" aria-label="六维能力目标与当前实测记录对比">
   <defs><linearGradient id="goal" x2="1" y2="1"><stop stop-color="#9876ff" stop-opacity=".4"/><stop offset="1" stop-color="#5f52fb" stop-opacity=".08"/></linearGradient></defs>
   <g stroke="currentColor" fill="transparent" opacity=".24">
    <polygon v-for="n in [20,40,60,80,100]" :key="n" :points="grid(n)"/>
    <line v-for="(_,i) in axes" :key="i" x1="160" y1="117" :x2="pt(i,100)[0]" :y2="pt(i,100)[1]"/>
   </g>
   <g v-for="([label],i) in axes" :key="label">
    <text :x="pt(i,118)[0]" :y="pt(i,118)[1]" :text-anchor="i%3===0?'middle':i<3?'start':'end'" fill="currentColor" dominant-baseline="middle">{{label}}</text>
   </g>
   <polygon stroke="#9283ff" stroke-width="1.7" :points="shape(data.map(d=>d.target))" fill="url(#goal)"/>
   <circle v-for="(d,i) in data" :key="i" :cx="pt(i,d.target)[0]" :cy="pt(i,d.target)[1]" r="3.2" stroke="#bcb2ff" fill="#8270ff"/>
   <polygon v-if="data.some(d=>d.score!==null)" stroke="var(--green)" stroke-width="2" :points="shape(data.map(d=>d.score||0))" fill="#36d39926"/>
   <template v-for="(d,i) in data" :key="i"><circle v-if="d.score!==null" :cx="pt(i,d.score)[0]" :cy="pt(i,d.score)[1]" r="3" fill="var(--green)"><title>{{axes[i]![0]}} {{d.score}}</title></circle></template>
  </svg>
  <div class="row small muted"><span>训练目标</span><span>{{data.some(d=>d.score!==null)?'评审均分':'当前待评估'}}</span></div>
 </div>
</template>
<style scoped>
.radar{display:flex;flex-direction:column;justify-content:center;align-items:center;flex:1}
.radar svg{width:100%;height:218px;display:block;font-size:12px;color:color-mix(in srgb,var(--muted) 70%,var(--text))}
.row{gap:26px}span:before{display:inline-block;content:'';width:8px;height:8px;border-radius:50%;background:var(--accent);margin-right:7px}span+span:before{background:var(--green)}
</style>
