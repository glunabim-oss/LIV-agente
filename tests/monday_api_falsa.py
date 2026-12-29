"""La API de Monday de mentira, para lo de los agentes. Contesta por el nombre de cada consulta de `monday_api.CONSULTAS`,
con la forma del esquema oficial (github.com/mondaycom/mcp, schema.dev.graphql).

    with abierta() as api:      # api.url, api.pedido, api.agentes...
"""
import copy
import email
import email.policy
import json
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LLAVE_DE_LIV = "llave-del-agente-" + "z" * 40


def hace(minutos):
    return datetime.fromtimestamp(time.time() - minutos * 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def agente(ident, usuario, nombre, estado="ACTIVE", **mas):
    return {"id": ident, "kind": "PERSONAL", "state": estado, "inactive_reason": None, "agent_user_id": usuario, "goal": None, "plan": None, "identity": None,
            "is_running": False, "profile": {"name": nombre, "role": None, "role_description": None}, **mas}


COLORES = {"Pendiente": "#fdab3d", "Pagado": "#00c875", "Facturado": "#579bfc", "En curso": "#fdab3d", "Listo": "#00c875", "Detenido": "#df2f4a"}


def un_tablero(nombre, columnas, grupos, filas):
    """`columnas`: (id, titulo, tipo, estados). `filas`: (id, nombre, grupo, {columna: texto})."""
    return {"name": nombre, "columns": [{"id": "name", "title": "Name", "type": "name", "archived": False, "settings": {}}] + [
                {"id": i, "title": t, "type": tipo, "archived": False, "settings": {"labels": [{"label": e, "is_done": e in ("Pagado", "Listo")} for e in es]} if es else {}}
                for i, t, tipo, *resto in columnas for es in [resto[0] if resto else ()]],
            "groups": [{"id": g, "title": t, "color": c, "archived": False} for g, t, c in grupos],
            "items": [{"id": i, "name": n, "group": g, "celdas": dict(c)} for i, n, g, c in filas]}


COBROS = un_tablero("Obras en curso",
    [("estado", "Estado", "status", ("En curso", "Listo", "Detenido")), ("pago", "Pago", "status", ("Pendiente", "Facturado", "Pagado")), ("resp", "Responsable", "people"),
     ("entrega", "Entrega", "date"), ("monto", "Monto", "numbers"), ("comp", "Comprobantes", "file"), ("nota", "Notas", "text"), ("rel", "Cliente", "board_relation"), ("ok", "Aprobado", "checkbox")],
    [("g1", "Este mes", "#579bfc"), ("g2", "Próximos", "#a25ddc"), ("g3", "Terminados", "#00c875")],
    [("10001", "Hospital de Talca", "g1", {"estado": "En curso", "pago": "Facturado", "resp": "Ana Ruiz", "entrega": "2027-01-15", "monto": "4500000", "rel": "Salud Sur"}),
     ("10002", "Nave Hidrotec", "g1", {"estado": "Detenido", "pago": "Pendiente", "resp": "Luis Ortega", "entrega": "2027-01-08", "monto": "1800000", "rel": "Hidrotec", "comp": ["orden.pdf"]}),
     ("10003", "Torre Norte", "g2", {"estado": "En curso", "pago": "Pendiente", "monto": "9200000", "nota": "Falta la memoria"}),
     ("10004", "Torre Norte, etapa 2", "g2", {"pago": "Pendiente"}), ("10005", "Clínica Sur", "g3", {"estado": "Listo", "pago": "Pagado", "ok": True, "comp": ["pago-1.png", "pago-2.png"]})])
COMPRAS = un_tablero("Compras", [("estado", "Estado", "status", ("En curso", "Listo"))], [("g1", "Pedidos", "#579bfc")], [("20001", "Rejillas de impulsión", "g1", {"estado": "En curso"})])


class Api:
    def __init__(self):
        self.enteros, self.subido, self.de_una = {"101": copy.deepcopy(COBROS), "102": copy.deepcopy(COMPRAS)}, [], 500
        self.pedido, self.falla, self.vieja, self.sin_identity = [], {}, False, False
        self.agentes = {
            "500": agente("500", "90", "Agente de compras", identity="Pide tres cotizaciones por compra.\nAvisa a Carmen.", goal="Que ninguna compra se retrase",
                          profile={"name": "Agente de compras", "role": "Comprador", "role_description": "Pide y compara cotizaciones"}),
            "501": agente("501", "91", "Vigía de plazos", "INACTIVE", inactive_reason="DEACTIVATED_BY_USER", plan="1. Mira las fechas."),
        }
        self.trabajos = {"500": [{"job_id": "j1", "name": "Cotizar", "instructions": "Escribe a tres proveedores.", "enabled": True, "is_default": False,
                                  "triggers": [{"enabled": True, "name": "Cambia el estado", "summary": "Estado del pedido = Cotizando"}]}]}
        self.corridas = {"500": [
            {"run_id": "r1", "status": "COMPLETED", "source": "AUTOMATION", "title": "Cotizar bomba de agua", "short_summary": "", "outcome_status": "success", "outcome_reason": None,
             "started_at": hace(200), "total_cost": 12.4},
            {"run_id": "r2", "status": "FAILED", "source": "SCHEDULE", "title": "Repaso diario", "short_summary": "", "outcome_status": "failure", "outcome_reason": "Sin acceso a Compras",
             "started_at": hace(60), "total_cost": 3}]}
        self.accesos = {"500": {"102": "READ_WRITE"}}
        self.yo = {LLAVE_DE_LIV: {"id": "77", "name": "LIV", "email": "agent-900@agent.monday.com", "kind": "external_agent_detached_member"}}
        self.dueno, self.tareas, self.dichos, self.puesto = "", {}, {}, []
        self.lento, self.n = 0.0, 5000
        # Para los cortes: {"Estado": "antes"} no llega a hacerlo; {"Estado": "despues"} lo hace y no contesta. `sordo`: tampoco deja leer.
        self.corta, self.sordo, self.borradas, self.tras = {}, False, {}, {}

    # ───── lo que contesta cada consulta ─────
    def Agentes(self, q, v, quien):
        return {"custom_agents": list(self.agentes.values())}

    def AgentesDe(self, q, v, quien):
        return {"custom_agents": [a for a in self.agentes.values() if a["agent_user_id"] in v["u"]]}

    def UnAgente(self, q, v, quien):
        return {"custom_agents": [a for a in self.agentes.values() if a["id"] in v["a"]]}

    def Trabajos(self, q, v, quien):
        return {"agent_jobs": self.trabajos.get(v["a"], [])}

    def Corridas(self, q, v, quien):
        return {"agent_runs": self.corridas.get(v["a"], [])}

    def Accesos(self, q, v, quien):
        return {"agent_knowledge": {"resources": [{"resource_id": t, "scope_type": "BOARD", "permission_type": p} for t, p in self.accesos.get(v["a"], {}).items()]}}

    def Lanza(self, q, v, quien):
        return {"run_agent": {"trigger_uuid": "u-1"}}

    def Activa(self, q, v, quien):
        self.agentes[v["a"]]["state"] = "ACTIVE"
        return {"activate_agent": {"success": True}}

    def Pausa(self, q, v, quien):
        self.agentes[v["a"]]["state"] = "INACTIVE"
        return {"deactivate_agent": {"success": True}}

    def Corrige(self, q, v, quien):
        self.agentes[v["a"]].update(v["d"])
        return {"update_agent": {"id": v["a"]}}

    def Trabajo(self, q, v, quien):
        next(j for j in self.trabajos[v["a"]] if j["job_id"] == v["j"])["instructions"] = v["t"]
        return {"upsert_job_on_agent": {"success": True}}

    def Enciende(self, q, v, quien):
        next(j for j in self.trabajos[v["a"]] if j["job_id"] == v["j"])["enabled"] = v["si"]
        return {"upsert_job_on_agent": {"success": True}}

    def Entra(self, q, v, quien):
        self.agentes["900"] = agente("900", "77", v["n"], "INACTIVE", kind="EXTERNAL")
        return {"connect_external_agent_sync": {"agent_id": "900", "api_token": LLAVE_DE_LIV}}

    def Sale(self, q, v, quien):
        if v["a"] not in self.agentes:
            raise LookupError("Agent not found")
        del self.agentes[v["a"]]
        return {"disconnect_external_agent": {"success": True}}

    def Da(self, q, v, quien):
        self.accesos.setdefault(v["a"], {})[v["t"]] = "READ_WRITE"
        return {"add_agent_resource_access": {"success": True, "downgraded": v["t"] == "201"}}

    def Retira(self, q, v, quien):
        self.accesos.get(v["a"], {}).pop(v["t"], None)
        return {"remove_agent_resource_access": {"success": True}}

    def Yo(self, q, v, quien):
        return {"me": self.yo.get(quien) or {"id": "11", "name": "Ana Ruiz", "email": "ana@ejemplo.com", "kind": "member"}}

    def Encargos(self, q, v, quien):
        return {"boards": [{"id": t, "name": {"101": "Obras en curso", "102": "Compras"}.get(t, "Otro"), "items_page": {"items": self.tareas.get(t, [])}, "updates": self.dichos.get(t, [])}
                           for t in v["t"]]}

    def LaTarea(self, q, v, quien):
        for t, suyas in self.tareas.items():
            for x in suyas:
                if x["id"] in v["i"]:
                    return {"items": [{"id": x["id"], "name": x["name"], "url": x["url"], "board": {"id": t, "name": "Obras en curso"},
                                       "column_values": [{"id": "estado", "text": "En curso", "column": {"title": "Estado"}}, {"id": "resp", "text": "", "column": {"title": "Responsable"}}],
                                       "updates": [{"text_body": d["text_body"], "created_at": d["created_at"], "creator": d["creator"], "replies": []} for d in self.dichos.get(t, [])]}]}
        return {"items": []}

    def _pon(self, que, v, quien):
        self.puesto.append((que, quien == LLAVE_DE_LIV, v))
        return {"create_update" if que != "estado" else "change_multiple_column_values": {"id": "1"}}

    def Comenta(self, q, v, quien):
        self.n += 1
        self.escrito().setdefault(v["i"], []).insert(0, {"id": str(self.n), "text_body": re.sub("<[^>]*>", "", v["b"].replace("<br>", "\n")).replace("&lt;", "<").replace("&gt;", ">"), "assets": [], "replies": []})
        self._pon("comenta", v, quien)
        return {"create_update": {"id": str(self.n)}}

    def escrito(self):
        self.__dict__.setdefault("_escrito", {})
        return self._escrito

    def Contesta(self, q, v, quien):
        self._pon("contesta", v, quien)
        self.n += 1
        for d in (d for suyos in self.dichos.values() for d in suyos if d["id"] == v["p"]):
            d["replies"].append({"id": str(self.n), "body": v["b"], "text_body": v["b"].replace("<br>", "\n"), "created_at": hace(0), "creator_id": "77" if quien == LLAVE_DE_LIV else "11", "creator": {"name": "LIV"}, "assets": []})
        return {"create_update": {"id": str(self.n)}}

    def Hilos(self, q, v, quien):
        assert "limit" in q
        return {"updates": [d for suyos in self.dichos.values() for d in suyos if d["id"] in v["u"]]}

    def responde(self, padre, texto, quien=("11", "Ana Ruiz"), minutos=-1, archivos=()):
        """Alguien contesta en una conversacion."""
        self.n += 1
        d = next(d for suyos in self.dichos.values() for d in suyos if d["id"] == padre)
        d["replies"].append({"id": str(self.n), "body": f"<p>{texto}</p>", "text_body": texto, "created_at": hace(minutos), "creator_id": quien[0], "creator": {"name": quien[1]}, "assets": list(archivos)})
        return str(self.n)

    def Estado(self, q, v, quien):
        for x in self.enteros.get(v["t"], {}).get("items", []):
            if x["id"] == v["i"]:
                for c, valor in json.loads(v["v"]).items():
                    if isinstance(valor, dict) and "personsAndTeams" in valor:
                        valor = {"text": {11: "Ana Ruiz", 12: "Luis Ortega"}.get(valor["personsAndTeams"][0]["id"], "Alguien")} if valor["personsAndTeams"] else None
                    tipo = next((k["type"] for k in self.enteros[v["t"]]["columns"] if k["id"] == c), "")
                    x["celdas"][c] = bool(valor) if tipo == "checkbox" else (valor.get("label") or valor.get("date") or valor.get("text")) if isinstance(valor, dict) else valor
        return self._pon("estado", v, quien)

    # ───── un tablero entero, y subir archivos ─────
    def _item(self, t, x):
        b, lisa = self.enteros[t], self.vieja
        celdas = []
        for c in b["columns"][1:]:
            valor = x["celdas"].get(c["id"])
            una = {"id": c["id"], "type": c["type"], "text": valor if isinstance(valor, str) else ""}
            if c["type"] == "status" and valor and not lisa:
                una["label_style"] = {"color": COLORES[valor]}
            if c["type"] == "board_relation":
                una.update(text=None, display_value=valor or "")
            if c["type"] == "file":
                una["files"] = [{"__typename": "FileAssetValue", "name": n} for n in valor or []]
            if c["type"] == "checkbox":
                una["checked"] = bool(valor)
            celdas.append(una)
        return {"id": x["id"], "name": x["name"], "url": f"https://estudio.monday.com/boards/{t}/pulses/{x['id']}", "group": {"id": x["group"]}, "column_values": celdas, "board": {"id": t}}

    def Tablero(self, q, v, quien):
        if len(v["t"]) > 1:
            return {"boards": [b for t in v["t"] for b in self.Tablero(q, {**v, "t": [t]}, quien)["boards"]]}
        t = v["t"][0]
        if t not in self.enteros:
            return {"boards": []}
        b = self.enteros[t]
        q = v.get("q") or {}
        buscas = [r["compare_value"][0].lower() for r in q.get("rules") or [{"compare_value": [""]}]]
        encaja = any if q.get("operator") == "or" else all
        hay, n = [x for x in b["items"] if encaja(d in x["name"].lower() for d in buscas)], min(v["n"], self.de_una)
        return {"boards": [{"id": t, "name": b["name"], "columns": b["columns"], "groups": b["groups"],
                            "items_page": {"cursor": f"{t}|{n}" if len(hay) > n else None, "items": [self._item(t, x) for x in hay[:n]]}}]}

    def Esqueleto(self, q, v, quien):
        return {"boards": [{"id": t, "name": b["name"], "state": "active", **({"access_level": b.get("acceso", "edit")} if "access_level" in q else {}), "items_count": len(b["items"]),
                            "columns": b["columns"], "groups": b["groups"]} for t in v["t"][:v["n"]] if (b := self.enteros.get(t))]}

    def Subelementos(self, q, v, quien):
        return {"boards": [{"id": t, "items_page": {"items": [{"id": x["id"], "subitems": [{"id": f"{x['id']}{n}"} for n in range(x.get("subs", 0))] or None}
                                                              for x in self.enteros[t]["items"][:v["n"]]]}} for t in v["t"]]}

    def SigueTablero(self, q, v, quien):
        t, desde = v["c"].split("|")
        return {"next_items_page": {"cursor": None, "items": [self._item(t, x) for x in self.enteros[t]["items"][int(desde):]]}}

    def Ficha(self, q, v, quien):
        """Una tarea con lo suyo. `cuelga[tarea]`: (subtareas, actualizaciones)."""
        out = []
        for i in self.Filas(q, v, quien)["items"]:
            subs, dichos = getattr(self, "cuelga", {}).get(i["id"], ([], []))
            ya = [{"id": "9", "text_body": p[2]["b"].replace("<br>", "\n"), "created_at": hace(0), "creator": {"name": "Ana Ruiz"}} for p in self.puesto if p[0] == "comenta" and p[2]["i"] == i["id"]]
            out.append({**i, "subitems": subs or None, "updates": (ya + dichos)[:v["n"]]})
        return {"items": out}

    def Filas(self, q, v, quien):
        return {"items": [self._item(t, x) for t, b in self.enteros.items() for x in b["items"] if x["id"] in v["i"]]}

    def Sube(self, q, v, quien):
        self.subido.append(("columna", v["i"], v["c"], *v["file"]))
        x = next(x for b in self.enteros.values() for x in b["items"] if x["id"] == v["i"])
        x["celdas"][v["c"]] = [*(x["celdas"].get(v["c"]) or []), v["file"][0]]
        return {"add_file_to_column": {"id": "700"}}

    def SubeAComentario(self, q, v, quien):
        self.subido.append(("comentario", v["i"], "", *v["file"]))
        for u in (u for suyos in self.escrito().values() for u in suyos if u["id"] == v["i"]):
            u["assets"].append({"name": v["file"][0]})
        return {"add_file_to_update": {"id": "701"}}

    # ───── lo que se lee para comprobar, y el tablero de prueba ─────
    def Mira(self, q, v, quien):
        out = []
        for t, b in self.enteros.items():
            for x in b["items"]:
                if x["id"] not in v["i"]:
                    continue
                item = self._item(t, x)
                for c in item["column_values"]:
                    valor = x["celdas"].get(c["id"])
                    c["value"] = json.dumps(valor, ensure_ascii=False) if valor else None
                    if c["type"] == "people":
                        c["persons_and_teams"] = [{"id": i, "kind": "person"} for i, n in (("11", "Ana Ruiz"), ("12", "Luis Ortega"), ("90", "Agente de compras")) if n == valor]
                    if c["type"] == "date":
                        c["date"] = valor or ""
                    if c["type"] == "dropdown":
                        c["values"] = [{"id": "1", "label": y} for y in (valor or "").split(", ") if y]
                out.append({**item, "state": "active"})
        return {"items": out + [{"id": i, "name": n, "state": "deleted", "board": {"id": "101"}, "group": None, "column_values": []} for i, n in self.borradas.items() if i in v["i"]]}

    def PorNombre(self, q, v, quien):
        busca = v["q"]["rules"][0]["compare_value"][0].lower()
        return {"boards": [{"items_page": {"items": [{"id": x["id"], "name": x["name"]} for x in self.enteros[v["t"][0]]["items"] if busca in x["name"].lower()]}}]}

    def Hijos(self, q, v, quien):
        return {"items": [{"id": v["i"][0], "subitems": getattr(self, "hijos", {}).get(v["i"][0], [])}]}

    def Dichos(self, q, v, quien):
        i = v["i"][0]
        de_otros = [{"id": d["id"], "text_body": d["text_body"], "assets": [], "replies": d["replies"]} for suyos in self.dichos.values() for d in suyos if d["item_id"] == i]
        return {"items": [{"id": i, "updates": self.escrito().get(i, []) + de_otros}]}

    def TableroNuevo(self, q, v, quien):
        self.enteros["777"] = {**un_tablero(v["n"], [], [("topics", "Group Title", "#579bfc")], []), "suyo": True}
        return {"create_board": {"id": "777", "url": "https://estudio.monday.com/boards/777"}}

    def ColumnaNueva(self, q, v, quien):
        d = v.get("d") or {}
        ident = f"{v['c']}_{len(self.enteros[v['t']]['columns'])}"
        ajustes = {"labels": [{"label": x["label"], "is_done": False} for x in d["labels"]]} if isinstance(d, dict) and d.get("labels") else {"labels": [{"label": x, "is_done": x == "Listo"} for x in ("En curso", "Listo", "Detenido")]} if v["c"] == "status" else {}
        self.enteros[v["t"]]["columns"].append({"id": ident, "title": v["n"], "type": v["c"], "archived": False, "settings": ajustes})
        return {"create_column": {"id": ident}}

    def GrupoNuevo(self, q, v, quien):
        self.enteros[v["t"]]["groups"].append({"id": "grupo_2", "title": v["n"], "color": "#a25ddc", "archived": False})
        return {"create_group": {"id": "grupo_2"}}

    def QueTablero(self, q, v, quien):
        return {"boards": [{"id": t, "name": b["name"], "state": "active", "url": f"https://estudio.monday.com/boards/{t}", "columns": b["columns"], "groups": b["groups"]}
                           for t in v["t"] if (b := self.enteros.get(t))]}

    # ───── ayudas para las pruebas ─────
    def asigna(self, tablero, ident, nombre, a="77"):
        self.tareas.setdefault(tablero, []).insert(0, {"id": ident, "name": nombre, "url": f"https://estudio.monday.com/boards/{tablero}/pulses/{ident}",
                                                       "column_values": [{"id": "resp", "persons_and_teams": [{"id": a, "kind": "person"}] if a else []}]})

    def dice(self, tablero, ident, tarea, texto, quien=("13", "Carmen"), a="77", minutos=0):
        self.dichos.setdefault(tablero, []).insert(0, {
            "id": ident, "item_id": tarea, "body": f'<p><a class="user_mention_editor router" href="https://estudio.monday.com/users/{a}-x" data-mention-type="User" data-mention-id="{a}">@X</a> {texto}</p>',
            "text_body": texto, "created_at": hace(minutos), "creator_id": quien[0], "creator": {"name": quien[1]}, "item": {"name": "La tarea " + tarea, "url": "https://estudio.monday.com/x"}, "replies": []})

    def contesta(self, cabeceras, dato):
        nombre = re.match(r"\s*(?:query|mutation) (\w+)", dato["query"]).group(1)
        quien = cabeceras.get("Authorization")
        self.pedido.append((nombre, dato["variables"]))
        if self.lento:
            time.sleep(self.lento)
        if self.corta.get(nombre) == "antes" or self.sordo and dato["query"].lstrip().startswith("query"):
            return 0, None
        if quien not in (self.dueno, LLAVE_DE_LIV) or cabeceras.get("API-Version") != "dev":
            return 401, {"errors": [{"message": "Not Authenticated"}]}
        if self.vieja and ("agent_id: $a" in dato["query"] or "label_style" in dato["query"] or "access_level" in dato["query"]) or self.sin_identity and " identity" in dato["query"]:
            return 200, {"errors": [{"message": "Unknown argument or field for this version. Cannot query field.", "extensions": {"code": "GRAPHQL_VALIDATION_FAILED"}}]}
        if nombre in self.falla:
            http, codigo, dicho = self.falla[nombre]
            return http, {"data": {}, "errors": [{"message": dicho, "extensions": {"code": codigo}}]}
        try:
            dicho = {"data": getattr(self, nombre)(dato["query"], dato["variables"], quien)}
            if nombre in self.tras:                            # lo que hace una automatizacion, o alguien, justo despues
                self.tras[nombre]()
            return (0, None) if self.corta.get(nombre) == "despues" else (200, dicho)
        except LookupError as exc:
            return 200, {"data": None, "errors": [{"message": str(exc), "extensions": {"code": "NOT_FOUND"}}]}


@contextmanager
def abierta(dueno):
    api = Api()
    api.dueno = dueno

    class Puerta(BaseHTTPRequestHandler):
        def do_POST(self):                                    # noqa: N802
            crudo, tipo = self.rfile.read(int(self.headers["Content-Length"])), self.headers["Content-Type"]
            if self.path.endswith("/file"):                    # multipart, como lo manda la libreria oficial
                partes = {p.get_param("name", header="content-disposition"): p for p in
                          email.message_from_bytes(b"Content-Type: " + tipo.encode() + b"\r\n\r\n" + crudo, policy=email.policy.HTTP).iter_parts()}
                campos = {k: p.get_payload(decode=True) for k, p in partes.items()}
                variables = json.loads(campos["variables"])
                (cual, [donde]), = json.loads(campos["map"]).items()
                assert donde == "variables.file" and variables["file"] is None
                variables["file"] = (re.search(rb'name="0"; filename="([^"]*)"', crudo)[1].decode(), campos[cual], partes[cual].get_content_type())
                pregunta = {"query": campos["query"].decode(), "variables": variables}
            else:
                pregunta = json.loads(crudo)
            http, dato = api.contesta(self.headers, pregunta)
            if not http:                                       # se corta: ni una letra
                self.close_connection = True
                return self.connection.shutdown(2)
            cuerpo = json.dumps(dato).encode()
            self.send_response(http)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            try:
                self.wfile.write(cuerpo)
            except OSError:
                pass

        def log_message(self, *_a):
            pass
    puerta = ThreadingHTTPServer(("127.0.0.1", 0), Puerta)
    puerta.daemon_threads = True
    threading.Thread(target=puerta.serve_forever, daemon=True).start()
    api.url = f"http://127.0.0.1:{puerta.server_port}/v2"
    try:
        yield api
    finally:
        puerta.shutdown()
        puerta.server_close()
