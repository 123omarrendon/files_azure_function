import azure.functions as func
from src.adapters.azure_functions.emisionfoliar import emisionfoliar
from src.adapters.azure_functions.sensibilidad import sensibilidad
from src.adapters.azure_functions.analisissuelos import analisissuelos

app = func.FunctionApp()

@app.function_name(name="emisionfoliar")
@app.route(route="emisionfoliar", methods=["POST"], auth_level=func.AuthLevel.FUNCTION)
def run_emisionfoliar(req: func.HttpRequest) -> func.HttpResponse:
    return emisionfoliar(req)

@app.route(route="sensibilidad",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_sensibilidad(req: func.HttpRequest) -> func.HttpResponse:
    return sensibilidad(req)
   
@app.route(route="analisissuelos",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_analisissuelos(req: func.HttpRequest) -> func.HttpResponse:
    return analisissuelos(req)
   