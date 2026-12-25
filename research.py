"""Registro de investigación local. Las repeticiones nunca sustituyen la primera respuesta."""
import json, random, re, secrets, datetime as dt, itertools, collections, math
from statistics import mean
MODELS=['ChatGPT','Gemini','Claude']
FIELDS=[('gpt','gver'),('gem','mver'),('claude','cver')]
def check(ok,msg):
    if not ok: raise ValueError(msg)
def rows(c,q,args=()):
    return [dict(r) for r in c.execute(q,args)]
def dump(x): return json.dumps(x,ensure_ascii=False)
def init(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS meta(v INTEGER PRIMARY KEY REFERENCES clips,info TEXT);
    CREATE TABLE IF NOT EXISTS diagnoses(v INTEGER PRIMARY KEY REFERENCES clips,code TEXT NOT NULL,source TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS runs(v INTEGER REFERENCES clips,model TEXT,n INTEGER,code TEXT,version TEXT,confidence INTEGER,day TEXT,input TEXT,prompt TEXT,settings TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(v,model,n));
    CREATE TABLE IF NOT EXISTS votes(v INTEGER REFERENCES clips,slot INTEGER,expert TEXT,code TEXT,evidence TEXT,stamp TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(v,slot),unique(v,expert));
    CREATE TABLE IF NOT EXISTS follow(p INTEGER,v INTEGER,trial INTEGER,alias INTEGER UNIQUE,ord INTEGER,arm TEXT,due TEXT,hints TEXT,stamp TEXT,answer TEXT, PRIMARY KEY(p,v,trial),FOREIGN KEY(p,v) REFERENCES tasks);
    CREATE TABLE IF NOT EXISTS history(stamp TEXT DEFAULT CURRENT_TIMESTAMP,v INTEGER,model TEXT,n INTEGER,previous TEXT);
    """)
    cols={r[1] for r in c.execute('pragma table_info(runs)')}
    for k in ['seguridad_epilepsia','seguridad_codigo','confianza_tipo_no_valorable']:
        if k not in cols:c.execute('alter table runs add column '+k+' INTEGER')
    for model,(k,z) in zip(MODELS,FIELDS):
        c.execute(f"""insert or ignore into runs(v,model,n,code,version,settings)
          select id,?,1,{k},{z},'Registro anterior a 0.6' from clips where {k}<>''""",(model,))
SOURCES={
    'expertos':'Revisión por expertos participantes en el estudio',
    'ilae':'Diagnóstico proporcionado por la ILAE',
    'fuente':'Diagnóstico proporcionado por la fuente del vídeo'
}
def validate_reference(code,source,labels):
    check(code in labels and code!='IND','Selecciona un código ILAE o episodio no epiléptico.')
    check(source in SOURCES,'Selecciona la procedencia del diagnóstico.')
def save_reference(c,v,code,source):
    c.execute('insert or replace into diagnoses(v,code,source) values(?,?,?)',(v,code,source))
def metadata(c):
    return dict(meta={r[0]:json.loads(r[1]) for r in c.execute('select * from meta')},
       diagnoses={r['v']:dict(r) for r in c.execute('select * from diagnoses')},sources=SOURCES,
       runs=rows(c,'select * from runs order by v,model,n'),votes=rows(c,'select * from votes order by v,slot'),
       follow=rows(c,'select p,v,trial,arm,due,stamp from follow order by ord'))
def reference(votes):
    if len(votes)<2:return ''
    if votes[0]['code']==votes[1]['code']:return votes[0]['code']
    return votes[2]['code'] if len(votes)==3 else ''
def code(a):
    return (a.get('codigo_ilae') or a.get('naturaleza')) if a.get('estado')=='LECTURA' else None
def check_conf(a):
    k=a['naturaleza'];e=a.get('seguridad_epilepsia');t=a.get('seguridad_codigo')
    if k=='IND':
        check(e is None and a.get('no_valorable') is True,'Falta indicar información visual insuficiente.')
    else:
        check(not a.get('no_valorable') and type(e)==int and 1<=e<=10 and k==('E' if e>=6 else 'NE'),'Revisa la escala de 1 a 10.')
    nv=a.get('confianza_tipo_no_valorable',False)
    check(type(nv)==bool and (k=='E' or not nv),'Opción de confianza no aplicable.')
    check((type(t)==int and 0<=t<=5) if k=='E' and not nv else t is None,'Revisa la confianza en el código.')
def admin(c,d,labels,demo):
    if not c.in_transaction:c.execute('begin immediate')
    op=d['op'];v=int(d.get('v',0));p=int(d.get('p',0))
    if op=='batch':
        import csv,io
        text=d['csv'].lstrip('\ufeff')
        lines=csv.DictReader(io.StringIO(text),delimiter=';')
        count=0
        for line in lines:
            if not (line.get('codigo') or '').strip():continue
            try:
                a={k:(x or '').strip() for k,x in line.items() if k}
                conf=a['seguridad_codigo'];nature=a['seguridad_epilepsia']
                entry=dict(op='run',v=int(a['video'].upper().lstrip('V')),model=a['modelo'],n=int(a['ejecucion']),
                 code=a['codigo'],version=a['version'],seguridad_codigo=int(conf) if conf and conf.upper()!='NV' else None,confianza_tipo_no_valorable=conf.upper()=='NV',seguridad_epilepsia=int(nature) if nature else None,day=a['fecha'],
                 input=a['entrada'],prompt=a['instrucciones'],settings=a['ajustes'])
                admin(c,entry,labels,demo)
                count+=1
            except (ValueError,TypeError,KeyError) as err:
                raise ValueError(f'Fila {lines.line_num}. {err}. Se ha cancelado el lote completo.')
        check(count,'No se encontraron respuestas. Usa la plantilla CSV separada por punto y coma.')
        return {'count':count}
    if op=='plan':
        t=int(d['trial']);pct=int(d['percent']);days=int(d['days'])
        check(t in (0,1) and (t or not demo) and 0<=pct<=100 and 0<=days<=365,'Parámetros de sesión inválidos.')
        check(t or not c.execute('select 1 from release_results where p=?',(p,)).fetchone(),'La sesión está cerrada.')
        check(t or days>=1,'En estudio utiliza al menos un día entre sesiones.')
        check(c.execute('select 1 from people where id=? and active=1',(p,)).fetchone(),'Perfil inactivo.')
        check(not c.execute('select 1 from follow where p=? and trial=?',(p,t)).fetchone(),'La segunda sesión ya está programada.')
        r=rows(c,'select * from readings where p=? and trial=?',(p,t))
        check(len(r)==c.execute('select count(*) from tasks where p=?',(p,)).fetchone()[0],'Completa primero todos los casos del banco.')
        ids=[i['v'] for i in r if code(json.loads(i['answer']))]
        check(ids,'Sin lecturas válidas.')
        rng=random.SystemRandom();rng.shuffle(ids)
        n=max(1,int(len(ids)*pct/100+.5)) if pct else 0
        md={v:json.loads(x) for v,x in c.execute('select * from meta')}
        # Agrupar todos los clips del mismo paciente para no contaminar los brazos.
        selected={md.get(i,{}).get('paciente') or i for i in ids[:n]}
        again=[i for i in ids if (md.get(i,{}).get('paciente') or i) in selected]
        schedule=[(i,'Repetición',{}) for i in again]
        if d['assist']:
            # Asignar pacientes completos al mismo brazo dentro de cada lector.
            groups=collections.defaultdict(list)
            for i in ids:
                if i in again:continue
                hints=dict(c.execute('select model,code from runs where n=1 and v=?',(i,)))
                check(len(hints)==3,'Completa las primeras respuestas de las tres IA en todos los vídeos antes de sortear la fase asistida.')
                groups[md.get(i,{}).get('paciente') or i].append((i,hints))
            check(len(groups)>=2,'Se necesitan dos pacientes distintos tras reservar las repeticiones. Reduce el porcentaje o añade casos.')
            arms=['Con IA','Control'];rng.shuffle(arms)
            blocks=list(groups.values());rng.shuffle(blocks)
            for j,block in enumerate(blocks):
                arm=arms[j%2]
                for i,h in block:schedule.append((i,arm,h if arm=='Con IA' else {}))
        check(schedule,'Elige un porcentaje de repetición o activa la fase asistida.')
        due=(dt.datetime.utcnow().date()+dt.timedelta(days=days)).isoformat()
        rng.shuffle(schedule)
        for j,(i,arm,h) in enumerate(schedule):
            alias=secrets.randbelow(900000000)+100000000
            while c.execute('select 1 from follow where alias=?',(alias,)).fetchone():alias=secrets.randbelow(900000000)+100000000
            c.execute('insert into follow(p,v,trial,alias,ord,arm,due,hints) values(?,?,?,?,?,?,?,?)',(p,i,t,alias,j,arm,due,dump(h)))
        return {'due':due,'count':len(schedule)}
    check(c.execute('select 1 from clips where id=?',(v,)).fetchone(),'Vídeo desconocido.')
    if op=='meta':
        a=d['info']
        check(set(a)<=set('paciente meses duracion sexo origen inicio final cara cuerpo audio interaccion calidad'.split()),'Campo de vídeo desconocido.')
        check(isinstance(a,dict) and all(isinstance(z,str) and len(z)<=80 for z in a.values()),'Datos inválidos.')
        check(not a.get('paciente') or re.fullmatch('[a-zA-Z0-9_-]{1,32}',a['paciente']),'Utiliza un código de paciente sin espacios.')
        for k,m in [('meses',215),('duracion',86400)]:
            if a.get(k):check(0<=float(a[k])<=m,'Edad o duración fuera de intervalo.')
        c.execute('insert or replace into meta values(?,?)',(v,dump(a)))
    elif op=='diagnosis':
        validate_reference(d['code'],d['source'],labels)
        save_reference(c,v,d['code'],d['source'])
    elif op=='run':
        m=d['model'];n=int(d['n']);z=d.get('code','')
        check(m in MODELS and 1<=n<=5 and c.execute('select id from clips where id=?',(v,)).fetchone(),'Modelo, vídeo o repetición incorrectos.')
        key=(v,m,n)
        old=c.execute('select * from runs where v=? and model=? and n=?',key).fetchone()
        prev=dict(old) if old else None
        check(d.get('original')==prev,'La fila ya existe o ha cambiado. Recarga antes de editar.')
        if old:c.execute('insert into history(v,model,n,previous) values(?,?,?,?)',(*key,dump(prev)))
        if not z:
            check(d.get('clear') and old,'Falta el código ILAE.')
            c.execute('delete from runs where v=? and model=? and n=?',key)
        else:
            check(z in labels,'Código ILAE no reconocido.')
            se=d.get('seguridad_epilepsia');sc=d.get('seguridad_codigo')
            nv=d.get('confianza_tipo_no_valorable',False)
            check_conf(dict(confianza_tipo_no_valorable=nv,naturaleza=z if z in ('NE','IND') else 'E',no_valorable=z=='IND',seguridad_epilepsia=se,seguridad_codigo=sc))
            details=[d.get(k,(prev or {}).get(k)) or '' for k in ('version','day','input','prompt','settings')]
            check(all(isinstance(x,str) and len(x)<=lim for x,lim in zip(details,(120,10,120,8000,500))),'Revisa los datos de la ejecución.')
            if details[1]:check(dt.date.fromisoformat(details[1])<=dt.date.today()+dt.timedelta(days=1),'Fecha futura.')
            c.execute('insert or replace into runs(v,model,n,code,version,day,input,prompt,settings,seguridad_epilepsia,seguridad_codigo,confianza_tipo_no_valorable) values(?,?,?,?,?,?,?,?,?,?,?,?)',(*key,z,*details,se,sc,int(nv)))
        if n==1:
            k,w=FIELDS[MODELS.index(m)]
            c.execute(f'update clips set {k}=?,{w}=? where id=?',(z,details[0] if z else '',v))
    else: raise ValueError('Acción no disponible.')
    return {}
def follow_state(c,p,t):
    tasks=[];reads=[]
    for r in rows(c,'select * from follow where p=? and trial=? order by ord',(p,t)):
        key=r['alias']
        tasks.append(dict(p=p,v=key,hints=json.loads(r['hints'])))
        if r['answer']:reads.append(dict(p=p,v=key,trial=t,answer=json.loads(r['answer'])))
    return tasks,reads
def follow_save(c,d,types):
    c.execute('begin immediate')
    a=d['answer'];p=d['p'];v=d['v'];t=d['trial']
    check(a['caso']==f'V{v:04}' and a['lector']==f'I{p:04}' and a['estado'] in ('LECTURA','EXCLUIDO_RECONOCIDO'),'Código de sesión incorrecto.')
    if a['estado']=='LECTURA':
        check_conf(a)
        check(a['naturaleza'] in ['E','NE','IND'] and type(a['pases'])==int and a['pases']>=0,'Lectura incorrecta.')
        z=a['codigo_ilae']
        if a['naturaleza']=='E':
            check(z in types and a['clase']=={'1':'F','2':'U','3':'G','4':'NC'}[z[0]],'Código ILAE incorrecto.')
            a['etiqueta']=types[z]
        else:check(not z,'Tipo inesperado.')
    check(c.execute("update follow set answer=?,stamp=CURRENT_TIMESTAMP where alias=? and p=? and trial=? and answer is null and due<=date('now')",(dump(a),v,p,t)).rowcount,'Caso cerrado o sesión no disponible.')
    return {}

def istype(z):return bool(z and z[0] in '1234')
def kind(u,v):
    if u==v:return 0
    if u[0]!=v[0]:return 3
    return 1 if u.startswith(v+'.') or v.startswith(u+'.') else 2
def kstats(pairs):
    n=len(pairs)
    if not n:return None,None
    left=collections.Counter();right=collections.Counter();agree=0
    for a,b in pairs:
        left[a]+=1;right[b]+=1;agree+=a==b
    e=sum(x*right[k] for k,x in left.items())
    return agree/n,(agree*n-e)/(n*n-e) if e<n*n else None
def avg(xs):
    a=[x for x in xs if x is not None]
    return sum(a)/len(a) if a else None
def num(x):return '—' if x is None else ('%.3f'%x).replace('.',',')
def pct(x):return '—' if x is None else ('%.1f'%(100*x)).replace('.',',')+' %'
def multi(records,q):
    if not records:return ['0','—','—','—']
    n=len(records[0]);f=collections.Counter(itertools.chain.from_iterable(records))
    if n<2:return [len(records),'—','—','—']
    o=avg([sum(k*(k-1) for k in collections.Counter(a).values())/(n*(n-1)) for a in records])
    e=sum((k/(n*len(records)))**2 for k in f.values());g=(1-e)/(q-1)
    return [len(records),pct(o),num((o-e)/(1-e) if e<1 else None),num((o-g)/(1-g))]
def majority(values):
    if len(values)<2 or not all(values):return None
    z,n=collections.Counter(values).most_common(1)[0]
    return z if n>len(values)/2 else None
def metrics(c,t,types,B=0,subset='Todo',strong=False):
    import io,csv,zipfile
    check(B in [0,500,2000,5000] and t in [0,1],'Parámetros inválidos.')
    info=metadata(c);md=info['meta']
    vids=[r[0] for r in c.execute('select id from clips order by id')]
    def matches(v):
        a=md.get(v,{})
        if subset=='Todo':return True
        if '=' in subset:
            k,x=subset.split('=',1)
            return a.get(k)==x
        ages={'0–23 meses':(0,23),'2–5 años':(24,71),'6–11 años':(72,143),'12–17 años':(144,215)}
        if subset in ages:
            lo,hi=ages[subset]
            return a.get('meses') and lo<=float(a['meses'])<=hi
        return subset in [a.get('calidad'),a.get('origen')]
    vids=[v for v in vids if matches(v)]
    check(vids,'Sin vídeos para esta selección.')
    def patient(v):return md.get(v,{}).get('paciente') or ('#'+str(v))
    patients=list(dict.fromkeys(patient(v) for v in vids))
    people={r['id']:r['role'] for r in rows(c,'select * from people')}
    H={p:'I%04d'%p for p in people}
    role={H[p]:k for p,k in people.items()}
    select=rows(c,'select * from readings where trial=? order by p,v',(t,))
    follow=rows(c,'select * from follow where trial=?',(t,))
    groups=collections.defaultdict(list);first={};conf={};runs={};votes=collections.defaultdict(list)
    tables=[];exports={}
    def table(name,head,body):
        tables.append(dict(name=name,head=head.split('|'),body=body))
    for r in info['votes']:votes[r['v']].append(r)
    refs={v:reference(a) for v,a in votes.items() if v in vids and (not strong or all('EEG' in j['evidence'] for j in a))}
    for v,r in info['diagnoses'].items():
        refs.pop(v,None)
        if v in vids and (not strong or md.get(v,{}).get('origen')=='Vídeo-EEG'):
            refs[v]=r['code']
    refs={v:z for v,z in refs.items() if istype(z)}
    hum=[]
    for r in select:
        a=json.loads(r['answer']);v=r['v'];h=H[r['p']]
        if v not in vids:continue
        hum.append(dict(video=v,perfil=role[h],fecha=r['stamp'],**a))
        if code(a):
            first[h,v]=code(a);conf[h,v]=a.get('seguridad_codigo')
    for r in info['runs']:
        m=r['model'];v=r['v']
        if v not in vids:continue
        runs[m,v,r['n']]=r['code']
        if r['n']==1:first[m,v]=r['code'];conf[m,v]=r['seguridad_codigo']
    humans=sorted({h for h,v in first if h in role})
    for h in humans:groups[role[h]].append(h)
    ai=MODELS
    panels={'Clínicos':humans,'IA':ai,**groups}
    allpairs=list(itertools.combinations(humans+ai,2))
    names=['Clínico–clínico','IA–IA','Clínico–IA']
    buckets=collections.defaultdict(list);detail=[];matrix=collections.Counter();raw=[]
    for l,r in allpairs:
        ix=1 if l in ai else 2 if r in ai else 0
        pair={v:(first.get((l,v)),first.get((r,v))) for v in vids}
        pair={v:(u,w) for v,(u,w) in pair.items() if u and w}
        if not pair:continue
        def nature(z):return 'E' if istype(z) else z
        nat=kstats([(nature(u),nature(w)) for u,w in pair.values()])
        pairs={v:(u,w) for v,(u,w) in pair.items() if istype(u) and istype(w)}
        exact=kstats(list(pairs.values()));cl=kstats([(u[0],w[0]) for u,w in pairs.values()])
        counts=[0]*4
        for v,(u,w) in pairs.items():
            k=kind(u,w);counts[k]+=1
            if ix==2:matrix[u,w]+=1
            raw.append(dict(video=v,lector1=l,lector2=r,codigo1=u,codigo2=w,discrepancia=k))
        detail.append([l,r,len(pair),num(nat[1]),len(pairs),pct(exact[0]),num(exact[1]),pct(cl[0]),num(cl[1])])
        item=(pairs,exact,cl,counts,nat)
        buckets[names[ix]].append(item)
        if ix==2:
            buckets[role[l]+' × '+r].append(item);buckets['Clínicos × '+r].append(item)
        if ix==0 and role[l]==role[r]:buckets[role[l]].append(item)
    boot=[[],[],[]];delta=[[],[],[]];contrasts=[(0,1),(0,2),(1,2)]
    if B and len(patients)>1:
        rng=random.Random(2025)
        prepared=[]
        for name in names:
            panel=[]
            for pairs,exact,*_ in buckets[name]:
                if exact[1] is None:continue
                clusters=collections.defaultdict(list)
                for v,ab in pairs.items():clusters[patient(v)].append(ab)
                panel.append([clusters[k] for k in patients])
            prepared.append(panel)
        for _ in range(B):
            sample=rng.choices(range(len(patients)),k=len(patients))
            stats=[]
            for i,panel in enumerate(prepared):
                vals=[kstats([ab for j in sample for ab in cluster[j]])[1] for cluster in panel]
                val=avg(vals) if vals and None not in vals else None
                if val is not None:boot[i].append(val)
                stats.append(val)
            for i,(l,r) in enumerate(contrasts):
                if stats[l]!=None and stats[r]!=None:delta[i].append(stats[l]-stats[r])
    def ci(a):
        if not a or len(a)<.9*B:return '—'
        a.sort()
        return ' a '.join(num(a[round((len(a)-1)*q)]) for q in [.025,.975])
    main=[];dis=[];ks=[]
    for i,name in enumerate(names+[n for n in buckets if n not in names]):
        g=buckets[name];k=avg([a[1][1] for a in g]);ks.append(k)
        main.append([name,sum(a[1][1]!=None for a in g),sum(len(a[0]) for a in g),pct(avg([a[1][0] for a in g])),num(k),ci(boot[i]) if i<3 else '—',pct(avg([a[2][0] for a in g])),num(avg([a[2][1] for a in g])),num(avg([a[4][1] for a in g]))])
        if i<3:
            counts=[sum(a[3][j] for a in g) for j in range(4)]
            dis.append([name]+[str(n)+' · '+pct(n/sum(counts) if sum(counts) else None) for n in counts])
    table('Concordancia de la primera valoración','Grupo|Pares con κ|Comparaciones|Exacta|κ exacta|IC 95 %|Clase|κ clase|κ naturaleza',main)
    if B:
        table('Bootstrap por paciente · '+str(B)+' réplicas','Estimación|κ o diferencia|IC 95 %|Réplicas válidas',
         [[names[i],num(ks[i]),ci(boot[i]),len(boot[i])] for i in range(3)]+
         [[names[l]+' menos '+names[r],num(ks[l]-ks[r] if None not in [ks[l],ks[r]] else None),ci(delta[i]),len(delta[i])] for i,(l,r) in enumerate(contrasts)])
    table('Discrepancias por comparación','Grupo|0 · Idéntico|1 · Especificidad|2 · Intraclase|3 · Otra clase',dis)
    cats=[z for z in types if any(z in m for m in matrix)]
    table('Matriz clínico–IA','Clínico ↓ / IA →'+''.join('|'+z for z in cats),[[u]+[matrix[u,w] for w in cats] for u in cats])
    table('Paneles completos','Panel|Lectores|Vídeos|Acuerdo|κ Fleiss|AC1 Gwet',[[n,len(g)]+multi([[first[h,v] for h in g] for v in vids if all(istype(first.get((h,v))) for h in g)],len(types)) for n,g in panels.items() if len(g)>=2])
    table('Parejas individuales','Lector A|Lector B|N comunes|κ naturaleza|N tipo|Exacta|κ exacta|Clase|κ clase',detail)
    def repeat(a):
        o,k=kstats(a);return [len(a),pct(o),num(k)]
    rr=[];fl=[];arms=collections.defaultdict(list)
    for r in follow:
        v=r['v'];h=H[r['p']]
        if v not in vids:continue
        a=json.loads(r['answer'] or '{}');z=code(a);u=first.get((h,v))
        fl.append(dict(video=v,lector_sesion=h,brazo=r['arm'],prevista=r['due'],fecha=r['stamp'],mostrado=r['hints'],antes=u,despues=z,confianza_previa=conf.get((h,v)),**a))
        if z and u:arms[r['arm']].append((h,v,u,z,a.get('seguridad_codigo')))
    for h in humans:
        valid=[(u,z) for j,v,u,z,_ in arms['Repetición'] if j==h and istype(u) and istype(z)]
        rr.append([h,role[h]]+repeat(valid))
    table('Reproducibilidad humana · lecturas sin ayuda','Lector|Perfil|Pares|Exacta|κ',rr)
    rr=[]
    for m in ai:
        fingerprints=collections.defaultdict(set)
        for r in info['runs']:
            if r['model']==m:
                fingerprints[r['v']].add(tuple(r[k] for k in ('version','input','prompt','settings')))
        full=[[runs.get((m,v,n)) for n in range(1,6)] for v in vids if len(fingerprints[v])==1 and all(next(iter(fingerprints[v])))]
        full=[x for x in full if all(map(istype,x))]
        mx=[max(collections.Counter(a).values()) for a in full]
        rr.append([m,len(full),pct(avg([x==5 for x in mx])),pct(avg([x>=4 for x in mx]))]+multi(full,len(types))[1:])
    table('Reproducibilidad de IA · cinco códigos y configuración común','Modelo|Vídeos|5/5|≥4/5|Acuerdo|κ Fleiss|AC1 Gwet',rr)
    def consensus(group,v):return majority([first.get((h,v)) for h in group])
    cs=[];bycase=[]
    for v in vids:
        bycase.append(dict(video=v,referencia=refs.get(v,''),**{n:consensus(g,v) for n,g in panels.items()}))
    for n,g in panels.items():
        if n=='IA' or len(g)<2:continue
        common=[v for v in vids if all((h,v) in first for h in g+ai)]
        joint=[(consensus(g,v),consensus(ai,v)) for v in common]
        cs.append([n,len(common),sum(not u for u,z in joint),sum(not z for u,z in joint)]+repeat([(u,z) for u,z in joint if istype(u) and istype(z)]))
    table('Mayoría estricta frente a mayoría de IA','Panel|Completos|Sin mayoría humana|Sin mayoría IA|N tipo|Exacta|κ',cs)
    benchmarks=[]
    neuro=groups.get('Neuropediatra',[])
    if len(neuro)>=2:
        for name,g in [('Consenso IA',ai)]+[(s,[s]) for s in ai]:
            a=[(consensus(neuro,v),consensus(g,v) if len(g)>1 else first.get((name,v))) for v in vids if all((h,v) in first for h in neuro+ai)]
            benchmarks.append([name]+repeat([(u,z) for u,z in a if istype(u) and istype(z)]))
    table('Concordancia con la mayoría de neuropediatras','Grupo|N|Exacta|κ',benchmarks)
    scores=[];curves=[];sens=[];confidence=[]
    sets={**panels,**{m:[m] for m in ai}}
    for name,g in sets.items():
        pairs=[(v,first[h,v],conf.get((h,v))) for h in g for v in vids if (h,v) in first]
        eligible=[(refs[v],z) for v,z,_ in pairs if v in refs]
        if eligible:
            fs=[]
            for u in types:
                n=sum(a==u for a,z in eligible);pred=sum(z==u for a,z in eligible);tp=eligible.count((u,u))
                if not n:continue
                f=2*tp/(n+pred);fs.append(f);sens.append([name,u,types[u],n,tp,pct(tp/n),num(f)])
            scores.append([name,len(eligible),pct(avg([u==z for u,z in eligible])),pct(avg([u[0]==z[0] for u,z in eligible])),num(avg(fs))])
        valid=[(v,z,k) for v,z,k in pairs if k!=None and istype(z)]
        high=[(z,consensus(neuro,v)) for v,z,k in valid if k>=4 and istype(consensus(neuro,v))]
        confidence.append([name,len(valid),num(avg([k for v,z,k in valid])),sum(k>=4 for v,z,k in valid),len(high) if name in ai else '—',sum(z!=u for z,u in high) if name in ai else '—'])
        for score in range(6):
            a=[z==refs[v] for v,z,k in valid if k==score and v in refs]
            if a:curves.append([name,score,len(a),pct(avg(a))])
    for name,g in panels.items():
        if len(g)<2:continue
        consensus_pairs=[(refs[v],consensus(g,v)) for v in refs if all((h,v) in first for h in g)]
        if consensus_pairs:
            scores.append(['Mayoría · '+name,len(consensus_pairs),pct(avg([u==z for u,z in consensus_pairs])),pct(avg([bool(z and u[0]==z[0]) for u,z in consensus_pairs])),'—'])
    table('Confianza en el tipo elegido','Grupo|N|Media sobre 5|N ≥ 4|Con mayoría neuroped.|Discordantes IA',confidence)
    table('Exactitud frente a referencia adjudicada','Grupo|Lecturas|Código|Clase|F1 macro',scores)
    table('Sensibilidad por tipo de referencia','Grupo|Código|Tipo|N|Aciertos|Sensibilidad|F1',sens)
    table('Aciertos por nivel de confianza (0–5)','Grupo|Nivel|N|Aciertos',curves)
    phase=[]
    for arm in ['Control','Con IA']:
        cases=arms[arm];a=[(u==refs[v],z==refs[v]) for h,v,u,z,k in cases if v in refs]
        phase.append([arm,len(cases),sum(u!=z for h,v,u,z,k in cases),len(a),a.count((False,True)),a.count((True,False)),pct(avg([x for x,y in a])),pct(avg([y for x,y in a]))])
    table('Segunda valoración · casos emparejados','Brazo|N|Cambios|Con referencia|Corregidos|Introducidos|Antes|Después',phase)
    bytype=[]
    for z in types:
        vs={v for v,r in refs.items() if r==z}
        if not vs:continue
        row=[z,types[z],len(vs)]
        for name in names:
            pairs=[a==b for pair,*_ in buckets[name] for v,(a,b) in pair.items() if v in vs]
            row.extend([len(pairs),pct(avg(pairs))])
        bytype.append(row)
    table('Acuerdo exacto por tipo adjudicado','Código|Tipo|Vídeos|Pares CC|CC|Pares IA|IA|Pares mixtos|Mixtos',bytype)
    exports={'lecturas':hum,'asignaciones':[dict(video=v,lector=H[p]) for p,v in c.execute('select p,v from tasks') if v in vids],'segunda_sesion':fl,'comparaciones':raw,'consensos':bycase,
        'videos':[dict(video=v,**md.get(v,{}),codigo_referencia=info['diagnoses'].get(v,{}).get('code') or reference(votes[v]),procedencia_diagnostico=SOURCES.get(info['diagnoses'].get(v,{}).get('source'),'Pendiente')) for v in vids],
        'ia':[r for r in info['runs'] if r['v'] in vids],'expertos':[r for r in info['votes'] if r['v'] in vids],
        'correcciones_ia':[r for r in rows(c,'select * from history') if r['v'] in vids]}
    return dict(tables=tables,summary=[len(vids),len(humans),len(refs),len(patients),sum(not md.get(v,{}).get('paciente') for v in vids)],exports=exports)
def archive(result,options):
    import csv,io,zipfile
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        def save(name,head,items):
            f=io.StringIO();w=csv.writer(f,delimiter=';',quoting=csv.QUOTE_ALL)
            def safe(x):return "'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x
            w.writerow([safe(k) for k in head]);w.writerows([[safe(x) for x in row] for row in items])
            z.writestr(name+'.csv',f.getvalue().encode('utf-8-sig'))
        index=[dump(options)]
        for i,t in enumerate(result['tables'],1):
            save('tabla_%02d'%i,t['head'],t['body']);index.append('%02d. '%i+t['name'])
        for name,records in result['exports'].items():
            if records:
                head=list(dict.fromkeys(k for r in records for k in r))
                save(name,head,[[r.get(k) for k in head] for r in records])
        z.writestr('Indice.txt','\n'.join(index).encode('utf-8-sig'))
    return b.getvalue()
