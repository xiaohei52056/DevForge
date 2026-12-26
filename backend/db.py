"""SQLite document collections. Multi-collection writes commit as one transaction."""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')
DATA = Path(os.getenv("DEVFORGE_DATA", ROOT / 'data'))
DATA.mkdir(parents=True, exist_ok=True)
DB = DATA / 'forge.sqlite3'


def now():
    return datetime.now().isoformat(timespec='seconds')


def defaults():
    return {
        "created": now(),
        "profile": {"name": "小黑", "goal": "Java 后端开发工程师", "city": "", "date": "", "hours": 4,
                    "bio": "即将毕业的大学生，接触过 Java、Spring Boot、Vue、Python、MySQL，有 AI 辅助开发经验。希望在真实项目中提升独立开发和排错能力，拓展全栈与 AI 应用开发。"},
        "settings": {"theme": "dark", "events": True, "budget": 20, "model": "deepseek-flash",
                     "pro": "deepseek-v4-pro", "limit": 16000, "tokens": 2400, "inPrice": 2, "outPrice": 8,
                     "proIn": 9, "proOut": 27, "memory": True, "cache": True},
        "current": "A01", "custom": [], "capstone": "", "progress": {}, "submissions": [],
        "evidence": [], "runs": [], "labs": {}, "notes": [], "jobs": [], "resumes": [], "memories": [],
        "interviews": [], "chats": [], "usage": [], "time": {}, "cache": {}, "reservations": {},
        "incidents": [{"id":"intro","title":"欢迎加入研发部","role":"技术负责人",
                       "text":"今天先接手考易通。请在本地找到工程入口，画出从前端到数据库的调用链。",
                       "created":now(),"read":False}],
        "projects": [
            {"id": key, "name": title, "description": desc, "path": "", "docs": []}
            for key, title, desc in [
                ("exam", "考易通", "在线考试平台 · 已有工程维护与优化"),
                ("food", "保质期管家", "家庭食品库存与保质期管理 · 从零到上线"),
                ("oss", "开源项目接手", "陌生工程阅读与协作"),
                ("capstone", "简历核心项目", "根据岗位需求与能力缺口确定选题"),
            ]
        ],
    }


def connect():
    con = sqlite3.connect(DB, timeout=15)
    con.execute("CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    return con


def encode(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def init():
    con = connect()
    try:
        with con:
            con.execute("PRAGMA journal_mode=WAL")
            con.executemany("INSERT OR IGNORE INTO state VALUES(?,?)", [(k,encode(v)) for k,v in defaults().items()])
    finally:
        con.close()


@contextmanager
def transaction():
    con = connect()
    try:
        with con:
            con.execute("BEGIN IMMEDIATE")
            yield con
    finally:
        con.close()


def get(key, default=None, *, con=None):
    if con is None:
        conn = connect()
        try:
            return get(key, default, con=conn)
        finally:
            conn.close()
    row = con.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def put(key, value, *, con=None):
    if con is None:
        with transaction() as conn:
            return put(key, value, con=conn)
    con.execute("INSERT OR REPLACE INTO state VALUES (?,?)", (key,encode(value)))
    return value


def update(key, fn):
    with transaction() as con:
        return put(key, fn(get(key,con=con)), con=con)


def snapshot():
    con = connect()
    try:
        return {k: json.loads(v) for k,v in con.execute("SELECT key,value FROM state WHERE key NOT IN ('cache','reservations')")}
    finally:
        con.close()


init()

