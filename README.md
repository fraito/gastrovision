# GastroVision Web · MVP 0.3

**Anticipa la demanda. Optimiza tus compras.**

Prototipo académico local. Datos sintéticos. Web comercial y espacio de trabajo operativo. No se realizan transformaciones de Pentaho en la aplicación.

## Novedades v0.3

- Identidad provisional renovada con símbolo SVG local y favicon.
- Portada con vista ilustrativa del planificador, basada en el ejemplo (no datos en directo).
- Mejor jerarquía visual de indicadores, formularios, navegación y tablas.
- Sin cambios en el backend ni en los CSV.

## Novedades v0.2

- Simulación de stock cero desde el planificador, sin modificar SQLite. El CSV de compra simulado se identifica mediante su nombre; la previsión de demanda no cambia.
- Gráfico diario para intervalos de hasta 60 días y mensual para periodos mayores, con consulta de valores mediante clic o teclado.
- Acceso directo al planificador desde la portada e impresión de la lista.
- Sin dependencias nuevas ni cambios en el contrato CSV.

## Inicio rápido

Requisitos: Python 3.10 o posterior, navegador moderno, terminal y conexión a Internet solo para instalar Flask si aún no está disponible. SQLite está incluido en Python. Desde la carpeta donde está `app.py`:

**Windows (PowerShell; no es necesario activar el entorno):**

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

**Linux / macOS:**

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Abrir `http://127.0.0.1:5000/` (web comercial) o `http://127.0.0.1:5000/app` (aplicación). El primer arranque importa los CSV de ejemplo sin pasos manuales y crea `instance/gastrovision.sqlite`. La base de datos persiste al reiniciar. Ctrl+C para detener el servidor. Si el puerto 5000 está ocupado, añadir `--port 5001` al comando de arranque.

El servidor escucha solo en localhost. No es un producto desplegable en Internet sin trabajo adicional de seguridad. No necesita cuentas, servicios externos o CDNs durante su uso.

## Estructura

```
GastroVision_Web/
  app.py                         servidor Flask y rutas API
  gastrovision/
    data.py                      contrato, importación, SQLite, inventario
    forecast.py                  previsión, compras y exportación
    analytics.py                 consultas BI
  templates/
    index.html                   web comercial
    app.html                     interfaz SaaS
  static/
    style.css                    identidad provisional mediante variables CSS
    app.js                       interfaz, filtros, gráficos CSS, exportación
  data/ejemplo/                  copia intacta de los CSV de arranque
  tests/test_core.py             pruebas de núcleo y rutas HTTP
  demo_export/prevision_demanda.csv  exportación Python de prueba (no definitiva)
  CONTRATO.txt                   contrato v0.1 original
  requirements.txt
  README.md
  PRUEBAS.txt
```

`instance/` se crea automáticamente y se excluye de Git. No sincronizar una SQLite activa con Drive. Guardar este proyecto en `05_Web` o en GitHub; mantener los CSV definitivos originales y ETL en las carpetas compartidas acordadas.

## Primera demostración (ejemplo)

1. Abre la web comercial y pulsa Abrir demo. Comprueba la etiqueta «Datos de ejemplo». Los valores esperados del histórico 23–29/11/2026 son ventas 289 €, compras 97,50 €, merma 0,24 € y 29 platos.
2. En Carta y recetas, enseña la hamburguesa y las patatas fritas. En Ventas, filtra los días. En Aprovisionamiento, compara compras y consumo por ingrediente; no mezcles unidades.
3. En Planificador, selecciona 30/11/2026 con margen 0 %. La demanda prevista es patatas 0,7 kg, carne 0,4 kg y pan 2 ud. El stock del kit basta: compra 0 y coste 0 €.
4. Para mostrar una compra no nula, selecciona **Simular stock cero** en el planificador con margen 0 % y pulsa Calcular recomendación: 0,7 kg, 0,4 kg y 2 ud, coste 6,54 €. No modifica SQLite. El resultado es una simulación, no una compra real.
5. Edita cantidades, comprueba el total y exporta `lista_compra.csv`. Exporta también `prevision_demanda.csv` para Power BI (la demanda no cambia con el stock ni con el margen).
6. Visita Previsión e informes: la validación del ejemplo solo tiene un día abierto de prueba. No utilizar el MAE como garantía de precisión real.
7. Restablece el ejemplo en Importar datos si necesitas volver al estado inicial.

## Integración de los CSV definitivos

En Importar datos, selecciona «Definitivos sintéticos» y carga simultáneamente estos ocho CSV:

- Originales de referencia: `platos.csv`, `ingredientes.csv`, `calendario.csv`, `inventario.csv`.
- Resultados Pentaho: `ventas_diarias.csv`, `consumo_diario.csv`, `compras_diarias.csv`, `desperdicio_diario.csv`.
- Opcional pero recomendado para la carta: `recetas.csv`.

No se necesitan tickets, detalle de tickets, compras ni desperdicios originales para el funcionamiento de la aplicación. No se importa el CSV ilustrativo de previsión. No se vuelve a calcular ETL en Python. El importador admite seleccionar archivos de una carpeta local temporal y conserva el conjunto anterior si falla la validación. Una importación correcta reemplaza toda la versión anterior, incluidos ajustes de stock. No mezclar versiones distintas. Comprueba con la compañera de Pentaho que las cuatro salidas proceden efectivamente de su transformación.

Valida cabecera exacta, UTF-8 (admite BOM), separador `;`, números no negativos con punto decimal, enteros, fechas ISO, unidades, duplicados, relaciones de ID, calendario continuo, coherencia día/mes, stock completo, fecha común de corte y hechos dentro del histórico. Advierte si el periodo definitivo difiere del previsto, si falta consumo, si los costes de merma difieren de la fórmula de referencia o si no se han importado las recetas. No puede verificar balance definitivo de stock sin stock inicial ni comprobar el ETL sin los originales; son responsabilidades de datos/Pentaho. La etiqueta de procedencia es declarada al importar, no certificación automática.

Histórico acordado: 01/01/2025–09/12/2026; calendario hasta 31/01/2027. Se detectan las fechas reales del archivo, sin fijar el código a las fechas de ejemplo. Se interpreta la primera fecha del calendario como inicio histórico y la fecha común del inventario importado como corte. Las fechas posteriores al corte se usan solo como horizonte de previsión.

## Modelo y decisiones técnicas

- Consumo teórico por ingrediente procedente de `consumo_diario.csv`; no se transforma desde tickets en Python.
- Cada fecha futura abierta usa una media de consumo en fechas anteriores al corte con el mismo día semanal. Prioriza el mismo evento y día semanal, festivos comparables o la misma temporada si dispone de al menos tres observaciones. Para eventos/festivos insuficientes, usa día semanal ordinario si existe. Si no existen días semanales comparables, usa la media de días abiertos ordinarios o, en último término, todos los días abiertos anteriores. No se aplican factores arbitrarios. Los registros ausentes en días abiertos se completan con cero; los días cerrados tienen demanda cero.
- El margen de seguridad es una preferencia de planificación del usuario (0–100 %, por defecto 0), no un factor de ajuste del modelo predictivo. Compra recomendada = max(0, suma de demanda del horizonte × (1 + margen/100) − stock utilizable). Se descuenta el stock una sola vez. Compra inmediata, sin recepciones intermedias. Las previsiones se redondean a tres decimales; compras de ud se redondean hacia arriba a enteros y kg/l hacia arriba a milésimas. Coste estimado con coste unitario de referencia, no un presupuesto de proveedor.
- Los cambios de stock se conservan en una tabla SQLite separada de `inventario`. Los CSV no se alteran. Los cambios manuales de la lista de compra son temporales y se exportan al usuario; no crean compras efectivas ni cambian el inventario.
- Validación temporal: reserva el último 20 % de días abiertos (mínimo uno si hay dos o más), entrena exclusivamente con fechas anteriores al tramo y calcula el MAE por ingrediente/unidad. No representa ahorro ni rendimiento en restaurantes reales.
- Power BI importa la misma previsión calculada en el servidor con el contrato `fecha;id_ingrediente;demanda_prevista`. Descargar del planificador, guardar en `05_Web`, entregar a BI y actualizar manualmente. El CSV es independiente del margen y del stock. No se incluye PBIX ni se embeberá un informe aún no entregado.
- UI inicial en HTML/CSS/JS puro, con gráficos HTML/CSS y tooltips, sin Chart.js ni Bootstrap para evitar recursos externos. Son decisiones provisionales. Marca, nombre del restaurante y planes conceptuales son provisionales y deben coordinarse. La página comercial no afirma ahorros ni presenta precios de suscripción inventados. No se han implementado mínimos, caducidades, tendencia reciente específica, patrón mensual explícito, autenticación, pagos, OCR o integración visual de Power BI.

## Pruebas y estado verificable

En Windows, después de instalar Flask:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Linux/macOS: `.venv/bin/python -m unittest discover -s tests -v`.

En el entorno de creación de v0.3: 14 pruebas de núcleo aprobadas y 4 pruebas HTTP omitidas (Flask no disponible). Sintaxis JavaScript comprobada. Portada, dashboard, simulación de stock cero y menú móvil comprobados en Chromium con respuestas de prueba generadas por el núcleo Python y los CSV del kit, sin servidor Flask. La integración HTTP debe verificarse localmente. La v0.2 fue aceptada por el responsable técnico en su equipo; v0.3 requiere su comprobación final.

Siguientes prioridades: comprobar Flask/HTTP localmente, cargar archivos definitivos del equipo, ejecutar previsión sobre el periodo final, exportar CSV y contrastarlo con Power BI, confirmar identidad y ensayar con copias locales.

## v0.4 — histórico de prevalidación (Pentaho pendiente)

La entrega `GastroVision_Historicos_Prevalidacion.zip` contiene nueve CSV compatibles con el contrato v0.1. No son resultados certificados de una ejecución real de Spoon. Conservar su procedencia y no confundirlos con las futuras salidas ETL.

1. Detener Flask con Ctrl+C. Desde la raíz en Windows, con `.venv` activo, extraer los nueve CSV a `data/prevalidacion/` (la actualización v0.4 ya los incluye).
2. Ejecutar `python scripts/integrate_prevalidation.py`. Usa la misma ruta SQLite que Flask (por defecto `instance/gastrovision.sqlite`; respeta `GASTROVISION_DB`). Requiere que exista la base anterior. Valida en una base temporal, hace copia SQLite con fecha en `instance/backups/` (o junto a la base personalizada), reemplaza transaccionalmente la base activa y verifica todos los registros. Los ajustes anteriores se conservan solamente en la copia. No ejecutar con Flask activo.
3. Ejecutar `python scripts/integrate_prevalidation.py --verify-only` antes de ajustar stock. Comprueba datos y exportación sin cambiar la base.
4. Ejecutar `python -m unittest discover -s tests -v`; después `python app.py`. En `/app`, verificar origen Prevalidación, ventas 173.012,50 EUR, compras 40.750,30 EUR, merma 480,24 EUR, 18.756 raciones, 15 platos, 53 ingredientes y 110 escandallos. Histórico 01/01/2025–09/12/2026.
5. En planificador probar 17–20/12/2026, margen 0%, stock importado: 256,52 EUR. Comparar simulación stock cero sin modificar inventario. Si se hacen ajustes, este importe puede cambiar.
6. `exports/prevalidacion/prevision_demanda.csv` contiene las 2.809 previsiones (53 fechas × 53 ingredientes) del 10/12/2026–31/01/2027. `validacion_integracion.json` registra comprobaciones, hashes y validación temporal. Compartir con BI como prevalidación, no ETL ejecutado. La exportación del planificador usa el mismo motor. Si se modifica el conjunto de datos, volver a generar la previsión.

Los CSV de ejemplo se conservan exclusivamente como fixtures de pruebas y para la opción explícita Restaurar ejemplo; no participan en el histórico activo. No pulsar Restaurar ejemplo durante la defensa. La portada comercial consulta la API de la base activa y muestra una simulación, no valores fijos. No se altera el diseño CSS ni la lógica de previsión.

Los CSV de prevalidación, exportaciones, `.venv` y SQLite no se versionan por defecto; compartirlos por Drive. El script está limitado intencionadamente a esta entrega (recuentos y totales comprobados). Para las futuras salidas de Spoon, conservar una nueva copia e importar los nueve CSV con el importador web seleccionando Definitivos sintéticos una vez ejecutado y validado el ETL; no usar este script de prevalidación para una entrega distinta.

Para restaurar la base anterior, detener Flask y usar la copia exacta indicada por el script. Mantener también una copia de la base nueva si se desea conservarla. No sustituir SQLite mientras esté en uso.

## v0.5 — identidad corporativa y caso La Despensa

Se incorpora el logotipo aportado por el equipo (recorte del original, sin alterar su diseño), favicon, imágenes conceptuales de exterior e interior y dossier del restaurante. La Despensa es una taberna ficticia de Málaga inspirada en las antiguas posadas españolas. La portada comercial enlaza con el caso práctico y la sección Carta y recetas muestra su contexto; las tablas y contadores se alimentan de la base activa, no de la carta estática del dossier. Los recursos están en `static/identity/` y funcionan sin internet. Se conserva la paleta operativa validada en v0.3.

Actualización exclusivamente de frontend y recursos: no modifica SQLite, importador, motor predictivo, exportaciones ni dependencias. Extraer sobre v0.4, arrancar `python app.py` y recargar con Ctrl+F5. Comprobar `/` y `/app?page=catalog`. El origen de los datos sigue siendo prevalidación mientras no se ejecute y valide Pentaho.

## MVP v0.6 — Previsión e informes / Power BI

En **Previsión e informes**, la aplicación muestra el tramo temporal reservado y los errores por ingrediente. MAE se mantiene en su unidad original; WAPE = suma de errores absolutos / suma del consumo real × 100, sin valor si el denominador es cero. El modelo, las previsiones y las recomendaciones no cambian. Las métricas se calculan sobre datos sintéticos, no acreditan precisión real ni ahorros.

**Descargar paquete Power BI** (`/api/export/bi`) genera un ZIP de la base activa en una transacción de lectura: nueve CSV con las cabeceras del contrato, `prevision_demanda.csv` para todo el horizonte, `validacion_prevision.csv` auxiliar, `manifiesto.json` con procedencia, periodos, recuentos y SHA-256, y `LEEME.txt`. El inventario exportado es el original importado (no el stock ajustado). No es una nueva ejecución de Pentaho. Se mantiene la exportación de intervalos desde el planificador y se añaden descargas completas y de validación. Los CSV auxiliares no modifican el contrato.

Descomprimir el paquete en una carpeta compartida de Drive por versión; Power BI Desktop debe importar o actualizar los CSV manualmente (UTF-8, delimitador `;`, decimal `.`). No se incluye PBIX ni actualización automática. Si el origen es prevalidación, conservar la etiqueta hasta que las salidas reales de Spoon estén verificadas. Después de importar las salidas definitivas, descargar nuevamente el paquete.

Instalación: detener Flask, aplicar el ZIP de actualización en la raíz y ejecutar `python app.py`. No migrar SQLite otra vez. Pruebas: `python -m unittest discover -s tests -v`. Commit: `feat: add forecast validation and Power BI export package`.
