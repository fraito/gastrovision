'use strict';
// Vista de portada: misma API y mismo modelo que el planificador.
(async()=>{
 const byId=id=>document.getElementById(id);
 const eur=n=>Number(n).toLocaleString('es-ES',{style:'currency',currency:'EUR'});
 const qty=n=>Number(n).toLocaleString('es-ES',{maximumFractionDigits:3});
 async function get(url){const r=await fetch(url);if(!r.ok)throw Error('API');return r.json()}
 try{
  const meta=await get('/api/meta');const d=new Date(meta.corte+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+1);const day=d.toISOString().slice(0,10);
  const p=await get('/api/plan?'+new URLSearchParams({inicio:day,fin:day,margen:0,escenario:'sin_stock'}));
  const needed=p.filas.filter(x=>x.compra>0).sort((a,b)=>b.coste_estimado-a.coste_estimado);
  byId('preview-mode').textContent=meta.modo==='prevalidacion'?'Prevalidación':meta.modo==='ejemplo'?'Ejemplo':'Sintéticos';
  byId('preview-date').textContent=day.split('-').reverse().join('/')+' · SIMULACIÓN STOCK CERO';
  byId('preview-cost').textContent=eur(p.coste_total);byId('preview-count').textContent=String(needed.length);
  for(const item of needed.slice(0,3)){
   const row=document.createElement('div');for(const [tag,value] of [['span',item.nombre],['b',qty(item.compra)+' '+item.unidad],['span',eur(item.coste_estimado)]]){const e=document.createElement(tag);e.textContent=value;row.append(e)}byId('preview-table').append(row);
  }
  byId('preview-note').textContent=(needed.length?'Hasta tres ingredientes de mayor coste. El total incluye toda la lista. ':'No se requiere compra en esta simulación. ')+(meta.modo==='prevalidacion'?'Datos de referencia; Pentaho pendiente.':'Datos sintéticos; stock real no modificado.');
 }catch(e){byId('preview-note').textContent='Vista no disponible. Abre el planificador para consultar los datos activos.'}
})();
