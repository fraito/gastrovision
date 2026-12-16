"""Una única previsión explicable basada en consumo procesado por Pentaho."""
import csv, io, math
from statistics import mean
from decimal import Decimal, ROUND_CEILING
from .data import metadata,query,inventory,parse_date,date_range

class Forecast:
    def __init__(self,db):
        self.meta=metadata(db)
        self.cal={r['fecha']:r for r in query(db,'SELECT * FROM calendario ORDER BY fecha')}
        self.ingredients=inventory(db)
        self.actual={(r['fecha'],r['id_ingrediente']):r['cantidad_consumida'] for r in query(db,'SELECT * FROM consumo_diario')}
    def comparable(self,day,training_end):
        target=self.cal[day]
        if not target['abierto']: return [],'Cerrado'
        hist=[d for d,r in self.cal.items() if d<=training_end and d<day and r['abierto']]
        if not hist: raise ValueError('No hay histórico abierto anterior a la fecha')
        same=[d for d in hist if self.cal[d]['dia_semana']==target['dia_semana']]
        normal=[d for d in same if self.cal[d]['festivo']==0 and not self.cal[d]['evento']]
        # Eventos y festivos: solo ajustes con al menos tres observaciones comparables.
        if target['evento']:
            events=[d for d in same if self.cal[d]['evento']==target['evento'] and self.cal[d]['festivo']==target['festivo']]
            if len(events)>=3: return events,'Mismo evento y día semanal'
        if target['festivo']:
            holiday=[d for d in same if self.cal[d]['festivo'] and not self.cal[d]['evento']]
            if len(holiday)>=3: return holiday,'Mismo día semanal festivo'
        base=normal or same
        season=[d for d in base if self.cal[d]['temporada']==target['temporada']]
        if len(season)>=3: return season,'Día semanal y temporada (sin ajuste especial)'
        if base: return base,'Media del día semanal (sin ajuste especial)'
        clean=[d for d in hist if not self.cal[d]['festivo'] and not self.cal[d]['evento']]
        return clean or hist,'Media de días abiertos (fallback)'
    def predict_day(self,day,training_end):
        dates,method=self.comparable(day,training_end)
        return [{'fecha':day,'id_ingrediente':r['id_ingrediente'],'demanda_prevista':round(mean(self.actual.get((d,r['id_ingrediente']),0) for d in dates),3) if dates else 0,'metodo':method,'observaciones':len(dates)} for r in self.ingredients]
    def plan(self,start,end,margin=0,scenario="stock"):
        if scenario not in ("stock","sin_stock"): raise ValueError("Escenario de stock no válido")
        a,b=parse_date(start),parse_date(end)
        if a>b or start<=self.meta['corte'] or end>self.meta['fin']: raise ValueError('El intervalo debe estar después del corte histórico y dentro del calendario')
        margin=float(margin)
        if not math.isfinite(margin) or not 0<=margin<=100: raise ValueError('Margen entre 0 y 100 %')
        days=date_range(a,b)
        predictions=[p for d in days for p in self.predict_day(d,self.meta['corte'])]
        predictions.sort(key=lambda p:(p['fecha'],p['id_ingrediente']))
        result=[]
        for r in self.ingredients:
            iid=r['id_ingrediente']; demand=sum(Decimal(str(p['demanda_prevista'])) for p in predictions if p['id_ingrediente']==iid)
            stock=0 if scenario=='sin_stock' else r['stock_utilizable']
            need=max(Decimal(0),demand*(1+Decimal(str(margin))/100)-Decimal(str(stock)))
            buy=need.quantize(Decimal('1' if r['unidad']=='ud' else '0.001'),rounding=ROUND_CEILING)
            cost=(buy*Decimal(str(r['coste_unitario']))).quantize(Decimal('0.01'))
            result.append({**r,'stock_planificado':stock,'demanda':float(demand),'compra':float(buy),'coste_estimado':float(cost)})
        return {'inicio':start,'fin':end,'margen':margin,'escenario':scenario,'dias':len(days),'filas':result,'prevision':predictions,'coste_total':round(sum(r['coste_estimado'] for r in result),2)}
    def backtest(self):
        days=[d for d,r in self.cal.items() if d<=self.meta['corte'] and r['abierto']]
        if len(days)<2: return {'dias':0,'filas':[],'aviso':'No hay días suficientes para reservar validación.'}
        n=max(1,len(days)//5); train=days[-n-1]; test=days[-n:]; rows=[]
        pred=[p for d in test for p in self.predict_day(d,train)]
        for i in self.ingredients:
            iid=i['id_ingrediente']; errors=[abs(p['demanda_prevista']-self.actual.get((p['fecha'],iid),0)) for p in pred if p['id_ingrediente']==iid]
            rows.append({'nombre':i['nombre'],'unidad':i['unidad'],'mae':round(mean(errors),3)})
        return {'dias':n,'entrenamiento_hasta':train,'inicio_validacion':test[0],'fin_validacion':test[-1],'filas':rows,'aviso':'Muestra de validación pequeña; no demuestra precisión real.' if n<14 else 'Validación temporal sobre datos sintéticos.'}

def csv_bytes(rows,headers):
    out=io.StringIO(newline=''); w=csv.DictWriter(out,fieldnames=headers,delimiter=';',lineterminator='\n',extrasaction='ignore'); w.writeheader(); w.writerows(rows)
    return out.getvalue().encode('utf-8')
