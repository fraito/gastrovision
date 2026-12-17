"""Importa el contrato v0.1, sin ejecutar transformaciones ETL."""
import csv, io, re, sqlite3, math
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Cada declaración conserva el nombre y el orden exacto de las columnas.
SCHEMA = {
 'platos': ('id_plato:int nombre:str categoria:str precio:num', 'id_plato'),
 'ingredientes': ('id_ingrediente:int nombre:str unidad:unit coste_unitario:num', 'id_ingrediente'),
 'calendario': ('fecha:date dia_semana:int mes:int festivo:bool evento:optional temporada:str abierto:bool', 'fecha'),
 'inventario': ('id_ingrediente:int stock_actual:num fecha_actualizacion:date', 'id_ingrediente'),
 'recetas': ('id_plato:int id_ingrediente:int cantidad:num', 'id_plato,id_ingrediente'),
 'ventas_diarias': ('fecha:date id_plato:int unidades_vendidas:count importe_ventas:num', 'fecha,id_plato'),
 'consumo_diario': ('fecha:date id_ingrediente:int cantidad_consumida:num', 'fecha,id_ingrediente'),
 'compras_diarias': ('fecha:date id_ingrediente:int cantidad_comprada:num coste_compras:num', 'fecha,id_ingrediente'),
 'desperdicio_diario': ('fecha:date id_ingrediente:int cantidad_desperdiciada:num coste_desperdicio:num', 'fecha,id_ingrediente'),
}
REQUIRED = tuple(t for t in SCHEMA if t != 'recetas')
FACTS = ('ventas_diarias','consumo_diario','compras_diarias','desperdicio_diario')

def fields(table): return [tuple(x.split(':')) for x in SCHEMA[table][0].split()]
def connect(path):
    db = sqlite3.connect(path); db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON'); return db

def parse_date(s):
    d = date.fromisoformat(s)
    if d.isoformat() != s: raise ValueError('fecha no canónica AAAA-MM-DD')
    return d

def cast(v, kind):
    if kind == 'date': return parse_date(v).isoformat()
    if kind in ('int','count','bool'):
        if not re.fullmatch(r'\d+',v): raise ValueError('se esperaba entero')
        n = int(v)
        if (kind=='int' and n<1) or (kind=='bool' and v not in ('0','1')): raise ValueError('entero fuera de rango')
        if n>9223372036854775807: raise ValueError('entero demasiado grande')
        return n
    if kind=='num':
        if not re.fullmatch(r'\d+(?:\.\d+)?',v): raise ValueError('se esperaba número no negativo con punto decimal')
        n=float(v)
        if not math.isfinite(n): raise ValueError('número no finito')
        return n
    if kind=='unit' and v not in ('kg','l','ud'): raise ValueError('unidad no válida: kg, l o ud')
    if kind != 'optional' and not v.strip(): raise ValueError('texto vacío')
    return v

def read_csv(table, content):
    fs=fields(table); headers=[k for k,_ in fs]; records=[]; keys=set(); pk=SCHEMA[table][1].split(',')
    try:
        reader=csv.reader(io.StringIO(content.decode('utf-8-sig'),newline=''),delimiter=';',strict=True)
        if next(reader,None)!=headers: raise ValueError('cabecera incorrecta; esperada: '+';'.join(headers))
        for row in reader:
            try:
                if len(row)!=len(fs): raise ValueError('número de columnas incorrecto')
                values=dict(zip(headers,[cast(v,k) for v,(_,k) in zip(row,fs)]))
                key=tuple(values[k] for k in pk)
                if key in keys: raise ValueError(f'clave duplicada {key}')
                keys.add(key); records.append(values)
            except ValueError as e: raise ValueError(f'línea {reader.line_num}: {e}') from e
    except (UnicodeError,csv.Error,ValueError) as e: raise ValueError(f'{table}.csv: {e}') from e
    return records

def date_range(start,end):
    return [(start+timedelta(days=i)).isoformat() for i in range((end-start).days+1)]

def validate(files):
    missing=[t+'.csv' for t in REQUIRED if t+'.csv' not in files]
    if missing: raise ValueError('Faltan archivos: '+', '.join(missing))
    rows={t:read_csv(t,files[t+'.csv']) if t+'.csv' in files else [] for t in SCHEMA}
    for t in ('platos','ingredientes','calendario','inventario'):
        if not rows[t]: raise ValueError(f'{t}.csv no puede estar vacío')
    ingredients={r['id_ingrediente'] for r in rows['ingredientes']}; plates={r['id_plato'] for r in rows['platos']}
    cal={r['fecha']:r for r in rows['calendario']}
    for r in cal.values():
        d=parse_date(r['fecha'])
        if d.isoweekday()!=r['dia_semana'] or d.month!=r['mes']: raise ValueError(f'Calendario incoherente: {d}')
    if set(date_range(parse_date(min(cal)),parse_date(max(cal))))!=set(cal): raise ValueError('El calendario contiene fechas ausentes')
    if {r['id_ingrediente'] for r in rows['inventario']}!=ingredients: raise ValueError('Inventario debe contener exactamente todos los ingredientes')
    cutoffs={r['fecha_actualizacion'] for r in rows['inventario']}
    if len(cutoffs)!=1: raise ValueError('Se requiere una fecha de stock de origen común para identificar el corte histórico')
    cutoff=cutoffs.pop()
    if cutoff not in cal or max(cal)<=cutoff: raise ValueError('Calendario debe incluir el cierre de inventario y fechas posteriores')
    for t,rr in rows.items():
        for r in rr:
            if 'id_plato' in r and r['id_plato'] not in plates: raise ValueError(f'{t}: plato desconocido {r["id_plato"]}')
            if 'id_ingrediente' in r and r['id_ingrediente'] not in ingredients: raise ValueError(f'{t}: ingrediente desconocido {r["id_ingrediente"]}')
            if t in FACTS:
                d=r['fecha']
                if d not in cal or d>cutoff: raise ValueError(f'{t}: fecha fuera del histórico {d}')
                if t in ('ventas_diarias','consumo_diario') and not cal[d]['abierto'] and any(v>0 for k,v in r.items() if k not in ('fecha','id_plato','id_ingrediente')): raise ValueError(f'{t}: actividad en día cerrado {d}')
    if not any(d<=cutoff and r['abierto'] for d,r in cal.items()): raise ValueError('No existen días abiertos en el histórico')
    warnings=[]
    if not rows['recetas']: warnings.append('No se han importado recetas; escandallos no disponibles.')
    elif {r['id_plato'] for r in rows['recetas']}!=plates: warnings.append('Algunos platos no tienen receta.')
    costs={r['id_ingrediente']:r['coste_unitario'] for r in rows['ingredientes']}
    if any(abs(r['coste_desperdicio']-r['cantidad_desperdiciada']*costs[r['id_ingrediente']])>0.011 for r in rows['desperdicio_diario']): warnings.append('Hay costes de merma que difieren de cantidad × coste de referencia; revisar con Pentaho.')
    if not rows['consumo_diario']: warnings.append('Consumo vacío: no es posible distinguir ausencia de ventas de falta de datos; revisar antes de usar.')
    if (parse_date(cutoff)-parse_date(min(cal))).days<28: warnings.append('Histórico inferior a 4 semanas: previsión meramente orientativa.')
    return rows,cutoff,warnings

def import_files(path,files,mode):
    if mode not in ('ejemplo','prevalidacion','definitivos'): raise ValueError('Origen de datos no válido')
    rows,cutoff,warnings=validate(files)
    if mode in ('prevalidacion','definitivos') and (cutoff!='2026-12-09' or min(r['fecha'] for r in rows['calendario'])!='2025-01-01' or max(r['fecha'] for r in rows['calendario'])!='2027-01-31'):
        warnings.append('Periodo distinto del definitivo propuesto en el contrato; confirma la versión con el equipo.')
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    db=connect(path)
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            for table in reversed(tuple(SCHEMA)): db.execute(f'DROP TABLE IF EXISTS {table}')
            db.execute('DROP TABLE IF EXISTS metadata'); db.execute('DROP TABLE IF EXISTS ajustes_stock')
            for t in SCHEMA:
                cols=[f'{name} '+('REAL' if kind=='num' else 'INTEGER' if kind in ('int','bool','count') else 'TEXT')+' NOT NULL' for name,kind in fields(t)]
                db.execute(f'CREATE TABLE {t} ({", ".join(cols)}, PRIMARY KEY ({SCHEMA[t][1]}))')
                if rows[t]: db.executemany(f'INSERT INTO {t} VALUES ({",".join("?" for _ in cols)})',[tuple(r.values()) for r in rows[t]])
            db.execute('CREATE TABLE metadata (clave TEXT PRIMARY KEY, valor TEXT NOT NULL)')
            db.execute('CREATE TABLE ajustes_stock (id_ingrediente INTEGER PRIMARY KEY, stock REAL NOT NULL, actualizado TEXT NOT NULL)')
            meta={'modo':mode,'corte':cutoff,'inicio':min(r['fecha'] for r in rows['calendario']),'fin':max(r['fecha'] for r in rows['calendario']),'importado':datetime.now().astimezone().isoformat(timespec='seconds'),'avisos':'\n'.join(warnings)}
            db.executemany('INSERT INTO metadata VALUES (?,?)',meta.items())
    finally: db.close()
    return {'filas':{t:len(r) for t,r in rows.items()},'avisos':warnings,'corte':cutoff}

def demo_files():
    p=ROOT/'data'/'ejemplo'
    return {t+'.csv':(p/('salidas_esperadas' if t in FACTS else 'originales')/(t+'.csv')).read_bytes() for t in SCHEMA}

def metadata(db): return dict(db.execute('SELECT clave,valor FROM metadata').fetchall())

def query(db, sql, args=()): return [dict(r) for r in db.execute(sql,args)]

def inventory(db):
    return query(db,'''SELECT i.id_ingrediente,i.nombre,i.unidad,i.coste_unitario,v.stock_actual,v.fecha_actualizacion,
       COALESCE(a.stock,v.stock_actual) AS stock_utilizable,a.actualizado AS ajuste_fecha
       FROM ingredientes i JOIN inventario v USING(id_ingrediente) LEFT JOIN ajustes_stock a USING(id_ingrediente) ORDER BY i.nombre''')

def adjust_stock(db, iid, qty):
    qty=cast(str(qty),'num')
    if not db.execute('SELECT 1 FROM ingredientes WHERE id_ingrediente=?',(iid,)).fetchone(): raise ValueError('Ingrediente inexistente')
    with db: db.execute('INSERT OR REPLACE INTO ajustes_stock VALUES (?,?,?)',(iid,qty,datetime.now().astimezone().isoformat(timespec='seconds')))
