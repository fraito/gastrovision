"""Pruebas de integración con la entrega local (no requiere versionar sus CSV)."""
import io
import importlib.util
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from gastrovision.data import ROOT, connect, demo_files, import_files, adjust_stock, metadata, inventory
from gastrovision.analytics import analytics
from scripts.integrate_prevalidation import integrate, load_source, verify_database

SOURCE=ROOT/'data'/'prevalidacion'
HAS_SOURCE=(SOURCE/'ventas_diarias.csv').is_file()

@unittest.skipUnless(HAS_SOURCE,'Faltan CSV locales de prevalidación')
class PrevalidationTests(unittest.TestCase):
    def test_backup_replacement_repeat_and_export(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'db.sqlite';out=Path(td)/'exports'
            import_files(path,demo_files(),'ejemplo')
            with closing(connect(path)) as db: adjust_stock(db,1,'0')
            first=integrate(path,SOURCE,out)
            with closing(connect(first['backup'])) as db:
                self.assertEqual(metadata(db)['modo'],'ejemplo')
                self.assertEqual(analytics(db)['ventas'],289)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM ajustes_stock').fetchone()[0],1)
            second=integrate(path,SOURCE,out)
            self.assertNotEqual(first['backup'],second['backup'])
            self.assertEqual(first['sha256_prevision'],second['sha256_prevision'])
            _,rows=load_source(SOURCE);r,data=verify_database(path,rows)
            self.assertEqual(r['prevision_filas'],2809)
            self.assertEqual((out/'prevision_demanda.csv').read_bytes(),data)
            self.assertEqual(r['plan_17_20']['coste_total'],256.52)
            with closing(connect(path)) as db:
                self.assertEqual(len(inventory(db)),53)
                self.assertEqual(db.execute('SELECT nombre FROM ingredientes WHERE id_ingrediente=1').fetchone()[0],'Leche entera')
                self.assertEqual(db.execute('SELECT COUNT(*) FROM ajustes_stock').fetchone()[0],0)
    def test_invalid_source_leaves_active_database(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'db.sqlite';import_files(path,demo_files(),'ejemplo')
            with self.assertRaises(FileNotFoundError):integrate(path,Path(td)/'missing',Path(td)/'out')
            with closing(connect(path)) as db:self.assertEqual(analytics(db)['ventas'],289)

@unittest.skipUnless(HAS_SOURCE and importlib.util.find_spec('flask'),'Requiere CSV locales y Flask')
class PrevalidationHTTPTests(unittest.TestCase):
    def test_full_dataset_http(self):
        from app import create_app
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'db.sqlite';files,_=load_source(SOURCE)
            import_files(path,files,'prevalidacion');client=create_app(path).test_client()
            self.assertEqual(client.get('/api/meta').json['modo'],'prevalidacion')
            self.assertEqual(client.get('/api/analytics').json['ventas'],173012.50)
            self.assertEqual(len(client.get('/api/catalog').json['platos']),15)
            self.assertEqual(len(client.get('/api/inventory').json),53)
            self.assertEqual(len(client.get('/api/validation').json['filas']),53)
            q='?inicio=2026-12-10&fin=2027-01-31'
            p=client.get('/api/plan'+q);self.assertEqual(p.status_code,200);self.assertEqual(len(p.json['prevision']),2809)
            f=client.get('/api/export/forecast'+q);self.assertEqual(f.status_code,200);self.assertEqual(len(f.data.splitlines()),2810)
            for url in ('/','/app','/static/preview.js','/static/app.js'):
                self.assertEqual(client.get(url).status_code,200)
            self.assertNotIn(b'6,54',client.get('/').data)
            response=client.post('/api/import',data={'modo':'prevalidacion','archivos':[(io.BytesIO(b),name) for name,b in files.items()]},content_type='multipart/form-data')
            self.assertEqual(response.status_code,200);self.assertEqual(client.get('/api/analytics').json['ventas'],173012.50)
