<script setup lang="ts">
import { ListChecks, Send, MessageSquareText, History, CircleHelp } from 'lucide-vue-next'

defineEmits<{ (e: 'navigate', page: string): void }>()

const steps = [
  { icon: ListChecks, name: '① 任务课堂', text: '在「今日工作台」读业务背景和讲义，按右栏「动手清单」实际动手。' },
  { icon: Send, name: '② 提交验收', text: '写「分析与实现」（≥30 字）和「验证证据」（≥15 字，或附件 / 运行记录），按验收标准逐条对照。' },
  { icon: MessageSquareText, name: '③ 项目答辩', text: '回答技术负责人的一道追问（≥20 字）；70 分及以上即通过。' },
  { icon: History, name: '④ 通过之后', text: '系统自动生成知识库复习卡片和能力档案证据；在「提交记录」回看每次材料与评分。' },
]

const pages = [
  { name: '成长驾驶舱', route: 'home', group: '主线', use: '每天先来这里：看今日主线任务和每日建议，点「开始学习」。' },
  { name: '今日工作台', route: 'workbench', group: '主线', use: '一个任务的 4 步都在这里完成：任务课堂 → 提交验收 → 项目答辩 → 提交记录。' },
  { name: '培训路线', route: 'roadmap', group: '主线', use: '看 5 个阶段、50 个任务的完整地图；切换任务、添加自建任务、选简历项目方向。' },
  { name: 'AI 私人导师', route: 'mentor', group: '主线', use: '卡住随时问，可选角色和模式，也能发截图。' },
  { name: '项目中心', route: 'projects', group: '配套', use: '只读看源码、Git 提交历史，在副本里跑测试；公网版关联 GitHub 仓库。' },
  { name: '虚拟公司', route: 'company', group: '配套', use: '模拟同事发来的工作消息：可直接回复练沟通，也可「转为专项训练」。' },
  { name: '故障实验室', route: 'lab', group: '配套', use: '15 个本地故障演练：复现问题 → 选修复方案 → 回归通过 → 写复盘。' },
  { name: '技术知识库', route: 'knowledge', group: '配套', use: '答辩后自动生成复习卡片，也可以自己记笔记、自评下次复习时间。' },
  { name: '能力档案', route: 'skills', group: '后期', use: '看技能雷达、能力证据和 AI 协作占比。' },
  { name: '模拟面试', route: 'interview', group: '后期', use: '拿真实项目练面试表达，可接 DeepSeek 追问。' },
  { name: '求职中心', route: 'career', group: '后期', use: '录入岗位 JD、分析技能差距、准备简历、跟踪投递。' },
  { name: '系统设置', route: 'settings', group: '设置', use: '改昵称、目标、每日时长，配置 DeepSeek，备份或恢复数据。' },
]

const faq = [
  ['「提交验收」按钮为什么是灰的？', '看按钮上方的自查清单：分析与实现 ≥ 30 字；验证证据 ≥ 15 字，或添加附件、关联一条运行记录。两项都满足按钮才可点。答辩按钮则要求回答 ≥ 20 字。'],
  ['动手清单勾不勾有区别吗？', '动手清单只用来自己追踪进度，不勾也能提交；提交后系统会自动全部打勾。真正决定是否通过的是提交材料和答辩。'],
  ['答辩为什么没通过？', '本地规则 70 分通过：材料要包含任务相关关键词和具体的路径 / 输出 / 验证记录，答辩（≥20 字）要说清因果、排查顺序或判断依据。失败时看「提交记录」里的缺项提示，补齐后重新提交。'],
  ['「验证证据」写什么？', '粘贴脱敏的命令输出、测试日志、代码差异、文件路径或观察记录；也可以添加附件（文本、日志或截图，合计 2 MB 内），或在项目中心跑一次测试后在表单里「关联工具实测」。'],
  ['把消息「转为专项训练」后去哪了？', '它会成为一个「专项训练」任务，出现在今日工作台，以及培训路线对应阶段的「专项补强」分组里；回到虚拟公司点「查看训练」也能直接进入。'],
  ['为什么有的任务没有讲义？', '只有内置课程任务（A01–E06）带完整讲义。事件处置专项和自建专项用「业务背景 + 动手清单 + 验收标准」说明要做什么；从虚拟公司新转的任务会自动带上事件背景和处置清单。'],
  ['要配置 DeepSeek 吗？', '不配置也能用完整流程：本地规则检查材料完整性和答辩结构。配置后（系统设置，或公网服务器托管的环境变量）可启用 DeepSeek 评审与更细的追问，AI 导师也才能自由问答。'],
  ['学习数据存在哪里？', '本地版在 data/forge.sqlite3；公网版在服务器 /opt/devforge/data/forge.sqlite3。系统设置里可以导出 / 恢复 JSON 备份。'],
]
</script>

<template>
  <div class="guide stack">
    <section class="guide-block">
      <h3>一个任务怎么走完（主线 4 步）</h3>
      <ol class="flow-grid">
        <li v-for="step in steps" :key="step.name">
          <span class="fi"><component :is="step.icon" :size="17"/></span>
          <strong>{{ step.name }}</strong>
          <p>{{ step.text }}</p>
        </li>
      </ol>
      <p class="tip"><CircleHelp :size="14"/>先有任务再谈流程的话：<button class="link" @click="$emit('navigate', 'roadmap')">培训路线</button> 或 <button class="link" @click="$emit('navigate', 'home')">成长驾驶舱</button> 点「开始」进入今日工作台。</p>
    </section>

    <section class="guide-block">
      <h3>12 个页面分别在什么时候用</h3>
      <div class="page-map">
        <div v-for="p in pages" :key="p.route" class="pm-row">
          <span class="pm-group" :class="p.group">{{ p.group }}</span>
          <button class="pm-name link" @click="$emit('navigate', p.route)">{{ p.name }}</button>
          <span class="pm-use">{{ p.use }}</span>
        </div>
      </div>
    </section>

    <section class="guide-block">
      <h3>三种“任务”有什么区别</h3>
      <div class="cards">
        <article>
          <h4>内置课程任务 <span class="tag purple mono">A01–E06</span></h4>
          <p>系统自带 5 个阶段 50 个任务，有完整讲义、动手清单、验收标准和答辩题，按推荐顺序做即可。</p>
        </article>
        <article>
          <h4>事件处置专项 <span class="tag amber">专项训练</span></h4>
          <p>在「虚拟公司」把一条模拟消息点「转为专项训练」生成；讲义是这条消息的背景和处置清单，走同样的提交 → 答辩流程。</p>
        </article>
        <article>
          <h4>自建专项 <span class="tag amber">专项训练</span></h4>
          <p>在「培训路线 → 添加任务」手动创建，或用 DeepSeek 生成草稿；没有讲义时按业务背景和动手清单完成。</p>
        </article>
      </div>
    </section>

    <section class="guide-block">
      <h3>常见问题</h3>
      <details v-for="item in faq" :key="item[0]">
        <summary>{{ item[0] }}</summary>
        <p>{{ item[1] }}</p>
      </details>
    </section>
  </div>
</template>

<style scoped>
.guide{gap:26px}
.guide-block{display:flex;flex-direction:column;gap:12px;min-width:0}
.guide-block>h3{font-size:15px;color:var(--lilac)}
.flow-grid{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}
.flow-grid li{background:var(--raised);border:1px solid var(--line);border-radius:12px;padding:14px 14px 13px;display:flex;flex-direction:column;gap:6px}
.flow-grid .fi{width:30px;height:30px;border-radius:9px;display:grid;place-items:center;background:color-mix(in srgb,var(--accent) 16%,transparent);color:var(--lilac)}
.flow-grid strong{font-size:13px}
.flow-grid p{font-size:12px;line-height:1.7;color:var(--muted)}
.tip{display:flex;align-items:center;flex-wrap:wrap;gap:4px;font-size:12px;color:var(--muted)}
.tip .link{display:inline;font-size:12px}
.page-map{border:1px solid var(--line);border-radius:12px;overflow:hidden}
.pm-row{display:grid;grid-template-columns:46px 104px minmax(0,1fr);gap:10px;align-items:center;padding:9px 14px;font-size:13px}
.pm-row+.pm-row{border-top:1px solid var(--line)}
.pm-group{font-size:11px;border-radius:6px;padding:2px 0;text-align:center;background:var(--raised);color:var(--muted)}
.pm-group.主线{color:var(--lilac);background:color-mix(in srgb,var(--accent) 14%,transparent)}
.pm-group.配套{color:var(--blue);background:color-mix(in srgb,var(--blue) 12%,transparent)}
.pm-group.后期{color:var(--amber);background:color-mix(in srgb,var(--amber) 12%,transparent)}
.pm-name{justify-self:start;background:none;border:0;padding:0;font-size:13px;color:var(--text);font-weight:500;cursor:pointer}
.pm-name:hover{color:var(--lilac)}
.pm-use{font-size:12px;line-height:1.65;color:var(--muted)}
.cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.cards article{background:var(--raised);border:1px solid var(--line);border-radius:12px;padding:14px;display:flex;flex-direction:column;gap:8px}
.cards h4{font-size:13px;display:flex;align-items:center;flex-wrap:wrap;gap:7px}
.cards p{font-size:12px;line-height:1.7;color:var(--muted)}
details{border:1px solid var(--line);border-radius:10px;padding:11px 14px;background:var(--raised)}
details+details{margin-top:8px}
summary{cursor:pointer;color:var(--text);font-size:13px;font-weight:500}
details p{margin-top:8px;font-size:12px;line-height:1.8;color:var(--muted)}
@media(max-width:860px){.flow-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.cards{grid-template-columns:1fr}}
@media(max-width:560px){.flow-grid{grid-template-columns:1fr}.pm-row{grid-template-columns:44px minmax(0,1fr);row-gap:3px}.pm-use{grid-column:1/-1}}
</style>