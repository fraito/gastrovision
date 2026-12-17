import csv
import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from gastrovision.data import ROOT, SCHEMA, connect, demo_files, import_files, validate, adjust_stock, inventory
from gastrovision.forecast import Forecast, csv_bytes
from gastrovision.reporting import build_bi_package, validation_report, FORECAST_HEADERS

class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'db.sqlite'
        import_files(self.path,demo_files(),'ejemplo')
    def check_package(self, db, original, mode):
        data,manifest=build_bi_package(db)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertEqual(z.testzip(),None)
            self.assertEqual(json.loads(z.read('manifiesto.json')),manifest)
            self.assertEqual(manifest['origen'],mode)
            tables={t+'.csv':z.read(t+'.csv') for t in SCHEMA}
            exported,cut,warnings=validate(tables); expected,cut2,warnings2=validate(original)
            self.assertEqual((cut,warnings),(cut2,warnings2))
            for table in SCHEMA:
                self.assertEqual({tuple(r.values()) for r in exported[table]},{tuple(r.values()) for r in expected[table]})
            for name,r in manifest['archivos'].items():
                b=z.read(name);self.assertEqual(hashlib.sha256(b).hexdigest(),r['sha256'])
                self.assertEqual(len(list(csv.DictReader(io.StringIO(b.decode()),delimiter=';'))),r['filas'])
            f=Forecast(db);p=f.plan(manifest['prevision']['inicio'],manifest['prevision']['fin'])
            self.assertEqual(z.read('prevision_demanda.csv'),csv_bytes(p['prevision'],FORECAST_HEADERS))
            return data,manifest
    def test_demo_package_and_stock_unchanged(self):
        with closing(connect(self.path)) as db:
            adjust_stock(db,1,'0');before=inventory(db)
            self.check_package(db,demo_files(),'ejemplo');self.assertEqual(inventory(db),before)
    def test_validation_preserves_model_and_calculates_wape(self):
        with closing(connect(self.path)) as db:
            f=Forecast(db);base=f.backtest();v=validation_report(f)
            self.assertEqual([r['mae'] for r in v['filas']],[r['mae'] for r in base['filas']]);self.assertLess(v['entrenamiento_hasta'],v['inicio_validacion'])
            for r in v['filas']:
                self.assertEqual(r['dias'],base['dias'])
                if r['consumo_real']:
                    self.assertAlmostEqual(r['wape_pct'],100*r['mae']/r['consumo_real'],delta=0.006)
    def test_zero_actual_wape(self):
        with closing(connect(self.path)) as db:
            f=Forecast(db);f.actual={};v=validation_report(f)
            self.assertTrue(all(r['wape_pct'] is None for r in v['filas']))
    @unittest.skipUnless((ROOT/'data/prevalidacion/platos.csv').is_file(),'Requiere CSV prevalidados locales')
    def test_full_package(self):
        files={t+'.csv':(ROOT/'data/prevalidacion'/(t+'.csv')).read_bytes() for t in SCHEMA}
        import_files(self.path,files,'prevalidacion')
        with closing(connect(self.path)) as db:
            _,m=self.check_package(db,files,'prevalidacion');self.assertEqual(m['archivos']['prevision_demanda.csv']['filas'],2809);self.assertEqual(m['archivos']['validacion_prevision.csv']['filas'],53);self.assertEqual(m['validacion']['dias'],118)

@unittest.skipUnless(importlib.util.find_spec('flask'),'Requiere Flask')
class ReportingHTTPTests(unittest.TestCase):
    def test_exports(self):
        from app import create_app
        with tempfile.TemporaryDirectory() as td:
            client=create_app(Path(td)/'db.sqlite').test_client()
            self.assertIn('wape_pct',client.get('/api/validation').json['filas'][0])
            r=client.get('/api/export/validation');self.assertEqual(r.status_code,200);self.assertIn(b'wape_pct',r.data)
            r=client.get('/api/export/bi');self.assertEqual(r.status_code,200)
            with zipfile.ZipFile(io.BytesIO(r.data)) as z:self.assertIn('prevision_demanda.csv',z.namelist())
