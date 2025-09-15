import azure.functions as func
import logging
import json
import time

from src.infrastructure.storage.storage_blob import StorageBlob
from src.infrastructure.storage.database import Database
from src.application.use_cases.get_blob_content import get_blob_content
from src.shared.utils.util import Util

blob_service = StorageBlob()
db = Database()
ut = Util()


def gps(req: func.HttpRequest) -> func.HttpResponse:
    init_time = time.time()
    try:
        req_body = req.get_json()
        proceso = req_body.get('proceso')
        sistema = req_body.get('sistema')
        archivo = req_body.get('BaseDatosFuente')
        ##################################################################################################################################################################################################################################
        # VALID BODY
        ##################################################################################################################################################################################################################################
        if not proceso or not sistema:
            return func.HttpResponse(
                json.dumps(
                    {'ok': False, 'message': 'Faltan campos: proceso o sistema'}),
                status_code=400,
                mimetype="application/json"
            )
        ##################################################################################################################################################################################################################################
        # GET PARAMS & get shhets
        ##################################################################################################################################################################################################################################
        params = db.get_params(proceso, sistema, archivo)
        files = blob_service.get_file_name_gps(params.get("message").get("SourcePath"))
        ##################################################################################################################################################################################################################################
        # PROCESS DATA
        ##################################################################################################################################################################################################################################
        process_data = ut.process_gps(files,path= params.get("message").get("SourcePath"))
        if process_data is None:
            return func.HttpResponse(json.dumps({
                'ok': False,
                'message': "fallo en el procesamiento de la data del proceso de GPS"
            }), status_code=500, mimetype='application/json')
        ##################################################################################################################################################################################################################################
        # UPDATE OK DATA BY FILE
        ##################################################################################################################################################################################################################################
        upload_file = blob_service.upload_file_to_volume(
            f"{params.get('message').get('TargetPath')}/{params.get('message').get('TargetFileName')}", process_data.get("message"))
        if upload_file.get("ok") is False:
            return func.HttpResponse(json.dumps({
                'ok': False,
                'message': "fallo en la ingesta del archivo al volumen para el proceso de GPS"
            }), status_code=500, mimetype='application/json')

        return func.HttpResponse(json.dumps({
            'ok': True,
            'filasCopiadas':   process_data.get("count_rows"),
            "filasLeidas":  process_data.get("count_rows"),
            "TiempoCopiado":  int(time.time() - init_time)
        }), status_code=200, mimetype="application/json")

    except Exception as e:
        logging.error(e)
        return func.HttpResponse(
            json.dumps({'ok': False, 'error': str(e)}),
            status_code=500,
            mimetype="application/json")