"""Additive workspace migration and role-scoped business workflows."""
import json
import os
import urllib.request
from datetime import date
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

MIGRATION = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS records(
 id INTEGER PRIMARY KEY, kind TEXT NOT NULL, dept TEXT NOT NULL,
 owner INTEGER NOT NULL REFERENCES users, title TEXT NOT NULL, body TEXT NOT NULL,
 day TEXT, cents INTEGER NOT NULL, client INTEGER REFERENCES records,
 stage TEXT NOT NULL, reviewer INTEGER REFERENCES users, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS records_scope ON records(dept,kind);
CREATE TABLE IF NOT EXISTS dependencies(
 task INTEGER REFERENCES tasks, prerequisite INTEGER REFERENCES tasks,
 PRIMARY KEY(task,prerequisite));
CREATE TABLE IF NOT EXISTS capacity(person INTEGER PRIMARY KEY REFERENCES users, slots INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS seen(person INTEGER REFERENCES users, notice TEXT, PRIMARY KEY(person,notice));
CREATE TABLE IF NOT EXISTS usage_daily(day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
PRAGMA user_version=1;
COMMIT;
"""

class Payload(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)

class Record(Payload):
    kind: Literal['event','article','request','contact','quote','income','expense','rule']
    title: str = Field(min_length=1,max_length=150)
    body: str = Field(default='',max_length=6000)
    dept: str
    day: date | None = None
    client: int | None = Field(default=None,gt=0)
    cents: int = Field(default=0,ge=0,le=10**12,strict=True)
    trigger: Literal['blocked','overdue','today'] | None = None

class Change(Payload):
    action: Literal['approve','reject','qualify','convert','lose','disable','enable','pause','restore','reset','link','unlink','capacity','read']
    id: int = Field(default=0,ge=0,le=2**53)
    value: int = Field(default=0,ge=0,le=2**53)
    text: str = Field(default='',max_length=180)

class Question(Payload):
    question: str = Field(min_length=1,max_length=600)

def check(condition, message='Access denied.', status=403):
    if not condition:
        raise HTTPException(status,message)

def visible(c,u):
    query = """SELECT r.*, a.name AS author, b.name AS decided_by FROM records r
        JOIN users a ON a.id=r.owner LEFT JOIN users b ON b.id=r.reviewer"""
    args = []
    if u['role']!='admin':
        query += " WHERE r.dept=? AND r.kind NOT IN ('income','expense')"
        args.append(u['dept'])
        if u['role']=='member':
            query += " AND (r.kind IN ('event','article') OR (r.kind='request' AND r.owner=?))"
            args.append(u['id'])
    return [dict(r) for r in c.execute(query+' ORDER BY r.id DESC',args)]

def workspace(c,u,tasks,members,today):
    rows = visible(c,u)
    indexed = {t['id']:t for t in tasks}
    limits = dict(c.execute('SELECT person,slots FROM capacity'))
    for m in members:
        m['slots'] = limits.get(m['id'],5)
    for t in tasks:
        t['needs'] = []
    for task,pre,status in c.execute('SELECT task,prerequisite,status FROM dependencies JOIN tasks ON tasks.id=prerequisite'):
        if task in indexed:
            indexed[task]['needs'].append(dict(id=pre if pre in indexed else None,
                title=indexed.get(pre,{}).get('title','Restricted prerequisite'),done=status=='done'))
    seen = {r[0] for r in c.execute('SELECT notice FROM seen WHERE person=?',(u['id'],))}
    notices = []
    def add(key,label,page):
        notices.append(dict(key=key,label=label,page=page,read=key in seen))
    rules = [r for r in rows if r['kind']=='rule' and r['reviewer'] is None]
    for t in tasks:
        if t['status']=='done':
            continue
        flags = {'blocked':t['status']=='blocked','today':t['due_date']==today,'overdue':t['due_date']<today}
        if t['assignee']==u['id']:
            add(f"task-{t['id']}-{t['updated_at']}",'Assignment · '+t['title'],'board')
        for flag,match in flags.items():
            if match:
                key = f"{flag}-{t['id']}-{t['updated_at']}"
                add(key,flag.title()+' · '+t['title'],'board')
                for rule in rules:
                    if rule['dept']==t['department'] and rule['stage']==flag:
                        add(f"rule-{rule['id']}-{key}",rule['title']+' · '+t['title'],'board')
    for r in rows:
        if r['kind'] in ('request','quote') and (r['owner']==u['id'] or r['stage']=='pending'):
            add(f"{r['id']}-{r['stage']}",r['stage'].title()+' · '+r['title'],'decisions')
        if r['kind']=='contact' and r['day'] and r['day']<=today and r['stage']!='lost':
            add(f"follow-{r['id']}",'Follow up · '+r['title'],'sales')
    return dict(records=rows,notices=notices,cloud=bool(os.getenv('NOVA_AI_MODEL') and os.getenv('OPENAI_API_KEY')))

def register(n):
    @n.app.post('/api/records',status_code=201)
    def create(b: Record,request: Request):
        u=n.user_for(request)
        check(b.dept in n.DEPTS and (u['role']=='admin' or b.dept==u['dept']))
        if b.kind!='request':
            n.require_lead(u)
        if b.kind in ('income','expense'):
            check(u['role']=='admin')
        check((b.kind in ('income','expense','quote'))==(b.cents>0),'Check amount.',422)
        check((b.kind=='rule')==(b.trigger is not None),'Check trigger.',422)
        check(b.day or b.kind not in ('event','income','expense','quote'),'Date required.',422)
        check(b.kind!='article' or b.body,'Article content required.',422)
        check(b.kind!='quote' or b.client,'Select a client.',422)
        check(not b.client or b.kind in ('quote','income','expense'),'Unexpected client.',422)
        stage=b.trigger or {'request':'pending','quote':'pending','contact':'lead'}.get(b.kind,'active')
        with n.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if b.client:
                check(c.execute("SELECT 1 FROM records WHERE id=? AND kind='contact' AND dept=? AND stage='client'",
                                (b.client,b.dept)).fetchone(),'Select a client in the same department.',422)
            rid=c.execute("""INSERT INTO records(kind,dept,owner,title,body,day,cents,client,stage,created)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",(b.kind,b.dept,u['id'],b.title,b.body,
                b.day.isoformat() if b.day else None,b.cents,b.client,stage,n.now())).lastrowid
            n.audit(c,u['id'],b.kind+'_created',f'Record {rid}')
            return {'id':rid}
