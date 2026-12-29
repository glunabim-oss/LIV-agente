"""Los cambios en un modelo de Revit: que se aprueba, como se manda y como se comprueba despues.

Los cambios preparados viven en una cola que guarda el conector en su archivo, y que sigue ahi al cerrar LIV. Por eso no se
ensena lo que LIV cree haber preparado, sino lo que hay en la cola: entero, en palabras y ensayado antes. Se aplica entero o no se
aplica, solo si la cola y el modelo siguen como se aprobaron, una sola vez, y despues se le pregunta al modelo dato a dato. El
«hecho» del conector no basta: en su copia escribe el mismo lo que dice haber hecho.
"""
from __future__ import annotations

import collections
import dataclasses
import hashlib
import json

from . import almacen, control_cad, evidencia_revit as ev, hilo, historial, operaciones as op, orden_revit, programas, revit, sitios
from .camino import lleva
from .errores import Fallo
from .evidencia_revit import Visto
from .propuesta import Propuesta

COLA = "revit_cola"
TOPE = 1_000                                      # cambios de una vez: con mas, no hay quien los mire
PAGINA = 60
_PREPARA = {"chat": None}                         # que chat ha preparado lo que hay en la cola. None: esta LIV no ha preparado nada

_ELEMENTO = "e.element_id AS id, e.is_type AS es_tipo, e.category AS categoria, e.family_name AS familia, e.type_name AS tipo"
_CONSULTAS = {
    "tipo": f"SELECT t.change_id AS n, t.target_unique_id AS uid, {_ELEMENTO}, t.new_type_unique_id AS nuevo_uid, x.element_id AS elemento, x.family_name AS nueva_familia, "
            "x.type_name AS nuevo_tipo FROM staging.staged_type_changes t LEFT JOIN elements e ON e.link_row_id = 0 AND e.unique_id = t.target_unique_id "
            "LEFT JOIN elements x ON x.link_row_id = 0 AND x.unique_id = t.new_type_unique_id WHERE t.status = 'pending' AND t.change_id > {n} ORDER BY t.change_id",
    "dato": "SELECT v.change_id AS n, v.target_unique_id AS uid, v.element_id AS id, v.is_type AS es_tipo, v.category AS categoria, v.family_name AS familia, v.type_name AS tipo, "
            "v.param_id AS dato, v.param_name AS que, v.storage_type AS guarda, v.unit_symbol AS simbolo, v.old_value_num AS habia, v.new_value_text AS texto, v.new_value_num AS num, "
            "v.new_element_id AS elemento, v.new_element_unique_id AS nuevo_uid, v.value_mode AS modo, d.guid AS guid, d.built_in_param AS interno, x.element_id AS elemento_uid, "
            "COALESCE(x.type_name, l.name) AS nuevo_nombre, l.element_id AS elemento_otro FROM v_staged_diff v LEFT JOIN param_defs d ON d.param_id = v.param_id "
            "LEFT JOIN elements x ON x.link_row_id = 0 AND x.unique_id = v.new_element_unique_id LEFT JOIN lookup_elements l ON l.unique_id = v.new_element_unique_id "
            "WHERE v.status = 'pending' AND v.change_id > {n} ORDER BY v.change_id",
    "borra": f"SELECT t.change_id AS n, t.target_unique_id AS uid, {_ELEMENTO} FROM staging.staged_deletes t LEFT JOIN elements e ON e.link_row_id = 0 AND e.unique_id = t.target_unique_id "
             "WHERE t.status = 'pending' AND t.change_id > {n} ORDER BY t.change_id",
}


def _a_trozos(cosas: list, pide) -> list:
    """Pedir algo por partes. Si la respuesta no cabe, partes mas pequenas: una respuesta recortada no se da por buena."""
    out, i, cuantas = [], 0, PAGINA
    while i < len(cosas):
        try:
            out += pide(cosas[i:i + cuantas])
            i += cuantas
        except Fallo as fallo:
            if fallo.code != "REVIT_LARGO" or cuantas == 1:
                raise
            cuantas = max(1, cuantas // 4)
    return out


# ───── La cola: lo que hay preparado de verdad ─────

def lee_cola(modelo: str) -> list[dict]:
    """Todo lo que se aplicaria ahora mismo, en el orden en que lo aplica Revit."""
    out = []
    for clase, sql in _CONSULTAS.items():
        ultimo, cuantas = 0, PAGINA
        while True:
            try:
                hay = revit.filas(sql.replace("{n}", str(ultimo)), modelo, cuantas)
            except Fallo as fallo:
                if "no such table" in str(fallo).lower():
                    break                         # en este modelo aun no se ha preparado nada
                if fallo.code != "REVIT_LARGO" or cuantas == 1:
                    raise
                cuantas = max(1, cuantas // 4)
                continue
            out += [{"clase": clase, **f} for f in hay]
            if len(out) > TOPE:
                raise Fallo(f"Hay más de {TOPE} cambios preparados en Revit: son demasiados para que la persona los mire de una vez. No he tocado nada. "
                            "Vacía la cola y prepáralos por partes.", "REVIT_MUCHOS", 413)
            if len(hay) < cuantas:
                break
            ultimo = hay[-1]["n"]
    fuera = {f["uid"] for f in out if f["clase"] == "borra"}      # a lo que se va a borrar no se le cambia nada mas: el conector lo salta
    return [_viste(f) for f in out if f["clase"] == "borra" or f["uid"] not in fuera]


def _viste(f: dict) -> dict:
    """Una fila de la cola, con lo que hace falta para ensenarla, mandarla y comprobarla."""
    nombre = lambda *trozos: ": ".join(str(t) for t in trozos if t)      # noqa: E731
    f = {**f, "categoria": f.get("categoria") or "elementos", "quien": nombre(f.get("familia"), f.get("tipo")) or f.get("categoria") or "Elemento"}
    if f["clase"] == "tipo":
        return {**f, "que": "Tipo", "guarda": "ElementId", "pone": nombre(f.get("nueva_familia"), f.get("nuevo_tipo")) or "otro tipo", "spec": {"builtInName": "ELEM_TYPE_PARAM"}}
    if f["clase"] == "borra":
        return {**f, "que": "", "pone": "", "spec": {"builtInName": "ELEM_TYPE_PARAM"}}
    f["unidad"] = ev.UNIDADES.get(str(f.get("simbolo") or "").strip())
    f["elemento"] = next((f[k] for k in ("elemento_uid", "elemento_otro", "elemento") if f.get(k) is not None), None) if f.get("nuevo_uid") else f.get("elemento")
    f["spec"] = {k: v for k, v in (("guid", f.get("guid")), ("builtInName", f.get("interno")), ("name", f.get("que")), ("unit", f["unidad"])) if v}
    simbolo = " " + str(f["simbolo"]) if f.get("simbolo") else ""
    f["pone"] = "vacío" if f.get("modo") == "clear" else str(f["texto"]) if f.get("texto") is not None else ev.numero(f["num"]) + simbolo if f.get("num") is not None \
        else f.get("nuevo_nombre") or (f"el elemento {f['elemento']}" if f.get("elemento") is not None else "vacío")
    f["que"] = f.get("que") or f"dato {f.get('dato')}"
    return f


def _sello(que) -> str:
    return hashlib.sha256(json.dumps(que, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _huella(filas: list[dict]) -> str:
    """Que cambios son, sin sus numeros: los mismos cambios preparados otra vez son los mismos."""
    return _sello(sorted(json.dumps([f.get(k) for k in ("clase", "uid", "dato", "modo", "texto", "num", "elemento", "nuevo_uid")], ensure_ascii=False) for f in filas))


# ───── El modelo, preguntado a el ─────

def lee_vivo(filas: list[dict]) -> list[Visto]:
    """Como esta ahora cada dato en el modelo abierto, sin pasar por la copia del conector."""
    por, visto = collections.defaultdict(list), {}
    for f in filas:
        por[json.dumps(f["spec"], sort_keys=True)].append(f["id"])

    def pregunta(spec: str, ids: list) -> list:
        hay = revit.pide("manage_parameters", {"action": "get", "actionSummary": "LIV: leer el modelo", "elementIds": ids, "parameters": [json.loads(spec)]})
        suyos = {e.get("elementId"): e for e in hay.get("elements") or [] if isinstance(e, dict)}
        if set(ids) - set(suyos):
            raise Fallo("Revit no me ha contestado por todos los elementos.", "REVIT_A_MEDIAS", 502)
        return [(i, suyos[i]) for i in ids]
    for spec, ids in por.items():
        for i, e in _a_trozos(list(dict.fromkeys(ids)), lambda trozo, spec=spec: pregunta(spec, trozo)):
            if e.get("success") is False and not e.get("parameters"):
                if "not found" not in str(e.get("errorMessage")):
                    raise Fallo("Revit no me ha dejado leer un elemento.", "REVIT_A_MEDIAS", 502)
                visto[spec, i] = Visto(False)
                continue
            v = next(iter((e.get("parameters") or {}).values()), {})
            visto[spec, i] = Visto(True, not v.get("errorMessage") and bool(v), v.get("value"), str(v.get("displayValue") or ""), bool(v.get("isReadOnly")), str(v.get("storageType") or ""))
    return [visto[json.dumps(f["spec"], sort_keys=True), f["id"]] for f in filas]


# ───── Proponer la cola ─────

def _ordena(cual: str, datos: dict, ensayo: bool) -> dict:
    """La orden al conector. Entera o nada, y en ese modelo: no lo elige quien la pide."""
    titulo = programas.en_corto(datos.get("transactionName") or datos.get("actionSummary"), 80) or "LIV: cambios aprobados"
    return {"actionSummary": titulo, "transactionName": titulo, "errorPolicy": "atomic", "dryRun": ensayo, "docKey": cual}


def _aplica(cual: str, datos: dict, ensayo: bool) -> dict:
    dicho = revit.llama("apply_changes", _ordena(cual, datos, ensayo), revit.ESCRIBIR)
    hay = revit._json(dicho)
    if not isinstance(hay, dict) or "status" not in hay:
        raise Fallo("Revit ha contestado algo que no entiendo.", "REVIT_RARO", 502)
    if hay.get("success") is not True:
        raise Fallo(dicho, "MCP_FALLO", 502)
    return hay


_PORQUE = {"checked_out": "lo está editando otra persona del equipo", "is_type_param_use_type_id": "es un dato del tipo, no del elemento: hay que cambiarlo en el tipo",
           "param_not_found": "ese elemento no tiene ese dato", "not_found": "ese elemento ya no está en el modelo", "linked_element_readonly": "es de un vínculo, y ahí no se escribe",
           "type_mismatch": "el valor no es del tipo que pide ese dato", "set_failed": "Revit no acepta ese valor", "revit_error": "Revit da un error al hacerlo",
           "DOCUMENT_READONLY": "el modelo está abierto solo para leer", "NO_ACTIVE_DOCUMENT": "no hay ningún modelo abierto", "DOC_KEY_MISMATCH": "hay delante otro modelo"}


def _porque(hay: dict) -> list[str]:
    """Por que no ha entrado, con las palabras de Revit detras."""
    out = []
    for g in hay.get("errors") or []:
        if not isinstance(g, dict) or not g.get("errorCode"):
            continue
        muestra = next((s for s in g.get("samples") or [] if isinstance(s, dict)), {})
        dicho = programas.en_corto(muestra.get("errorMessage"), 200)
        out.append((_PORQUE.get(g["errorCode"]) or str(g["errorCode"])) + (f" ({dicho})" if dicho else ""))
    return out or [_PORQUE.get(str(hay.get("errorCode"))) or programas.en_corto(hay.get("errorMessage"), 300) or "sin decir por qué"]


def _ficha(fallo: Fallo) -> dict:
    hay = revit._json(str(fallo))
    return hay if isinstance(hay, dict) else {}


def _ensaya(cual: str, datos: dict) -> dict:
    """Hacerlo y deshacerlo dentro de Revit. Si no entraria entero, no se le pregunta a la persona por ello."""
    try:
        hay = _aplica(cual, datos, True)
    except Fallo as fallo:
        if not (hay := _ficha(fallo)):
            raise
    if hay.get("status") != "ok" or (hay.get("summary") or {}).get("failed"):
        porque = _porque(hay)
        fallo = Fallo("Lo he ensayado y Revit no lo aceptaría: " + "; ".join(porque) + ". No he cambiado nada. Corrige lo preparado con stage_sql, o quita esas filas, y vuelve a pedirlo.",
                      "REVIT_NO_ENTRA", 409)
        fallo.claro = f"Lo he ensayado y Revit no lo aceptaría: {porque[0].split(' (')[0]}. No he cambiado nada."
        raise fallo
    return hay


def _repasa(dibujo: dict, filas: list[dict]) -> list[Visto]:
    """Leer el modelo antes. Lo que no se puede ver no se puede ensenar, ni comprobar despues."""
    if perdidos := [f for f in filas if f.get("id") is None]:
        raise Fallo(f"{len(perdidos)} de los cambios preparados son sobre elementos que no están en la última lectura del modelo, y no puedo decirle a la persona qué son. "
                    "Haz sync_db con sus categorías y con sus parámetros, y vuelve a pedirlo. No he tocado nada.", "REVIT_SIN_VER", 409)
    vivo = lee_vivo(filas)
    if idos := [f for f, v in zip(filas, vivo) if not v.esta]:
        raise Fallo(f"Ya no {'está' if len(idos) == 1 else 'están'} en el modelo: " + "; ".join(ev.nombra(f) for f in idos[:6]) + ". No he tocado nada. Quítalos de lo preparado con stage_sql.",
                    "REVIT_CAMBIO", 409)
    return vivo


def _ya_esta(f: dict, v: Visto, escala: dict) -> bool:
    return f["clase"] != "borra" and not v.fijo and ev.mira(f, v, v, escala) == "bien"


def _propone_cola(datos: dict) -> dict:
    if datos.get("onlyEmpty"):
        raise Fallo("Con onlyEmpty no puedo decirle a la persona qué cambiaría. Prepara solo las filas que están vacías y pídelo sin él. No he tocado nada.", "REVIT_SOLO_VACIOS", 400)
    dibujo = revit.delante()
    if datos.get("docKey") and datos["docKey"] != dibujo["id"]:
        raise Fallo(f"Lo que quieres aplicar es de otro modelo, y en Revit está delante «{dibujo['titulo']}». No he tocado nada.", "REVIT_OTRO", 409)
    de_otro_chat()
    aclarado = control_cad.aclara(dibujo, _mira_como_quedo)
    filas = lee_cola(dibujo["id"]) if revit.al_dia(dibujo) else []
    if not filas:
        raise Fallo("No hay ningún cambio preparado en este modelo. Prepáralos antes con stage_sql.", "REVIT_NADA", 409)
    vivo = _repasa(dibujo, filas)
    escala = ev.escalas(filas, vivo)
    ya, fijos = sum(_ya_esta(f, v, escala) for f, v in zip(filas, vivo)), sum(v.fijo and f["clase"] == "dato" for f, v in zip(filas, vivo))
    if ya + fijos == len(filas):
        raise Fallo(("Lo preparado ya está así en el modelo" if not fijos else "Nada de lo preparado se puede cambiar: son datos de solo lectura, o ya están así") + ". No hay nada que aplicar.",
                    "REVIT_IGUAL", 409)
    _ensaya(dibujo["id"], datos)
    huella = _huella(filas)
    repite = control_cad.si_se_repite(dibujo, COLA, {"huella": huella}, dibujo["archivo"])
    claro, detalle = orden_revit.de_cola(filas, vivo, ya, fijos, _PREPARA["chat"] is None)
    if aclarado:
        claro["ojo"] = [aclarado, *claro["ojo"]]
    return {**dibujo, "huella": huella, "antes": _sello([dataclasses.astuple(v) for v in vivo]), "claro": claro, "detalle": detalle, **({"repite": repite} if repite else {})}


def de_otro_chat() -> None:
    """Lo preparado se aplica todo junto: lo de un chat no puede salir con el clic dado en otro."""
    from . import trabajos                         # aqui, que trabajos importa a quien lo usa
    otro = _PREPARA["chat"]
    if otro and otro != hilo.en() and trabajos.hay(otro):
        raise Fallo(f"En Revit hay cambios preparados desde otro chat, «{trabajos.fila(otro)['titulo']}», sin aplicar. Dile a la persona que "
                    "primero los aplique o los descarte allí: si no, saldrían mezclados.", "REVIT_DE_OTRO", 409)


def _prepara(datos: dict):
    """`stage_sql`: no toca el modelo, pero llena la cola. Si ya habia algo de otro dia, se dice: se aplicaria todo junto."""
    de_otro_chat()
    habia, modelo = 0, {"docKey": datos["docKey"]} if datos.get("docKey") else {}
    if _PREPARA["chat"] is None:
        try:
            hay = revit.pide("query_sql", {"sql": "SELECT (SELECT COUNT(*) FROM staging.staged_param_updates WHERE status = 'pending') + (SELECT COUNT(*) FROM staging.staged_type_changes "
                                                  "WHERE status = 'pending') + (SELECT COUNT(*) FROM staging.staged_deletes WHERE status = 'pending') AS n", "limit": 1, **modelo})
            habia = int(((hay.get("rows") or [[0]])[0] or [0])[0] or 0)
        except (Fallo, TypeError, ValueError):
            habia = 0                              # sin cola todavia. Si la hay y no se ha podido contar, la tarjeta la ensena entera
    dicho = revit.llama("stage_sql", datos, cabe=programas.CABE)
    if not revit.dice_que_no(dicho):
        _PREPARA["chat"] = hilo.en()
    return f"[OJO: antes de esto ya había {habia} cambios preparados de otra vez, y se aplicarían todos juntos. Si no son de lo que pide la persona, bórralos de la cola.]\n{dicho}" \
        if habia else dicho


# ───── Aplicarla ─────

def _aplica_cola(aprobado: dict, datos: dict) -> str:
    guardadas: dict = {}

    def prepara():
        filas = lee_cola(aprobado["id"])
        if _huella(filas) != aprobado["huella"]:
            raise Fallo("Lo preparado en Revit ya no es lo que aprobaste. No he tocado nada: vuelve a pedirlo y lo miras otra vez.", "REVIT_CAMBIO", 409)
        vivo = _repasa(aprobado, filas)
        if _sello([dataclasses.astuple(v) for v in vivo]) != aprobado["antes"]:
            raise Fallo("Alguno de esos datos ha cambiado en el modelo desde que lo aprobaste. No he tocado nada: vuelve a pedirlo y lo miras otra vez.", "REVIT_CAMBIO", 409)
        if any(f["clase"] == "borra" for f in filas):
            revit.al_dia(aprobado)                 # para contar despues lo que Revit borre de mas
        guardadas.update(filas=filas, vivo=vivo)
        return "", {"revit": filas, "antes": [dataclasses.asdict(v) for v in vivo], "contador": None}, aprobado["archivo"]

    def manda():
        try:
            return _aplica(aprobado["id"], datos, False)
        except Fallo as fallo:
            hay = _ficha(fallo)
            if hay.get("status") != "rolled_back":
                raise
            raise Fallo("Revit lo ha rechazado y lo ha deshecho entero: " + "; ".join(_porque(hay)) + ". El modelo está como estaba.", "REVIT_DESHECHO", 409) from None
    parametros = {"huella": aprobado["huella"]}
    control_cad.autorizado(aprobado, COLA, parametros, aprobado.get("repite"), aprobado["archivo"])
    claro = aprobado["claro"]
    tarjeta = {"dibujo": aprobado["titulo"], "que": claro["que"], "puntos": claro["puntos"], "suelta": True, **({"repite": aprobado["repite"]["id"]} if aprobado.get("repite") else {})}
    hecho = lleva(aprobado, revit.fija, lambda: control_cad.Apunte(aprobado, COLA, [], [], tarjeta, parametros), prepara, manda, _sabe("apply_changes", datos))
    if hecho.sabido == op.RESPONDIDO:
        _PREPARA["chat"] = None
    que, cuenta, sigue = _como_queda(aprobado, guardadas["filas"], guardadas["vivo"], hecho.sabido)
    cola = _de_mas(aprobado, guardadas["filas"]) if hecho.sabido == op.RESPONDIDO else ""
    hecho.apunte.observa(que, sigue, {**(cuenta.escrita() if cuenta else {}), **({"de_mas": cola} if cola else {})})
    return _acaba(hecho, cola + _avisos(hecho.salida))


def _sabe(herramienta: str, datos: dict):
    def sabe(exc):
        cual = ev.sabido(exc, herramienta, datos)
        return cual, (historial.CON_ERROR if cual == op.SIN_RESPUESTA and ev.contesto(exc) else "") + ev.codigo(exc)
    return sabe


def _como_queda(dibujo: dict, filas: list[dict], antes: list[Visto], sabido: str):
    """Preguntarle al modelo por cada dato. Da que se ve, cuanto se ha podido comprobar, y si Revit puede seguir con ello."""
    if sabido == op.SIN_RESPUESTA and not revit.contesta():
        return op.ILEGIBLE, None, True
    try:
        revit.fija(dibujo)
        que, cuenta = ev.observa(filas, antes, lee_vivo(filas))
        revit.fija(dibujo)                        # que no haya cambiado de modelo mientras se leia
    except Fallo:
        return op.ILEGIBLE, None, False
    return que, cuenta, False


def _de_mas(dibujo: dict, filas: list[dict]) -> str:
    """Al borrar algo, Revit borra tambien lo que cuelga de ello, y su conector no lo cuenta."""
    pedidos = sum(f["clase"] == "borra" for f in filas)
    if not pedidos:
        return ""
    try:
        idos = revit.al_dia(dibujo).get("borrados")
    except Fallo:
        return ""
    if idos is None or idos <= pedidos:
        return ""
    mas = idos - pedidos
    return " Se ha borrado 1 elemento más, que dependía de lo borrado." if mas == 1 else f" Se han borrado {mas} elementos más, que dependían de lo borrado."


def _avisos(salida) -> str:
    dichos = [programas.en_corto(a.get("description") or a.get("message") or a.get("text"), 160) for a in (salida.get("warnings") or [] if isinstance(salida, dict) else []) if isinstance(a, dict)]
    return " Revit avisa: " + "; ".join(d for d in dichos[:4] if d) + "." if any(dichos) else ""


def _acaba(hecho, cola: str = "") -> str:
    """Lo que se le cuenta al modelo de LIV. Lo que no consta que quedara bien sale como fallo."""
    o = hecho.apunte.op
    sin_anotar = "" if hecho.apunte.anotado else "\nOJO: esto no lo he podido anotar en el historial. Mira si queda sitio en el disco."
    dice = historial.como_quedo(o)
    if o.estado in ("completada", "parcial"):
        return dice + cola + ("" if o.estado == "completada" else " Cuéntaselo así a la persona, y no lo repitas por tu cuenta.") + sin_anotar
    if hecho.sabido == op.REVERTIDO and o.estado == "fallida":
        raise hecho.fallo
    if o.estado in op.SIN_EFECTO:
        fallo = Fallo(dice + " " + control_cad.si_lo_pide(o) + sin_anotar, "PLANO_NO_CONSTA", 502)
        fallo.claro = dice
        raise fallo
    porque = f" Revit contestó con un error ({str(hecho.fallo)[:300]})." if hecho.fallo and ev.contesto(hecho.fallo) else f" {hecho.fallo}" if getattr(hecho.fallo, "code", "") == "REVIT_SIGUE" else ""
    fallo = control_cad.sin_saber(o, porque + sin_anotar)
    fallo.claro = getattr(hecho.fallo, "claro", "") if getattr(hecho.fallo, "code", "") == "REVIT_SIGUE" else ""
    fallo.claro = (fallo.claro + " " if fallo.claro else "") + "No sé si se hizo. Mira el modelo y dime si está hecho o no."
    raise fallo


# ───── Las ordenes de una en una ─────

def _comprobables(herramienta: str, datos: dict) -> list[dict]:
    """De una orden suelta, lo que se le puede preguntar despues al modelo: los datos que cambia, o los elementos que borra."""
    ids = datos.get("elementIds")
    if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids):
        return []
    base = {"categoria": "elementos", "quien": "Elemento"}
    if herramienta == "transform_elements" and datos.get("action") == "delete":
        return [{**base, "clase": "borra", "id": i, "que": "", "pone": "", "spec": {"builtInName": "ELEM_TYPE_PARAM"}} for i in ids][:TOPE]
    datos_ = [d for d in datos.get("parameters") or [] if isinstance(d, dict)]
    if herramienta != "manage_parameters" or datos.get("action") != "set" or not datos_ or len(ids) * len(datos_) > TOPE:
        return []
    out = []
    for d in datos_:
        vale, spec = d.get("value"), {k: d[k] for k in ("guid", "builtInName", "name", "unit") if d.get(k)}
        num = int(vale) if isinstance(vale, bool) else vale if isinstance(vale, (int, float)) else None
        cual = str(d.get("name") or d.get("builtInName") or d.get("guid") or "")
        out += [{**base, "clase": "dato", "id": i, "dato": cual, "que": cual, "spec": spec, "modo": "clear" if vale is None else "typed", "texto": vale if isinstance(vale, str) else None, "num": num,
                 "elemento": vale if isinstance(vale, int) else None, "unidad": d.get("unit") or "la de Revit",
                 "pone": orden_revit.valor(d)} for i in ids]
    return out


def suelta(dibujo: dict, herramienta: str, datos: dict, como: str):
    """Mandar una orden suelta: apuntada antes, mandada una vez y, si se puede, comprobada en el modelo."""
    parametros, repite = control_cad.de_suelta(herramienta, datos), dibujo.get("repite")
    hace, visto = orden_revit.tarjeta(herramienta, datos, como), {}

    def prepara():
        filas = _comprobables(herramienta, datos)
        vivo = [dataclasses.replace(v, fijo=False) for v in lee_vivo(filas)] if filas else []      # si no se puede tocar, eso no es estar hecho
        filas = [{**f, "guarda": f.get("guarda") or v.guarda} for f, v in zip(filas, vivo)]
        visto.update(filas=filas, vivo=vivo)
        return "", {"revit": filas, "antes": [dataclasses.asdict(v) for v in vivo], "contador": revit.contador(dibujo)}, dibujo["archivo"]

    def manda():
        dicho = revit.llama(herramienta, datos, revit.ESCRIBIR, programas.CABE)
        if no := revit.dice_que_no(dicho):
            raise Fallo(no, "MCP_FALLO", 502)
        return dicho
    control_cad.autorizado(dibujo, historial.SUELTA, parametros, repite, dibujo["archivo"])
    tarjeta = {"dibujo": dibujo["titulo"], "que": hace["que"], "puntos": hace["puntos"], "suelta": True, **({"repite": repite["id"]} if repite else {})}
    hecho = lleva(dibujo, revit.fija, lambda: control_cad.Apunte(dibujo, historial.SUELTA, [], [], tarjeta, parametros), prepara, manda, _sabe(herramienta, datos))
    if hecho.sabido == op.RESPONDIDO or hecho.sabido == op.REVERTIDO and visto["filas"]:
        que, cuenta, sigue = _como_queda(dibujo, visto["filas"], visto["vivo"], hecho.sabido) if visto["filas"] else (op.ILEGIBLE, None, False)
    elif hecho.sabido == op.REVERTIDO:
        que, cuenta, sigue = op.ILEGIBLE, None, False
    else:
        que, cuenta, sigue = _mira_suelta(dibujo, hecho.prueba, visto["filas"], visto["vivo"], not ev.contesto(hecho.fallo))
    hecho.apunte.observa(que, sigue, cuenta.escrita() if cuenta else None)
    dice = _acaba(hecho)
    return hecho.salida if isinstance(hecho.salida, list) else f"{dice}\n{hecho.salida}"


def _mira_suelta(dibujo: dict, prueba: dict, filas: list[dict], antes: list[Visto], corto: bool):
    if corto and not revit.contesta():
        return op.ILEGIBLE, None, True
    try:
        if filas:
            return _como_queda(dibujo, filas, antes, op.RESPONDIDO)
        revit.fija(dibujo)
        ahora = revit.contador(dibujo, True) if prueba.get("contador") else None
    except Fallo:
        return op.ILEGIBLE, None, False
    # El de antes es el de la ultima lectura: si es el mismo, nadie ha tocado el modelo. Si no lo es, pudo ser esto u otra cosa.
    return (op.SIN_CAMBIOS if ahora and ahora == prueba["contador"] else op.ILEGIBLE), None, False


# ───── Lo que quedo sin saberse ─────

def _mira_como_quedo(fila: almacen.Fila, dibujo: dict) -> op.Operacion:
    """Preguntarle al modelo por un cambio que quedo sin saberse, y anotarlo."""
    fila, prueba = dataclasses.replace(fila, op=op.al_abrir(fila.op)), almacen.evidencia(fila.op.id)
    if prueba is None or "revit" not in prueba:
        raise control_cad.sin_aclarar(fila)
    filas, antes = prueba["revit"], [Visto(**v) for v in prueba["antes"]]
    if filas:
        que, cuenta, sigue = _como_queda(dibujo, filas, antes, fila.op.ultimo.sabido)
    else:
        que, cuenta, sigue = _mira_suelta(dibujo, prueba, [], [], not historial.contesto_mal(fila.op.ultimo))
    return control_cad.guarda_vista(fila, que, sigue, cuenta.escrita() if cuenta else None)


def comprueba(cual: str) -> str:
    """El boton «Que lo mire LIV»."""
    fila = control_cad.busca(cual)
    pid, suyo = sitios.partes(fila.op.destino)
    dibujo = {"programa": "revit", "pid": pid, "id": suyo, "titulo": fila.tarjeta.get("dibujo") or "", "archivo": fila.tarjeta.get("archivo") or ""}
    with revit.REVIT:
        programas.valida({"programa": "revit", "herramienta": "ping", "datos": {}})
        try:
            revit.fija(dibujo)
        except Fallo as fallo:
            raise Fallo(f"Para comprobarlo tengo que ver «{dibujo['titulo'] or 'ese modelo'}» abierto, y no lo tengo delante. Ponlo delante en Revit y vuelve a pulsar. "
                        "Si ya lo cerraste, míralo tú y dime cómo está.", "PLANO_NO_DELANTE", 409) from fallo
        return control_cad.lo_que_se_vio(fila, _mira_como_quedo(fila, dibujo))


# ───── Lo que `programas` le deja a este modulo (`programas.Ejecutor`; se lo pone `montaje`) ─────

def para_pedir(herramienta: str, datos: dict) -> dict:
    """Antes de pedir permiso: en que modelo se escribe y que cambiaria. Si hay un cambio sin aclarar, no se escribe otro encima."""
    with revit.REVIT:
        if herramienta == "apply_changes":
            return _propone_cola(datos)
        if revit.no_escribe(herramienta, datos):
            if herramienta == "manage_documents" and datos.get("action") in revit.GUARDA:
                control_cad.libre(revit.delante())
            return {"programa": "revit", "pid": "", "id": "", "titulo": "", "archivo": ""}
        dibujo = revit.delante()
        control_cad.aclara(dibujo, _mira_como_quedo)
        repite = control_cad.si_se_repite(dibujo, historial.SUELTA, control_cad.de_suelta(herramienta, datos), dibujo["archivo"])
        return {**dibujo, **({"repite": repite} if repite else {})}


def manda(herramienta: str, datos: dict, como: str, propuesta: Propuesta | None):
    """Una orden a Revit. Lo que cambia el modelo, solo en el de la propuesta aprobada, y apuntado antes de mandarlo."""
    if como == "lee":
        return _prepara(datos) if herramienta == "stage_sql" else revit.llama(herramienta, datos, cabe=programas.CABE)
    if propuesta is None or not propuesta.dibujo:
        raise Fallo("En Revit no se cambia nada sin el permiso de la persona.", "REVIT_PERMISO", 403)
    with revit.REVIT:
        if herramienta == "apply_changes":
            return _aplica_cola(propuesta.dibujo, datos)
        if revit.no_escribe(herramienta, datos):
            if herramienta == "manage_documents" and datos.get("action") in revit.GUARDA:
                control_cad.libre(revit.delante())
            dicho = revit.llama(herramienta, datos, revit.ESCRIBIR, programas.CABE)
            if no := revit.dice_que_no(dicho):
                raise Fallo(no, "MCP_FALLO", 502)
            return dicho
        return suelta(propuesta.dibujo, herramienta, datos, como)
