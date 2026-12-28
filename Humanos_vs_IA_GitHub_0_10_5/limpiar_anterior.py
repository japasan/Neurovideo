"""Limpieza puntual de bases y copias de vídeo gestionadas por versiones anteriores."""
import os,re,sqlite3
from pathlib import Path

def legacy_files(base):
    if not base.is_dir() or base.is_symlink():return []
    db=base/'estudio.sqlite3'
    if not db.is_file() or db.is_symlink():return []
    c=sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        names={r[0] for r in c.execute("select name from sqlite_master where type='table'")}
        if not {'clips','readings','people','tasks'}<=names or 'accounts' in names:return []
        result=[]
        for i,ext,digest in c.execute('select id,ext,digest from clips'):
            if not isinstance(i,int) or ext not in ('mp4','m4v','webm','mov'):continue
            f=base/'videos'/f'{i}.{ext}'
            if not f.parent.is_symlink() and f.is_file() and not f.is_symlink():
                import hashlib
                h=hashlib.sha256()
                with f.open('rb') as src:
                    for part in iter(lambda:src.read(1048576),b''):h.update(part)
                if h.hexdigest()!=digest:raise SystemExit(f'Contenido distinto al registrado en {f}. Se cancela la limpieza.')
                result.append(f)
    finally:c.close()
    for prefix in ('antes_de_06.sqlite3','antes_de_070.sqlite3','estudio.sqlite3'):
        for tail in ('-wal','-shm','-journal',''):
            p=base/(prefix+tail)
            if p.is_file() and not p.is_symlink():result.append(p)
    return result

def main():
    home=Path(os.environ.get('NEUROVIDEO_DATA',Path.home()/'NeuroVideo_Datos'))
    files=legacy_files(home)
    if not os.getenv('NEUROVIDEO_DATA'):files+=legacy_files(Path.home()/'NeuroVideo_Datos_Pruebas_02')
    if not files:print('No se han encontrado datos anteriores compatibles.');return
    print('Cierra todas las versiones del programa antes de continuar.\nSe eliminarán definitivamente estos archivos de versiones anteriores:')
    for f in files:print(' •',f)
    print('Esto incluye investigadores, lecturas y copias de vídeo antiguas. No afecta al banco nuevo.')
    if input('Escribe BORRAR para ejecutar o pulsa Intro para cancelar: ').strip()!='BORRAR':
        print('Cancelado.');return
    for f in files:f.unlink()
    print('Limpieza terminada.')
if __name__=='__main__':main()
