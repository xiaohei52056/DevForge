export const axes=[
  ['Java 开发',85,/java|工程结构|spring|代码审查|测试|算法/i],
  ['数据库',85,/数据库|sql|索引|事务|数据建模/i],
  ['架构设计',75,/架构|并发|设计|建模|需求|幂等|接口|http/i],
  ['排障部署',90,/部署|故障|docker|debug|git|linux|性能/i],
  ['AI 应用',80,/ai|rag|agent|模型|ocr/i],
  ['技术表达',80,/沟通|表达|面试|答辩|复盘|简历/i]
] as const
export function chartEvidence(records:any[]){
  return axes.map(([,target,match])=>{
    const group=records.filter(r=>match.test(r.skill))
    return {target,score:group.length?Math.round(group.reduce((sum,r)=>sum+r.score,0)/group.length):null}
  })
}

