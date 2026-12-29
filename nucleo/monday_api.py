"""La API de Monday, para lo que su conector no trae: los agentes, un tablero entero con sus colores, y subir archivos.

El conector (nucleo/programas.py) sigue siendo la puerta de todo lo demas. Aqui solo salen las consultas escritas en
`CONSULTAS`: ni Claude ni la ventana pueden mandar otra, solo rellenar sus huecos. Van a la version «dev» de la API, que
es donde Monday tiene los agentes y que puede cambiar: por eso alguna consulta lleva una segunda forma.

La llave va en la cabecera y no sale en ningun texto, error ni registro.
"""
from __future__ import annotations

import http.client
import json
import re
import socket
import ssl
import urllib.error
import urllib.request
import uuid

from .errores import Fallo

PUERTA = "https://api.monday.com/v2"
ESPERA = 30.0
ESPERA_ARCHIVO = 180.0
CABE = 8_000_000

_DE_AGENTE = "id kind state inactive_reason agent_user_id goal plan profile { name role role_description }"
# Una tarea con sus celdas como se ven. La segunda forma, sin lo que mas puede cambiar: los colores y las formulas.
_CELDA = ("id type text ... on MirrorValue { display_value } ... on BoardRelationValue { display_value } ... on CheckboxValue { checked } "
          "... on FileValue { files { __typename ... on FileAssetValue { name } ... on FileLinkValue { name } } }")
_FILA = "id name url group { id } column_values { " + _CELDA + " ... on StatusValue { label_style { color } } ... on FormulaValue { display_value } }"
_FILA_LISA = "id name url group { id } column_values { id type text ... on FileValue { files { __typename ... on FileAssetValue { name } } } }"
_TABLERO = ("query Tablero($t: [ID!], $n: Int!, $q: ItemsQuery) { boards(ids: $t) { id name columns { id title type archived settings } "
            "groups { id title color archived } items_page(limit: $n, query_params: $q) { cursor items { %s } } } }")
CONSULTAS: dict[str, tuple[str, ...]] = {
    "tablero": (_TABLERO % _FILA, _TABLERO % _FILA_LISA),
    "sigue_tablero": tuple("query SigueTablero($c: String!, $n: Int!) { next_items_page(cursor: $c, limit: $n) { cursor items { %s } } }" % f for f in (_FILA, _FILA_LISA)),
    "filas": tuple("query Filas($i: [ID!]) { items(ids: $i) { board { id } %s } }" % f for f in (_FILA, _FILA_LISA)),
    # Una tarea con lo que cuelga de ella: sus subtareas y lo que se ha escrito en ella.
    "ficha": tuple("query Ficha($i: [ID!], $n: Int!) { items(ids: $i) { board { id } %s subitems { id name url column_values { id type text %s } } "
                   "updates(limit: $n) { id text_body created_at creator { name } %s } } }" % f
                   for f in ((_FILA, "... on StatusValue { label_style { color } }", "replies { id text_body created_at creator { name } } assets { name }"),
                             (_FILA_LISA, "", ""))),
    # Como esta montado: que enlaza con que, de donde sale cada espejo, las formulas y donde estan los subelementos.
    "esqueleto": tuple("query Esqueleto($t: [ID!], $n: Int!) { boards(ids: $t, limit: $n) { id name state %s items_count "
                       "columns { id title type archived settings } groups { id title archived } } }" % x for x in ("access_level", "")),
    "subelementos": ("query Subelementos($t: [ID!], $n: Int!) { boards(ids: $t) { id items_page(limit: $n) { items { id subitems { id } } } } }",),
    # Para comprobar un cambio: la tarea como esta de verdad, con lo que cada celda guarda y no solo lo que ensena.
    "mira": ("query Mira($i: [ID!]) { items(ids: $i, limit: 100, exclude_nonactive: false) { id name state board { id } group { id } column_values { id type text value "
             "... on PeopleValue { persons_and_teams { id kind } } ... on CheckboxValue { checked } ... on DateValue { date time } ... on TimelineValue { from to } "
             "... on StatusValue { index } ... on DropdownValue { values { id label } } ... on BoardRelationValue { linked_item_ids display_value } "
             "... on FileValue { files { __typename ... on FileAssetValue { name } ... on FileLinkValue { name } } } } } }",
             "query Mira($i: [ID!]) { items(ids: $i, limit: 100) { id name state board { id } group { id } column_values { id type text value } } }"),
    "por_nombre": ("query PorNombre($t: [ID!], $q: ItemsQuery) { boards(ids: $t) { items_page(limit: 100, query_params: $q) { items { id name } } } }",),
    "hijos": ("query Hijos($i: [ID!]) { items(ids: $i) { id subitems { id name } } }",),
    "dichos": ("query Dichos($i: [ID!]) { items(ids: $i) { id updates(limit: 50) { id text_body assets { name } replies { id text_body } } } }",),
    # El ensayo: un tablero de LIV, privado y vacio, con una columna de cada clase.
    "tablero_nuevo": ("mutation TableroNuevo($n: String!, $d: String) { create_board(board_name: $n, board_kind: private, description: $d, empty: true) { id url } }",),
    "columna_nueva": ("mutation ColumnaNueva($t: ID!, $n: String!, $c: ColumnType!, $d: JSON) { create_column(board_id: $t, title: $n, column_type: $c, defaults: $d) { id } }",),
    "grupo_nuevo": ("mutation GrupoNuevo($t: ID!, $n: String!) { create_group(board_id: $t, group_name: $n) { id } }",),
    "que_tablero": ("query QueTablero($t: [ID!]) { boards(ids: $t) { id name state url columns { id title type archived settings } groups { id title archived } } }",),
    "sube": ("mutation Sube($i: ID!, $c: String!, $file: File!) { add_file_to_column(item_id: $i, column_id: $c, file: $file) { id } }",),
    "sube_a_comentario": ("mutation SubeAComentario($i: ID!, $file: File!) { add_file_to_update(update_id: $i, file: $file) { id } }",),
    "agentes": (f"query Agentes($n: Int) {{ custom_agents(limit: $n) {{ {_DE_AGENTE} identity is_running }} }}",
                f"query Agentes($n: Int) {{ custom_agents(limit: $n) {{ {_DE_AGENTE} }} }}"),
    "agentes_de": (f"query AgentesDe($u: [ID!]) {{ custom_agents(agent_user_ids: $u) {{ {_DE_AGENTE} identity is_running }} }}",),
    "un_agente": (f"query UnAgente($a: [ID!]) {{ custom_agents(ids: $a) {{ {_DE_AGENTE} identity is_running }} }}",
                  f"query UnAgente($a: [ID!]) {{ custom_agents(ids: $a) {{ {_DE_AGENTE} }} }}"),
    "trabajos": ("query Trabajos($a: ID!) { agent_jobs(agent_id: $a) { job_id name instructions enabled is_default triggers { enabled name summary } } }",),
    "corridas": ("query Corridas($a: ID!, $n: Int) { agent_runs(agent_id: $a, limit: $n) { run_id status source title short_summary outcome_status "
                 "outcome_reason started_at total_cost } }",),
    "accesos": ("query Accesos($a: ID!) { agent_knowledge(agent_id: $a) { resources { resource_id scope_type permission_type } } }",
                "query Accesos($a: ID!) { agent_knowledge(id: $a) { resources { resource_id scope_type permission_type } } }"),
    "lanza": ("mutation Lanza($a: ID!) { run_agent(agent_id: $a) { trigger_uuid } }", "mutation Lanza($a: ID!) { run_agent(id: $a) { trigger_uuid } }"),
    "activa": ("mutation Activa($a: ID!) { activate_agent(agent_id: $a) { success } }", "mutation Activa($a: ID!) { activate_agent(id: $a) { success } }"),
    "pausa": ("mutation Pausa($a: ID!) { deactivate_agent(agent_id: $a) { success } }",
              "mutation Pausa($a: ID!) { deactivate_agent(id: $a, inactive_reason: DEACTIVATED_BY_USER) { success } }"),
    "corrige": ("mutation Corrige($a: ID!, $d: UpdateAgentInput!) { update_agent(agent_id: $a, input: $d) { id } }",
                "mutation Corrige($a: ID!, $d: UpdateAgentInput!) { update_agent(id: $a, input: $d) { id } }"),
    "trabajo": ("mutation Trabajo($a: ID!, $j: ID!, $t: String!) { upsert_job_on_agent(agent_id: $a, job_id: $j, instructions: $t) { success } }",),
    "enciende": ("mutation Enciende($a: ID!, $j: ID!, $si: Boolean!) { upsert_job_on_agent(agent_id: $a, job_id: $j, enabled: $si) { success } }",),
    "entra": ("mutation Entra($n: String!) { connect_external_agent_sync(input: { custom: { name: $n } }) { agent_id api_token } }",),
    "sale": ("mutation Sale($a: ID!) { disconnect_external_agent(id: $a) { success } }",),
    "da": ("mutation Da($a: ID!, $t: ID!) { add_agent_resource_access(agent_id: $a, resource_id: $t, scope_type: BOARD, permission_type: READ_WRITE) "
           "{ success downgraded } }",
           "mutation Da($a: ID!, $t: ID!) { add_agent_resource_access(id: $a, resource_id: $t, scope_type: BOARD, permission_type: READ_WRITE) { success } }"),
    "retira": ("mutation Retira($a: ID!, $t: ID!) { remove_agent_resource_access(agent_id: $a, resource_id: $t, scope_type: BOARD) { success } }",
               "mutation Retira($a: ID!, $t: ID!) { remove_agent_resource_access(id: $a, resource_id: $t, scope_type: BOARD) { success } }"),
    # Con la llave de LIV como agente: quien soy, lo que me han puesto y contestar.
    "yo": ("query Yo { me { id name email kind } }",),
    "encargos": ("""query Encargos($t: [ID!], $n: Int!) { boards(ids: $t, limit: 25) { id name
        items_page(limit: $n, query_params: { order_by: [{ column_id: "__last_updated__", direction: desc }] }) { items { id name url
          column_values(types: [people]) { id ... on PeopleValue { persons_and_teams { id kind } } } } }
        updates(limit: 40) { id item_id body text_body created_at creator_id creator { name } item { name url }
          replies { id body text_body created_at creator_id creator { name } } } } }""",),
    # Con la llave de la persona: la conversacion entera de unos comentarios, con sus archivos.
    "hilos": ("""query Hilos($u: [ID!]) { updates(ids: $u, limit: 50) { id item_id text_body created_at creator_id creator { name }
        assets { id name file_size public_url }
        replies { id text_body created_at creator_id creator { name } assets { id name file_size public_url } } } }""",),
    "la_tarea": ("""query LaTarea($i: [ID!]) { items(ids: $i) { id name url board { id name } column_values { id text column { title } }
        updates(limit: 10) { text_body created_at creator { name } replies { text_body created_at creator { name } } } } }""",),
    "comenta": ("mutation Comenta($i: ID!, $b: String!) { create_update(item_id: $i, body: $b) { id } }",),
    "contesta": ("mutation Contesta($i: ID!, $p: ID!, $b: String!) { create_update(item_id: $i, parent_id: $p, body: $b) { id } }",),
    "estado": ("mutation Estado($i: ID!, $t: ID!, $v: JSON!) { change_multiple_column_values(item_id: $i, board_id: $t, column_values: $v) { id } }",),
}

# La consulta no encaja con su version de la API: no se ha hecho nada, y se puede probar otra forma.
_NO_ENCAJA = re.compile(r"cannot query field|doesn't exist on type|does not exist on type|unknown (argument|type|field)|doesn't accept argument|"
                        r"undefinedfield|undefined_field|argumentnotaccepted|validation_failed|is not defined by type|must have a selection", re.I)
_NO_PUEDE = re.compile(r"unauthorized|not.?authori[sz]ed|forbidden|permission|not.?enabled|admin_required|feature", re.I)


class _Quieto(urllib.request.HTTPRedirectHandler):
    """Un salto se llevaria la llave detras: no se sigue ninguno."""

    def redirect_request(self, *_a):
        return None


def _que_dice(dato: dict) -> tuple[str, str]:
    """(codigo, mensaje) del primer error que trae la respuesta."""
    errores = [e for e in dato.get("errors") or [] if isinstance(e, dict)] if isinstance(dato.get("errors"), list) else []
    if errores:
        extra = errores[0].get("extensions")
        return str(extra.get("code") or "") if isinstance(extra, dict) else "", str(errores[0].get("message") or "")
    return str(dato.get("error_code") or ""), str(dato.get("error_message") or "")


def _falla(codigo: str, dicho: str, http_: int = 200) -> Fallo:
    todo = f"{codigo} {dicho}"
    corto = " ".join(dicho.split())[:200]
    fallo = _que_fallo(todo, corto, http_)
    fallo.clave = f"{codigo} {http_}"               # para saber despues si llego a empezar
    return fallo


def _que_fallo(todo: str, corto: str, http_: int) -> Fallo:
    if http_ == 401 or "not authenticated" in todo.lower():
        return Fallo("Monday no acepta la llave.", "MONDAY_LLAVE", 401)
    if http_ == 429 or re.search(r"rate.?limit|daily.?limit|complexity|concurrency|too many", todo, re.I):
        return Fallo("Tu cuenta de Monday ha llegado a su límite de consultas. Hay que esperar.", "MONDAY_LIMITE", 429)
    if _NO_ENCAJA.search(todo):
        return Fallo("Monday ha cambiado esa parte de su API, que está en pruebas, y ya no me entiende.", "MONDAY_NO_ENCAJA", 502)
    if http_ == 403 or _NO_PUEDE.search(todo):
        return Fallo("Tu cuenta de Monday no me deja hacer eso" + (f": «{corto}»" if corto else "") + ".", "MONDAY_NO_PUEDE", 403)
    return Fallo("Monday ha contestado con un error" + (f": «{corto}»" if corto else f" ({http_})") + ".", "MONDAY_API", 502)


def _formulario(consulta: str, variables: dict, archivo: tuple[str, bytes, str]) -> tuple[bytes, str]:
    """El cuerpo de una subida, como lo hace la libreria oficial (@mondaydotcomorg/api): query, variables, map y el archivo."""
    nombre, datos, tipo = archivo
    raya = "liv" + uuid.uuid4().hex
    limpio = "".join(c for c in nombre if c.isprintable()).replace("\\", "_").replace('"', "%22") or "archivo"
    partes = []
    for campo, valor in (("query", consulta), ("variables", json.dumps({**variables, "file": None})), ("map", json.dumps({"0": ["variables.file"]}))):
        partes.append(f'--{raya}\r\nContent-Disposition: form-data; name="{campo}"\r\n\r\n{valor}\r\n'.encode("utf-8"))
    partes.append(f'--{raya}\r\nContent-Disposition: form-data; name="0"; filename="{limpio}"\r\nContent-Type: {tipo}\r\n\r\n'.encode("utf-8") + datos + b"\r\n")
    return b"".join(partes) + f"--{raya}--\r\n".encode("ascii"), "multipart/form-data; boundary=" + raya


def _no_salio(exc: BaseException) -> bool:
    """Si consta que la pregunta no llego a Monday: no hay red, o no se ha abierto la conexion. `urllib` envuelve igual un corte a
    medio mandar, asi que solo valen los que no dejan duda."""
    razon = getattr(exc, "reason", None)
    return isinstance(razon, (socket.gaierror, ConnectionRefusedError, ssl.SSLCertVerificationError)) or getattr(razon, "errno", 0) in (101, 113, 10051, 10065)


def _una(consulta: str, llave: str, espera: float, variables: dict, archivo=None) -> dict:
    if archivo is None:
        cuerpo, tipo = json.dumps({"query": consulta, "variables": variables}).encode("utf-8"), "application/json"
    else:
        cuerpo, tipo = _formulario(consulta, variables, archivo)
    pregunta = urllib.request.Request(PUERTA + ("/file" if archivo else ""), data=cuerpo, method="POST", headers={
        "Authorization": llave, "API-Version": "dev", "Content-Type": tipo, "Accept": "application/json", "User-Agent": "LIV"})
    http_ = 200
    try:
        with urllib.request.build_opener(_Quieto).open(pregunta, timeout=espera) as r:
            crudo = r.read(CABE + 1)
    except urllib.error.HTTPError as exc:
        http_ = exc.code
        try:
            crudo = exc.read(100_000)
        except OSError:
            crudo = b""
    except (OSError, http.client.HTTPException) as exc:
        if isinstance(getattr(exc, "reason", exc), TimeoutError):
            raise Fallo("Monday no ha contestado a tiempo.", "MONDAY_ESPERA", 504) from None
        if not consulta.startswith("query") and not _no_salio(exc):
            raise Fallo("Se ha cortado la conexión con Monday después de mandarlo.", "MONDAY_CORTE", 504) from None
        raise Fallo("No he podido llegar a Monday. Mira tu conexión a internet.", "MONDAY_RED", 502) from None
    try:
        dato = json.loads(crudo.decode("utf-8-sig") or "{}") if len(crudo) <= CABE else {}
    except ValueError:
        dato = {}
    dato = dato if isinstance(dato, dict) else {}
    trae = dato.get("data") if isinstance(dato.get("data"), dict) else {}
    codigo, dicho = _que_dice(dato)
    # Una lectura puede venir a medias: lo que trae sirve. Un cambio con un error no se da por hecho.
    if codigo or dicho or http_ != 200:
        if http_ == 200 and consulta.startswith("query") and any(x is not None for x in trae.values()):
            return trae
        raise _falla(codigo, dicho, http_)
    if not trae:
        raise Fallo("Monday ha contestado algo que no entiendo.", "MONDAY_RARO", 502)
    return trae


def pide(cual: str, llave: str, espera: float = ESPERA, archivo=None, **variables) -> dict:
    """Una de las consultas de arriba. Si su forma ya no vale se prueba la siguiente; por nada mas se repite."""
    formas = CONSULTAS[cual]
    for i, forma in enumerate(formas):
        try:
            return _una(forma, llave, espera, variables, archivo)
        except Fallo as fallo:
            if fallo.code != "MONDAY_NO_ENCAJA" or i == len(formas) - 1:
                raise
    raise AssertionError(cual)
