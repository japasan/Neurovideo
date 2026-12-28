"""Simulación metodológica. Nadie ha evaluado vídeos reales."""
import json,sqlite3,random,datetime as dt,itertools,collections,os
from pathlib import Path
import numpy as np,pandas as pd
import research as rs
os.chdir(Path(__file__).parent)
R=random.Random(30194)
T=json.load(open('tipos.json'))
c=sqlite3.connect(':memory:');c.row_factory=sqlite3.Row
c.executescript('''create table clips(id integer primary key,gpt,gem,claude,gver,mver,cver);create table people(id integer primary key, role);create table tasks(p,v,ord,primary key(p,v));create table readings(p,v,trial,stamp,answer);''')
rs.init(c)
names=['N1','N2','P1','P2','R1']+rs.MODELS
roles=['Neuropediatra']*2+['Pediatra general']*2+['Residente de pediatría']
for i,role in enumerate(roles,1):c.execute('insert into people values(?,?)',(i,role))
def mix(a):R.shuffle(a);return a
def yn(p):return 'Sí' if R.random()<p else 'No'
def pick(a,w):return R.choices(a,weights=w)[0]
refs=mix(['NE']*30+['1.1']*6+['1.2']*16+['1.3']*6+['2.2']*5+['2.3']*4+['3.1.1']*6+['3.2']*8+['3.3.1']*5+['3.3.4']*7+['3.3.5']*4+['3.3.6']*3)
assert len(refs)==100
quality=mix(['Buena']*55+['Aceptable']*32+['Deficiente']*13)
source=mix(['expertos']*50+['ilae']*20+['fuente']*30)
# Limitar las referencias simuladas ILAE a crisis.
for j in range(100):
 if refs[j]=='NE' and source[j]=='ilae':
  k=next(k for k in range(100) if refs[k]!='NE' and source[k]!='ilae')
  source[j],source[k]=source[k],source[j]
origin=mix(['Domiciliario']*62+['Vídeo-EEG']*38)
videos=[];out=[]
for j,ref in enumerate(refs):
 v=j+1;c.execute('insert into clips(id) values(?)',(v,))
 age=R.randint(3,19) if ref=='3.3.4' else R.randint(48,150) if ref=='3.1.1' else R.randint(2,204)
 q=quality[j];orig=origin[j];dur=round(R.uniform(10,89),1)
 a=dict(paciente='S%03d'%v,meses=str(age),sexo=R.choice(['Masculino','Femenino']),duracion=str(dur),origen=orig,calidad=q,inicio=yn(.73),final=yn(.75),audio=yn(.81),interaccion=yn(.44),cara=pick(['Completa','Parcial','Ausente'],[60,30,10]),cuerpo=pick(['Completa','Parcial','Ausente'],[50,47,3]))
 rs.admin(c,dict(op='meta',v=v,info=a),T,False)
 rs.save_reference(c,v,ref,source[j])
 difficulty={'Buena':-.045,'Aceptable':.04,'Deficiente':.14}[q]+(.045 if a['inicio']=='No' else 0)+R.uniform(-.1,.1)
 videos.append(dict(video=v,ref=ref,source=source[j],difficulty=difficulty,**a))
prompt='Simulación. Valora la naturaleza E, NE o IND y puntúa de 1 a 10 salvo IND. Si E, selecciona un código ILAE 2025 y confianza 0–5 o NV. '+json.dumps(T,ensure_ascii=False)
for i,name in enumerate(names):
 human=i<5;p=i+1;last={}
 for n in range(1,3 if human else 6):
  order=mix(list(range(100)))
  for pos,j in enumerate(order,1):
   a=videos[j];v=j+1;ref=refs[j];d=a['difficulty']
   if human and j==i*13:code='EX'
   elif n>1 and R.random() < (.48 if human else .65):code=last[j]
   elif R.random()<.018+.12*max(d,0):code='IND'
   elif R.random()<max(.02,[.07,.08,.13,.13,.19,.14,.14,.14][i]+d):
    code='NE' if ref!='NE' else R.choice(['1.2','2.2','3.1.1','3.3.1'])
   elif ref=='NE':code=ref
   elif R.random()<max(.04,[.14,.18,.27,.29,.35,.30,.30,.30][i]+1.4*d):
    alt=[x for x in T if x!=ref and x[0]==ref[0]]
    code=R.choice(alt if R.random()<.55 else [x for x in T if x[0]!=ref[0]])
   else:code=ref
   if n==1:last[j]=code
   nature=code if code in ('EX','NE','IND') else 'E'
   se=sc=None;nv=False
   if nature in ('E','NE'):
    level=max(1,min(5,round(R.gauss(4.1-1.6*((code=='NE')!=(ref=='NE'))-3*d,1))))
    se=5+level if nature=='E' else 6-level
   if nature=='E':
    nv=R.random()<.015
    if not nv:sc=max(0,min(5,round(R.gauss(4.1-1.35*(ref!=code)-2*d,1))))
   ts=dt.datetime(2026,1,1,9)+dt.timedelta(days=i+((n-1)*23 if human else n),seconds=pos*120)
   dur=float(a['duracion'])
   passes=pick([1,2,3,4],[46,34,15,5]) if human and code!='EX' else 0
   sec=int((passes-1)*dur*.55+dur*R.uniform(.26,.9)+R.uniform(4,22)) if passes else None
   ans=dict(version='0.9.4',caso='V%04d'%v if n==1 else 'V%d'%(100000000+p*1000+pos),lector='I%04d'%p,estado='EXCLUIDO_RECONOCIDO' if code=='EX' else 'LECTURA',naturaleza=None if code=='EX' else nature,no_valorable=nature=='IND',seguridad_epilepsia=se,codigo_ilae=code if nature=='E' else None,etiqueta=T.get(code),clase={'1':'F','2':'U','3':'G','4':'NC'}.get(code[0]),seguridad_codigo=sc,confianza_tipo_no_valorable=nv,pases=passes,segundos_desde_inicio=sec)
   if code!='EX':rs.check_conf(ans)
   if human:
    if n==1:
     c.execute('insert into tasks values(?,?,?)',(p,v,pos))
     c.execute('insert into readings values(?,?,0,?,?)',(p,v,str(ts),rs.dump(ans)))
    else:c.execute('insert into follow values(?,?,0,?,?,?,?,?,?,?)',(p,v,int(ans['caso'][1:]),pos,'Repetición',str(dt.datetime(2026,1,22,12,20)+dt.timedelta(days=i)),'{}',str(ts),rs.dump(ans)))
   else:
    c.execute('insert into runs(v,model,n,code,version,day,input,prompt,settings,seguridad_epilepsia,seguridad_codigo,confianza_tipo_no_valorable) values(?,?,?,?,?,?,?,?,?,?,?,?)',(v,name,n,code,'SIM-094',str(ts.date()),'Vídeo con audio' if a['audio']=='Sí' else 'Vídeo sin audio',prompt,'Sin ejecución real',se,sc,int(nv)))
   out.append([v,name,'Clínicos' if human else 'IA',n,pos,ref,code,nature,se,sc,sec,passes if human else None])
df=pd.DataFrame(out,columns='video lector grupo ronda orden referencia respuesta naturaleza confianza_episodio confianza_tipo segundos pases'.split())
V=pd.DataFrame(videos);V.meses=V.meses.astype(int);V.duracion=V.duracion.astype(float)
assert len(df)==2500 and not df.duplicated(['video','lector','ronda']).any()
root=Path('datos');root.mkdir(exist_ok=True)
df.to_csv(root/'respuestas.csv',index=False,sep=';',encoding='utf-8-sig')
V.to_csv(root/'casos.csv',index=False,sep=';',encoding='utf-8-sig')
res=rs.metrics(c,0,T,500)
(root/'exportacion_094.zip').write_bytes(rs.archive(res,{'simulado':True,'B':500,'trial':0,'strong':False,'subset':'Todo'}))
for t in res['tables']:
 if t['name'].startswith(('Concordancia de la primera','Reproducibilidad','Bootstrap','Paneles completos','Exactitud frente','Discrepancias por')):print(t['name'],t['body'][:5])
D=df[df.ronda==1].merge(V,on='video')
D['E']=D.ref!='NE';D['valid']=D.naturaleza.isin(['E','NE']);D['hit']=D.respuesta==D.ref
D['right']=(D.E==(D.naturaleza=='E'))&D.valid
D['classok']=D.respuesta.str[0]==D.ref.str[0]
def summary(x):
 y=x[x.naturaleza!='EX'];u=y[y.valid];e=y[y.E];m=u[u.E];n=u[~u.E]
 return [len(y),len(u),m.right.sum(),len(m),n.right.sum(),len(n),e.hit.sum(),len(e),e.classok.sum(),len(m[m.right]),y.hit.sum(),len(y[y.naturaleza=='IND'])]
groups=[D[D.grupo==g] for g in ['Clínicos','IA']]
for key,x in list(zip(['Clínicos','IA'],groups))+list(D.groupby('lector')):
 print(key,summary(x))
for col in ['calidad','origen','source','inicio']:
 for val,x in D.groupby(col):
  print(val,len(x)//8,[(z.hit.sum(),len(z)) for _,z in x[x.E&(x.naturaleza!='EX')].groupby('grupo')])
print(V[['meses','duracion']].describe())
for col in ['sexo','cara','cuerpo','final','audio','interaccion']:print(V[col].value_counts().to_dict())
print(pd.cut(V.meses,[0,23,71,143,215]).value_counts())
for x in groups:
 if x.segundos.notna().any():print('time',x.segundos.quantile([.25,.5,.75]).tolist(),x.pases.median())
 z=x[x.naturaleza=='E']
 print('confidence',[(k,int(t.hit.sum()),len(t)) for k,t in z.groupby(pd.cut(z.confianza_tipo,[-1,2,3,5]),observed=True)],z.confianza_tipo.isna().sum())
 print('extreme',[(int(t.right.sum()),len(t)) for _,t in x[x.valid].groupby(x.confianza_episodio.isin([1,2,9,10]))])
 print('breakdown',[(k,int(t.hit.sum()),len(t),int(t.right.sum())) for k,t in x[x.E&(x.naturaleza!='EX')].groupby(x.ref.str[0])])
 print('false high',len(z[(z.confianza_tipo>=4)&(~z.hit)&z.E]))
for n,g in df.groupby(['grupo','ronda']):print(n,g.naturaleza.value_counts().to_dict())
idx=np.random.default_rng(9425).integers(0,100,(5000,100))
def ratio(x,mask,out):
 a=x[mask].groupby('video')[out].agg(['sum','size']).reindex(range(1,101),fill_value=0).to_numpy()
 b=a[idx].sum(1)
 return np.r_[a[:,0].sum()/a[:,1].sum(),b[:,0]/b[:,1]]
def intervals(r):return np.round(100*np.r_[r[0],np.quantile(r[1:],[.025,.975])],2)
metrics={}
for i,x in enumerate(groups):
 metrics[i]=[ratio(x,mask,out) for mask,out in [(x.E&x.valid,'right'),(~x.E&x.valid,'right'),(x.E&(x.naturaleza!='EX'),'hit'),(x.naturaleza!='EX','hit'),(x.E,'hit'),(x.E&x.valid,'hit')]]
stats=[]
for a,b in zip(*metrics.values()):
 stats.append([intervals(q) for q in [a,b,a-b]])
print(np.array(stats))
for z in groups:
 print('detalles',pd.crosstab(z.E,z.naturaleza))
for i,x in enumerate(groups):
 print('risk',[(int(y.right.sum()),len(y)) for k,y in x[x.valid].groupby(x.confianza_episodio.isin([1,2,9,10]))])
for name,g in df[df.grupo=='IA'].groupby('lector'):
 m=g.pivot(index='video',columns='ronda',values='respuesta')
 ix=m.nunique(axis=1)==1
 print(name,ix.sum(),(ix&(m[1]!=V.set_index('video').ref)).sum(),(ix&~m[1].isin(['NE','IND'])&(m[1]!=V.set_index('video').ref)).sum())
print([t['body'][0] for t in res['tables'] if 'Mayoría estricta' in t['name']])
pd.DataFrame([[name,group,*triplet] for name,rows in zip(['Sensibilidad','Especificidad','ILAE','Global','ILAE con EX','ILAE sin IND'],stats) for group,triplet in zip(['Clínicos','IA','Diferencia en puntos'],rows)],columns=['Variable','Grupo','Estimación','IC inferior','IC superior']).to_csv(root/'intervalos.csv',sep=';',index=False,decimal=',',encoding='utf-8-sig')
z=df.query("grupo=='Clínicos' and referencia!='NE' and respuesta!='EX'").copy()
z['acierto']=z.referencia==z.respuesta
both=z.pivot(index=['video','lector'],columns='ronda',values='acierto')
pd.crosstab(both[1],both[2]).to_csv(root/'cambios_entre_sesiones.csv',sep=';')
rows=[]
for k in T:
 if k not in refs:continue
 r=[k,T[k],refs.count(k)]
 for group in groups:
  x=group[(group.ref==k)&(group.naturaleza!='EX')]
  r.extend([x.hit.sum(),len(x)])
 rows.append(r)
pd.DataFrame(rows,columns=['codigo','tipo','casos','aciertos_clinicos','lecturas_clinicas','aciertos_ia','consultas_ia']).to_csv(root/'por_tipo.csv',sep=';',index=False,encoding='utf-8-sig')
