"""Un Revit de mentira con el conector de verdad leido linea a linea (DraftCodeLab/revit-mcp 4.0.3): sus dos bases SQLite, su vista
`v_staged_diff`, sus respuestas y sus rarezas. El modelo vivo va aparte de la copia: asi se ve si LIV se cree la copia o pregunta."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

PIE = 304.8                                       # Revit guarda las longitudes en pies; la persona las ve en milimetros
TIPO = "ELEM_TYPE_PARAM"
VISTA = """CREATE TEMP VIEW IF NOT EXISTS v_staged_diff AS SELECT s.change_id, s.status, s.error_code, s.error_message, s.target_unique_id, e.element_id, e.is_type, e.category,
 e.family_name, e.type_name, s.param_id, d.name AS param_name, d.storage_type, d.unit_symbol, p.value_text AS old_value_text, p.value_num AS old_value_num, p.value_element_id AS old_element_id,
 s.new_value_text, s.new_value_num, s.new_element_id, s.new_element_unique_id, s.value_mode, s.note FROM staging.staged_param_updates s
 LEFT JOIN main.elements e ON e.link_row_id = 0 AND e.unique_id = s.target_unique_id LEFT JOIN main.param_defs d ON d.param_id = s.param_id
 LEFT JOIN main.parameters p ON p.element_row_id = e.row_id AND p.param_id = s.param_id"""
COLAS = ("staged_param_updates", "staged_type_changes", "staged_deletes")


class Dato:
    def __init__(self, guarda, valor=None, simbolo="", fijo=False, veces=1.0, interno=None):
        self.guarda, self.valor, self.simbolo, self.fijo, self.veces, self.interno = guarda, valor, simbolo, fijo, veces, interno


class Cosa:
    def __init__(self, uid, categoria, familia, tipo, datos, es_tipo=False, de=None, cuelga=()):
        self.uid, self.categoria, self.familia, self.tipo, self.datos, self.es_tipo, self.de, self.cuelga = uid, categoria, familia, tipo, datos, es_tipo, de, cuelga


def modelo() -> dict[int, Cosa]:
    muro = lambda uid, nota, alto, **mas: Cosa(uid, "Muros", None, None, {      # noqa: E731
        "Comentarios": Dato("String", nota, interno="ALL_MODEL_INSTANCE_COMMENTS"), "Altura desconectada": Dato("Double", alto / PIE, "mm", veces=PIE),
        "Caudal": Dato("Double", 2.0, "L/s", veces=28.3168), "Estructural": Dato("Integer", 0), "Área": Dato("Double", 10.0, "m²", fijo=True, veces=0.0929)}, de=20, **mas)
    return {20: Cosa("t-20", "Muros", "Muro básico", "200 mm", {"Función": Dato("String", "Exterior")}, True), 21: Cosa("t-21", "Muros", "Muro básico", "300 mm", {"Función": Dato("String", "Exterior")}, True),
            101: muro("u-101", "", 3000), 102: muro("u-102", "viejo", 3000), 103: muro("u-103", "", 2800, cuelga=(104,)),
            104: Cosa("u-104", "Puertas", "Puerta", "900", {"Comentarios": Dato("String", "", interno="ALL_MODEL_INSTANCE_COMMENTS")})}


class Mal(Exception):
    pass


class Revit:
    TOPE = 32_768

    def __init__(self, raiz: Path):
        self.raiz, self.vivo, self.pid = Path(raiz), modelo(), 77
        self.clave, self.titulo, self.archivo = "proy-1", "Torre Norte.rvt", "C:\\Obras\\Torre Norte\\Torre Norte.rvt"
        self.serie, self.sesion = 0, "s1"
        self.pedidas, self.trabajos = [], {}
        self.entre = lambda herramienta, datos: None        # algo que pasa justo antes de atender esa llamada
        self.despues = lambda herramienta, datos: None      # o justo despues de hacerla, antes de contestar
        self.abierto, self.lento, self.cuadro, self.miente, self.ajenos, self.no_deja = True, {}, "", False, set(), set()

    # ───── como lo ve LIV ─────

    def llama(self, cual, herramienta, datos, *plazo):
        assert cual == "revit", cual
        self.pedidas.append((herramienta, json.loads(json.dumps(datos))))
        mal = False
        try:
            self.entre(herramienta, datos)
            if self.cuadro and self.trabajos and herramienta not in ("get_job_status", "query_sql", "manage_dialogs"):
                raise Mal(f"Revit UI did not become idle within 5s to start '{herramienta}'.")
            if not self.abierto and herramienta not in ("get_job_status", "query_sql", "launch_revit"):
                raise Mal("No active Revit instances found with the Revit MCP plugin loaded. Please start Revit and open a project.")
            sale = getattr(self, herramienta)(dict(datos))
            if isinstance(sale, tuple):
                sale, mal = sale
            self.despues(herramienta, datos)
        except Mal as exc:
            sale, mal = str(exc), True
        if herramienta in self.lento:
            self.trabajos["j1"], sale, mal = [self.lento[herramienta], sale, mal], {"status": "running", "jobId": "j1", "toolName": herramienta}, False
        return self._sale(sale, mal)

    def _sale(self, sale, mal=False):
        texto = sale if isinstance(sale, str) else json.dumps(sale, ensure_ascii=False)
        if len(texto) > self.TOPE:
            texto = json.dumps({"truncated": True, "originalChars": len(texto), "head": texto[:400]})
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=texto)], is_error=mal)

    def get_job_status(self, d):
        if d["jobId"] not in self.trabajos:
            raise Mal(f"Background job '{d['jobId']}' was not found. It may have expired or never existed.")
        t = self.trabajos[d["jobId"]]
        if t[0] > 0:
            t[0] -= 1
            return {"status": "modal_blocked", "jobId": "j1", "activeDialogs": [{"title": self.cuadro}]} if self.cuadro else {"status": "running", "jobId": "j1"}
        return t[1], t[2]

    # ───── el modelo ─────

    def _toca(self):
        self.serie += 1

    def ping(self, d):
        return {"status": "pong", "processId": self.pid, "activeDoc": self.titulo}

    def list_revit_instances(self, d):
        return [{"processId": self.pid, "activeDocumentKey": self.clave, "activeDocumentTitle": self.titulo, "activeDocumentPath": self.archivo, "isDocumentOpen": bool(self.clave)}]

    def manage_selection(self, d):
        return {"success": True, "elementIds": []}

    def manage_dialogs(self, d):
        return {"success": True}

    def launch_revit(self, d):
        self.abierto = True
        return {"success": True}

    def manage_documents(self, d):
        if d["action"] in self.no_deja:
            return {"success": False, "errorMessage": "The file could not be saved."}
        return {"success": True}

    def export_view_image(self, d):
        return {"success": True}

    def _ensena(self, x: Dato, unidad=None) -> dict:
        vale = x.valor
        if x.guarda == "Double" and unidad:
            vale = x.valor * x.veces
        dice = f"{x.valor * x.veces:.1f} {x.simbolo}".replace(".", ",") if x.guarda == "Double" else "" if x.valor is None else str(x.valor)
        return {"name": "", "value": vale, "displayValue": dice, "storageType": x.guarda, "isReadOnly": x.fijo, "updated": False}

    def _busca(self, c: Cosa, spec: dict) -> tuple[str, Dato] | None:
        if spec.get("builtInName") == TIPO:
            return None if c.es_tipo else ("Tipo", Dato("ElementId", c.de))
        return next(((n, x) for n, x in c.datos.items() if spec.get("builtInName") and x.interno == spec["builtInName"] or n == spec.get("name")), None)

    def manage_parameters(self, d):
        out, tocados, primero = [], 0, ""
        for i in d["elementIds"]:
            c = self.vivo.get(i)
            if c is None:
                out.append({"elementId": i, "success": False, "errorMessage": f"Element with ID {i} not found.", "parameters": {}})
                continue
            fila = {"elementId": i, "success": True, "parameters": {}}
            for spec in d.get("parameters") or []:
                hay = self._busca(c, spec)
                if hay is None:
                    fila["parameters"][spec.get("name") or spec.get("builtInName")] = {"name": "x", "errorMessage": "Parameter not found on element."}
                    continue
                nombre, x = hay
                if d["action"] == "set":
                    if x.fijo:
                        fila.update(success=False, errorMessage=f"Parameter '{nombre}' is read-only.")
                        primero = primero or fila["errorMessage"]
                    elif not self.miente:
                        vale = spec["value"]
                        x.valor = vale / x.veces if x.guarda == "Double" and spec.get("unit") else int(vale) if x.guarda == "Integer" else vale
                        tocados += 1
                    else:
                        tocados += 1
                fila["parameters"][nombre] = {**self._ensena(x, spec.get("unit")), "name": nombre}
            out.append(fila)
        if d["action"] == "set":
            if not tocados:
                return {"success": False, "errorMessage": f"No parameters were updated across {len(out)} element(s). {primero}", "elements": out}
            self._toca()
        return {"success": True, "elements": out, "totalUpdated": tocados}

    def _borra(self, i) -> int:
        c = self.vivo.pop(i)
        return 1 + sum(self._borra(x) for x in c.cuelga if x in self.vivo)

    def transform_elements(self, d):
        if faltan := [i for i in d["elementIds"] if i not in self.vivo]:
            return {"success": False, "action": d["action"], "errorMessage": f"Element {faltan[0]} not found."}
        if d["action"] == "delete":
            for i in d["elementIds"]:
                self._borra(i)
        self._toca()
        return {"success": True, "action": d["action"], "affectedElementIds": d["elementIds"]}

    def create_elements(self, d):
        if not d.get(d["action"].replace("_i", "I")):
            return {"success": False, "errorMessage": f"Missing '{d['action']}' specification in request."}
        self.vivo[500] = Cosa("u-500", "Muros", None, None, {}, de=20)
        self._toca()
        return {"success": True, "createdElementIds": [500]}

    def execute_csharp(self, d):
        if "falla" in d["code"]:
            return {"success": False, "errorCode": "RUNTIME_ERROR", "errorMessage": "Object reference not set"}, True
        self._toca()
        return {"success": True, "returnValue": 1}

    # ───── la copia y la cola ─────

    def _model(self) -> Path:
        return self.raiz / f"{self.clave}.model.db"

    def _cola(self, clave="") -> Path:
        return self.raiz / f"{clave or self.clave}.staging.db"

    def _ids(self) -> dict[str, int]:
        return {n: -1000 - k for k, n in enumerate(dict.fromkeys(n for c in sorted(modelo().values(), key=lambda c: c.es_tipo) for n in c.datos))}

    def sync_db(self, d):
        dentro = {i: c for i, c in self.vivo.items() if not d.get("categories") or c.categoria in d["categories"]}
        con, habia = sqlite3.connect(self._model()), {}
        con.executescript("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT); CREATE TABLE IF NOT EXISTS elements (row_id INTEGER PRIMARY KEY, link_row_id INTEGER, unique_id TEXT,"
                          " element_id INTEGER, is_type INTEGER, category TEXT, family_name TEXT, type_name TEXT); CREATE TABLE IF NOT EXISTS param_defs (param_id INTEGER, name TEXT, guid TEXT,"
                          " built_in_param TEXT, storage_type TEXT, unit_symbol TEXT); CREATE TABLE IF NOT EXISTS parameters (element_row_id INTEGER, param_id INTEGER, value_text TEXT, value_num REAL,"
                          " value_element_id INTEGER, is_readonly INTEGER); CREATE TABLE IF NOT EXISTS lookup_elements (unique_id TEXT, element_id INTEGER, kind TEXT, name TEXT);")
        habia = dict(con.execute("SELECT element_id, 1 FROM elements"))
        meta = dict(con.execute("SELECT key, value FROM meta"))
        modo = "full" if meta.get("plugin_session_id") != self.sesion else "up_to_date" if meta.get("plugin_change_seq") == str(self.serie) else "delta"
        for t in ("elements", "param_defs", "parameters"):
            con.execute(f"DELETE FROM {t}")
        ids = self._ids()
        for n, pid in ids.items():
            x = next(c.datos[n] for c in modelo().values() if n in c.datos)
            con.execute("INSERT INTO param_defs VALUES (?, ?, NULL, ?, ?, ?)", (pid, n, x.interno, x.guarda, x.simbolo or None))
        for i, c in dentro.items():
            t = c if c.es_tipo else self.vivo.get(c.de) or c
            con.execute("INSERT INTO elements VALUES (?, 0, ?, ?, ?, ?, ?, ?)", (i, c.uid, i, int(c.es_tipo), c.categoria, t.familia, t.tipo))
            for n, x in c.datos.items() if d.get("includeParams") is not False else ():
                num = x.valor * x.veces if x.guarda == "Double" and x.valor is not None else x.valor if x.guarda == "Integer" else None
                con.execute("INSERT INTO parameters VALUES (?, ?, ?, ?, NULL, ?)", (i, ids[n], x.valor if x.guarda == "String" else None, num, int(x.fijo)))
        alcance = {"categories": d.get("categories"), "activeViewOnly": False, "includeParams": d.get("includeParams") is not False, "paramNames": None}
        for k, v in {"doc_key": self.clave, "doc_title": self.titulo, "scope_json": json.dumps(alcance), "plugin_session_id": self.sesion, "plugin_change_seq": str(self.serie)}.items():
            con.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (k, v))
        con.commit()
        con.close()
        self.ultimo = self.clave
        return {"success": True, "docKey": self.clave, "docTitle": self.titulo, "docPath": self.archivo, "syncMode": modo, "deltaDeletedElements": len(set(habia) - set(self.vivo)) if modo == "delta" else 0}

    def _abre(self, clave) -> sqlite3.Connection:
        clave = clave or getattr(self, "ultimo", "")
        ruta = self.raiz / f"{clave}.model.db"
        if not clave or not ruta.is_file():
            raise Mal(json.dumps({"success": False, "errorCode": "DB_NOT_FOUND", "errorMessage": f"Model database for docKey '{clave}' does not exist. Call sync_db first."}))
        con = sqlite3.connect(ruta)
        if self._cola(clave).is_file():
            con.execute("ATTACH DATABASE ? AS staging", (str(self._cola(clave)),))
            con.execute(VISTA)
        return con

    def query_sql(self, d):
        con = self._abre(d.get("docKey"))
        try:
            cur = con.execute(d["sql"])
            filas, tope = cur.fetchall(), min(1000, d.get("limit") or 200)
            return {"success": True, "columns": [c[0] for c in cur.description], "rows": filas[:tope], "rowCount": min(len(filas), tope), "truncated": len(filas) > tope}
        except sqlite3.Error as exc:
            return {"success": False, "errorCode": "SQL_ERROR", "errorMessage": str(exc)}, True
        finally:
            con.close()

    def _staging(self, clave="") -> sqlite3.Connection:
        con = sqlite3.connect(self._cola(clave))
        con.executescript("CREATE TABLE IF NOT EXISTS staged_param_updates (change_id INTEGER PRIMARY KEY AUTOINCREMENT, target_unique_id TEXT NOT NULL, param_id INTEGER NOT NULL, new_value_text TEXT,"
                          " new_value_num REAL, new_element_id INTEGER, new_element_unique_id TEXT, value_mode TEXT NOT NULL DEFAULT 'auto', note TEXT, status TEXT NOT NULL DEFAULT 'pending', error_code TEXT,"
                          " error_message TEXT); CREATE TABLE IF NOT EXISTS staged_type_changes (change_id INTEGER PRIMARY KEY AUTOINCREMENT, target_unique_id TEXT NOT NULL, new_type_unique_id TEXT NOT NULL,"
                          " status TEXT NOT NULL DEFAULT 'pending', error_code TEXT, error_message TEXT); CREATE TABLE IF NOT EXISTS staged_deletes (change_id INTEGER PRIMARY KEY AUTOINCREMENT,"
                          " target_unique_id TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', error_code TEXT, error_message TEXT);")
        return con

    def stage_sql(self, d):
        self._abre(d.get("docKey")).close()
        con = self._staging(d.get("docKey") or self.ultimo)
        try:
            con.executescript(d["sql"])
            con.commit()
            return {"success": True, "affectedRows": con.total_changes}
        except sqlite3.Error as exc:
            return {"success": False, "errorCode": "SQL_ERROR", "errorMessage": str(exc)}, True
        finally:
            con.close()

    def apply_changes(self, d):
        clave = d.get("docKey") or self.ultimo
        if clave != self.clave:
            return {"success": False, "status": "error", "errorCode": "DOC_KEY_MISMATCH", "errorMessage": "does not match"}, True
        con, guardado = self._staging(clave), json.dumps({i: {n: x.valor for n, x in c.datos.items()} | {"·": c.de} for i, c in self.vivo.items()})
        por_uid, ids, copia = {c.uid: i for i, c in self.vivo.items()}, {v: k for k, v in self._ids().items()}, dict(self.vivo)
        borra = [u for u, in con.execute("SELECT target_unique_id FROM staged_deletes WHERE status = 'pending'")]
        cuenta, errores = {"applied": 0, "skippedReadonly": 0, "skippedUnchanged": 0, "failed": 0}, []

        def mal(codigo, uid, dice=""):
            cuenta["failed"] += 1
            errores.append({"errorCode": codigo, "count": 1, "samples": [{"targetUniqueId": uid, "errorMessage": dice}]})
        for uid, nuevo in con.execute("SELECT target_unique_id, new_type_unique_id FROM staged_type_changes WHERE status = 'pending' ORDER BY change_id").fetchall():
            if uid not in borra:
                if not self.miente:
                    self.vivo[por_uid[uid]].de = por_uid[nuevo]
                cuenta["applied"] += 1
        for uid, pid, texto, num, modo in con.execute("SELECT target_unique_id, param_id, new_value_text, new_value_num, value_mode FROM staged_param_updates WHERE status = 'pending' ORDER BY change_id").fetchall():
            if uid in borra:
                continue
            c = self.vivo.get(por_uid.get(uid))
            x = c and c.datos.get(ids[pid])
            if c is None:
                mal("not_found", uid)
            elif uid in self.ajenos:
                mal("checked_out", uid, "Element is checked out by another user.")
            elif x is None:
                mal("is_type_param_use_type_id" if c.de and ids[pid] in self.vivo[c.de].datos else "param_not_found", uid)
            elif x.fijo:
                cuenta["skippedReadonly"] += 1
            else:
                nuevo = {"String": "", "Integer": 0, "Double": 0.0}[x.guarda] if modo == "clear" else texto if x.guarda == "String" else round(num) if x.guarda == "Integer" else \
                    (num if num is not None else float(texto.split()[0].replace(",", "."))) / x.veces
                if nuevo == x.valor:
                    cuenta["skippedUnchanged"] += 1
                else:
                    if not self.miente:
                        x.valor = nuevo
                    cuenta["applied"] += 1
        for uid in borra:
            if uid not in por_uid:
                mal("not_found", uid)
            elif not self.miente:
                self._borra(por_uid[uid])
                cuenta["applied"] += 1
        fuera = bool(cuenta["failed"]) and d.get("errorPolicy") == "atomic"
        if fuera or d.get("dryRun"):
            self.vivo = copia
            for i, datos in json.loads(guardado).items():
                self.vivo[int(i)].de = datos.pop("·")
                for n, v in datos.items():
                    self.vivo[int(i)].datos[n].valor = v
        else:
            for t in COLAS:
                con.execute(f"DELETE FROM {t} WHERE status = 'pending'")
        self._toca()                              # tambien al ensayar: Revit cuenta lo que hace y lo que deshace
        con.commit()
        con.close()
        out = {"success": not fuera, "status": "rolled_back" if fuera else "partial" if cuenta["failed"] else "ok", "docKey": clave, "dryRun": bool(d.get("dryRun")), "summary": cuenta}
        if errores:
            out["errors"] = errores
        return out, fuera
