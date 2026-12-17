"""Informes y entrega BI de la base activa; no realiza ETL ni modifica el modelo."""
import hashlib
import io
import json
import zipfile
from datetime import datetime, timedelta
from decimal import Decimal
from .data import SCHEMA, fields, metadata, query, parse_date, date_range
from .forecast import Forecast, csv_bytes

FORECAST_HEADERS = ['fecha','id_ingrediente','demanda_prevista']
VALIDATION_HEADERS = ['id_ingrediente','nombre','unidad','dias','consumo_real','consumo_previsto','mae','wape_pct']


def validation_report(model):
    report = model.backtest()
    if not report['dias']:
        return report
    train = report['entrenamiento_hasta']
    days = [d for d in date_range(parse_date(report['inicio_validacion']),parse_date(report['fin_validacion'])) if model.cal[d]['abierto']]
    totals = {i['id_ingrediente']:[Decimal(0),Decimal(0),Decimal(0)] for i in model.ingredients}
    for day in days:
        for p in model.predict_day(day,train):
            iid=p['id_ingrediente']; real=Decimal(str(model.actual.get((day,iid),0))); predicted=Decimal(str(p['demanda_prevista']))
            t=totals[iid]; t[0]+=real; t[1]+=predicted; t[2]+=abs(real-predicted)
    rows=[]
    for i,base in zip(model.ingredients,report['filas']):
        iid=i['id_ingrediente']; real,predicted,error=totals[iid]
        rows.append({**base,'id_ingrediente':iid,'dias':len(days),'consumo_real':float(real),'consumo_previsto':float(predicted),'wape_pct':round(float(error/real*100),2) if real else None})
    return {**report,'filas':rows}


def validation_csv(report):
    return csv_bytes(report['filas'],VALIDATION_HEADERS)


def canonical(row,table):
    # Evita notación científica en columnas decimales del contrato.
    return {k:format(Decimal(str(row[k])),'f') if kind=='num' else row[k] for k,kind in fields(table)}


def build_bi_package(db):
    """Exporta una instantánea consistente. El inventario es el importado, no sus ajustes operativos."""
    owned = not db.in_transaction
    if owned: db.execute('BEGIN')
    try:
        m=metadata(db); model=Forecast(db)
        start=(parse_date(m['corte'])+timedelta(days=1)).isoformat()
        plan=model.plan(start,m['fin']); validation=validation_report(model)
        files={}; counts={}
        for table,(_,pk) in SCHEMA.items():
            rows=query(db,f'SELECT * FROM {table} ORDER BY {pk}')
            name=table+'.csv'; files[name]=csv_bytes([canonical(r,table) for r in rows],[k for k,_ in fields(table)]); counts[name]=len(rows)
        files['prevision_demanda.csv']=csv_bytes(plan['prevision'],FORECAST_HEADERS); counts['prevision_demanda.csv']=len(plan['prevision'])
        files['validacion_prevision.csv']=validation_csv(validation); counts['validacion_prevision.csv']=len(validation['filas'])
        origin={'ejemplo':'Datos de ejemplo, no ejecutados en Pentaho.','prevalidacion':'Histórico sintético de referencia; Pentaho pendiente.','definitivos':'Datos sintéticos definitivos según origen declarado al importar; ejecución de Pentaho no certificada por GastroVision.'}[m['modo']]
        manifest={'origen':m['modo'],'nota_origen':origin,'importado':m['importado'],'exportado':datetime.now().astimezone().isoformat(timespec='seconds'),'historico':{'inicio':m['inicio'],'fin':m['corte']},'prevision':{'inicio':start,'fin':m['fin']},'validacion':{k:v for k,v in validation.items() if k!='filas'},'inventario':'Stock original importado; no incluye ajustes operativos.','archivos':{name:{'filas':counts[name],'sha256':hashlib.sha256(data).hexdigest()} for name,data in files.items()}}
        files['manifiesto.json']=json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf-8')
        files['LEEME.txt']=(origin+'\n\nImportar CSV UTF-8, separador ;, decimal punto (configuración regional inglés Estados Unidos para columnas decimales).\nRelacionar calendario[fecha] con las tablas de hechos y previsión; ingredientes[id_ingrediente] con consumo, compras, desperdicio, inventario y previsión; platos[id_plato] con ventas. Relaciones 1:N de dirección única. Recetas es opcional; no crear caminos ambiguos.\nvalidacion_prevision.csv es auxiliar, por ingrediente: MAE en la unidad original; WAPE = suma de errores absolutos / suma de consumo real × 100, vacío cuando el consumo real es cero. No sumar cantidades de unidades distintas. No es una medición de ahorros ni de precisión en producción.\nLos nueve CSV son una copia lógica de SQLite, no una nueva ejecución de Spoon. prevision_demanda.csv se genera con el mismo motor del planificador. Inventario conserva el stock original importado.\n').encode('utf-8')
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for name,data in files.items(): z.writestr(name,data)
        return output.getvalue(),manifest
    finally:
        if owned: db.rollback()
