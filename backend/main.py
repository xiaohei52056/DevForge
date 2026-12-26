"""Local-only DevForge application."""
from datetime import date
import os
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import db, ai, assessment, projects, auth, repos
from .curriculum import STAGES, TASKS, CAPSTONES

app = FastAPI(title='DevForge', docs_url=None, redoc_url=None, openapi_url=None)
# Local desktop use stays on loopback; a public reverse proxy can add its own hosts via env.
ALLOWED_HOSTS = ['localhost','127.0.0.1','testserver'] + [
    h.strip() for h in os.getenv('DEVFORGE_ALLOWED_HOSTS','').split(',') if h.strip()]
app.add_middleware(TrustedHostMiddleware,allowed_hosts=ALLOWED_HOSTS)


PUBLIC_API = {'/api/health', '/api/auth/session', '/api/auth/login', '/api/auth/logout'}


@app.middleware('http')
async def local_only(request:Request, call_next):
    if request.url.path.startswith('/api/'):
        origin = request.headers.get('origin')
        same = 'http://' + request.headers.get('host','')
        if origin and origin not in {same,'http://127.0.0.1:5173','http://localhost:5173'}:
            return JSONResponse({'detail':'仅接受本机工作台请求'},403)
        if request.method=='POST':
            if not request.headers.get('content-type','').lower().startswith('application/json'):
                return JSONResponse({'detail':'需要 JSON 数据'},415)
            if int(request.headers.get('content-length','0'))>128*1024*1024:
                return JSONResponse({'detail':'数据超过 128 MB'},413)
        if request.url.path not in PUBLIC_API and not auth.authorized(request):
            return JSONResponse({'detail':'请先登录。'},401,headers={'Cache-Control':'no-store'})
    response = await call_next(request)
    response.headers['X-Frame-Options']='DENY'
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='no-referrer'
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control']='no-store'
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request,exc):
    e = exc.errors()[0]
    return JSONResponse({'detail':f"请检查 {e['loc'][-1]} 输入。{e['msg']}"},422)


app.include_router(auth.router)
app.include_router(ai.router)
app.include_router(assessment.router)
app.include_router(projects.router)
app.include_router(repos.router)


@app.get('/api/health')
def health():
    return {'app':'DevForge','version':'1.0.0'}


@app.get('/api/state')
def state():
    return {**db.snapshot(), 'tasks':TASKS,'stages':STAGES,'capstones':CAPSTONES,
            'configured':bool(ai.key()), 'envKey':bool(os.getenv('DEEPSEEK_API_KEY')),
            'cloud':{'enabled':os.getenv('DEVFORGE_CLOUD','').strip() == '1'}}


def validate(body, allowed):
    template = db.defaults()
    for k,v in body.items():
        if k not in allowed or not isinstance(v,type(template[k])):
            raise HTTPException(400,'数据字段无效：'+k)
        if k in ('settings','profile'):
            for key,value in template[k].items():
                if key not in v or (type(value) is int and type(v[key]) not in (int,float)) or (
                        type(value) is not int and type(v[key]) != type(value)):
                    raise HTTPException(400,'设置无效：'+key)
        if k=='settings':
            if not (type(v['tokens']) is int and 128<=v['tokens']<=16000 and type(v['limit']) is int and
                    2000<=v['limit']<=100000 and 0<=v['budget']<=100000 and
                    all(0<v[field]<10000 for field in ('inPrice','outPrice','proIn','proOut')) and
                    all(v[field] in ai.MODELS for field in ('model','pro'))):
                raise HTTPException(400,'检查预算、模型（仅支持 DeepSeek-V4.1-Flash / DeepSeek-V4-Pro）、单价和上下文上限。')
        if k=='profile' and (not v['name'].strip() or not v['goal'].strip() or not 0<v['hours']<=24):
            raise HTTPException(400,'请填写昵称、职业目标和有效学习时长。')
        if k=='custom' and any(not isinstance(t,dict) or not set(TASKS[0]).issubset(t) for t in v):
            raise HTTPException(400,'训练任务信息不完整')


@app.post('/api/state')
def save(body:dict):
    allowed = set('settings profile current custom capstone projects progress labs notes memories jobs resumes interviews incidents chats'.split())
    validate(body,allowed)
    with db.transaction() as con:
        for k,v in body.items():
            db.put(k,v,con=con)
        if any(k in body for k in ('chats','memories','notes','settings')) and 'chats' not in body:
            db.put('cache',{},con=con)
    return {'ok':True}


@app.post('/api/time')
def track(body:dict):
    today = date.today().isoformat()
    delta = body.get('seconds')
    if type(delta)!=int or not 1<=delta<=90:
        raise HTTPException(400,'时长不正确')
    return db.update('time',lambda t:{**t,today:t.get(today,0)+delta})


@app.get('/api/export')
def export_all():
    return {'format':'DevForge-1','data':db.snapshot()}


@app.post('/api/restore')
def restore(body:dict):
    template = db.defaults()
    data = body.get('data')
    if body.get('format')!='DevForge-1' or not isinstance(data,dict) or set(data)!=set(template)-{'cache','reservations'}:
        raise HTTPException(400,'备份格式不正确')
    validate(data,set(template))
    for k in ('projects','evidence','submissions','notes','jobs','memories','chats','runs','interviews','incidents','resumes'):
        if any(not isinstance(item, dict) or not item.get('id') for item in data[k]):
            raise HTTPException(400,'备份记录不完整：'+k)
    with db.transaction() as con:
        for k,v in data.items():
            db.put(k,v,con=con)
        db.put('cache',{},con=con)
    return {'ok':True}


@app.post('/api/reset')
def reset(body:dict):
    if body.get('confirm')!='清空学习数据':
        raise HTTPException(400,'确认文字不匹配')
    with db.transaction() as con:
        for k,v in db.defaults().items():
            if k not in ('settings','usage','reservations'):
                db.put(k,v,con=con)
    return {'ok':True}


if (db.ROOT/'dist').is_dir():
    app.mount('/', StaticFiles(directory=db.ROOT/'dist',html=True),name='app')


# Public deployments live under http://<host>/DevForge/ while the desktop build keeps using
# the site root. Strip the prefix before routing so both forms share the same handlers.
MOUNT_PREFIX = '/DevForge'
_inner_app = app


async def app(scope, receive, send):
    if scope['type'] in ('http', 'websocket'):
        path = scope.get('path', '')
        if path == MOUNT_PREFIX or path.startswith(MOUNT_PREFIX + '/'):
            scope = dict(scope)
            scope['root_path'] = scope.get('root_path', '') + MOUNT_PREFIX
            scope['path'] = path[len(MOUNT_PREFIX):] or '/'
            raw = scope.get('raw_path')
            if raw:
                scope['raw_path'] = raw[len(MOUNT_PREFIX):] or b'/'
    await _inner_app(scope, receive, send)

