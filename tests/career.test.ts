import { afterEach, describe, it, expect, vi } from 'vitest'
import { createSSRApp } from 'vue'
import { createPinia } from 'pinia'
import { renderToString } from 'vue/server-renderer'
import { useForge } from '../src/store'
import Career from '../src/pages/Career.vue'
import Company from '../src/pages/Company.vue'
import Interview from '../src/pages/Interview.vue'
import Knowledge from '../src/pages/Knowledge.vue'
import { blankJob, findSkills, parseJob, skillStats } from '../src/pages/jobAnalysis'
import { pendingIncident } from '../src/pages/incidents'
import { localReview, modes, parseAssessment, questionFor, reportText, summarize, type Session } from '../src/pages/interviewModel'

describe('主要页面初始状态', () => {
  afterEach(() => vi.unstubAllGlobals())
  const pages = [
    { component: Career, hash: '#career/role', expected: '技能对照' },
    { component: Company, hash: '#company/intro', expected: '工作消息' },
    { component: Interview, hash: '#interview/role', expected: '指定岗位' },
    { component: Knowledge, hash: '#knowledge/note', expected: '复习日期' },
    { component: Knowledge, hash: '#knowledge/report', expected: '每周技术报告' },
    { component: Knowledge, hash: '#knowledge/review', expected: '先试着独立复述' },
  ]
  it.each(pages)('renders $hash from populated local state', async ({component,hash,expected}) => {
    vi.stubGlobal('window', {addEventListener() {}})
    vi.stubGlobal('location', {hash})
    vi.stubGlobal('document', {querySelector: () => null})
    const app = createSSRApp(component)
    const pinia = createPinia()
    app.use(pinia)
    const f = useForge(pinia)
    Object.assign(f.s, {
      current:'A01', profile:{goal:'Java 开发',city:''}, settings:{events:true},
      tasks: [{id:'A01',title:'阅读考易通',project:'exam',skills:['Java'],stage:1}], custom:[],
      projects:[{id:'exam',name:'考易通'}], progress:{}, time:{}, runs:[], interviews:[], submissions:[], resumes:[], evidence:[],
      jobs:[{...blankJob(),id:'role',company:'示例',title:'Java 开发',jd:'熟悉 Java'}],
      incidents:[{id:'intro',title:'团队消息',role:'产品经理',text:'模拟需求'}],
      notes:[{id:'note',title:'卡片',text:'**回归用例**',category:'项目经验',created:f.stamp,due:f.stamp,interval:1}],
    })
    expect(await renderToString(app)).toContain(expected)
  })
})

describe('岗位分析', () => {
  it('distinguishes required skills, bonuses, education and experience across headings', () => {
    const result = parseJob('岗位职责：负责订单接口维护。\n任职要求：2027届，本科及以上，2年开发经验；熟悉 Java、Spring Boot、MySQL。\n加分项：使用 Redis，了解 Docker。\n无需 C++。')
    expect(result.responsibilities).toEqual(['负责订单接口维护'])
    expect(result.degree).toBe('本科及以上')
    expect(result.experience).toBe('2年开发经验')
    expect(result.graduation).toBe('2027届')
    expect(result.skills.filter(i => i.level === '必备').map(i => i.name)).toEqual(['Java','Spring Boot','MySQL'])
    expect(result.skills.filter(i => i.level === '加分').map(i => i.name)).toEqual(['Redis','Docker'])
    expect(result.skills.find(i => i.name === 'C++')).toBeUndefined()
  })
  it('does not treat JavaScript as Java, MySQL as generic SQL or Node.js as JS', () => {
    expect(findSkills('JavaScript / MySQL')).toEqual(['MySQL','JavaScript'])
    expect(findSkills('Node.js')).toEqual(['Node.js'])
    expect(findSkills('熟悉 Go 和 Github，JDK 21')).toEqual(['Java','Go'])
  })
  it('counts roles rather than keyword repetitions', () => {
    const counts = skillStats(['熟悉 Java。精通 Java。Java 加分', 'Java 优先', 'Python'].map(jd => ({...blankJob(), jd})))
    expect(counts[0]).toEqual({name:'Java',count:2,required:1,plus:1})
  })
})

describe('团队消息', () => {
  const task = {id: 'A01',project: 'exam'}
  const s = {projects: [{id:'exam',name:'考易通'}], incidents: [], settings:{events:true}, progress: {A01:{status:'done'}}}
  it('injects once per threshold, respects mute, and ignores unverified work', () => {
    const event = pendingIncident(s, task)
    expect(event?.project).toBe('考易通')
    expect(pendingIncident({...s,incidents:[event]},task)).toBeNull()
    expect(pendingIncident({...s,settings:{events:false}},task)).toBeNull()
    expect(pendingIncident({...s,progress:{A01:{status:'defense'}}},task)).toBeNull()
    expect(pendingIncident({...s, progress: Array(4).fill({status:'done'})}, task)?.id).toBe('auto-1')
  })
})

describe('面试报告', () => {
  const base = (): Session => ({
    id:'example', mode: 0, title:'单元测试', created:'2026-01-01', total:5, taskId:'A01', project:'考易通',
    topic:'接手工程', focus:'Java 开发', jobId:'', skills:['Redis','Java'], question:'', rounds:[],
  })
  it.each(modes.map((_,i) => i))('can ask five distinct questions in track %i', mode => {
    const item = base()
    item.mode = mode
    for(let i=0;i<5;i++) {
      item.question = questionFor(item)
      expect(item.question).not.toMatch(/\$(?:task|focus|project|skill)|undefined/)
      item.rounds.push(localReview(item,'我负责考易通中的 Java 接口。我先通过日志定位问题，然后复现并验证结果。'))
    }
    expect(new Set(item.rounds.map(r => r.question)).size).toBe(5)
    expect(summarize(item,true)).toHaveLength(0)
    expect(summarize(item,false)).toHaveLength(5)
    expect(reportText(item)).toContain('本地自查')
  })
  it('rejects impossible scores and malformed model replies', () => {
    expect(() => parseAssessment('{"feedback":"建议","scores":[101,0,0,0,0]}')).toThrow()
    expect(() => parseAssessment('模型连接错误')).toThrow()
    expect(parseAssessment('{"feedback":"说明一次真实的改动","scores":[3,5,-1,94,90],"next":"如何验证？"}').next).toBe('如何验证？')
  })
})
