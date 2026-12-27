"""Keep learner reports, model opinion, and actual test runs distinct."""
import json
import re
import uuid
from datetime import date, timedelta
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ConfigDict

from . import ai, db
from .curriculum import TASKS

router = APIRouter(prefix='/api')


def ident():
    return uuid.uuid4().hex


def find(items, identity, message='没有找到该任务'):
    record = next((i for i in items if i['id']==identity),None)
    if record is None:
        raise HTTPException(404,message)
    return record


class File(BaseModel):
    name: str = Field(max_length=256)
    content: str


class Submission(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    taskId: str
    analysis: str = Field(min_length=30,max_length=30000)
    proof: str = Field(default='',max_length=100000)
    ai: list[int] = Field(min_length=5,max_length=5)
    runId: str | None = ''
    files: list[File] = Field(default_factory=list,max_length=20)
    deep: bool = False


class Answer(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    id: str
    answer: str = Field(min_length=20,max_length=20000)
    deep: bool = False


def material(rec):
    text = rec['analysis']+'\n'+rec['proof']
    for file in rec['files']:
        if not file['content'].startswith('data:'):
            text += '\n' + file['name'] + '\n' + file['content'][:4000]
    return text


async def review(task, rec, run, answer=''):
    instruction = ('你是严格的技术负责人。对照每条验收条件，审查功能、边界、异常、一致性、性能、可维护性和测试。'
        '指出缺失证据，切勿假设截图、测试或运行结果。仅输出有效 JSON，不要代码围栏。'
        '{"feedback":"具体指出问题并给建议","question":"结合提交内容的一道答辩追问","score":0}，'
        'score 是 0~100 的整数。缺少必要证据或答辩错误必须低于 70 分。')
    prompt = f"{instruction}\n任务：{task['title']}\n要求：{task['criteria']}\n"
    if answer:
        prompt += '这是最终验收。追问：'+rec['question']+'\n回答：'+answer[:2500]+'\n'
    if run:
        prompt += f"工具执行 {run['command']}，通过标记 {run['ok']}，输出节选：{run['output'][-1200:]}\n"
    prompt += '学员陈述和附件节选（不含图片）：\n'+material(rec)[:9000]
    raw = (await ai.ask(ai.Query(prompt=prompt,role='技术负责人',pro=True,taskId=task['id'],cache=False)))['text']
    try:
        result = json.loads(raw[raw.index('{'):raw.rindex('}')+1])
        if not all(isinstance(result[k],str) and result[k].strip() for k in ('feedback','question')) or not 0<=int(result['score'])<=100:
            raise ValueError()
        return result
    except (KeyError, TypeError, ValueError):
        raise HTTPException(502,'模型没有返回有效的评审结果，请重试或使用本地评审。') from None


@router.post('/submit')
async def submit(body: Submission):
    task = find(TASKS+db.get('custom'),body.taskId)
    if any(x<0 or x>100 for x in body.ai):
        raise HTTPException(400,'协作比例须在 0 到 100 之间')
    if len(body.proof)<15 and not (any(f.content.strip() for f in body.files) or body.runId):
        raise HTTPException(400,'请附上测试证据、运行记录或文件。')
    if sum(len(f.content.encode()) for f in body.files)>2097152:
        raise HTTPException(413,'附件内容超过 2 MB')
    run = find(db.get('runs'),body.runId,'执行记录不存在') if body.runId else None
    if run and run['project']!=task['project']:
        raise HTTPException(400,'请选择当前项目的运行记录')
    rec = {**body.model_dump(),'id':ident(),'created':db.now(),'answer':'','question':task['question'],
           'status':'defense','score':0, 'review':''}
    rec['feedback'] = '已收到材料，请独立完成答辩。' + ('已关联工具记录，尚未验证全部验收条件。' if run else '当前证据由你提供，未经工具实测。')
    if body.deep:
        result = await review(task,rec,run)
        rec.update(question=result['question'],review=result['feedback'])
    with db.transaction() as con:
        all_records = db.get('submissions',con=con)
        for older in all_records:
            if older['taskId']==body.taskId and older['status']=='defense':
                older.update(status='revise',feedback='已由新提交替代')
        progress = db.get('progress',con=con)
        state = progress.setdefault(body.taskId, {'started':db.now(),'steps':[]})
        state.update(status='defense', steps=list(range(len(task['steps']))))
        state.pop('draft',None)
        db.put('progress',progress,con=con)
        db.put('submissions',[rec,*all_records],con=con)
    return rec


def rubric(task, rec, run, answer):
    source = material(rec).lower()
    words = task['keywords'] or task['skills']
    hits = [w for w in words if w.lower() in source]
    missing = []
    if words and len(hits)<min(2,len(words)):
        missing.append('补充任务相关的具体分析，如'+'、'.join(words[:4]))
    if len(set(rec['analysis'])) < 16:
        missing.append('分析内容重复，需说明自己的判断')
    if not run and not any(f['content'].strip() for f in rec['files']) and not re.search(
            r"\d|文件|源码|路径|用例|断言|输出|日志|结果|验证|观察|前后|实际|测量|反馈|记录|链接|仓库|https?://|\.java|\.vue|\.xml|test|pass",rec['proof'],re.I):
        missing.append('附上可检查的路径、具体输出、测试数据或观察记录')
    if len(set(answer))<14 or answer.strip() in source or not re.search(
            r"因|所以|如果|先|再|通过|避免|检查|确认|否则|验证|影响|导致|比较|保证|判断|区分|可以|需要|由于|对比|例如|当|从|若|防止|选择|使用|为了|根据|排查",answer):
        missing.append('答辩需独立说明判断依据、因果关系或排查顺序')
    if run and not run['ok']:
        missing.append('关联测试未通过，修正后重新运行')
    score = 70 + min(10,len(hits)*2) + min(10,len(answer)//15) + (10 if run and run['ok'] else 0)
    return (min(60,score-15*len(missing)) if missing else score), missing


@router.post('/defend')
async def defend(body: Answer):
    rec = find(db.get('submissions'),body.id,'提交不存在')
    if rec['status']!='defense':
        raise HTTPException(409,'该次答辩已经结束')
    tid = rec['taskId']
    task = find(TASKS+db.get('custom'),tid)
    run = find(db.get('runs'),rec['runId'],'请重新关联运行记录') if rec['runId'] else None
    score,missing = rubric(task,rec,run,body.answer)
    feedback = '本地规则检查（材料完整性与答辩结构，不判断代码正确性）'
    if body.deep:
        result = await review(task,rec,run,body.answer)
        feedback = 'DeepSeek 评审意见 · '+result['feedback']
        score = min(score,int(result['score']))
    passed = score >= 70 and not missing
    feedback += '\n' + ('材料与答辩检查通过。' if passed else '请修改后重新提交。') + '。'.join(missing)
    feedback += '\n' + (f"工具记录：{run['command']} {'成功' if run['ok'] else '失败'}，仅代表此次命令结果。" if run else '仅有学员自述或附件，未运行项目测试。')
    status = 'done' if passed else 'revise'
    with db.transaction() as con:
        records = db.get('submissions',con=con)
        rec = find(records,body.id)
        if rec['status']!='defense':
            raise HTTPException(409,'该次答辩已经结束')
        rec.update(status=status,answer=body.answer,feedback=feedback,score=score,graded=db.now(),aiGraded=body.deep)
        db.put('submissions',records,con=con)
        progress = db.get('progress',con=con)
        progress[tid].update(status=status)
        progress[tid].pop('draft', None)
        if passed:
            progress[tid].update(finished=db.now(),steps=list(range(len(task['steps']))))
        db.put('progress',progress,con=con)
        level = '已练习'
        if passed and run and run['ok'] and body.deep:
            level = '实战验证'
        elif passed:
            level = 'AI辅助完成' if any(rec['ai']) else '独立完成'
        evidence = [dict(id=ident(),taskId=tid,submission=rec['id'],created=db.now(),skill=skill,
                         status=level,score=score,detail=feedback) for skill in task['skills']]
        db.put('evidence',evidence+db.get('evidence',con=con),con=con)
        memory = {'id':ident(),'created':db.now(),'text':f"{task['title']} · {level}。{feedback[:180]}"}
        db.put('memories',[memory,*db.get('memories',con=con)],con=con)
        note = {'id':ident(),'created':db.now(),'title':task['title'] + (' · 答辩复盘' if passed else ' · 待改进'),
                'category':task['skills'][0] if task['skills'] else '项目经验','interval':1,
                'due':(date.today()+timedelta(days=int(passed))).isoformat(),
                'text':f"### 我的分析\n{rec['analysis']}\n\n### 验证记录\n{rec['proof'][:2000]}\n\n### {rec['question']}\n{body.answer}\n\n### 评审\n{feedback}"}
        db.put('notes',[note,*db.get('notes',con=con)],con=con)
    return rec


