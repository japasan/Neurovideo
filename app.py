"""Humanos vs IA · Servicio WSGI, versión 0.10.0."""
import research as rs, mysql_copy
from urllib.parse import parse_qs
import csv, io, json, os, random, re, secrets, sqlite3, sys, threading, webbrowser, hashlib
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse, unquote
from contextlib import contextmanager
ROOT=Path(__file__).resolve().parent
DEMO=False
DATA=Path(os.environ.get('NEUROVIDEO_DATA',Path.home()/'NeuroVideo_Datos'))/'humanos_080'
TYPES=json.loads((ROOT/'tipos.json').read_text())
CATALOG=json.loads((ROOT/"descriptores.json").read_text())
LABELS=dict(TYPES,NE='No epiléptico',IND='Indeterminado')
GROUPS=['Neuropediatra','Pediatra general','Residente de pediatría']
TOKEN=secrets.token_urlsafe(32)
from http.cookies import SimpleCookie

def require(cond,msg):
    if not cond: raise ValueError(msg)
@contextmanager
def db():
    con=sqlite3.connect(DATA/'estudio.sqlite3',timeout=15)
    con.row_factory=sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    try:
        with con:yield con
    finally:con.close()
def init():
    (DATA/'videos').mkdir(parents=True,exist_ok=True)
    with db() as c:c.executescript("""
    CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY,name TEXT,surname TEXT,center TEXT,role TEXT,quota INTEGER,active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS clips(id INTEGER PRIMARY KEY AUTOINCREMENT,digest TEXT UNIQUE,ext TEXT,gpt TEXT DEFAULT '',gem TEXT DEFAULT '',gver TEXT DEFAULT '',mver TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS tasks(p INTEGER REFERENCES people,v INTEGER REFERENCES clips,ord INTEGER,PRIMARY KEY(p,v));
    CREATE TABLE IF NOT EXISTS readings(p INTEGER,v INTEGER,trial INTEGER,stamp TEXT DEFAULT CURRENT_TIMESTAMP,answer TEXT,PRIMARY KEY(p,v,trial),FOREIGN KEY(p,v) REFERENCES tasks);
    """)
    with db() as c:
        columns={r[1] for r in c.execute('pragma table_info(clips)')}
        for col in ('claude','cver','filename'):
            if col not in columns:c.execute(f"alter table clips add column {col} text default ''")
        rs.init(c)
        c.execute('create table if not exists release_results(p integer primary key references people)')
        c.executescript("""
        CREATE TABLE IF NOT EXISTS accounts(
        id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE NOT NULL,
        salt BLOB NOT NULL, verifier BLOB NOT NULL, person INTEGER UNIQUE REFERENCES people,
        active INTEGER DEFAULT 1, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY,p INTEGER,trial INTEGER,second INTEGER,
          expires INTEGER,account INTEGER REFERENCES accounts);
        CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
        """)
        c.execute("BEGIN IMMEDIATE")
        if not c.execute('select 1 from accounts').fetchone():
            global FIRST_LOGIN
            account(c,None,ADMIN_USER,ADMIN_KEY)
            FIRST_LOGIN=True
        c.execute('create table if not exists study_phase(id integer primary key, phase integer check(phase in (1,2)))')
        first=c.execute('insert or ignore into study_phase values(1,1)').rowcount
        c.execute('create table if not exists protocol(id integer primary key, days integer not null)')
        migrate=c.execute('insert or ignore into protocol(id,days) values(1,14)').rowcount
        # Apply the former default only once. Scheduled openings stay fixed.
        if 'default_revision' not in {r[1] for r in c.execute('pragma table_info(protocol)')}:
            c.execute('alter table protocol add column default_revision integer not null default 1')
            c.execute('update protocol set days=14 where id=1 and days=21')
        c.execute('create table if not exists openings(p integer references people,trial integer,finished text,opens text,primary key(p,trial))')
        legacy=migrate and c.execute('select phase from study_phase where id=1').fetchone()[0]==2
        for person in rows(c,'select id from people where active=1'):
            assign(c,person['id'],first)
            for t in (0,1):schedule(c,person['id'],t,legacy)
def derive(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,650000)
def account(c,person,username,password,uid=0):
    username=username.strip().lower()
    require(re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,47}',username),'Usa entre 3 y 48 caracteres de usuario, con letras sin tilde, números, punto, guion o guion bajo.')
    require(not c.execute('select 1 from accounts where username=? and id!=?',(username,uid)).fetchone(),'Nombre de usuario ya registrado.')
    if password or not uid:
        require(isinstance(password,str) and 6<=len(password)<=128 and password.strip() and username!=password.lower(),'La contraseña debe tener entre 6 y 128 caracteres.')
        salt=secrets.token_bytes(16);hashed=derive(password,salt)
    if not uid:
        return c.execute('insert into accounts(username,salt,verifier,person) values(?,?,?,?)',(username,salt,hashed,person)).lastrowid
    old=c.execute('select username from accounts where id=? and person is ?',(uid,person)).fetchone()
    require(old,'Cuenta no encontrada.')
    if password or username!=old[0]:
        c.execute('delete from sessions where account=?',(uid,))
        c.execute('update accounts set username=? where id=?',(username,uid))
        if password:c.execute('update accounts set salt=?,verifier=? where id=?',(salt,hashed,uid))
    return uid

def rows(c,q,args=()):return [dict(x) for x in c.execute(q,args)]
def days(c):
    return c.execute('select days from protocol where id=1').fetchone()[0]

def schedule(c,p,t,legacy=False):
    total=c.execute('select count(*) from tasks where p=?',(p,)).fetchone()[0]
    count,finished=c.execute('select count(*),max(stamp) from readings where p=? and trial=?',(p,t)).fetchone()
    if not total or count<total:
        c.execute('delete from openings where p=? and trial=?',(p,t))
        c.execute('update follow set due=NULL where p=? and trial=? and answer is null and due is not null',(p,t))
        return
    if c.execute('select 1 from openings where p=? and trial=?',(p,t)).fetchone():return
    started=c.execute('select min(stamp) from follow where p=? and trial=? and answer is not null',(p,t)).fetchone()[0]
    delay=0 if t or legacy or started else days(c)
    opens=c.execute('select datetime(?,?)',(finished,f'+{delay} days')).fetchone()[0]
    c.execute('insert into openings values(?,?,?,?)',(p,t,finished,opens))
    c.execute('update follow set due=? where p=? and trial=? and answer is null',(opens,p,t))

def stage(c,p,t):
    row=c.execute('select finished,opens,opens<=CURRENT_TIMESTAMP from openings where p=? and trial=?',(p,t)).fetchone()
    if not row:return dict(stage='first',second=False,opens=None)
    done=not c.execute('select 1 from follow where p=? and trial=? and answer is null',(p,t)).fetchone()
    return dict(stage='done' if done else 'second' if row[2] else 'waiting',second=bool(row[2]),opens=row[1],finished=row[0])

def prepare_repeat(c,p,t,reset=False):
    first=[r[0] for r in c.execute('select v from tasks where p=? order by ord',(p,))]
    existing={r['v']:r for r in c.execute('select v,answer from follow where p=? and trial=?',(p,t))}
    if not reset and len(existing)==len(first):return
    # Keep submitted records intact, including any historical assisted readings.
    fixed=[v for v,r in existing.items() if r['answer']]
    pending=[v for v in first if v not in fixed]
    rng=random.SystemRandom()
    rng.shuffle(pending)
    while len(pending)>1 and not fixed and pending==first:rng.shuffle(pending)
    for n,v in enumerate(pending,len(first)+1):
        if v in existing:
            c.execute("update follow set ord=?,arm='Repetición',hints='{}',due=date('now') where p=? and trial=? and v=?",(n,p,t,v))
        else:
            alias=secrets.randbelow(900000000)+100000000
            while c.execute('select 1 from follow where alias=?',(alias,)).fetchone():
                alias=secrets.randbelow(900000000)+100000000
            c.execute("insert into follow(p,v,trial,alias,ord,arm,due,hints) values(?,?,?,?,?,'Repetición',date('now'),'{}')",(p,v,t,alias,n))

def assign(c,p,reset=False):
    c.execute('update people set quota=(select count(*) from clips) where id=?',(p,))
    ids=[r[0] for r in c.execute('select id from clips where id not in (select v from tasks where p=?)',(p,))]
    random.SystemRandom().shuffle(ids)
    pos=c.execute('select coalesce(max(ord),0) from tasks where p=?',(p,)).fetchone()[0]
    for i,v in enumerate(ids):c.execute('insert into tasks values(?,?,?)',(p,v,pos+i+1))
    if ids or reset:
        pending=[r[0] for r in c.execute('select v from tasks where p=? and v not in (select v from readings where p=? and trial=0)',(p,p))]
        random.SystemRandom().shuffle(pending)
        for i,v in enumerate(pending,1):
            c.execute('update tasks set ord=? where p=? and v=?',(pos+len(ids)+i,p,v))
    for t in (0,1):
        prepare_repeat(c,p,t,reset)
        if ids:schedule(c,p,t)

def state(c):
    return dict(days=days(c),stages={i:stage(c,i,0) for i, in c.execute('select id from people')},admins=rows(c,'select id,username,active from accounts where person is null order by username'),released=[r[0] for r in c.execute("select p from release_results")],**rs.metadata(c),demo=DEMO,default_id=0,people=rows(c,'select people.*,accounts.username from people join accounts on accounts.person=people.id order by surname,name'),clips=rows(c,'select id,gpt,gem,gver,mver,claude,cver,filename from clips order by id'),tasks=rows(c,'select * from tasks order by p,ord'),reads=[dict(r,answer=json.loads(r['answer'])) for r in rows(c,'select * from readings order by stamp desc')],labels=LABELS,groups=GROUPS)
def txt(d,k,n=120):
    s=d[k];require(isinstance(s,str) and 0<len(s.strip())<=n,'Revisa los campos obligatorios.');return s.strip()
def change(c,d):
    op=d['op'];p=int(d.get('p',0));v=int(d.get('v',0))
    if not c.in_transaction:c.execute('BEGIN IMMEDIATE')
    who=c.execute('select * from people where id=?',(p,)).fetchone()
    if p:require(who,'Investigador inexistente.')
    if op=='person':
        a=[txt(d,k) for k in ('name','surname','center','role')]
        require(a[3] in GROUPS,'Perfil no válido.')
        n=0
        if p:c.execute('update people set name=?,surname=?,center=?,role=?,quota=? where id=?',a+[n,p])
        else:p=c.execute('insert into people(name,surname,center,role,quota) values(?,?,?,?,?)',a+[n]).lastrowid
        acc=c.execute('select id from accounts where person=?',(p,)).fetchone()
        account(c,p,d['username'],d.get('password',''),acc[0] if acc else 0)
        assign(c,p)
    elif op=='active':
        c.execute('update people set active=1-active where id=?',(p,))
        if not who['active']:assign(c,p)
        else:
            c.execute('delete from sessions where p=?',(p,))

    elif op=='interval':
        n=d['days']
        require(type(n)==int and 0<=n<=365,'Indica un número entero de 0 a 365 días.')
        c.execute('update protocol set days=? where id=1',(n,))
    elif op=='rename':
        require(c.execute('update clips set filename=? where id=?',(txt(d,'filename',512),v)).rowcount,'Vídeo no encontrado.')
    elif op=='clear':
        c.execute('delete from follow where trial=1 and p=?',(p,))
        c.execute('delete from readings where trial=1 and p=?',(p,))
        prepare_repeat(c,p,1)
        schedule(c,p,1)
    elif op=='read':
        require(who and who['active'] and c.execute('select 1 from tasks where p=? and v=?',(p,v)).fetchone(),'Asignación no disponible.')
        trial=int(d['trial']);a=d['answer']
        require(not DEMO or trial==1,'Solo se admiten lecturas de prueba.')
        require(trial in (0,1) and a['caso']==f'V{v:04}' and a['lector']==f'I{p:04}','Lectura incorrecta.')
        require(a['estado'] in ('LECTURA','EXCLUIDO_RECONOCIDO'),'Estado incorrecto.')
        if a['estado']=='LECTURA':
            rs.check_conf(a)
            k=a['naturaleza'];t=a['codigo_ilae']
            require(type(a['pases']) is int and a['pases']>=0 and k in ('E','IND','NE') ,'Revisa la valoración.')
            if k=='E':
                require(t in TYPES and t[0]==dict(F='1',U='2',G='3',NC='4').get(a['clase']),'Clase no válida.')
                a['etiqueta']=TYPES[t]
            else:require(not t,'Tipo inesperado.')
        require(not c.execute('select 1 from readings where p=? and v=? and trial=?',(p,v,trial)).fetchone(),'La lectura ya se cerró.')
        c.execute('insert into readings(p,v,trial,answer) values(?,?,?,?)',(p,v,trial,json.dumps(a,ensure_ascii=False)))
        schedule(c,p,trial)
    else:raise ValueError('Acción desconocida.')
    return {'p':p}
def reset_counts(c):
    return [c.execute('select count(*) from '+query).fetchone()[0] for query in (
        'people','readings','follow where answer is not null','runs','clips')]

def reset_study(c,sid,uid,d):
    password=d.get('password')
    require(isinstance(password,str) and 0<len(password)<=128,'Introduce tu contraseña de administrador.')
    require(d.get('confirm') is True,'Falta confirmar el reinicio.')
    c.execute('begin immediate')
    account_row=c.execute('''select a.salt,a.verifier from accounts a join sessions s on s.account=a.id
        where s.digest=? and s.expires>? and s.p=0 and a.id=? and a.person is null and a.active=1''',
        (sid,int(time.time()),uid)).fetchone()
    require(account_row,'Se necesita una sesión de administrador activa.')
    now=int(time.time())
    if len(failed)>=60 and failed[-60]>now-60:
        raise ValueError('Demasiados intentos. Espera un minuto.')
    if not secrets.compare_digest(derive(password,account_row['salt']),account_row['verifier']):
        failed.append(now)
        raise ValueError('Contraseña de administrador incorrecta. No se ha eliminado ningún dato.')
    require(d.get('counts')==reset_counts(c),'Han cambiado los registros. Cierra la ventana y vuelve a revisar el resumen.')
    # Preserve the final reference of legacy cases without keeping individual votes.
    for v, in c.execute('select distinct v from votes where v not in (select v from diagnoses)').fetchall():
        code=rs.reference(rows(c,'select code from votes where v=? order by slot',(v,)))
        if code:c.execute("insert into diagnoses values(?,?,'')",(v,code))
    c.execute('delete from sessions where digest<>?',(sid,))
    c.execute('delete from accounts where person is not null')
    if c.execute("select 1 from sqlite_master where type='table' and name='experience'").fetchone():
        c.execute('delete from experience')
    for table in ('votes','follow','readings','release_results','openings','tasks','people'):
        c.execute('delete from '+table)
    c.execute('update study_phase set phase=1 where id=1')
    c.execute('update protocol set days=14 where id=1')
    return {'ok':True}

def remove_clip(c,d):
    v=int(d['v'])
    c.execute('begin immediate')
    clip=c.execute('select ext,filename from clips where id=?',(v,)).fetchone()
    require(clip,'El vídeo ya no está en el banco.')
    require(d.get('confirm')==f'V{v:04}' and d.get('filename')==clip['filename'],'Confirma el vídeo que quieres eliminar.')
    counts=[c.execute('select count(*) from '+table+' where v=?'+condition,(v,)).fetchone()[0]
            for table,condition in [('readings',''),('follow',' and answer is not null'),('runs','')]]
    require(d.get('counts')==counts,'Han cambiado las valoraciones. Actualiza la página y vuelve a comprobarlas.')
    people=[r[0] for r in c.execute('select p from tasks where v=?',(v,))]
    for table in ('history','votes','runs','diagnoses','meta','follow','readings','tasks'):
        c.execute('delete from '+table+' where v=?',(v,))
    c.execute('delete from clips where id=?',(v,))
    for person in people:
        c.execute('update people set quota=(select count(*) from tasks where p=?) where id=?',(person,person))
        for t in (0,1):schedule(c,person,t)
    path=DATA/'videos'/f"{v}.{clip['ext']}"
    staged=path.with_name(secrets.token_hex(16)+'.deleting')
    moved=path.exists()
    if moved:path.replace(staged)
    try:c.commit()
    except Exception:
        if moved:staged.replace(path)
        raise
    if moved:
        try:staged.unlink()
        except OSError:return {'warning':'Vídeo retirado del banco. Queda un archivo .deleting pendiente de retirar del disco del servidor.'}
    return {'deleted':v}

def upload(stream,size,ext,filename,code,source):
    rs.validate_reference(code,source,LABELS)
    require(ext in ('mp4','webm','mov','m4v') and 0<size<=2*1024**3,'Usa MP4, MOV, M4V o WebM de hasta 2 GB.')
    tmp=DATA/(secrets.token_hex(12)+'.tmp');h=hashlib.sha256()
    try:
        with tmp.open('wb') as out:
            while size:
                buf=stream.read(min(size,1024**2));require(buf,'Carga interrumpida.');size-=len(buf);h.update(buf);out.write(buf)
        with tmp.open('rb') as f:header=f.read(32)
        require(header.startswith(bytes.fromhex('1a45dfa3')) if ext=='webm' else header[4:8] in (b'ftyp',b'moov',b'mdat',b'wide'),'El archivo no parece un vídeo compatible.')
        with db() as c:
            c.execute('begin immediate')
            previous=c.execute('select id from clips where digest=?',(h.hexdigest(),)).fetchone()
            if previous:raise ValueError(f'Vídeo duplicado. Ya existe como V{previous[0]:04}. No se ha añadido.')
            v=c.execute('insert into clips(digest,ext,filename) values(?,?,?)',(h.hexdigest(),ext,filename[:512])).lastrowid
            rs.save_reference(c,v,code,source)
            for row in rows(c,'select id from people where active=1'):assign(c,row['id'])
            tmp.replace(DATA/'videos'/f'{v}.{ext}')
            return {'v':v}
    finally:tmp.unlink(missing_ok=True)
import time
from http import HTTPStatus
from wsgiref.simple_server import make_server,WSGIServer,WSGIRequestHandler
from socketserver import ThreadingMixIn
from collections import deque
os.umask(0o077)
ONLINE=__name__!='__main__' or bool(os.getenv('PUBLIC_ORIGIN'))
FIRST_LOGIN=False
ADMIN_USER=os.getenv('ADMIN_USER','admin').strip().lower()
ADMIN_KEY=os.getenv('ADMIN_PASSWORD') or ('' if ONLINE else secrets.token_urlsafe(18))
ORIGIN=(os.getenv('PUBLIC_ORIGIN') or os.getenv('RENDER_EXTERNAL_URL','')).rstrip('/')
if ONLINE:
    require(ADMIN_KEY.strip()==ADMIN_KEY and 6<=len(ADMIN_KEY)<=128 and re.fullmatch(r'https://[a-zA-Z0-9.-]+(:\d+)?',ORIGIN) and os.getenv('NEUROVIDEO_DATA'),'Configura PUBLIC_ORIGIN HTTPS, ADMIN_PASSWORD (6–128 caracteres) y NEUROVIDEO_DATA.')
COOKIE='__Host-hvia' if ONLINE else 'hvia_local'
failed=deque(maxlen=200)
def digest(x):return hashlib.sha256(x.encode()).hexdigest()
def getstate(c,p,t,second=None,current=None):
    if not p:
        info=state(c)
        # One response per (person, video, session, trial). Exclusions and unanswered tasks are separate.
        counts={}
        for index,table in enumerate(('readings','follow')):
            for r in c.execute(f'select p,v,trial,answer from {table} where answer is not null'):
                if json.loads(r['answer']).get('estado')=='LECTURA':
                    counts.setdefault((r['v'],r['trial'],index),set()).add(r['p'])
        for video in info['clips']:
            video['reviews']=[[len(counts.get((video['id'],trial,index),())) for index in (0,1)] for trial in (0,1)]
        return info
    people=rows(c,'select * from people where id=?',(p,))
    current=current or stage(c,p,t)
    if current['stage'] in ('waiting','done'):
        tasks,reads=[],[]
    elif current['second']:
        tasks,reads=rs.follow_state(c,p,t)
    else:
        tasks=rows(c,'select * from tasks where p=? order by ord',(p,))
        reads=[dict(r,answer=json.loads(r['answer'])) for r in rows(c,'select * from readings where p=? and trial=?',(p,t))]
    for r in reads:r['answer']={'estado':r['answer']['estado']}
    people[0]['quota']=len(tasks)
    return dict(catalog=CATALOG,demo=False,default_id=p,reader=True,trial=t,labels=LABELS,people=people,tasks=tasks,reads=reads,hidden=True,**current)
def sendfile(path,start,total):
    with path.open('rb') as f:
        f.seek(start)
        while total:
            b=f.read(min(262144,total))
            if not b:break
            yield b
            total-=len(b)

def validate_signs(a):
    signs=a.get('descriptores',[])
    require(type(signs)==list and len(signs)<=120,'Lista de descriptores incorrecta.')
    if not signs:return
    require(a.get('estado')=='LECTURA' and a.get('naturaleza')=='E' and str(a.get('codigo_ilae','')).startswith(('1','2')),'Descriptores no aplicables.')
    seen=set()
    for x in signs:
        require(type(x)==dict and set(x)=={'grupo','nombre','lado','parte'} and all(type(v)==str for v in x.values()),'Descriptor incorrecto.')
        g,n=x['grupo'],x['nombre']
        key=(g,n if g!='Otros' else '')
        require(key not in seen and (0<len(n.strip()) and len(n)<=250 if g=='Otros' else n in CATALOG['grupos'].get(g,[])),'Descriptor no válido o repetido.')
        require(x['lado'] in ['']+CATALOG['lados'] and len(x['parte'])<=80,'Modificador no válido.')
        seen.add(key)

def application(env,respond):
    method=env['REQUEST_METHOD'];path=env['PATH_INFO']
    headers=[('Cache-Control','no-store'),('Referrer-Policy','same-origin' if path=='/' else 'no-referrer'),('X-Content-Type-Options','nosniff'),('X-Frame-Options','SAMEORIGIN'),('Content-Security-Policy',"frame-ancestors 'self'; base-uri 'none'; object-src 'none'")]
    if ONLINE:headers.append(('Strict-Transport-Security','max-age=31536000'))
    def send(obj,mime='application/json',status=200):
        b=obj if type(obj)==bytes else json.dumps(obj,ensure_ascii=False).encode()
        respond(str(status)+' '+HTTPStatus(status).phrase,headers+[('Content-Type',mime),('Content-Length',str(len(b)))])
        return [b]
    def fail(n=403,msg='Acceso no disponible.'):return send({'error':msg},status=n)
    if path=='/health' and method=='GET':return send({'ok':True})
    if env.get('HTTP_HOST','').lower()!=urlparse(ORIGIN).netloc.lower():
        return fail(403,'Dominio incorrecto. Revisa PUBLIC_ORIGIN en el servidor.')
    # Admitir enlaces externos solo a la portada pública en ventana principal.
    public_navigation=(method=='GET' and path=='/' and
                       env.get('HTTP_SEC_FETCH_MODE')=='navigate' and
                       env.get('HTTP_SEC_FETCH_DEST')=='document')
    if not public_navigation and env.get('HTTP_SEC_FETCH_SITE','none') not in ('same-origin','none'):
        return fail()
    if method=='POST' and (env.get('HTTP_ORIGIN')!=ORIGIN or (path!='/mysql' and env.get('HTTP_X_LOCAL')!=TOKEN)):return fail()
    if method not in ('GET','POST'):return fail(405)
    try:
        if method=='GET' and path in ('/','/study.js'):
            return send((ROOT/('index.html' if path=='/' else 'study.js')).read_bytes().replace(b'__TOKEN__',TOKEN.encode()),'text/html; charset=utf-8' if path=='/' else 'text/javascript; charset=utf-8')
        jar=SimpleCookie();jar.load(env.get('HTTP_COOKIE',''))
        sid=digest(jar[COOKIE].value if COOKIE in jar else '')
        now=int(time.time())
        with db() as c:
            def switch(p,t=0,s=0):
                token=secrets.token_urlsafe(36)
                c.execute('delete from sessions where digest=? or expires<=?',(sid,now))
                if p is not None:c.execute('insert into sessions values(?,?,?,?,?,?)',(digest(token),p,t,s,now+14400,uid))
                headers.append(('Set-Cookie',COOKIE+'='+token+'; Path=/; HttpOnly; SameSite=Strict; Max-Age='+('14400' if p is not None else '0')+('; Secure' if ONLINE else '')))
                c.commit()
                return send({'ok':True})
            n=int(env.get('CONTENT_LENGTH') or 0)
            if method=='POST' and path=='/login':
                if len(failed)>=60 and failed[-60]>now-60:return fail(429,'Demasiados intentos. Espera un minuto.')
                require(0<n<2048,'Credenciales incorrectas.')
                credentials=json.loads(env['wsgi.input'].read(n))
                username=credentials.get('username','').strip().lower()
                password=credentials.get('password','')
                hit=c.execute('select * from accounts where username=? and active=1 and (person is null or person in (select id from people where active=1))',(username,)).fetchone()
                hashed=derive(password,hit['salt'] if hit else bytes(16))
                if hit and secrets.compare_digest(hashed,hit['verifier']):
                    uid=hit['id']
                    c.execute('begin immediate')
                    if c.execute('select 1 from accounts where id=? and username=? and active=1 and verifier=? and (person is null or person in (select id from people where active=1))',(uid,username,hashed)).fetchone():
                        return switch(hit['person'] or 0)
                failed.append(now);return fail(401,'Usuario o contraseña incorrectos, o cuenta desactivada.')
            sess=c.execute('''select s.p,s.trial,s.second,s.account,a.username from sessions s join accounts a on a.id=s.account
               where s.digest=? and expires>? and a.active=1 and (a.person is null or a.person=s.p)
               and (s.p=0 or s.p in (select id from people where active=1))''',(sid,now)).fetchone()
            if not sess:return send({'locked':True}) if path=='/state' else fail()
            p,t,second,uid,username=sess
            if p:
                if method=='POST':c.execute('begin immediate')
                else:c.execute('begin')
                current=stage(c,p,t)
                second=current['second']
                if method=='GET' and path=='/phase':return send(dict(current,total=c.execute('select count(*) from tasks where p=?',(p,)).fetchone()[0]))
                if method=='GET' and path!='/state' and current['stage'] in ('waiting','done'):return fail()
            if method=='GET':
                if path=='/state':return send(dict(getstate(c,p,t,current=current if p else None),username=username,account_id=uid))
                if path=='/test' and p:return send((ROOT/'test.html').read_bytes(),'text/html; charset=utf-8')
                if not re.fullmatch('/video/[0-9]+',path):return fail(404)
                v=int(path.split('/')[-1])
                if p and second:
                    hit=c.execute("select v from follow where p=? and trial=? and alias=? and due<=CURRENT_TIMESTAMP",(p,t,v)).fetchone()
                    if not hit:return fail()
                    v=hit[0]
                elif p and not c.execute('select 1 from tasks where p=? and v=?',(p,v)).fetchone():return fail()
                row=c.execute('select ext from clips where id=?',(v,)).fetchone()
                if not row:return fail(404)
                file=DATA/'videos'/f'{v}.{row[0]}'
                if not file.is_file():return fail(404)
                size=file.stat().st_size;start=0;end=size-1;status='200 OK'
                if env.get('HTTP_RANGE'):
                    m=re.fullmatch(r'bytes=(\d+)-(\d*)',env['HTTP_RANGE'])
                    if not m:return fail(416)
                    start=int(m[1]);end=min(int(m[2] or end),end)
                    if start>end:return fail(416)
                    status='206 Partial Content';headers.append(('Content-Range',f'bytes {start}-{end}/{size}'))
                length=end-start+1
                respond(status,headers+[('Content-Type',{'mov':'video/quicktime','webm':'video/webm'}.get(row[0],'video/mp4')),('Content-Length',str(length)),('Accept-Ranges','bytes')])
                return sendfile(file,start,length)
            if path=='/mysql':
                if p or not 0<n<2048:return fail()
                form=parse_qs(env['wsgi.input'].read(n).decode())
                if form.get('token')!=[TOKEN]:return fail()
                user=c.execute('select * from accounts where id=? and person is null and active=1',(uid,)).fetchone()
                if not user or (len(failed)>=60 and failed[-60]>now-60):return fail()
                if not secrets.compare_digest(derive(form.get('password',[''])[0],user['salt']),user['verifier']):
                    failed.append(now)
                    return send('Contraseña incorrecta. Vuelve a Administración para intentarlo de nuevo.'.encode(),'text/plain; charset=utf-8',403)
                name,stream=mysql_copy.prepare(c,DATA/'videos',form.get('videos')==['1'],LABELS,rs.ORIGINS,rs.SOURCES,CATALOG)
                respond('200 OK',headers+[('Content-Type','application/sql'),('Content-Disposition',f'attachment; filename="{name}.sql"')])
                return stream
            if not p and path.startswith('/upload/'):return send(upload(env['wsgi.input'],n,path.split('/')[-1],unquote(env.get('HTTP_X_VIDEO_NAME','')),env.get('HTTP_X_CODE'),env.get('HTTP_X_SOURCE')))
            require(path=='/api' and 0<n<25000000,'Solicitud no válida.')
            d=json.loads(env['wsgi.input'].read(n));op=d['op']
            if op=='logout':return switch(None)
            if op=='password':
                user=c.execute('select * from accounts where id=?',(uid,)).fetchone()
                require(user and (user['person'] or 0)==p,'Cambia la contraseña desde tu perfil original.')
                require(secrets.compare_digest(derive(d['current'],user['salt']),user['verifier']),'La contraseña actual es incorrecta.')
                require(d['password'] and d['password']!=d['current'],'Elige otra contraseña.')
                account(c,user['person'],username,d['password'],uid)
                return switch(None)
            if p:
                if op!='read' or (d.get('p'),d.get('trial'))!=(p,t):return fail()
                require(current['stage'] in ('first','second'),'No hay una sesión abierta. Actualiza la página.')
                validate_signs(d['answer'])
                result=rs.follow_save(c,d,TYPES) if second else change(c,d)
            elif op=='reset_study':result=reset_study(c,sid,uid,d)
            elif op=='remove_clip':result=remove_clip(c,d)
            elif op=='enter':
                target=d['p'];test=d['trial']
                require(test in (0,1) and c.execute('select 1 from people where active=1 and id=?',(target,)).fetchone(),'Perfil inactivo.')
                return switch(target,test)
            elif op=='administrator':
                c.execute('BEGIN IMMEDIATE')
                target=int(d.get('id',0))
                account(c,None,d['username'],d.get('password',''),target)
                result={'relogin':target==uid and bool(d.get('password') or d['username'].strip().lower()!=username)}
            elif op=='toggle_admin':
                c.execute('BEGIN IMMEDIATE')
                target=int(d['id'])
                require(target!=uid,'No puedes desactivar tu propia cuenta.')
                require(c.execute('update accounts set active=1-active where id=? and person is null',(target,)).rowcount,'Administrador no encontrado.')
                c.execute('delete from sessions where account=?',(target,))
                result={}
            elif op=='grid':
                require(isinstance(d['items'],list) and 1<=len(d['items'])<=10000,'Lote no válido.')
                for item in d['items']:rs.admin(c,dict(item,op='run'),LABELS,False)
                result={'count':len(d['items'])}
            elif op in ('diagnosis','run','meta','batch'):result=rs.admin(c,d,LABELS,False)
            elif op in ('metrics','archive'):
                c.execute('begin')
                result=rs.metrics(c,d['trial'],TYPES,int(d['B']),d['subset'],d['strong'])
                if op=='archive':return send(rs.archive(result,d),'application/zip')
                result.pop('exports')
            elif op=='read':return fail()
            else:result=change(c,d)
            c.commit();return send(result)
    except ValueError as ex:return fail(400,str(ex))
    except (KeyError,AttributeError,TypeError,OverflowError,IndexError):return fail(400,'Revisa el formato de los datos.')
    except (sqlite3.Error,OSError):return fail(500,'No se pudo completar la operación de almacenamiento.')
if __name__=='__main__':
    require(not ONLINE,'Para HTTPS inicia el servicio WSGI según la guía.')
    class Local(ThreadingMixIn,WSGIServer):daemon_threads=True
    class Quiet(WSGIRequestHandler):
        def log_message(self,*a):pass
    init()
    with make_server('127.0.0.1',0,application,server_class=Local,handler_class=Quiet) as server:
        ORIGIN='http://127.0.0.1:'+str(server.server_port)
        print('Humanos vs IA 0.10.0',ORIGIN,flush=True)
        if FIRST_LOGIN:print('Usuario inicial:',ADMIN_USER,'\nContraseña inicial:',ADMIN_KEY,'\nGuárdala ahora. Solo se muestra una vez.',flush=True)
        else:print('Usa tu usuario y contraseña habituales de la versión 0.8.',flush=True)
        threading.Timer(.6,webbrowser.open,args=[ORIGIN]).start()
        try:server.serve_forever()
        except KeyboardInterrupt:pass
else:init()
