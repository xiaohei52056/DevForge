"""Single-account login gate.

Auth is enabled only when both DEVFORGE_USERNAME and DEVFORGE_PASSWORD are present
in the environment (or in the git-ignored .env file loaded by db.py). Without them,
for example in offline unit tests, the app keeps its original local-only behaviour.
"""
import base64
import hashlib
import hmac
import json
import os
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

router = APIRouter(prefix='/api/auth')
COOKIE = 'devforge_session'
TTL = 7 * 24 * 3600
FAIL_WINDOW = 600
FAIL_LIMIT = 10
_failures: dict[str, deque] = defaultdict(deque)


def _username() -> str:
    return os.getenv('DEVFORGE_USERNAME', '').strip()


def _password() -> str:
    return os.getenv('DEVFORGE_PASSWORD', '')


def enabled() -> bool:
    return bool(_username() and _password())


def _secret() -> bytes:
    raw = os.getenv('DEVFORGE_SECRET', '') or ('devforge-session:' + _username() + ':' + _password())
    return raw.encode('utf-8')


def _cred_tag() -> str:
    """Bind every session to the current credentials so changing the password revokes old cookies."""
    return hashlib.sha256(('devforge-cred:' + _username() + ':' + _password()).encode('utf-8')).hexdigest()[:16]


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def make_token(user: str, now: float | None = None) -> str:
    payload = _b64(json.dumps({'u': user, 'p': _cred_tag(), 'exp': int(now or time.time()) + TTL, 'n': os.urandom(8).hex()},
                              separators=(',', ':')).encode('utf-8'))
    sig = _b64(hmac.new(_secret(), payload.encode('ascii'), hashlib.sha256).digest())
    return payload + '.' + sig


def read_token(token: str) -> str:
    if not token or '.' not in token:
        return ''
    payload, sig = token.rsplit('.', 1)
    expected = _b64(hmac.new(_secret(), payload.encode('ascii', 'ignore'), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        return ''
    try:
        data = json.loads(_unb64(payload))
    except Exception:
        return ''
    if not isinstance(data, dict) or not isinstance(data.get('exp'), int):
        return ''
    user = _username()
    if data.get('u') != user or data.get('p') != _cred_tag() or data['exp'] < time.time():
        return ''
    return user


def current_user(request: Request) -> str:
    if not enabled():
        return ''
    return read_token(request.cookies.get(COOKIE, ''))


def authorized(request: Request) -> bool:
    return (not enabled()) or bool(current_user(request))


def _recent_failures(ip: str) -> deque:
    queue = _failures[ip]
    cutoff = time.time() - FAIL_WINDOW
    while queue and queue[0] < cutoff:
        queue.popleft()
    return queue


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


@router.get('/session')
def session(request: Request):
    user = current_user(request)
    return {'enabled': enabled(), 'authenticated': (not enabled()) or bool(user), 'user': user if enabled() else ''}


@router.post('/login')
def login(body: Login, request: Request, response: Response):
    if not enabled():
        raise HTTPException(400, '服务端尚未配置登录账号。')
    ip = request.client.host if request.client else 'unknown'
    failures = _recent_failures(ip)
    if len(failures) >= FAIL_LIMIT:
        raise HTTPException(429, '登录尝试次数过多，请 10 分钟后再试。')
    user_ok = hmac.compare_digest(body.username.strip().encode('utf-8'), _username().encode('utf-8'))
    pass_ok = hmac.compare_digest(body.password.encode('utf-8'), _password().encode('utf-8'))
    if not (user_ok and pass_ok):
        failures.append(time.time())
        raise HTTPException(401, '账号或密码不正确。')
    failures.clear()
    response.set_cookie(COOKIE, make_token(_username()), max_age=TTL, httponly=True, samesite='lax', secure=False, path='/')
    return {'ok': True, 'user': _username()}


@router.post('/logout')
def logout(response: Response):
    response.delete_cookie(COOKIE, path='/', httponly=True, samesite='lax', secure=False)
    return {'ok': True}