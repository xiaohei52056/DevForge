<script setup lang="ts">
import { ArrowRight } from 'lucide-vue-next'
import { useForge } from '../store'
import GuideContent from '../components/GuideContent.vue'

const f = useForge()
function go(page: string) { f.go(page) }
</script>

<template>
  <div class="page guide-page">
    <header class="page-head">
      <div><h1>使用指南</h1><p class="muted">3 分钟看懂 DevForge：主线流程、每个页面什么时候用、常见问题</p></div>
      <button class="btn primary" @click="f.go('workbench')">去今日工作台<ArrowRight :size="16"/></button>
    </header>
    <section class="panel"><GuideContent @navigate="go" /></section>
  </div>
</template>