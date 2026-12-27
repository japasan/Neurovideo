"""Instantánea independiente para MySQL 8. Los vídeos se leen por bloques."""
import datetime, hashlib, json, sqlite3, secrets

def ident(s):
    return '`'+s.replace('`','``')+'`'

def literal(x):
    if x is None:return 'NULL'
    if isinstance(x,(int,float)):return str(x)
    if isinstance(x,bytes):return "X'"+x.hex()+"'"
    return "CONVERT(X'"+x.encode().hex()+"' USING utf8mb4)"

def insert(table,row):
    return 'INSERT INTO '+ident(table)+' VALUES ('+','.join(map(literal,row))+');\n'

def schema(db,t):
    cols=list(db.execute('PRAGMA table_info('+ident(t)+')'))
    pk=[x[1] for x in sorted(cols,key=lambda x:x[5]) if x[5]]
    unique=[]
    for idx in db.execute('PRAGMA index_list('+ident(t)+')'):
        if idx[2] and idx[3]!='pk':
            unique.append([i[2] for i in db.execute('PRAGMA index_info('+ident(idx[1])+')')])
    fields=[]
    for _,k,kind,required,default,key in cols:
        indexed=key or any(k in u for u in unique)
        typ='BIGINT' if 'INT' in kind.upper() else 'LONGBLOB' if kind.upper()=='BLOB' else 'VARCHAR(190)' if indexed else 'LONGTEXT'
        if t=='accounts' and k=='username':typ+=' COLLATE utf8mb4_unicode_ci'
        fields.append(ident(k)+' '+typ+(' NOT NULL' if required or key else '')+(' AUTO_INCREMENT' if typ=='BIGINT' and pk==[k] and t in ('people','clips','accounts') else ''))
    if pk:fields.append('PRIMARY KEY ('+','.join(map(ident,pk))+')')
    for u in unique:fields.append('UNIQUE ('+','.join(map(ident,u))+')')
    refs={}
    for i,seq,parent,k,target,*rest in db.execute('PRAGMA foreign_key_list('+ident(t)+')'):
        if not target:
            target=sorted((r for r in db.execute('PRAGMA table_info('+ident(parent)+')') if r[5]),key=lambda r:r[5])[seq][1]
        refs.setdefault((i,parent),[]).append((seq,k,target))
    for (_,parent),pairs in refs.items():
        cols=sorted(pairs)
        fields.append('FOREIGN KEY ('+','.join(ident(x[1]) for x in cols)+') REFERENCES '+ident(parent)+' ('+','.join(ident(x[2]) for x in cols)+')')
    return 'CREATE TABLE '+ident(t)+' (\n  '+',\n  '.join(fields)+'\n) ENGINE=InnoDB;\n'

def prepare(c,folder,media,labels,origins,sources,catalog):
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')
    name='humanos_ia_'+stamp+'_'+secrets.token_hex(3)
    db=sqlite3.connect(':memory:',check_same_thread=False)
    c.backup(db)
    videos=[(v,folder/f'{v}.{ext}',digest) for v,ext,digest in db.execute('SELECT id,ext,digest FROM clips')] if media else []
    for v,path,_ in videos:
        if not path.is_file():
            db.close()
            raise ValueError(f'Falta el vídeo V{v:04}. Revisa el almacenamiento o descarga sin archivos.')
    def stream():
        try:
            for sql in generate(db,name,videos,media,labels,origins,sources,catalog):
                yield sql.encode('utf-8')
        finally:db.close()
    return name,stream()

def generate(db,name,videos,media,labels,origins,sources,catalog):
    yield f"""-- Humanos vs IA 0.10.3 | MySQL 8 | UTC | Archivos de vídeo: {'sí' if media else 'no'}
-- No se incluyen sesiones de acceso activas. Verificar FIN COPIA antes de importar.
SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
USE `{name}`;
SET @prev_fk=@@FOREIGN_KEY_CHECKS;
SET FOREIGN_KEY_CHECKS=0;
"""
    tables=[r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY rowid")]
    for t in tables:yield schema(db,t)
    yield """CREATE TABLE catalogos (categoria VARCHAR(40), codigo VARCHAR(190), detalle LONGTEXT, PRIMARY KEY(categoria,codigo)) ENGINE=InnoDB;
CREATE TABLE descriptores (p BIGINT,v BIGINT,trial BIGINT,sesion INT,orden INT,grupo TEXT,nombre TEXT,lado TEXT,parte TEXT,PRIMARY KEY(p,v,trial,sesion,orden)) ENGINE=InnoDB;
CREATE TABLE descriptores_ia (v BIGINT,modelo VARCHAR(190),consulta INT,orden INT,grupo TEXT,nombre TEXT,lado TEXT,parte TEXT,PRIMARY KEY(v,modelo,consulta,orden)) ENGINE=InnoDB;
CREATE TABLE video_bloques (v BIGINT, bloque INT, contenido MEDIUMBLOB, PRIMARY KEY(v,bloque), FOREIGN KEY(v) REFERENCES clips(id)) ENGINE=InnoDB;
CREATE TABLE copia_estado (version_app VARCHAR(32),con_videos INT,total_archivos BIGINT) ENGINE=InnoDB;
START TRANSACTION;
"""
    for t in tables:
        if t=='sessions':continue
        for row in db.execute('SELECT * FROM '+ident(t)):yield insert(t,row)
    for category,items in [('ilae',labels),('fuente',origins),('diagnostico',sources),('tabla_2',catalog)]:
        for key,val in items.items():
            yield insert('catalogos',(category,key,val if isinstance(val,str) else json.dumps(val,ensure_ascii=False)))
    for i,t in enumerate(('readings','follow'),1):
        for p,v,trial,answer in db.execute('SELECT p,v,trial,answer FROM '+ident(t)+' WHERE answer IS NOT NULL'):
            for j,x in enumerate(json.loads(answer).get('descriptores',[]),1):
                yield insert('descriptores',(p,v,trial,i,j,x['grupo'],x['nombre'],x['lado'],x['parte']))
    for v,m,n,signs in db.execute('SELECT v,model,n,descriptores FROM runs'):
        for j,x in enumerate(json.loads(signs or '[]'),1):
            yield insert('descriptores_ia',(v,m,n,j,x['grupo'],x['nombre'],x['lado'],x['parte']))
    yield 'COMMIT;\nSET FOREIGN_KEY_CHECKS=@prev_fk;\n'
    for v,path,digest in videos:
        h=hashlib.sha256()
        with path.open('rb') as f:
            for i,b in enumerate(iter(lambda:f.read(256*1024),b'')):
                h.update(b)
                yield insert('video_bloques',(v,i,b))
        if h.hexdigest()!=digest:raise ValueError('Archivo de vídeo modificado durante la copia.')
    yield insert('copia_estado',('0.10.3',int(media),len(videos)))+'-- FIN COPIA\n'
