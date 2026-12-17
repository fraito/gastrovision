"""Importa la entrega de referencia, conserva backup y exporta la previsión real del MVP."""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gastrovision.data import SCHEMA, connect, fields, import_files, validate, metadata, inventory, date_range, parse_date
from gastrovision.analytics import analytics, catalog
from gastrovision.forecast import Forecast, csv_bytes

COUNTS = {'platos':15,'ingredientes':53,'calendario':761,'inventario':53,'recetas':110,'ventas_diarias':5692,'consumo_diario':22630,'compras_diarias':5187,'desperdicio_diario':21676}
HEADERS = ['fecha','id_ingrediente','demanda_prevista']
START, CUT, END = '2025-01-01','2026-12-09','2027-01-31'

def require(ok, message):
    if not ok: raise ValueError(message)

def load_source(folder):
    files = {t+'.csv':(folder/(t+'.csv')).read_bytes() for t in SCHEMA}
    rows,cut,warnings = validate(files)
    require({t:len(v) for t,v in rows.items()}==COUNTS,'El conjunto no coincide con los recuentos de la entrega prevalidada.')
    require(cut==CUT and min(r['fecha'] for r in rows['calendario'])==START and max(r['fecha'] for r in rows['calendario'])==END,'Periodo inesperado.')
    require(not warnings,'Avisos del importador: '+str(warnings))
    # Comprobación independiente; no genera ni modifica salidas ETL.
    recipes=defaultdict(list)
    for r in rows['recetas']: recipes[r['id_plato']].append((r['id_ingrediente'],Decimal(str(r['cantidad']))))
    expected=defaultdict(Decimal)
    for r in rows['ventas_diarias']:
        for iid,q in recipes[r['id_plato']]: expected[r['fecha'],iid]+=q*r['unidades_vendidas']
    actual={(r['fecha'],r['id_ingrediente']):Decimal(str(r['cantidad_consumida'])) for r in rows['consumo_diario']}
    require(all(expected[k]==actual.get(k,Decimal(0)) for k in expected.keys()|actual.keys()),'Consumo no coincide con ventas por recetas.')
    return files,rows

def check_integrity(db):
    require([r[0] for r in db.execute('PRAGMA integrity_check')]==['ok'],'SQLite: fallo de integridad.')

def backup_database(path):
    require(path.is_file(),'No existe la base activa: '+str(path)+'. Verifica GASTROVISION_DB y arranca la v0.3 antes de migrar.')
    folder=path.parent/'backups';folder.mkdir(parents=True,exist_ok=True)
    target=folder/(path.stem+'-before-prevalidation-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.sqlite')
    with closing(connect(path)) as src, closing(sqlite3.connect(target)) as dst:
        check_integrity(src);src.backup(dst);check_integrity(dst)
    return target

def verify_database(path,rows):
    with closing(connect(path)) as db:
        check_integrity(db)
        m=metadata(db);require((m['modo'],m['inicio'],m['corte'],m['fin'])==('prevalidacion',START,CUT,END),'Metadatos inesperados.')
        for t,rr in rows.items():
            cols=[k for k,_ in fields(t)]; stored={tuple(r) for r in db.execute('SELECT '+','.join(cols)+' FROM '+t)}
            require(stored=={tuple(r[k] for k in cols) for r in rr} and db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0]==len(rr),'Diferencia entre CSV y SQLite en '+t)
        require(db.execute('SELECT COUNT(*) FROM ajustes_stock').fetchone()[0]==0,'Ajustes de stock antiguos presentes.')
        a=analytics(db);c=catalog(db); inv=inventory(db)
        require((a['ventas'],a['compras'],a['mermas'],a['platos'])==(173012.50,40750.30,480.24,18756),'Indicadores inesperados.')
        require(len(c['platos'])==15 and len(c['recetas'])==110 and len(inv)==53,'Catálogo o inventario incompleto.')
        f=Forecast(db);first='2026-12-10';p=f.plan(first,END);sim=f.plan(first,END,0,'sin_stock')
        days=date_range(parse_date(first),parse_date(END));ids={r['id_ingrediente'] for r in rows['ingredientes']}
        require({(r['fecha'],r['id_ingrediente']) for r in p['prevision']}=={(d,i) for d in days for i in ids} and len(p['prevision'])==2809,'Previsión incompleta o duplicada.')
        require(p['prevision']==sim['prevision'] and inventory(db)==inv,'La simulación alteró demanda o stock.')
        require(all(r['demanda_prevista']>=0 and (f.cal[r['fecha']]['abierto'] or r['demanda_prevista']==0) for r in p['prevision']),'Demanda inválida.')
        require(all(r['compra']>=0 and (r['unidad']!='ud' or r['compra'].is_integer()) for r in p['filas']),'Compra inválida.')
        v=f.backtest();require(len(v['filas'])==53 and v['entrenamiento_hasta']<v['inicio_validacion'],'Validación temporal inválida.')
        return {'modo':m['modo'],'filas':COUNTS,'indicadores':{k:a[k] for k in ('ventas','compras','mermas','platos')},'prevision_filas':len(p['prevision']),'validacion':v,'plan_17_20':{k:f.plan('2026-12-17','2026-12-20')[k] for k in ('coste_total','dias')},'plan_horizonte_coste':p['coste_total']},csv_bytes(p['prevision'],HEADERS)

def write_atomic(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name);f.write(data)
    try: os.replace(tmp,path)
    finally: tmp.unlink(missing_ok=True)

def integrate(path,folder,output):
    files,rows=load_source(folder)
    # Verifica en una base temporal antes de tocar la activa.
    with tempfile.TemporaryDirectory() as td:
        staged=Path(td)/'stage.sqlite';import_files(staged,files,'prevalidacion');verify_database(staged,rows)
    backup=backup_database(path);print('Copia de seguridad:',backup,flush=True)
    import_files(path,files,'prevalidacion') # reemplazo transaccional, no append
    report,data=verify_database(path,rows)
    report['backup']=str(backup);report['sha256_csv']={n:hashlib.sha256(b).hexdigest() for n,b in files.items()};report['sha256_prevision']=hashlib.sha256(data).hexdigest()
    write_atomic(output/'prevision_demanda.csv',data);write_atomic(output/'validacion_integracion.json',json.dumps(report,ensure_ascii=False,indent=2).encode('utf-8'))
    print('Importación y verificación correctas:',report['filas']);print('Indicadores:',report['indicadores']);print('Previsión:',output/'prevision_demanda.csv',report['prevision_filas'],'filas');return report

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--db',type=Path,default=Path(os.environ.get('GASTROVISION_DB',ROOT/'instance'/'gastrovision.sqlite')));parser.add_argument('--source',type=Path,default=ROOT/'data'/'prevalidacion');parser.add_argument('--output',type=Path,default=ROOT/'exports'/'prevalidacion');parser.add_argument('--verify-only',action='store_true');args=parser.parse_args()
    if args.verify_only:
        require(args.db.is_file(),'No existe la base activa');_,rows=load_source(args.source);report,data=verify_database(args.db,rows);require((args.output/'prevision_demanda.csv').read_bytes()==data,'La exportación no coincide con la base actual.');print('Verificación correcta:',report['indicadores'],report['prevision_filas'],'previsiones')
    else: integrate(args.db,args.source,args.output)

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,sqlite3.Error) as e: print('ERROR:',e,file=sys.stderr);sys.exit(1)
