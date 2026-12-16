from .data import metadata,query,inventory,parse_date

def analytics(db,start=None,end=None):
    m=metadata(db); start=start or m['inicio']; end=end or m['corte']
    parse_date(start);parse_date(end)
    if start>end or start<m['inicio'] or end>m['corte']: raise ValueError('Selecciona fechas del histórico disponible')
    args=(start,end)
    sales=query(db,'SELECT fecha,SUM(importe_ventas) importe,SUM(unidades_vendidas) unidades FROM ventas_diarias WHERE fecha BETWEEN ? AND ? GROUP BY fecha ORDER BY fecha',args)
    purchases=query(db,'''SELECT c.fecha,i.nombre,i.unidad,c.cantidad_comprada cantidad,c.coste_compras coste FROM compras_diarias c JOIN ingredientes i USING(id_ingrediente) WHERE fecha BETWEEN ? AND ? ORDER BY fecha DESC,i.nombre''',args)
    waste=query(db,'''SELECT d.fecha,i.nombre,i.unidad,d.cantidad_desperdiciada cantidad,d.coste_desperdicio coste FROM desperdicio_diario d JOIN ingredientes i USING(id_ingrediente) WHERE fecha BETWEEN ? AND ? ORDER BY fecha DESC,i.nombre''',args)
    top=query(db,'''SELECT p.nombre,SUM(v.unidades_vendidas) unidades,SUM(v.importe_ventas) importe FROM ventas_diarias v JOIN platos p USING(id_plato) WHERE fecha BETWEEN ? AND ? GROUP BY p.id_plato ORDER BY unidades DESC''',args)
    compare=query(db,'''WITH c AS (SELECT id_ingrediente,SUM(cantidad_consumida) consumo FROM consumo_diario WHERE fecha BETWEEN ? AND ? GROUP BY id_ingrediente), p AS (SELECT id_ingrediente,SUM(cantidad_comprada) compras FROM compras_diarias WHERE fecha BETWEEN ? AND ? GROUP BY id_ingrediente) SELECT i.nombre,i.unidad,COALESCE(p.compras,0) compras,COALESCE(c.consumo,0) consumo FROM ingredientes i LEFT JOIN c USING(id_ingrediente) LEFT JOIN p USING(id_ingrediente) ORDER BY i.nombre''',args+args)
    detail=query(db,'''SELECT v.fecha,p.nombre,v.unidades_vendidas unidades,v.importe_ventas importe FROM ventas_diarias v JOIN platos p USING(id_plato) WHERE fecha BETWEEN ? AND ? ORDER BY fecha DESC,p.nombre''',args)
    return {'inicio':start,'fin':end,'ventas':round(sum(r['importe'] for r in sales),2),'platos':sum(r['unidades'] for r in sales),'compras':round(sum(r['coste'] for r in purchases),2),'mermas':round(sum(r['coste'] for r in waste),2),'serie':sales,'top':top,'detalle':detail,'compras_detalle':purchases,'mermas_detalle':waste,'comparativa':compare}

def catalog(db):
    return {'platos':query(db,'SELECT * FROM platos ORDER BY nombre'),'recetas':query(db,'''SELECT p.nombre plato,i.nombre ingrediente,i.unidad,r.cantidad, r.cantidad*i.coste_unitario coste FROM recetas r JOIN platos p USING(id_plato) JOIN ingredientes i USING(id_ingrediente) ORDER BY p.nombre,i.nombre''')}
