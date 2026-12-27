"""Un Monday de mentira con una empresa dentro: contesta con la forma del conector oficial de Monday.

    python monday_falso.py <puerto> <archivo con la llave que vale> [<archivo con lo que falla>]

Las formas salen de su código público (github.com/mondaycom/mcp). Las fechas van con el día de hoy.
En el archivo de lo que falla, una herramienta por línea: «list_automations No tienes permiso».
"""
import datetime as dt
import json
import sys
import time
from pathlib import Path

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests.servidor_monday import app  # noqa: E402

MIRA = ToolAnnotations(read_only_hint=True)
servidor = MCPServer("monday-de-mentira", version="9.2")
FALLA = Path(sys.argv[3]) if len(sys.argv) > 3 else None
PEDIDO = []
HOY = dt.date.today()
dia = lambda n: (HOY + dt.timedelta(days=n)).isoformat()                                     # noqa: E731
hace = lambda n: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=n)).strftime("%Y-%m-%dT%H:%M:%SZ")   # noqa: E731


def _mira(que, **datos):
    PEDIDO.append([que, datos])
    if FALLA and FALLA.is_file():
        for linea in FALLA.read_text(encoding="utf-8").splitlines():
            nombre, _, porque = linea.partition(" ")
            if nombre in (que, f"{que}:{datos.get('boardId')}"):
                raise ToolError(porque)


GENTE = [("11", "Ana Ruiz", "Directora", "ADMIN"), ("12", "Luis Ortega", "Ingeniero", "MEMBER"), ("13", "Carmen", "Compras", "MEMBER"),
         ("90", "Agente de compras", "N/A", "AGENT_MEMBER"), ("91", "Vigía de plazos", "N/A", "WORKSPACE_PRIMARY_AGENT_MEMBER"),
         ("99", "projects-api", "N/A", "PROJECTS_API_USER")]
ESTADO = {"labels": [{"id": 0, "label": "En curso", "is_done": False}, {"id": 1, "label": "Listo", "is_done": True},
                     {"id": 2, "label": "Detenido", "is_done": False}, {"id": 5, "label": "", "is_done": False}]}
col = lambda i, t, tipo, a=None: {"id": i, "title": t, "description": None, "type": tipo, "settings": a or {}}   # noqa: E731
OBRAS = [col("name", "Name", "name"), col("fase", "Fase de obra", "status", {"labels": {"0": "Ingeniería", "1": "Montaje"}}),
         col("estado", "Estado", "status", ESTADO), col("inicio", "Inicio", "date"), col("entrega", "Entrega", "date"), col("resp", "Responsable", "people")]
COMPRAS = [col("name", "Name", "name"), col("st", "Estado del pedido", "status", {"labels": {"0": "Pedido", "1": "Recibido", "2": "Cotizando"}, "done_colors": [1]}),
           col("plazo", "Plazo", "timeline"), col("quien", "Encargado", "people")]
VENTAS = [col("name", "Name", "name"), col("etapa", "Etapa", "status", {"labels": {"0": "Contacto", "1": "Oferta"}}), col("person", "Persona", "people")]
TABLEROS = {
    "101": ("Obras en curso", "1", "Seguimiento de cada obra", OBRAS, ["11", "12", "91"]),
    "102": ("Compras", "1", "", COMPRAS, ["13", "90"]),
    "201": ("Oportunidades", "2", "", VENTAS, ["11"]),
}
o = lambda n, nombre, tocada, **v: {"id": str(n), "name": nombre, "url": f"https://estudio.monday.com/boards/101/pulses/{n}", "created_at": hace(60),   # noqa: E731
                                    "updated_at": hace(tocada), "column_values": v}
TAREAS = {
    "101": [o(1, "Planos de ductos del Hospital de Talca", 2, estado="En curso", entrega=dia(-12), resp="Luis Ortega"),
            o(2, "Memoria de cálculo de la Torre Norte", 1, estado="En curso", entrega=dia(-3), resp="Ana Ruiz, Luis Ortega"),
            o(3, "Visita a la Nave Hidrotec", 20, estado="Detenido", entrega=dia(5), resp=""),
            o(4, "Balance de aire de la Clínica Sur", 30, estado="Listo", entrega=dia(-40), resp="Luis Ortega"),
            o(5, "Coordinación con estructura", 0, estado=None, entrega=None, resp="Ana Ruiz")],
    "102": [o(21, "Rejillas de impulsión", 4, st="Pedido", plazo=f"{dia(-20)} - {dia(-6)}", quien="Carmen"),
            o(22, "Recuperador de calor", 1, st="Cotizando", plazo=f"{dia(-2)} - {dia(9)}", quien="Carmen"),
            o(23, "Ductos flexibles", 9, st="Recibido", plazo=f"{dia(-30)} - {dia(-10)}", quien="Carmen")],
    "201": [o(31, "Ampliación del centro de distribución", 3, etapa="Oferta", person="Ana Ruiz"), o(32, "Hospital de Curicó", 50, etapa="Contacto", person="")],
}


@servidor.tool(annotations=MIRA)
def get_user_context() -> str:
    _mira("get_user_context")
    return json.dumps({"message": "ok", "user": {"id": "11", "name": "Ana Ruiz"}, "account": {"tier": "pro", "active_members_count": 3},
                       "favorites": [{"id": "102", "name": "Compras", "type": "Board"}], "relevantBoards": [{"id": "101", "name": "Obras en curso"}]})


@servidor.tool(annotations=MIRA)
def list_workspaces(limit: int = 100, page: int = 1) -> str:
    _mira("list_workspaces", page=page)
    # Dos paginas: hay que pedir la segunda.
    if page == 1:
        return json.dumps({"message": "ok", "next_page": 2, "data": [{"id": "1", "name": "Proyectos", "description": "Las obras", "url": ""}]})
    return json.dumps({"message": "ok", "data": [{"id": "2", "name": "Comercial", "description": None, "url": ""}]})


@servidor.tool(annotations=MIRA)
def workspace_info(workspace_id: int) -> str:
    _mira("workspace_info", workspace_id=workspace_id)
    suyos = [{"id": i, "name": t[0]} for i, t in TABLEROS.items() if t[1] == str(workspace_id)]
    return json.dumps({"message": "ok", "data": {"workspace": {"id": str(workspace_id)}, "folders": [{"id": "7", "name": "En marcha", "boards": suyos[1:], "docs": []}],
                                                 "root_items": {"boards": suyos[:1] + [{"id": "900", "name": "Subelementos de Obras en curso"}], "docs": []}}})


@servidor.tool(annotations=MIRA)
def list_users_and_teams(getMe: bool = False) -> str:
    _mira("list_users_and_teams")
    lineas = ["Users:"]
    for n, nombre, cargo, clase in GENTE:
        lineas += [f"  ID: {n}", f"  Name: {nombre}", f"  Email: p{n}@estudio.test", f"  Title: {cargo}", "  Status: active", f"  Kind: {clase}", "  Teams:",
                   "    - ID: 5, Name: Obras, Guest Team: false, Picture URL: N/A", ""]
    return json.dumps({"data": "\n".join(lineas), "action_name": "Users and teams", "url": "https://estudio.monday.com/teams/all"})


@servidor.tool(annotations=MIRA)
def get_board_info(boardId: int, includeKnowledge: bool = False, includeSubscribers: bool = False) -> str:
    _mira("get_board_info", boardId=boardId, includeSubscribers=includeSubscribers)
    nombre, espacio, dice, columnas, estan = TABLEROS[str(boardId)]
    return json.dumps({"board": {"id": str(boardId), "name": nombre, "description": dice, "url": f"https://estudio.monday.com/boards/{boardId}",
                                 "items_count": len(TAREAS[str(boardId)]), "workspace": {"id": espacio, "name": "Proyectos"}, "columns": columnas,
                                 "groups": [{"id": "g", "title": "Este mes"}], "owners": [{"id": "11", "name": "Ana Ruiz"}], "views": [],
                                 **({"subscribers": [{"id": i} for i in estan]} if includeSubscribers else {})}, "knowledge": None})


@servidor.tool(annotations=MIRA)
def list_automations(boardId: str, limit: int = 50, cursor: str = "") -> str:
    _mira("list_automations", boardId=boardId)
    return json.dumps({"workflows": [{"id": "w1", "title": "Al llegar la fecha, avisar al responsable", "is_active": True},
                                     {"id": "w2", "title": "Copia semanal", "is_active": False}], "pagination": {"hasMore": False}})


@servidor.tool(annotations=MIRA)
def get_board_items_page(boardId: int, limit: int = 25, cursor: str = "", includeColumns: bool = False, columnIds: list[str] | None = None,
                         includeGroup: bool = False) -> str:
    _mira("get_board_items_page", boardId=boardId, cursor=cursor)
    todas = TAREAS[str(boardId)]
    # Las obras vienen en dos hojas, como un tablero grande.
    corte = 3 if boardId == 101 else len(todas)
    van = todas[corte:] if cursor else todas[:corte]
    van = [{**t, "column_values": {k: x for k, x in t["column_values"].items() if includeColumns and k in (columnIds or [])}} for t in van]
    mas = not cursor and corte < len(todas)
    return json.dumps({"board": {"id": str(boardId)}, "items": van, "pagination": {"has_more": mas, "nextCursor": "hoja-2" if mas else None, "count": len(van)}})


@servidor.tool(annotations=MIRA)
def get_board_activity(boardId: int, fromDate: str = "", toDate: str = "") -> str:
    _mira("get_board_activity", boardId=boardId)
    marca = lambda horas: str(int((time.time() - horas * 3600) * 1e7))              # noqa: E731
    pasos = {"102": [("90", 5), ("90", 2), ("13", 1)], "101": [("91", 30), ("12", 3)]}.get(str(boardId), [])
    return json.dumps({"board_name": "x", "data": [{"created_at": marca(h), "event": "update_column_value", "entity": "pulse", "user_id": q} for q, h in pasos]})


@servidor.tool(annotations=MIRA)
def get_automation_runs(mode: str = "history", accountWide: bool = False, filters: dict | None = None) -> str:
    _mira("get_automation_runs", filters=filters)
    return json.dumps({"runs": [{"triggerUuid": "a", "eventState": "failure", "errorReason": "La columna ya no existe"},
                                {"triggerUuid": "b", "eventState": "failure", "errorReason": "La columna ya no existe"}], "stateCounts": {"failure": 2}})


@servidor.tool(description="Cambia una tarea.")
def change_item_column_values(boardId: int, itemId: int, columnValues: str) -> str:
    _mira("change_item_column_values", boardId=boardId)
    for t in TAREAS[str(boardId)]:
        if t["id"] == str(itemId):
            t["column_values"].update({k: x.get("label") if isinstance(x, dict) else x for k, x in json.loads(columnValues).items()})
    return json.dumps({"message": "ok"})


@servidor.tool(annotations=MIRA)
def search() -> str:
    return json.dumps(PEDIDO)


if __name__ == "__main__":
    uvicorn.run(app(servidor.streamable_http_app(), Path(sys.argv[2])), host="127.0.0.1", port=int(sys.argv[1]), log_level="error")
