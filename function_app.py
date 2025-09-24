import azure.functions as func
from src.adapters.azure_functions.emisionfoliar import emisionfoliar
from src.adapters.azure_functions.sensibilidad import sensibilidad
from src.adapters.azure_functions.analisissuelos import analisissuelos
from src.adapters.azure_functions.capacitacioncontrolb import capacitacioncontrolb
from src.adapters.azure_functions.programadorppto import programadorppto
from src.adapters.azure_functions.programasaspersion import programasaspersion
from src.adapters.azure_functions.gps import gps
from src.adapters.azure_functions.vacaciones import vacaciones_control_b
from src.adapters.azure_functions.alturas import alturas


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

@app.route(route="capacitacioncontrolb",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_capacitacioncontrolb(req: func.HttpRequest) -> func.HttpResponse:
    return capacitacioncontrolb(req)

@app.route(route="programadorppto",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_programadorppto(req: func.HttpRequest) -> func.HttpResponse:
    return programadorppto(req)

@app.route(route="programasaspersion",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_programasaspersion(req: func.HttpRequest) -> func.HttpResponse:
    return programasaspersion(req)

@app.route(route="gps",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_gps(req: func.HttpRequest) -> func.HttpResponse:
    return gps(req)


@app.route(route="vacacionescontrolb",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_vacaciones(req: func.HttpRequest) -> func.HttpResponse:
    return vacaciones_control_b(req)
   
@app.route(route="altura",  methods=["POST"], auth_level=func.AuthLevel.ADMIN)
def run_altura(req: func.HttpRequest) -> func.HttpResponse:
    return alturas(req)
   
   