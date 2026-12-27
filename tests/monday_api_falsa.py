"""La API de Monday de mentira, para lo de los agentes. Contesta por el nombre de cada consulta de `monday_api.CONSULTAS`,
con la forma del esquema oficial (github.com/mondaycom/mcp, schema.dev.graphql).

    with abierta() as api:      # api.url, api.pedido, api.agentes...
"""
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


class Api:
    def __init__(self):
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
        self.lento = 0.0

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
        return self._pon("comenta", v, quien)

    def Contesta(self, q, v, quien):
        return self._pon("contesta", v, quien)

    def Estado(self, q, v, quien):
        return self._pon("estado", v, quien)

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
        if quien not in (self.dueno, LLAVE_DE_LIV) or cabeceras.get("API-Version") != "dev":
            return 401, {"errors": [{"message": "Not Authenticated"}]}
        if self.vieja and "agent_id: $a" in dato["query"] or self.sin_identity and " identity" in dato["query"]:
            return 200, {"errors": [{"message": "Unknown argument or field for this version. Cannot query field.", "extensions": {"code": "GRAPHQL_VALIDATION_FAILED"}}]}
        if nombre in self.falla:
            http, codigo, dicho = self.falla[nombre]
            return http, {"data": {}, "errors": [{"message": dicho, "extensions": {"code": codigo}}]}
        try:
            return 200, {"data": getattr(self, nombre)(dato["query"], dato["variables"], quien)}
        except LookupError as exc:
            return 200, {"data": None, "errors": [{"message": str(exc), "extensions": {"code": "NOT_FOUND"}}]}


@contextmanager
def abierta(dueno):
    api = Api()
    api.dueno = dueno

    class Puerta(BaseHTTPRequestHandler):
        def do_POST(self):                                    # noqa: N802
            http, dato = api.contesta(self.headers, json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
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
