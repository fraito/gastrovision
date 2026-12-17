"""Servidor local GastroVision. Ejecutar python app.py."""
import argparse, os, io, sqlite3
from pathlib import Path
from flask import Flask, jsonify, request, send_file, send_from_directory
from gastrovision.data import ROOT,SCHEMA,connect,import_files,demo_files,metadata,inventory,adjust_stock
from gastrovision.forecast import Forecast,csv_bytes
from gastrovision.analytics import analytics,catalog
from gastrovision.reporting import validation_report, validation_csv, build_bi_package

PREVISION_HEADERS=['fecha','id_ingrediente','demanda_prevista']


def create_app(db_path=None):
    app=Flask(__name__,static_folder='static',static_url_path='/static')
    app.config['MAX_CONTENT_LENGTH']=50*1024*1024
    path=Path(db_path or os.environ.get('GASTROVISION_DB',ROOT/'instance'/'gastrovision.sqlite'))
    if not path.exists(): import_files(path,demo_files(),'ejemplo')
    def with_db(func):
        db=connect(path)
        try: return func(db)
        finally: db.close()
    @app.errorhandler(ValueError)
    def invalid(e): return jsonify(error=str(e)),400
    @app.errorhandler(413)
    def too_large(e): return jsonify(error='La carga supera 50 MB.'),413
    @app.errorhandler(sqlite3.Error)
    def db_error(e):
        app.logger.exception('Error SQLite'); return jsonify(error='Error de base de datos. Consulta la terminal.'),500
    @app.get('/')
    def home(): return send_from_directory(ROOT/'templates','index.html')
    @app.get('/app')
    def dashboard(): return send_from_directory(ROOT/'templates','app.html')
    @app.get('/api/meta')
    def meta(): return jsonify(with_db(metadata))
    @app.get('/api/analytics')
    def stats(): return jsonify(with_db(lambda db:analytics(db,request.args.get('inicio'),request.args.get('fin'))))
    @app.get('/api/catalog')
    def recipes(): return jsonify(with_db(catalog))
    @app.get('/api/inventory')
    def stock(): return jsonify(with_db(inventory))
    @app.post('/api/inventory/<int:iid>')
    def stock_update(iid):
        body=request.get_json(silent=True) or {}; with_db(lambda db:adjust_stock(db,iid,body.get('stock',''))); return jsonify(ok=True)
    @app.get('/api/plan')
    def plan():
        return jsonify(with_db(lambda db:Forecast(db).plan(request.args.get('inicio',''),request.args.get('fin',''),request.args.get('margen',0),request.args.get('escenario','stock'))))
    @app.get('/api/validation')
    def validation(): return jsonify(with_db(lambda db:validation_report(Forecast(db))))
    @app.get('/api/export/validation')
    def export_validation():
        result=with_db(lambda db:validation_csv(validation_report(Forecast(db))))
        return send_file(io.BytesIO(result),mimetype='text/csv',as_attachment=True,download_name='validacion_prevision.csv')
    @app.get('/api/export/bi')
    def export_bi():
        result,manifest=with_db(build_bi_package)
        return send_file(io.BytesIO(result),mimetype='application/zip',as_attachment=True,download_name='GastroVision_PowerBI_'+manifest['origen']+'.zip')
    @app.get('/api/export/forecast')
    def export_forecast():
        result=with_db(lambda db:Forecast(db).plan(request.args.get('inicio',''),request.args.get('fin',''),0))
        return send_file(io.BytesIO(csv_bytes(result['prevision'],PREVISION_HEADERS)),mimetype='text/csv',as_attachment=True,download_name='prevision_demanda.csv')
    @app.post('/api/import')
    def upload():
        files={}
        allowed={t+'.csv' for t in SCHEMA}
        for f in request.files.getlist('archivos'):
            name=f.filename.replace('\\','/').split('/')[-1]
            if name in allowed:
                if name in files: raise ValueError('Archivo duplicado: '+name)
                files[name]=f.read()
        return jsonify(import_files(path,files,request.form.get('modo','definitivos')))
    @app.post('/api/demo')
    def restore(): return jsonify(import_files(path,demo_files(),'ejemplo'))
    return app

if __name__=='__main__':
    p=argparse.ArgumentParser(description='GastroVision local');p.add_argument('--port',type=int,default=5000); args=p.parse_args()
    create_app().run(host='127.0.0.1',port=args.port,debug=False)
