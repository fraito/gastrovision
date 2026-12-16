import csv, io, tempfile, unittest, importlib.util
from pathlib import Path
from gastrovision.data import *
from gastrovision.forecast import Forecast,csv_bytes
from gastrovision.analytics import analytics,catalog

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'test.sqlite';self.files=demo_files()
        import_files(self.path,self.files,'ejemplo')
    def db(self):
        db=connect(self.path);self.addCleanup(db.close);return db
    def test_import_counts_and_totals(self):
        db=self.db();a=analytics(db)
        self.assertEqual((a['ventas'],a['compras'],a['mermas'],a['platos']),(289,97.5,.24,29));self.assertEqual(len(catalog(db)['recetas']),4)
    def test_forecast_matches_example(self):
        f=Forecast(self.db());p=f.plan('2026-11-30','2026-11-30');actual={r['id_ingrediente']:r['demanda_prevista'] for r in p['prevision']}
        self.assertEqual(actual,{1:.7,2:.4,3:2});self.assertTrue(all(r['compra']==0 for r in p['filas']));self.assertEqual(p['coste_total'],0)
        b=csv_bytes(p['prevision'],['fecha','id_ingrediente','demanda_prevista']); expected=(ROOT/'data/ejemplo/salidas_esperadas/prevision_demanda.csv').read_bytes()
        self.assertEqual(list(csv.reader(io.StringIO(b.decode()),delimiter=';')),list(csv.reader(io.StringIO(expected.decode()),delimiter=';')))
    def test_repeat_import(self):
        import_files(self.path,self.files,'ejemplo');self.assertEqual(analytics(self.db())['ventas'],289)
    def test_failed_import_preserves(self):
        bad={**self.files,'ingredientes.csv':b'id;name\n1;Patatas\n'}
        with self.assertRaisesRegex(ValueError,'cabecera'):import_files(self.path,bad,'definitivos')
        self.assertEqual(metadata(self.db())['modo'],'ejemplo');self.assertEqual(analytics(self.db())['ventas'],289)
    def test_duplicates(self):
        bad={**self.files,'consumo_diario.csv':self.files['consumo_diario.csv']+b'2026-11-23;1;0.7\n'}
        with self.assertRaisesRegex(ValueError,'duplicada'):validate(bad)
    def test_invalid_fk(self):
        bad={**self.files,'consumo_diario.csv':self.files['consumo_diario.csv']+b'2026-11-23;99;0.7\n'}
        with self.assertRaisesRegex(ValueError,'desconocido'):validate(bad)
    def test_invalid_date(self):
        with self.assertRaises(ValueError):Forecast(self.db()).plan('2026-11-29','2026-11-30')
    def test_margin_and_rounding(self):
        db=self.db();adjust_stock(db,1,'0.2');adjust_stock(db,2,'0.1');adjust_stock(db,3,'0')
        p=Forecast(db).plan('2026-11-30','2026-11-30',10);rows={r['id_ingrediente']:r for r in p['filas']}
        self.assertEqual([rows[i]['compra'] for i in [1,2,3]],[.57,.34,3]);self.assertEqual(p['coste_total'],6.11)
    def test_simulation_does_not_change_stock(self):
        db=self.db(); f=Forecast(db)
        regular=f.plan('2026-11-30','2026-11-30'); simulated=f.plan('2026-11-30','2026-11-30',0,'sin_stock')
        self.assertEqual(regular['prevision'],simulated['prevision'])
        self.assertEqual(regular['coste_total'],0)
        self.assertEqual(simulated['coste_total'],6.54)
        self.assertTrue(all(r['stock_planificado']==0 for r in simulated['filas']))
        self.assertEqual(Forecast(db).plan('2026-11-30','2026-11-30')['coste_total'],0)
        with self.assertRaises(ValueError): f.plan('2026-11-30','2026-11-30',0,'bad')
    def test_stock_once_and_closed_day(self):
        files={**self.files,'calendario.csv':self.files['calendario.csv']+b'2026-12-01;2;12;0;;baja;1\n2026-12-02;3;12;0;;baja;0\n'}
        import_files(self.path,files,'ejemplo');db=self.db();adjust_stock(db,1,'0.5')
        p=Forecast(db).plan('2026-11-30','2026-12-02');r=next(r for r in p['filas'] if r['id_ingrediente']==1)
        self.assertEqual((r['demanda'],r['compra']),(1.4,.9));self.assertTrue(all(r['demanda_prevista']==0 for r in p['prevision'] if r['fecha']=='2026-12-02'))
    def test_missing_open_consumption_is_zero(self):
        lines=self.files['consumo_diario.csv'].splitlines();files={**self.files,'consumo_diario.csv':b'\n'.join(l for l in lines if l!=b'2026-11-23;1;0.7')+b'\n'}
        import_files(self.path,files,'ejemplo');p=Forecast(self.db()).plan('2026-11-30','2026-11-30')
        self.assertEqual(next(r for r in p['prevision'] if r['id_ingrediente']==1)['demanda_prevista'],0)
    def test_temporal_validation(self):
        d=Forecast(self.db()).backtest();self.assertEqual(d['dias'],1);self.assertLess(d['entrenamiento_hasta'],d['inicio_validacion']);self.assertEqual(len(d['filas']),3)
    def test_optional_recipes_and_required_files(self):
        files={k:v for k,v in self.files.items() if k!='recetas.csv'};r=import_files(self.path,files,'ejemplo');self.assertTrue(r['avisos']);self.assertEqual(catalog(self.db())['recetas'],[])
        del files['calendario.csv'];self.assertRaises(ValueError,validate,files)
    def test_stock_reset_after_reimport(self):
        db=self.db();adjust_stock(db,1,'0');self.assertEqual(next(r for r in inventory(db) if r['id_ingrediente']==1)['stock_utilizable'],0)
        import_files(self.path,self.files,'ejemplo');self.assertEqual(next(r for r in inventory(db) if r['id_ingrediente']==1)['stock_utilizable'],3.1)

@unittest.skipUnless(importlib.util.find_spec('flask'),'Flask no instalado; requiere pip install -r requirements.txt')
class FlaskTests(unittest.TestCase):
    def setUp(self):
        from app import create_app
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.client=create_app(Path(self.tmp.name)/'test.sqlite').test_client()
    def test_routes(self):
        for path in ['/','/app','/api/meta','/api/analytics','/api/catalog','/api/inventory','/api/validation','/static/app.js','/static/style.css']:
            self.assertEqual(self.client.get(path).status_code,200,path)
    def test_plan_and_csv(self):
        q='?inicio=2026-11-30&fin=2026-11-30';r=self.client.get('/api/plan'+q);self.assertEqual(r.status_code,200);self.assertEqual(r.json['coste_total'],0)
        f=self.client.get('/api/export/forecast'+q);self.assertEqual(f.status_code,200);self.assertIn(b'fecha;id_ingrediente;demanda_prevista',f.data);self.assertEqual(self.client.get('/api/plan?inicio=no&fin=no').status_code,400)
    def test_simulation_route(self):
        q='?inicio=2026-11-30&fin=2026-11-30'
        self.assertEqual(self.client.get('/api/plan'+q+'&escenario=sin_stock').json['coste_total'],6.54)
        self.assertEqual(self.client.get('/api/plan'+q).json['coste_total'],0)
        self.assertEqual(self.client.get('/api/plan'+q+'&escenario=bad').status_code,400)
    def test_upload_and_adjust(self):
        r=self.client.post('/api/import',data={'modo':'definitivos','archivos':[(io.BytesIO(v),k) for k,v in demo_files().items()]},content_type='multipart/form-data');self.assertEqual(r.status_code,200);self.assertEqual(self.client.get('/api/meta').json['modo'],'definitivos');self.assertEqual(self.client.post('/api/inventory/1',json={'stock':'0.2'}).status_code,200);self.assertEqual(self.client.post('/api/demo').status_code,200)

if __name__=='__main__':unittest.main()
