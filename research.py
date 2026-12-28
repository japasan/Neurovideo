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
from pathlib import Path
CATALOG=json.loads(Path(__file__).with_name('descriptores.json').read_text(encoding='utf-8'))
def validate_signs(a,ai=False):
    signs=a.get('descriptores',[])
    check(type(signs)==list and len(signs)<=120,'Lista de descriptores incorrecta.')
    if not signs:return
    check(a.get('estado')=='LECTURA' and a.get('naturaleza')=='E' and str(a.get('codigo_ilae','')).startswith(('1','2')),'Descriptores no aplicables.')
    seen=set()
    for x in signs:
        check(type(x)==dict and set(x)=={'grupo','nombre','lado','parte'} and all(type(v)==str for v in x.values()),'Descriptor incorrecto.')
        g,n=x['grupo'],x['nombre']
        check(not ai or g!='Otros','Usa solo los descriptores de la tabla 2.')
        key=(g,n if g!='Otros' else '')
        check(key not in seen and (0<len(n.strip()) and len(n)<=250 if g=='Otros' else n in CATALOG['grupos'].get(g,[])),'Descriptor no válido o repetido.')
        check(x['lado'] in ['']+CATALOG['lados'] and len(x['parte'])<=80,'Modificador no válido.')
        seen.add(key)

def ai_fields(c,key,z,d,prev,day):
    old=prev or {}
    hour=old.get('hora')  # Conservar registros históricos sin solicitar la hora.
    eligible=z.startswith(('1','2'))
    status=d.get('estado_descriptores',old.get('estado_descriptores') or 'Pendiente')
    signs=d.get('descriptores',json.loads(old.get('descriptores') or '[]'))
    if not eligible:
        check(not signs and status not in ('Registrados','Ninguno'),'Revisa los descriptores en el Banco de vídeos antes de cambiar de clase.')
        status='No procede' if z!='IND' else 'No valorable'
    elif 'estado_descriptores' not in d and not str(old.get('code','')).startswith(('1','2')):
        status='Pendiente'
    check(status in ('Pendiente','Ninguno','Registrados','No valorable','No procede') and (not eligible or status!='No procede'),'Estado de descriptores incorrecto.')
    check((status=='Registrados')==bool(signs),'Revisa la selección de descriptores.')
    validate_signs(dict(descriptores=signs,estado='LECTURA',naturaleza='E',codigo_ilae=z),ai=True)
    return hour,status,dump(signs)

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
    for col in ('hora','estado_descriptores','descriptores'):
        if col not in cols:c.execute('alter table runs add column '+col+' TEXT')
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
ORIGINS = {
  "001": {
    "label": "Mis vídeos propios",
    "reference": "Mis vídeos propios"
  },
  "002": {
    "label": "Kapoor D · Epileptic Disord · 2025",
    "reference": "Kapoor D, Sharma S, Kaminska A, Nabbout R, Chemaly N, Schiff M, et al. Seizures and electroencephalographic findings in inborn errors of metabolism: Clues to differential diagnosis in the neonatal period, infancy, childhood and adolescence, and review of the literature. Epileptic Disord. 2025;27(5):745-802. doi: 10.1002/epd2.70065."
  },
  "003": {
    "label": "ILAE · EpilepsyDiagnosis.org",
    "reference": "International League Against Epilepsy. EpilepsyDiagnosis.org."
  },
  "004": {
    "label": "Melikishvili G · Sleep Adv · 2022",
    "reference": "Melikishvili G, Sharkov A, Gachechiladze T, Tomenko T, Pivovarova A, Volkov I, et al. Epileptic spasms with terror during sleep in CDKL5 encephalopathy. Sleep Adv. 2022;3(1):zpac010. doi: 10.1093/sleepadvances/zpac010."
  },
  "005": {
    "label": "Chandrasekhar V · Cureus · 2024",
    "reference": "Chandrasekhar V, Balakrishnan RK, K V, Rachakonda S. Clinical Insights Into Eating-Induced Reflex Epilepsy: A Case Report of an Eight-Year-Old Girl. Cureus. 2024;16(8):e67862. doi: 10.7759/cureus.67862."
  },
  "006": {
    "label": "Kage A · Front Pediatr · 2025",
    "reference": "Kage A, Santana YC, Malcolm IL, Francia C, Yoong M, Wertheim D, et al. Continuous video recording with simultaneous amplitude-integrated EEG monitoring to improve seizure recognition in newborns. Front Pediatr. 2025;13:1585606. doi: 10.3389/fped.2025.1585606."
  },
  "007": {
    "label": "Uchida D · Epilepsia Open · 2022",
    "reference": "Uchida D, Ono T, Honda R, Watanabe Y, Toda K, Baba S, et al. Asymmetric epileptic spasms after corpus callosotomy in children with West syndrome may be a good indicator for unilateral epileptic focus and subsequent resective surgery. Epilepsia Open. 2022;7(3):474-487. doi: 10.1002/epi4.12631."
  },
  "008": {
    "label": "Zhong M · Medicine (Baltimore) · 2019",
    "reference": "Zhong M, Liao S, Li T, Wu P, Wang Y, Wu F, et al. Early diagnosis improving the outcome of an infant with epileptic encephalopathy with cytoplasmic FMRP interacting protein 2 mutation: Case report and literature review. Medicine (Baltimore). 2019;98(44):e17749. doi: 10.1097/md.0000000000017749."
  },
  "009": {
    "label": "Neubauer BA · Cureus · 2026",
    "reference": "Neubauer BA, Spors H. Marked Improvement in Epilepsy, Movement Disorder and Behaviour in a Child With CDKL5 Deficiency Disorder Treated With Ganaxolone and Fenfluramine: A Case Report. Cureus. 2026;18(11):e119576. doi: 10.7759/cureus.119576."
  },
  "010": {
    "label": "Nadeem F · Cureus · 2023",
    "reference": "Nadeem F, Ali M, Hameed N. Focal Seizures in a Child Receiving Terbutaline Sulfate: A Case Report. Cureus. 2023;15(8):e43540. doi: 10.7759/cureus.43540."
  },
  "011": {
    "label": "Wu R · BMC Pediatr · 2025",
    "reference": "Wu R, Li X, He Z, Meng Z, Liang L, Tang W. Multiple phenotypic traits including developmental impairment in a Chinese family with infantile convulsion and choreoathetosis syndrome: a case study expanding the clinical spectrum of prrt2-related syndrome. BMC Pediatr. 2025;25(1):769. doi: 10.1186/s12887-025-06180-9."
  },
  "012": {
    "label": "Wu J · Front Pediatr · 2026",
    "reference": "Wu J, Deng J, Xu M, Huang L, Zhao G. Overreliance on EEG normalization: a case report of DEE-SWAS treated as presumed NCSE leading to avoidable escalation. Front Pediatr. 2026;14:1835013. doi: 10.3389/fped.2026.1835013."
  },
  "013": {
    "label": "Accogli A · Neurology · 2021",
    "reference": "Accogli A, Wiegand G, Scala M, Cerminara C, Iacomino M, Riva A, et al. Clinical and Genetic Features in Patients With Reflex Bathing Epilepsy. Neurology. 2021;97(6):e577-e586. doi: 10.1212/wnl.0000000000012298."
  },
  "014": {
    "label": "Zhang J · CNS Neurosci Ther · 2022",
    "reference": "Zhang J, Wu D, Ji C, Li Y, Zhang X, Sun L, et al. Epileptic seizure induced by rapid repetitive limb movements. CNS Neurosci Ther. 2022;28(12):2331-2334. doi: 10.1111/cns.13968."
  },
  "015": {
    "label": "Li H · Front Pharmacol · 2024",
    "reference": "Li H, Chen X, Chen L, Li J, Liu X, Chen C, et al. Case report: Acute severe hyponatremia-induced seizures in a newborn: a community-acquired case and literature review. Front Pharmacol. 2024;15:1391024. doi: 10.3389/fphar.2024.1391024."
  },
  "016": {
    "label": "Chen WH · Children (Basel) · 2022",
    "reference": "Chen WH, Chan OW, Lin JJ, Chiang MC, Hsia SH, Wang HS, et al. Electrographic Seizures in Neonates with a High Risk of Encephalopathy. Children (Basel). 2022;9(6):770. doi: 10.3390/children9060770."
  },
  "017": {
    "label": "Cavalli A · J Clin Med · 2026",
    "reference": "Cavalli A, Peluso F, Frattini D, Cesaroni CA, Bondi C, Malmusi G, et al. Feeding-Triggered Seizures in a Newborn with AP1S1-Related MEDNIK Syndrome: Expanding the Phenotype of a Hyper-Rare Disease. J Clin Med. 2026;15(1):106. doi: 10.3390/jcm15010106."
  },
  "018": {
    "label": "Kanai S · Front Neurol · 2020",
    "reference": "Kanai S, Okanishi T, Nishimura M, Oguri M, Enoki H, Maegaki Y, et al. Insufficient Efficacy of Corpus Callosotomy for Epileptic Spasms With Biphasic Muscular Contractions. Front Neurol. 2020;11:232. doi: 10.3389/fneur.2020.00232."
  },
  "019": {
    "label": "Luo X · Front Pediatr · 2026",
    "reference": "Luo X, Kuang G, Jiang J, Wei P, Shu X. EEG and seizures of pertussis encephalopathy in infants. Front Pediatr. 2026;14:1679807. doi: 10.3389/fped.2026.1679807."
  },
  "020": {
    "label": "Sampat V · Ann Child Neurol Soc · 2023",
    "reference": "Sampat V, Singh A, Patel H. Atonic-BECTS: An unusual presentation of self-limited epilepsy in childhood. Ann Child Neurol Soc. 2023;1(4):320-323. doi: 10.1002/cns3.20043."
  },
  "021": {
    "label": "Zhang X · Ther Adv Neurol Disord · 2026",
    "reference": "Zhang X, Zha M, Ren J, Chen J, Zhou D, Sander JW, et al. Narcolepsy with co-occurring epilepsy: diagnostic pitfalls and management strategy. Ther Adv Neurol Disord. 2026;19:17562864261453762. doi: 10.1177/17562864261453762."
  },
  "022": {
    "label": "Guella I · Neurol Genet · 2016",
    "reference": "Guella I, Huh L, McKenzie MB, Toyota EB, Bebin EM, Thompson ML, et al. De novo FGF12 mutation in 2 patients with neonatal-onset epilepsy. Neurol Genet. 2016;2(6):e120. doi: 10.1212/nxg.0000000000000120."
  },
  "023": {
    "label": "Solazzi R · Neurol Genet · 2022",
    "reference": "Solazzi R, Moscatelli M, Sebastiano DR, Canafoglia L, Pezzoli L, Iascone M, et al. Severe Epilepsy and Movement Disorder May Be Early Symptoms of TMEM106B-Related Hypomyelinating Leukodystrophy. Neurol Genet. 2022;8(5):e200022. doi: 10.1212/nxg.0000000000200022."
  },
  "024": {
    "label": "Darra F · Neurol Genet · 2021",
    "reference": "Darra F, Lo Barco T, Opri R, Parrini E, Bianchini C, Fiorini E, et al. Migrating Focal Seizures and Myoclonic Status in ARV1-Related Encephalopathy. Neurol Genet. 2021;7(3):e593. doi: 10.1212/nxg.0000000000000593."
  },
  "025": {
    "label": "Vlaskamp DRM · Neurology · 2019",
    "reference": "Vlaskamp DRM, Shaw BJ, Burgess R, Mei D, Montomoli M, Xie H, et al. SYNGAP1 encephalopathy: A distinctive generalized developmental and epileptic encephalopathy. Neurology. 2019;92(2):e96-e107. doi: 10.1212/wnl.0000000000006729."
  },
  "026": {
    "label": "Salahat D · Oxf Med Case Reports · 2026",
    "reference": "Salahat D, Mujahed R, Jaber M, Tahayneh M, Khalifa N, Alnjoom Q, et al. A rare early-onset bilateral renal cysts, focal seizures in a 1-year-old male with tuberous sclerosis and No mutation identified. Oxf Med Case Reports. 2026;2026(1):omaf187. doi: 10.1093/omcr/omaf187."
  },
  "027": {
    "label": "Kamate M · Ann Indian Acad Neurol · 2025",
    "reference": "Kamate M, Basanagouda T. BRAT1 Mutation - A Developmental and Epileptic Encephalopathy with a Recognizable Phenotype. Ann Indian Acad Neurol. 2025;28(1):123-125. doi: 10.4103/aian.aian_550_24."
  },
  "028": {
    "label": "Kamoroff S · Ann Child Neurol Soc · 2025",
    "reference": "Kamoroff S, Abram H, Galan F. Difficult-to-Treat Epilepsy With Developmental Implications. Ann Child Neurol Soc. 2025;3(3):249-250. doi: 10.1002/cns3.70022."
  },
  "029": {
    "label": "Sarnacki PF · Ann Child Neurol Soc · 2025",
    "reference": "Sarnacki PF, Hsich G, Abrams A, Parikh S. Explosive-Onset Epilepsia Partialis Continua and Chorea. Ann Child Neurol Soc. 2025;3(1):62-63. doi: 10.1002/cns3.20106."
  },
  "030": {
    "label": "Marmoy OR · Clin Neurophysiol Pract · 2019",
    "reference": "Marmoy OR. Isolated nostril myoclonus: A novel ictal presentation in structural generalised epilepsy. Clin Neurophysiol Pract. 2019;4:76-80. doi: 10.1016/j.cnp.2019.02.003."
  },
  "031": {
    "label": "Mazumder R · Ann Neurol · 2022",
    "reference": "Mazumder R, Lagoro DK, Nariai H, Danieli A, Eliashiv D, Engel J, et al. Ictal Electroencephalographic Characteristics of Nodding Syndrome: A Comparative Case-Series from South Sudan, Tanzania, and Uganda. Ann Neurol. 2022;92(1):75-80. doi: 10.1002/ana.26377."
  },
  "032": {
    "label": "Faraguna MC · Neurol Genet · 2026",
    "reference": "Faraguna MC, Broomfield A, Gasperini S, Chien YH, Chen HA, Muschol NM, et al. Epilepsy Is Part of the CNS Phenotype in Classic Infantile Pompe Disease. Neurol Genet. 2026;12(5):e200432. doi: 10.1212/nxg.0000000000200432."
  },
  "033": {
    "label": "Yin X · Heliyon · 2025",
    "reference": "Yin X, Shi J, Mei D, Guo J, Ma T, Gao Y, et al. Spinal muscular atrophy with progressive myoclonic epilepsy: A case report from China with new ASAH1 variants. Heliyon. 2025;11(1):e41032. doi: 10.1016/j.heliyon.2024.e41032."
  },
  "034": {
    "label": "Contrucci BA · J Paediatr Child Health · 2026",
    "reference": "Contrucci BA, Bandeira HM, Angonese ST, de Almeida ML, de Oliveira RP, Tumas V, et al. GLRB-Related Hyperekplexia Presenting as Neonatal Seizure-Like Events. J Paediatr Child Health. 2026;62(8):1554-1557. doi: 10.1111/jpc.70484."
  },
  "035": {
    "label": "Minerva M · Front Pediatr · 2025",
    "reference": "Minerva M, Perilli L, Francioni A, Lotti F, Curcio MR, Grosso S. Recognizing pediatric febrile myoclonus: a video-documented case report and review of the current literature. Front Pediatr. 2025;13:1653744. doi: 10.3389/fped.2025.1653744."
  },
  "036": {
    "label": "Gailson T · J Mov Disord · 2024",
    "reference": "Gailson T, Gunasekaran PK, Saini AG, Reddy C. Tremors in Infantile Tremor Syndrome Mimicking Epilepsia Partialis Continua. J Mov Disord. 2024;17(3):351-353. doi: 10.14802/jmd.24074."
  }
}
RECORDINGS=('Vídeo','vEEG')
LEGACY_RECORDINGS={'Domiciliario':'Vídeo','Vídeo-EEG':'vEEG','Otro':''}
def normalize_meta(a):
    if (a.get('origen') in RECORDINGS or a.get('origen') in LEGACY_RECORDINGS):
        a.setdefault('tipo_grabacion',a.pop('origen'))
    if a.get('tipo_grabacion') in LEGACY_RECORDINGS:
        a['tipo_grabacion']=LEGACY_RECORDINGS[a['tipo_grabacion']]
    return a

def metadata(c):
    return dict(origins=ORIGINS,meta={r[0]:normalize_meta(json.loads(r[1])) for r in c.execute('select * from meta')},
       diagnoses={r['v']:dict(r) for r in c.execute('select * from diagnoses')},sources=SOURCES,
       runs=rows(c,'select * from runs order by v,model,n'),votes=rows(c,'select * from votes order by v,slot'),
       follow=[dict(r,answer=json.loads(r['answer']) if r['answer'] else None) for r in c.execute('select p,v,trial,arm,due,stamp,answer from follow order by ord')])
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
                if a.get('descriptores'):entry['descriptores']=json.loads(a['descriptores'])
                if a.get('estado_descriptores'):entry['estado_descriptores']=a['estado_descriptores']
                elif entry.get('descriptores'):entry['estado_descriptores']='Registrados'
                admin(c,entry,labels,demo)
                count+=1
            except (ValueError,TypeError,KeyError) as err:
                raise ValueError(f'Fila {lines.line_num}. {err}. Se ha cancelado el lote completo.')
        check(count,'No se encontraron respuestas. Usa la plantilla CSV separada por punto y coma.')
        return {'count':count}
    check(c.execute('select 1 from clips where id=?',(v,)).fetchone(),'Vídeo desconocido.')
    if op=='meta':
        a=d['info']
        check(set(a)<=set('paciente meses duracion sexo origen tipo_grabacion inicio final cara cuerpo audio interaccion calidad'.split()),'Campo de vídeo desconocido.')
        check(isinstance(a,dict) and all(isinstance(z,str) and len(z)<=80 for z in a.values()),'Datos inválidos.')
        previous=c.execute('select info from meta where v=?',(v,)).fetchone()
        old=normalize_meta(json.loads(previous[0])) if previous else {}
        if (a.get('origen') in RECORDINGS or a.get('origen') in LEGACY_RECORDINGS) and 'tipo_grabacion' not in a:
            a=normalize_meta(a)
        for key in ('origen','tipo_grabacion'):
            if key not in a and key in old:a[key]=old[key]
        check(not a.get('origen') or a['origen'] in ORIGINS,'Selecciona una única fuente de la lista.')
        check(not a.get('tipo_grabacion') or a['tipo_grabacion'] in RECORDINGS,'Tipo de grabación no válido.')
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
            extra=ai_fields(c,key,z,d,prev,details[1])
            c.execute('insert or replace into runs(v,model,n,code,version,day,input,prompt,settings,seguridad_epilepsia,seguridad_codigo,confianza_tipo_no_valorable,hora,estado_descriptores,descriptores) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(*key,z,*details,se,sc,int(nv),*extra))
        if n==1:
            k,w=FIELDS[MODELS.index(m)]
            c.execute(f'update clips set {k}=?,{w}=? where id=?',(z,details[0] if z else '',v))
    else: raise ValueError('Acción no disponible.')
    return {}
def follow_state(c,p,t):
    tasks=[];reads=[]
    for r in rows(c,'select * from follow where p=? and trial=? order by ord',(p,t)):
        key=r['alias']
        tasks.append(dict(p=p,v=key))
        if r['answer']:reads.append(dict(p=p,v=key,trial=t,answer=json.loads(r['answer'])))
    return tasks,reads
def follow_save(c,d,types):
    if not c.in_transaction:c.execute('begin immediate')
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
    check(c.execute("update follow set answer=?,stamp=CURRENT_TIMESTAMP where alias=? and p=? and trial=? and answer is null and due<=CURRENT_TIMESTAMP",(dump(a),v,p,t)).rowcount,'Caso cerrado o sesión no disponible.')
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
        return subset in [a.get('calidad'),a.get('tipo_grabacion')]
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
        if v in vids and (not strong or md.get(v,{}).get('tipo_grabacion')=='vEEG'):
            refs[v]=r['code']
    diagnostic={v:z for v,z in refs.items() if istype(z) or z=='NE'}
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
    for arm in ['Repetición','Control','Con IA']:
        if arm!='Repetición' and not arms[arm]:continue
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
    complete=dict(c.execute('select id,complete from clips'))
    def crisis(v):
        z=info['diagnoses'].get(v,{}).get('code') or reference(votes[v])
        return 'No' if z=='NE' else 'Sí' if istype(z) else ''
    exports={'lecturas':hum,'asignaciones':[dict(video=v,lector=H[p]) for p,v in c.execute('select p,v from tasks') if v in vids],'segunda_sesion':fl,'comparaciones':raw,'consensos':bycase,
        'videos':[dict(video=v,crisis_epileptica=crisis(v),informacion_completa='Sí' if complete[v] else 'No',**md.get(v,{}),referencia_origen=ORIGINS.get(md.get(v,{}).get('origen'),{}).get('reference',''),codigo_referencia=info['diagnoses'].get(v,{}).get('code') or reference(votes[v]),procedencia_diagnostico=SOURCES.get(info['diagnoses'].get(v,{}).get('source'),'Pendiente')) for v in vids],
        'ia':[r for r in info['runs'] if r['v'] in vids],'expertos':[r for r in info['votes'] if r['v'] in vids],
        'correcciones_ia':[r for r in rows(c,'select * from history') if r['v'] in vids]}
    exports['descriptores_ia']=[dict(video=r['v'],modelo=r['model'],consulta=r['n'],fecha=r['day'],orden=j,**x)
        for r in exports['ia'] for j,x in enumerate(json.loads(r['descriptores'] or '[]'),1)]
    exports['descriptores']=[dict(video=r['video'],lector=r.get('lector_sesion') or r['lector'],sesion=i,orden=j,**sign)
        for i,records in enumerate((hum,fl),1) for r in records for j,sign in enumerate(r.get('descriptores',[]),1)]
    for record in exports['ia']:record.pop('hora',None)
    base=list(tables)
    sections=extended(vids,md,diagnostic,patient,B,select,follow,info['runs'],table,tables,exports)
    sections.append(dict(title='Clasificación y reproducibilidad',note='Resultados de las valoraciones y de los códigos ILAE.',tables=base))
    return dict(sections=sections,tables=tables,summary=[len(vids),len(humans),len(refs),len(patients),sum(not md.get(v,{}).get('paciente') for v in vids)],exports=exports)
def archive(result,options):
    import csv,io,zipfile
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        def save(name,head,items):
            f=io.StringIO();w=csv.writer(f,delimiter=';',quoting=csv.QUOTE_ALL)
            def safe(x):
                if isinstance(x,list):return dump(x)
                return "'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x
            w.writerow([safe(k) for k in head]);w.writerows([[safe(x) for x in row] for row in items])
            z.writestr(name+'.csv',f.getvalue().encode('utf-8-sig'))
        index=[dump(options)]
        for group in result.get('sections',[]):index.extend([group['title'],group['note'],''])
        for i,t in enumerate(result['tables'],1):
            save('tabla_%02d'%i,t['head'],t['body']);index.append('%02d. '%i+t['name'])
        for name,records in result['exports'].items():
            if records:
                head=list(dict.fromkeys(k for r in records for k in r))
                save(name,head,[[r.get(k) for k in head] for r in records])
        z.writestr('Indice.txt','\n'.join(index).encode('utf-8-sig'))
    return b.getvalue()

def extended(vids,md,refs,patient,B,select,follow,runs,table,tables,exports):
    """Una unidad por vídeo en los resúmenes. Se mantienen los pares para auditoría."""
    from collections import defaultdict, Counter
    from itertools import combinations, product
    start=len(tables)
    chosen=set(vids)
    source={v:md.get(v,{}).get('origen') for v in vids}
    origin={v:('Propios' if k=='001' else 'Otras fuentes' if k in ORIGINS else 'Sin fuente') for v,k in source.items()}
    sides=['Propios','Otras fuentes']
    readers=defaultdict(dict);models=defaultdict(dict)
    signs={};coverage=defaultdict(Counter)
    def register(key,group,code,items,valid):
        if not code or code[0] not in '12':return
        counts=coverage[group]
        counts['aplicables']+=1
        if not valid or not isinstance(items,list):return
        seq=tuple((d['grupo'],d['nombre']) for d in items if d['grupo']!='Otros')
        if items and not seq:return
        counts['validos']+=1
        counts['vacios']+=not seq
        signs[key]=(frozenset(seq),seq)
    for session,records in enumerate((select,follow),1):
        for r in records:
            v=r['v']
            if v not in chosen or not r['answer'] or (session==2 and r['arm']!='Repetición'):continue
            a=json.loads(r['answer']);h='I%04d'%r['p'];z=code(a)
            if not z:continue
            readers[v,session][h]=z
            register((v,h,session),'Humanos · '+str(session)+'ª',z,a.get('descriptores'),True)
    versions=defaultdict(set)
    for r in runs:
        v,m,n=r['v'],r['model'],r['n']
        if v not in chosen or m not in MODELS or not r['code']:continue
        models[v,n][m]=r['code']
        if n==1:versions[m,origin[v]].add(r['version'] or 'Sin versión')
        register((v,m,n),m,r['code'],json.loads(r['descriptores'] or '[]'),r['estado_descriptores'] in ('Registrados','Ninguno'))

    groups=['IA–IA · consulta 1','Humano–IA · sesión 1 y consulta 1','Entre humanos · sesión 1',
            'Mismo investigador · sesiones 1 y 2','Entre humanos · sesión 2','Humano–IA · sesión 2 y consulta 1',
            'IA–IA · consultas 2 a 5 del mismo número','Misma IA · consultas 1 a 5','Humano–IA · sesión 1 y consultas 2 a 5','Humano–IA · sesión 2 y consultas 2 a 5']
    totals={g:[] for g in groups};pairs=defaultdict(list);terms=defaultdict(Counter)
    raw=[];similarity=defaultdict(list)
    def compare(i,v,l,r):
        g=groups[i]
        a=signs.get((v,*l));b=signs.get((v,*r))
        if a is None or b is None:return
        x,y=a[0],b[0];union=x|y;shared=x&y
        jac=len(shared)/len(union) if union else None
        row=(v,x==y,jac,a[1]==b[1])
        totals[g].append(row);pairs[g,l[0],r[0]].append(row)
        if i==1 and jac is not None:similarity[v,r[0]].append(jac)
        for k in union:terms[g,k]['ambos' if k in shared else 'uno']+=1
        raw.append(dict(video=v,grupo=g,lector_a=l[0],pase_a=l[1],lector_b=r[0],pase_b=r[1],
                        comunes=len(shared),union=len(union),exacta=int(x==y),secuencia=int(a[1]==b[1]),jaccard=jac))
    for v in vids:
        for s in (1,2):
            people=sorted(readers[v,s])
            for h,k in combinations(people,2):compare(2 if s==1 else 4,v,(h,s),(k,s))
            for h,m in product(people,MODELS):
                compare(1 if s==1 else 5,v,(h,s),(m,1))
                for n in range(2,6):compare(7+s,v,(h,s),(m,n))
        for h in sorted(readers[v,1]):compare(3,v,(h,1),(h,2))
        for n in range(1,6):
            for m,k in combinations(MODELS,2):compare(0 if n==1 else 6,v,(m,n),(k,n))
        for m in MODELS:
            for j,k in combinations(range(1,6),2):compare(7,v,(m,j),(m,k))
    def summarize(rows):
        by=defaultdict(list)
        for row in rows:by[row[0]].append(row)
        def metric(i):return pct(avg(avg(r[i] for r in vv) for vv in by.values()))
        return [len(by),len(rows),sum(r[2] is None for r in rows),metric(1),metric(3),sum(any(r[2]!=None for r in vv) for vv in by.values()),metric(2)]
    head='Vídeos|Pares|Ambos vacíos|Conjunto idéntico|Mismo orden|Vídeos con signos|Jaccard'
    table('Concordancia de descriptores por comparación','Comparación|'+head,[[g]+summarize(rows) for g,rows in totals.items()])
    table('Resultados por pareja o evaluador','Comparación|A|B|'+head,[[g,l,r]+summarize(rows) for (g,l,r),rows in sorted(pairs.items())])
    table('Acuerdo positivo por descriptor','Comparación|Grupo|Descriptor|Ambos|Solo uno|Acuerdo positivo',
          [[g,k[0],k[1],c['ambos'],c['uno'],pct(2*c['ambos']/(2*c['ambos']+c['uno']))] for (g,k),c in sorted(terms.items())])
    table('Disponibilidad de descriptores','Evaluador|Clases 1 y 2|Evaluables|Ninguno|Sin datos comparables',
          [[k,c['aplicables'],c['validos'],c['vacios'],c['aplicables']-c['validos']] for k,c in sorted(coverage.items())])
    exports['pares_descriptores']=raw
    sections=[dict(title='Descriptores · concordancia y repetición',tables=tables[start:],note=(
        'Cada vídeo pesa lo mismo. Se comparan términos de la tabla 2, sin lateralidad, región ni texto libre. '
        'Jaccard mide el porcentaje de términos compartidos sobre el total de términos distintos. Dos listas vacías cuentan como coincidencia exacta y se excluyen de Jaccard. '
        'Las respuestas pendientes, no valorables, no aplicables y las segundas lecturas asistidas quedan fuera. El acuerdo positivo por término se calcula sobre pares.'))]
    start=len(tables)
    def pp(d):return '—' if d is None else ('%+.1f'%(100*d)).replace('.',',')+' pp'
    def contrast(values,interval=False):
        clusters=defaultdict(lambda:[0.,0,0.,0])
        for v,x in values.items():
            if x is None or origin[v] not in sides:continue
            row=clusters[patient(v)];i=2*sides.index(origin[v])
            row[i]+=x;row[i+1]+=1
        counts=[sum(r[i+1] for r in clusters.values()) for i in (0,2)]
        means=[sum(r[2*j] for r in clusters.values())/n if n else None for j,n in enumerate(counts)]
        units=[sum(r[i]>0 for r in clusters.values()) for i in (1,3)]
        gap=means[1]-means[0] if all(counts) else None
        ci='—'
        if interval and B and min(units)>=2:
            rng=random.Random(3104);draws=[];pool=list(clusters.values())
            for _ in range(B):
                a=b=c=d=0
                for x,n,y,k in rng.choices(pool,k=len(pool)):
                    a+=x;b+=n;c+=y;d+=k
                if b and d:draws.append(c/d-a/b)
            if len(draws)>=.9*B:
                draws.sort()
                ci=' a '.join(pp(draws[int(q*(len(draws)-1))]) for q in (.025,.975))
        return [counts[0],units[0],pct(means[0]),counts[1],units[1],pct(means[1]),pp(gap)]+([ci] if interval else [])
    ch='N propios|Pac. propios|Propios|N otros|Pac. otros|Otros|Δ otros − propios'
    main=[];secondary=[];mix=[];strata=[];audit=[];human={};paired_results=[]
    for v in vids:
        z=refs.get(v)
        if z:human[v]=avg(k==z for k in readers[v,1].values())
    for m in MODELS:
        exact={};nature={};miss={};paired={};stability={};five={};jac={};bycode=defaultdict(dict)
        for v in vids:
            k=models[v,1].get(m);z=refs.get(v)
            if not k:continue
            miss[v]=k=='IND'
            jac[v]=avg(similarity[v,m])
            predictions=[models[v,n].get(m) for n in range(1,6)]
            if all(predictions):stability[v]=len(set(predictions))==1
            if z:
                exact[v]=k==z
                nature[v]=k!='IND' and (z=='NE')==(k=='NE')
                if human[v] is not None:paired[v]=exact[v]-human[v]
                if all(predictions):five[v]=avg(x==z for x in predictions)
                bycode[z][v]=exact[v]
            audit.append(dict(video=v,fuente=source[v],grupo=origin[v],modelo=m,referencia=z,respuesta=k,
                acierto=exact.get(v),media_humana=human.get(v),ventaja_ia=paired.get(v),jaccard_humano_ia=jac[v],cinco_iguales=stability.get(v)))
        main.append([m]+contrast(exact,True))
        adj=contrast(paired,True)
        for j in (2,5):
            if adj[j]!='—':adj[j]=adj[j].replace(' %',' pp')
        paired_results.append([m]+adj)
        for title,values in [('Naturaleza correcta',nature),('No valorable',miss),('Acierto medio de las 5 consultas completas',five),
                             ('Cinco respuestas idénticas',stability),('Jaccard humano–IA',jac)]:
            secondary.append([m,title]+contrast(values))
        matched=[]
        for z,vals in sorted(bycode.items()):
            stats=contrast(vals)
            strata.append([m,z]+stats)
            if stats[0] and stats[3]:
                matched.append(tuple(avg(x for v,x in vals.items() if origin[v]==side) for side in sides))
        left=avg(x for x,y in matched);right=avg(y for x,y in matched)
        mix.append([m,len(matched),pct(left),pct(right),pp(right-left if matched else None)])
    main.append(['Humanos · media por vídeo']+contrast(human,True))
    table('Acierto frente a la referencia · primera valoración','Evaluador|'+ch+'|IC 95 % de Δ',main)
    table('Ventaja de la IA sobre la media humana en los mismos vídeos','IA|'+ch+'|IC 95 % de Δ',paired_results)
    table('Diferencias de rendimiento, repetición y concordancia','IA|Indicador|'+ch,secondary)
    table('Comparación con igual peso para cada diagnóstico común','IA|Códigos comunes|Propios|Otros|Δ otros − propios',mix)
    table('Resultados por código de referencia','IA|Referencia|'+ch,strata)
    profile=[];versions_table=[]
    for group in sides+['Sin fuente']:
        subset=[v for v in vids if origin[v]==group]
        profile.append([group,len(subset),len({patient(v) for v in subset}),sum(v in refs for v in subset),
                        sum(refs.get(v)=='NE' for v in subset),sum(md.get(v,{}).get('tipo_grabacion')=='vEEG' for v in subset),
                        sum(md.get(v,{}).get('calidad')=='Buena' for v in subset)]+[sum(m in models[v,1] for v in subset) for m in MODELS])
        for m in MODELS:versions_table.append([m,group,', '.join(sorted(versions[m,group])) or '—'])
    table('Composición y cobertura de los grupos','Grupo|Vídeos|Pacientes|Con referencia|No epilépticos de referencia|vEEG|Calidad buena|'+'|'.join(MODELS),profile)
    table('Versiones en la primera consulta','IA|Grupo|Versiones registradas',versions_table)
    exports['comparacion_fuentes']=audit
    unknown=profile[2][1]
    note=('Fuente 001 frente a las demás fuentes conocidas. Vídeos sin fuente excluidos del contraste · %d. '%unknown+
          'Δ positivo indica un valor mayor en otras fuentes, en puntos porcentuales. Se compara el código exacto o NE. Las respuestas IND cuentan como fallos y las ausentes se excluyen. '
          'La ventaja resta a cada acierto de la IA la media humana del mismo vídeo. Para ver los IC del 95 %, elige réplicas por paciente. Cada vídeo sin identificador se trata como un paciente distinto. '
          'Una diferencia puede reflejar la mezcla de diagnósticos, la calidad, la versión o la referencia. La procedencia no demuestra exposición durante el entrenamiento.')
    if not all(row[1] for row in profile[:2]):note+=' Faltan vídeos de uno o ambos grupos. Revisa las fuentes y el filtro de vídeos.'
    elif min(row[2] for row in profile[:2])<2:note+=' Hay un solo paciente en algún grupo. El efecto del paciente puede confundirse con el de la fuente.'
    sections.append(dict(title='Posible sesgo por fuente · vídeos propios frente a otros',tables=tables[start:],note=note))
    return sections
