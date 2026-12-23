"""NOVA OS: private, role-scoped operations management for a small company."""
import suite
import agents
import asyncio
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import sys
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, timedelta, timezone
from getpass import getpass
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

BASE = Path(__file__).resolve().parent
DB = Path(os.getenv('NOVA_DB_PATH', str(BASE / 'data' / 'nova.sqlite3')))
TZ = ZoneInfo(os.getenv('NOVA_TIMEZONE', 'Asia/Karachi'))
SECURE = os.getenv('NOVA_COOKIE_SECURE', 'false').lower() == 'true'
AGENT_ENABLED = os.getenv('NOVA_AGENT_ENABLED', 'true').lower() == 'true'
HOSTS = os.getenv('NOVA_ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver').split(',')
ROLES = ('admin', 'head', 'member')
DEPTS = ('Leadership','Technology','Marketing & BD','Commercial','Operations')
STATUSES = ('todo','in_progress','blocked','review','done')
SCHEMA = '''
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE COLLATE NOCASE, title TEXT NOT NULL, dept TEXT NOT NULL, role TEXT NOT NULL, password_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, must_change INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL, dept TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL, project_id INTEGER NOT NULL REFERENCES projects(id), assignee INTEGER NOT NULL REFERENCES users(id), created_by INTEGER NOT NULL REFERENCES users(id), due_date TEXT NOT NULL, priority TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'todo', blocker TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS updates(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), local_date TEXT NOT NULL, completed TEXT NOT NULL, next TEXT NOT NULL, blocker TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(user_id,local_date));
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), action TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, scope TEXT NOT NULL, slot TEXT NOT NULL, created_at TEXT NOT NULL, payload TEXT NOT NULL, UNIQUE(scope,slot));
CREATE INDEX IF NOT EXISTS task_assignee ON tasks(assignee,status);
CREATE INDEX IF NOT EXISTS task_due ON tasks(due_date,status);
'''

def now(): return datetime.now(timezone.utc).isoformat()
def local_now(): return datetime.now(TZ)
def today(): return local_now().date().isoformat()
@contextmanager
def db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c = sqlite3.connect(DB,timeout=15)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    try:
        yield c
        c.commit()
    except BaseException:
        c.rollback(); raise
    finally: c.close()
def init():
    with db() as c:
        c.executescript(SCHEMA)
        if c.execute('PRAGMA user_version').fetchone()[0]==0:
            c.executescript(suite.MIGRATION)
        agents.migrate(c)
def hash_password(password):
    salt=secrets.token_hex(16)
    return salt+'$'+hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex()
def check_password(password, stored):
    try:
        salt,digest=stored.split('$',1)
        return hmac.compare_digest(hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=2**14,r=8,p=1).hex(),digest)
    except (ValueError,TypeError): return False
def token_hash(token): return hashlib.sha256(token.encode()).hexdigest()
def public_user(row): return {k:row[k] for k in ('id','name','email','title','dept','role','active','must_change')}
def audit(c,uid,action,detail): c.execute('INSERT INTO audit(user_id,action,detail,created_at) VALUES(?,?,?,?)',(uid,action,detail,now()))
def user_for(request, *, allow_change=False):
    token=request.cookies.get('nova_session','')
    with db() as c:
        row=c.execute('SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>? AND u.active=1',(token_hash(token),now())).fetchone()
    if row is None: raise HTTPException(401,'Sign in required.')
    if row['must_change'] and not allow_change: raise HTTPException(403,'Change your temporary password first.')
    return row

def require_lead(u):
    if u['role'] not in ('admin','head'): raise HTTPException(403,'Leadership access required.')
def visibility(u):
    if u['role']=='admin': return '1=1',[]
    if u['role']=='head': return 'a.dept=?',[u['dept']]
    return 't.assignee=?',[u['id']]
def task_rows(c,u):
    where,args=visibility(u)
    return [dict(r) for r in c.execute('''SELECT t.*,a.name AS assignee_name,a.dept AS department,p.name AS project_name FROM tasks t JOIN users a ON a.id=t.assignee JOIN projects p ON p.id=t.project_id WHERE '''+where+' ORDER BY t.due_date,t.id',args)]
def select_task(c,u,task_id):
    where,args=visibility(u)
    row=c.execute('''SELECT t.*,a.dept AS department FROM tasks t JOIN users a ON a.id=t.assignee WHERE t.id=? AND ('''+where+')',[task_id,*args]).fetchone()
    if not row: raise HTTPException(404,'Task not found.')
    return row
def scoped_users(c,u):
    query='SELECT * FROM users'
    args=[]
    if u['role']=='head': query+=' WHERE dept=?';args=[u['dept']]
    elif u['role']=='member': query+=' WHERE id=?';args=[u['id']]
    return [public_user(r) for r in c.execute(query+' ORDER BY role,name',args)]
def project_rows(c,u):
    if u['role']=='admin': q,args='SELECT p.* FROM projects p',[]
    elif u['role']=='head': q,args='SELECT DISTINCT p.* FROM projects p LEFT JOIN tasks t ON t.project_id=p.id LEFT JOIN users a ON a.id=t.assignee WHERE p.dept=? OR a.dept=?',[u['dept'],u['dept']]
    else: q,args='SELECT DISTINCT p.* FROM projects p JOIN tasks t ON t.project_id=p.id WHERE t.assignee=?',[u['id']]
    return [dict(r) for r in c.execute(q+' ORDER BY p.id DESC',args)]
def scope_tasks(c,scope):
    q='SELECT t.*,a.name AS assignee_name,a.dept AS department,p.name AS project_name FROM tasks t JOIN users a ON a.id=t.assignee JOIN projects p ON p.id=t.project_id'
    return [dict(r) for r in c.execute(q+(' WHERE a.dept=?' if scope!='all' else ''),([] if scope=='all' else [scope]))]
def operational_snapshot(c,scope):
    active=scope_tasks(c,scope); d=local_now().date(); due=d.isoformat(); soon=(d+timedelta(days=2)).isoformat()
    outstanding=[t for t in active if t['status']!='done']
    overdue=[t for t in outstanding if t['due_date']<due]
    blocked=[t for t in outstanding if t['status']=='blocked']
    upcoming=[t for t in outstanding if due<=t['due_date']<=soon]
    uq='SELECT id,name,dept FROM users WHERE active=1'; args=[]
    if scope!='all': uq+=' AND dept=?';args=[scope]
    members=[dict(r) for r in c.execute(uq,args)]
    submitted={r['user_id'] for r in c.execute('SELECT user_id FROM updates WHERE local_date=?',(due,))}
    missing=[{'name':m['name'],'department':m['dept']} for m in members if m['id'] not in submitted]
    fields=('id','title','assignee_name','due_date','department','project_name','blocker','priority')
    slim=lambda rows:[{k:t[k] for k in fields} for t in rows]
    recommendations=[]
    if overdue: recommendations.append(f'Leadership should review {len(overdue)} overdue task(s), confirm the cause and agree on a revised plan with their assignees.')
    if blocked: recommendations.append(f'Resolve or escalate {len(blocked)} blocked task(s) before increasing team workload.')
    if upcoming: recommendations.append(f'Confirm readiness for {len(upcoming)} task(s) due in the next two days.')
    if missing: recommendations.append(f'Request progress updates from {len(missing)} active team member(s).')
    if not recommendations: recommendations.append('No overdue tasks, blockers, near-term deadlines or missing updates were detected.')
    return {'date':due,'timezone':str(TZ),'scope':scope,'counts':{'total':len(active),'open':len(outstanding),'done':len(active)-len(outstanding),'overdue':len(overdue),'blocked':len(blocked),'upcoming':len(upcoming),'missing_updates':len(missing)},'overdue':slim(overdue),'blocked':slim(blocked),'upcoming':slim(upcoming),'missing':missing,'recommendations':recommendations,'engine':'Rules-based operational review; no employee decisions are made automatically.'}
def run_report(scope,slot):
    with db() as c:
        existing=c.execute('SELECT id FROM reports WHERE scope=? AND slot=?',(scope,slot)).fetchone()
        if existing: return existing['id']
        payload=operational_snapshot(c,scope)
        if slot.startswith('Weekly '):
            previous=c.execute("SELECT payload FROM reports WHERE scope=? AND slot LIKE 'Weekly %' ORDER BY id DESC LIMIT 1",(scope,)).fetchone()
            if previous:
                baseline=json.loads(previous['payload'])
                changes=', '.join(f"{key} {payload['counts'][key]-baseline['counts'][key]:+d}"
                                  for key in ('open','done','overdue','blocked'))
                payload['recommendations'].insert(0,f"Change since {baseline['date']} in task counts: {changes}.")
            else:
                payload['recommendations'].insert(0,'First weekly snapshot. Future reports will compare against this baseline.')
        c.execute('INSERT OR IGNORE INTO reports(scope,slot,created_at,payload) VALUES(?,?,?,?)',(scope,slot,now(),json.dumps(payload)))
        return c.execute('SELECT id FROM reports WHERE scope=? AND slot=?',(scope,slot)).fetchone()['id']
async def agent_loop():
    while True:
        try:
            await asyncio.to_thread(agents.cycle,sys.modules[__name__])
            with db() as c:
                paused=agents.policy(c)['paused']
            n=local_now()
            if not paused and n.weekday()<5:
                # Idempotent catch-up of the latest scheduled daily slot on each running workday.
                hours=[h for h in (9,14,18) if n.hour>=h]
                if hours:
                    slot=f'{n.date()} {max(hours):02d}:00'
                    for scope in ('all',*DEPTS):
                        await asyncio.to_thread(run_report,scope,slot)
                        if n.weekday()==4 and n.hour>=18:
                            await asyncio.to_thread(run_report,scope,f'Weekly {n.date()}')
        except Exception as exc: print('Operations scheduler error:',type(exc).__name__,file=sys.stderr)
        await asyncio.sleep(60)
@asynccontextmanager
async def lifespan(app):
    init()
    runner=asyncio.create_task(agent_loop()) if AGENT_ENABLED else None
    yield
    if runner:
        runner.cancel()
        try: await runner
        except asyncio.CancelledError: pass
app=FastAPI(title='NOVA OS',docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=HOSTS)
@app.middleware('http')
async def security(request,call_next):
    if request.method in ('POST','PATCH','PUT','DELETE'):
        origin=request.headers.get('origin')
        expected=request.url.scheme+'://'+request.headers.get('host','')
        # Production runs behind a trusted local TLS reverse proxy; compare exact host & HTTPS.
        if SECURE: expected='https://'+request.headers.get('host','')
        if (origin and origin!=expected) or request.headers.get('sec-fetch-site')=='cross-site': return JSONResponse({'detail':'Cross-site request denied.'},403)
        if request.method!='DELETE' and not request.headers.get('content-type','').startswith('application/json'): return JSONResponse({'detail':'JSON request required.'},415)
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if request.url.path.startswith('/api/'): response.headers['Cache-Control']='no-store'
    if SECURE: response.headers['Strict-Transport-Security']='max-age=31536000'
    return response
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')
suite.register(sys.modules[__name__])
agents.register(sys.modules[__name__])
@app.get('/')
def index(): return FileResponse(BASE/'static'/'index.html')
@app.get('/healthz')
def health():
    with db() as c: c.execute('SELECT 1')
    return {'status':'ok'}
class Payload(BaseModel): model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
class Login(Payload):
    email: str=Field(min_length=3,max_length=254); password: str=Field(min_length=1,max_length=128)
class PasswordChange(Payload):
    current: str=Field(min_length=1,max_length=128); new: str=Field(min_length=12,max_length=128)
class UserCreate(Payload):
    name: str=Field(min_length=1,max_length=100); email: str=Field(min_length=3,max_length=254); title: str=Field(min_length=1,max_length=120); dept: str; role: str; password: str=Field(min_length=12,max_length=128)
class ProjectCreate(Payload):
    name: str=Field(min_length=1,max_length=120); description: str=Field(default='',max_length=2000); dept: str
class TaskCreate(Payload):
    title: str=Field(min_length=1,max_length=160); description: str=Field(default='',max_length=4000); project_id: int; assignee: int; due_date: date; priority: str='medium'
class TaskUpdate(Payload):
    status: str; blocker: str=Field(default='',max_length=1000)
class DailyUpdate(Payload):
    completed: str=Field(min_length=1,max_length=3000); next: str=Field(min_length=1,max_length=3000); blocker: str=Field(default='',max_length=1500)
# Basic process-local login throttle. Public production should additionally rate-limit at reverse proxy.
_attempts={}
@app.post('/api/login')
def login(body:Login,request:Request,response:Response):
    ip=request.client.host if request.client else 'unknown'; t=datetime.now(timezone.utc).timestamp(); key=(ip,body.email.lower())
    _attempts[key]=[v for v in _attempts.get(key,[]) if t-v<900]
    if len(_attempts[key])>=8: raise HTTPException(429,'Too many sign-in attempts. Try again later.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT * FROM users WHERE email=? AND active=1',(body.email,)).fetchone()
        if not row or not check_password(body.password,row['password_hash']):
            _attempts[key].append(t);raise HTTPException(401,'Incorrect email or password.')
        _attempts.pop(key,None)
        token=secrets.token_urlsafe(32); expiry=(datetime.now(timezone.utc)+timedelta(hours=12)).isoformat()
        c.execute('DELETE FROM sessions WHERE expires_at<=?',(now(),));c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(token),row['id'],expiry));audit(c,row['id'],'login','User signed in')
    response.set_cookie('nova_session',token,max_age=43200,httponly=True,samesite='strict',secure=SECURE,path='/')
    return public_user(row)
@app.post('/api/logout')
def logout(request:Request,response:Response):
    with db() as c: c.execute('DELETE FROM sessions WHERE token_hash=?',(token_hash(request.cookies.get('nova_session','')),))
    response.delete_cookie('nova_session',path='/',secure=SECURE,httponly=True,samesite='strict');return {'ok':True}
@app.get('/api/me')
def me(request:Request): return public_user(user_for(request,allow_change=True))
@app.post('/api/password')
def password(body:PasswordChange,request:Request,response:Response):
    u=user_for(request,allow_change=True)
    if not check_password(body.current,u['password_hash']): raise HTTPException(400,'Current password incorrect.')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not c.execute('SELECT 1 FROM users WHERE id=? AND password_hash=? AND active=1',(u['id'],u['password_hash'])).fetchone():
            raise HTTPException(409,'Sign in again.')
        c.execute('UPDATE users SET password_hash=?,must_change=0 WHERE id=?',(hash_password(body.new),u['id']));c.execute('DELETE FROM sessions WHERE user_id=?',(u['id'],));audit(c,u['id'],'password_changed','Password updated')
    response.delete_cookie('nova_session',path='/',secure=SECURE,httponly=True,samesite='strict');return {'ok':True}
@app.get('/api/dashboard')
def dashboard(request:Request):
    u=user_for(request)
    with db() as c:
        tasks=task_rows(c,u);projects=project_rows(c,u);members=scoped_users(c,u)
        current=today(); counts={'total':len(tasks),'open':sum(t['status']!='done' for t in tasks),'done':sum(t['status']=='done' for t in tasks),'overdue':sum(t['status']!='done' and t['due_date']<current for t in tasks),'blocked':sum(t['status']=='blocked' for t in tasks)}
        extra=suite.workspace(c,u,tasks,members,current)
        extra['workforce']=agents.workspace(c,sys.modules[__name__],u,extra)
        own_update=c.execute('SELECT completed,"next",blocker FROM updates WHERE user_id=? AND local_date=?',(u['id'],current)).fetchone()
    return {**extra,'user':public_user(u),'tasks':tasks,'projects':projects,'members':members,'counts':counts,'date':current,'timezone':str(TZ),'agent_enabled':AGENT_ENABLED,'daily_update':dict(own_update) if own_update else None}
@app.post('/api/users',status_code=201)
def create_user(b:UserCreate,request:Request):
    u=user_for(request)
    if u['role']!='admin':raise HTTPException(403,'Admin access required.')
    if b.role not in ROLES or b.dept not in DEPTS or '@' not in b.email:raise HTTPException(422,'Invalid role, department or email.')
    with db() as c:
        try: cur=c.execute('INSERT INTO users(name,email,title,dept,role,password_hash,created_at) VALUES(?,?,?,?,?,?,?)',(b.name,b.email.lower(),b.title,b.dept,b.role,hash_password(b.password),now()))
        except sqlite3.IntegrityError:raise HTTPException(409,'Account email already exists.')
        audit(c,u['id'],'user_created',f'User {cur.lastrowid} created');return {'id':cur.lastrowid}
@app.post('/api/projects',status_code=201)
def create_project(b:ProjectCreate,request:Request):
    u=user_for(request);require_lead(u)
    if b.dept not in DEPTS or (u['role']=='head' and b.dept!=u['dept']):raise HTTPException(403,'Department not permitted.')
    with db() as c:
        cur=c.execute('INSERT INTO projects(name,description,dept,created_by,created_at) VALUES(?,?,?,?,?)',(b.name,b.description,b.dept,u['id'],now()));audit(c,u['id'],'project_created',f'Project {cur.lastrowid} created');return {'id':cur.lastrowid}
def validate_assignment(c,u,b):
    if b.priority not in ('low','medium','high','urgent'):raise HTTPException(422,'Invalid priority.')
    a=c.execute('SELECT dept,active FROM users WHERE id=?',(b.assignee,)).fetchone();p=c.execute('SELECT dept,status FROM projects WHERE id=?',(b.project_id,)).fetchone()
    if not a or not a['active'] or not p or p['status']!='active':raise HTTPException(422,'Select an active assignee and project.')
    if u['role']=='head' and (a['dept']!=u['dept'] or p['dept']!=u['dept']):raise HTTPException(403,'Cannot assign outside your department.')

@app.put('/api/tasks/{task_id}/details')
def edit_details(task_id:int,b:TaskCreate,request:Request):
    u=user_for(request)
    require_lead(u)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        row=select_task(c,u,task_id)
        if u['role']=='head':
            project=c.execute('SELECT dept FROM projects WHERE id=?',(row['project_id'],)).fetchone()
            if project['dept']!=u['dept']:
                raise HTTPException(403,'Only admins can edit cross-department assignments.')
        validate_assignment(c,u,b)
        values=b.model_dump(mode='json')
        changed=[key for key,value in values.items() if row[key]!=value]
        if changed:
            c.execute("""UPDATE tasks SET title=:title, description=:description,
                project_id=:project_id, assignee=:assignee, due_date=:due_date,
                priority=:priority, updated_at=:updated_at WHERE id=:id""",
                dict(values,updated_at=now(),id=task_id))
            audit(c,u['id'],'task_edited',f"Task {task_id}: changed {', '.join(changed)}")
    return {'ok':True}

@app.post('/api/tasks',status_code=201)
def create_task(b:TaskCreate,request:Request):
    u=user_for(request);require_lead(u)
    with db() as c:
        validate_assignment(c,u,b)
        cur=c.execute('INSERT INTO tasks(title,description,project_id,assignee,created_by,due_date,priority,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',(b.title,b.description,b.project_id,b.assignee,u['id'],b.due_date.isoformat(),b.priority,now(),now()));audit(c,u['id'],'task_created',f'Task {cur.lastrowid} created');return {'id':cur.lastrowid}
@app.patch('/api/tasks/{task_id}')
def update_task(task_id:int,b:TaskUpdate,request:Request):
    u=user_for(request)
    if b.status not in STATUSES or (b.status=='blocked' and not b.blocker):raise HTTPException(422,'Select valid status and explain blockers.')
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=select_task(c,u,task_id)
        if b.status=='done' and c.execute(
                "SELECT 1 FROM dependencies d JOIN tasks t ON t.id=d.prerequisite WHERE d.task=? AND t.status!='done'",(task_id,)).fetchone():
            raise HTTPException(409,'Complete prerequisites first.')
        if row['status']=='done' and b.status!='done' and c.execute(
                "SELECT 1 FROM dependencies d JOIN tasks t ON t.id=d.task WHERE d.prerequisite=? AND t.status='done'",(task_id,)).fetchone():
            raise HTTPException(409,'Reopen completed dependents first.')
        c.execute('UPDATE tasks SET status=?,blocker=?,updated_at=? WHERE id=?',(b.status,b.blocker if b.status=='blocked' else '',now(),row['id']));audit(c,u['id'],'task_updated',f'Task {task_id}: {row["status"]} → {b.status}')
    return {'ok':True}
@app.post('/api/updates')
def daily_update(b:DailyUpdate,request:Request):
    u=user_for(request)
    with db() as c:
        c.execute('INSERT INTO updates(user_id,local_date,completed,"next",blocker,created_at) VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,local_date) DO UPDATE SET completed=excluded.completed,"next"=excluded."next",blocker=excluded.blocker,created_at=excluded.created_at',(u['id'],today(),b.completed,b.next,b.blocker,now()));audit(c,u['id'],'daily_update','Daily operational update submitted')
    return {'ok':True}
@app.get('/api/updates')
def list_updates(request:Request):
    u=user_for(request);require_lead(u)
    with db() as c:
        q='SELECT up.*,u.name,u.dept FROM updates up JOIN users u ON up.user_id=u.id';args=[]
        if u['role']=='head':q+=' WHERE u.dept=?';args=[u['dept']]
        return [dict(r) for r in c.execute(q+' ORDER BY up.local_date DESC,up.id DESC LIMIT 100',args)]
@app.get('/api/reports')
def reports(request:Request):
    u=user_for(request);require_lead(u);scope='all' if u['role']=='admin' else u['dept']
    with db() as c:
        live=operational_snapshot(c,scope)
        history=[{'id':r['id'],'slot':r['slot'],'created_at':r['created_at'],'payload':json.loads(r['payload'])} for r in c.execute('SELECT * FROM reports WHERE scope=? ORDER BY id DESC LIMIT 20',(scope,))]
    return {'live':live,'history':history}
@app.post('/api/reports/run')
def run(request:Request):
    u=user_for(request);require_lead(u)
    scope='all' if u['role']=='admin' else u['dept']
    report_id=run_report(scope,'manual:'+now());return {'id':report_id}
@app.get('/api/audit')
def audit_log(request:Request):
    u=user_for(request)
    if u['role']!='admin':raise HTTPException(403,'Admin access required.')
    with db() as c:return [dict(r) for r in c.execute('SELECT a.id,a.action,a.detail,a.created_at,u.name FROM audit a LEFT JOIN users u ON a.user_id=u.id ORDER BY a.id DESC LIMIT 100')]

def create_admin(email,name,password):
    if '@' not in email or len(password)<12:raise ValueError('Provide valid email and a password of at least 12 characters.')
    init()
    with db() as c:
        c.execute('INSERT INTO users(name,email,title,dept,role,password_hash,must_change,created_at) VALUES(?,?,?,?,?,?,?,?)',(name,email.lower(),'Administrator','Leadership','admin',hash_password(password),0,now()))
    print('Admin created. Sign in with the selected email.')
if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='create-admin':
        password=getpass('New admin password (12+ characters): ')
        if password!=getpass('Confirm password: '):sys.exit('Passwords differ.')
        create_admin(sys.argv[2],sys.argv[3],password)
    else:sys.exit('Usage: python app.py create-admin admin@example.com "Admin Name"')
