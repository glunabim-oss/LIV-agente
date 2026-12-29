"""Lo que consta de lo que LIV ha hecho en los planos y modelos de la persona, contado en palabras.

Aqui solo se lee: ni se anota, ni se decide si un dibujo queda libre (eso es de control_cad). De lo que no se sabe se dice que no
se sabe: cuando AutoCAD no contesta, el cambio puede estar hecho.
"""
from __future__ import annotations

import collections
import hashlib
import json
import re
from datetime import datetime

from . import almacen, autocad, copia_plano, operaciones as op, programas, proyectos, sitios, vista_plano
from .errores import Fallo

CUANTAS = 8
PLANOS = tuple(s.id for s in sitios.SITIOS.values() if s.exe)
SUELTA = "orden_suelta"
REVISAR = "revisar"                               # la tarjeta de la marca: no es de un cambio, es de que falta historial
PORQUE = {"PLANO_SIN_COPIA": "no pude hacer la copia de antes", "PLANO_SIN_ANOTAR": "no pude anotarlo", "GUION_NO_EMPEZO": "AutoCAD no aceptó el guion de LIV",
          "AUTOCAD_OTRO": "tenías delante otro dibujo", "PLANO_CAMBIO": "el dibujo había cambiado desde que lo aprobaste",
          "PLANO_BLOQUEADA": "había capas bloqueadas", "PROGRAMA_CERRADO": "{} no contestaba", "PLANO_A_MEDIAS": "no pude leer el dibujo entero",
          "DOCUMENT_CHANGED": "cambiaste de dibujo en ese momento", "HOST_BUSY": "AutoCAD estaba ocupado",
          "REVIT_OTRO": "tenías delante otro modelo", "REVIT_CAMBIO": "el modelo, o lo preparado, había cambiado desde que lo aprobaste", "REVIT_OCUPADO": "Revit estaba ocupado",
          "REVIT_VACIO": "no había ningún modelo abierto", "DOC_KEY_MISMATCH": "tenías delante otro modelo", "DOCUMENT_READONLY": "el modelo está abierto solo para leer"}


CON_ERROR = "ERROR: "                             # contesto, pero con un error: no es lo mismo que callarse


def contesto_mal(intento: op.Intento) -> bool:
    return intento.sabido == op.SIN_RESPUESTA and intento.codigo.startswith(CON_ERROR)


def aun_puede(s: sitios.Sitio) -> str:
    """Lo que hay que saber antes de dar por no hecho algo que se mando a un servicio de internet."""
    return f"{s.nombre} no me confirmó nada y todavía podría hacerlo: si luego llega y ya se ha repetido, quedaría dos veces."


# ───── En palabras ─────

def _cuando(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y a las %H:%M")
    except ValueError:
        return "sin fecha"


# De un correo no se dice «hecho»: se dice si salio. Que lo lea quien lo recibe es otra cosa.
CORREO = {"CORREO_DESTINO": "el servidor no admitió a quien iba", "CORREO_RECHAZADO": "el servidor no lo aceptó", "CORREO_CLAVE": "el servidor no aceptó la contraseña",
          "CORREO_CORTADO": "se cortó la conexión antes de entregarlo", "CORREO_RED": "no pude hablar con el servidor", "CORREO_SIN_CIFRAR": "el servidor no cifraba la conexión"}
VISTO = {"enviados": "está en «Enviados»", "entrada": "te llegó a ti también", "respuesta": "ya lo han contestado", "devuelto": "pero volvió un aviso de que no se pudo entregar"}


def _del_correo(o: op.Operacion) -> str:
    intento = o.ultimo
    datos = json.loads(intento.observado[-1].datos) if intento and intento.observado else {}
    n = int(datos.get("no_admitio") or 0)
    if o.estado == "completada" and not n:
        return f"Salió: {VISTO[datos['prueba']]}." if datos.get("prueba") in VISTO else "Salió: tu servidor de correo lo aceptó."
    if o.estado in ("completada", "parcial"):
        return "Salió, pero no para todos: el servidor no admitió " + (f"{n} direcciones." if n > 1 else "una dirección.") + (f" Consta que salió: {VISTO[datos['prueba']]}." if datos.get("prueba") in VISTO else "")
    if o.estado == "incierta":
        return "NO SÉ SI SALIÓ: " + ("LIV se cerró mientras lo enviaba." if intento.codigo == "LIV_CERRADA" else "se cortó la conexión cuando el servidor ya lo estaba recibiendo.")
    if o.estado in ("declarada", "resuelta_por_ti"):
        return {"se_hizo": "La persona dice que salió.", "no_se_hizo": "La persona dice que no salió."}.get(o.declarado, "La persona ya lo ha arreglado.")
    if o.estado in ("reclamada", "enviando", "verificando"):
        return "Se está enviando."
    if o.estado in ("esperando", "lista", "propuesta"):
        return "No salió: LIV se cerró antes de enviarlo."
    porque = CORREO.get(intento.codigo if intento else "", "")
    return "No salió" + (f": {porque}." if porque else ".")


def como_quedo(o: op.Operacion) -> str:
    intento, dice = o.ultimo, o.veredicto.dice if o.veredicto else ""
    sabido = intento.sabido if intento else ""
    s = sitios.de(o.destino)
    if s.id == "correo":
        return _del_correo(o)
    porque = PORQUE.get(intento.codigo, "").replace("{}", s.nombre) if intento else ""
    if o.estado in ("completada", "parcial"):
        return dice + _cuantos(intento)
    if o.estado in op.SIN_EFECTO:
        if sabido == op.REVERTIDO:
            return f"Falló a la mitad y {s.nombre} lo deshizo entero."
        if sabido == op.SIN_RESPUESTA:
            return f"{s.nombre} dio un error, y no se ve ningún cambio. No me consta si llegó a empezar." if contesto_mal(intento) else dice
        return "No se hizo" + (f": {porque}." if porque else ". No llegó a empezar.")
    if o.estado == "incierta":
        return ("NO SÉ SI SE HIZO: " + (f"LIV se cerró mientras {s.nombre} trabajaba." if intento.codigo == "LIV_CERRADA"
                                        else f"{s.nombre} dio un error" + (", y el dibujo ha cambiado." if s.id == "autocad" else ".") if contesto_mal(intento)
                                        else f"{s.nombre} dijo que sí, y al leerlo se ve otra cosa." if sabido == op.RESPONDIDO else f"{s.nombre} no contestó.")
                + f" Hay que mirar {s.el}.")
    if o.estado == "resuelta_por_ti":
        return op.DECLARA.get(o.declarado, "")
    if o.estado == "declarada":
        return op.DECLARA.get(o.declarado, "") + f" Pero {s.nombre} aún no ha vuelto a contestar: hasta entonces no escribo en {s.ese}."
    if o.estado in ("reclamada", "enviando", "verificando"):
        return "Está en marcha."
    if o.estado in ("esperando", "lista", "propuesta"):
        return "No se hizo: LIV se cerró antes de empezar."
    return {"cancelada": "No lo aprobaste."}.get(o.estado, dice)


def _cuantos(intento: op.Intento | None) -> str:
    """Cuantos objetos se han comprobado, y como: «todo correcto» seria decir mas de lo que se sabe."""
    datos = json.loads(intento.observado[-1].datos) if intento and intento.observado else {}
    dice = " " + datos["dice"][:1].upper() + datos["dice"][1:] if datos.get("dice") else ""
    cuales = [str(c) for c in datos.get("cuales") or []]
    return dice + (" " + "; ".join(c[:1].upper() + c[1:] for c in cuales) + "." if cuales else "") + str(datos.get("de_mas") or "")


def nombre(fila: almacen.Fila) -> str:
    return f"«{fila.tarjeta.get('que') or 'un cambio'}», del {_cuando(fila.op.creada)}"


def dudoso(dibujo: dict) -> str:
    """El aviso para la tarjeta si lo ultimo que LIV hizo en un plano con ese nombre quedo sin saberse, y el dibujo se
    ha vuelto a abrir: ya no se puede comprobar. Escalar dos veces no es escalar una."""
    try:
        ultima = next((f for f in almacen.lista(60, de=(sitios.de(dibujo).id,)) if (f.tarjeta.get("dibujo") or "") == (dibujo.get("titulo") or "")), None)
    except Fallo:
        return ""
    if ultima is not None and op.no_consta(ultima.op):
        return f"De mi cambio anterior en este plano ({nombre(ultima)}) no me consta si llegó a empezar. Lo leí después y no se veía ningún cambio."
    if ultima is None or ultima.op.estado != "incierta":
        return ""
    return f"No sé si se hizo mi cambio anterior en este plano ({nombre(ultima)}). Míralo antes de aprobar: podrías hacerlo dos veces."


def _rota(r: dict) -> str:
    return f"«{r['que'] or 'un cambio'}», del {_cuando(r['creada'])}"


def _donde(sitio: str) -> dict:
    """Como se llama el programa y lo que se cambia en el, para la tarjeta."""
    s = sitios.de(sitio)
    return {"programa": s.nombre, **({"correo": True} if s.id == "correo" else {}), "cosa": s.cosa, "lugar": s.lugar, "el": s.el, "ese": s.en_ese, "este": s.en_este}


def por_aclarar() -> list[dict]:
    """Lo que quedo a medias y espera a la persona, para que la ventana lo ensene: la tarjeta, o que no llego a salir."""
    out, filas, rotas = [], almacen.lista(60, solo_abiertas=True), almacen.ilegibles()
    if (falta := almacen.por_revisar()) is not None:
        out.append({"id": REVISAR, "estado": REVISAR, "que": "", "dibujo": "", "cuando": _cuando(falta.get("cuando") or ""), "copia": "", "donde": copia_plano.DONDE,
                    "porque": falta.get("porque") or "danado", "dice": "", "puntos": [f"«{p.get('dibujo') or 'sin nombre'}»: {p.get('que') or 'un cambio'}, del {_cuando(p.get('cuando') or '')}"
                                                                                    for p in falta.get("planos") or []]})
    out += [{**_donde(r["destino"]), "id": r["id"], "estado": "ilegible", "que": r["que"] or "Un cambio", "dibujo": r["dibujo"] or "sin nombre", "cuando": _cuando(r["creada"]), "puntos": [],
             "copia": "", "donde": copia_plano.DONDE, "dice": ""} for r in rotas]
    for f in filas:
        if f.op.estado not in ("incierta", "esperando"):
            continue
        out.append({**_donde(f.op.destino), "id": f.op.id, "estado": f.op.estado, "que": f.tarjeta.get("que") or "Un cambio", "dibujo": f.tarjeta.get("dibujo") or "sin nombre",
                    "cuando": _cuando(f.op.creada), "puntos": list(f.tarjeta.get("puntos") or []), "copia": f.tarjeta.get("copia") or "",
                    "donde": copia_plano.DONDE, "dice": como_quedo(f.op), "suelta": f.op.accion != "plano_autocad", "error": bool(f.op.ultimo and contesto_mal(f.op.ultimo)),
                    "dijo_si": bool(f.op.ultimo and f.op.ultimo.sabido == op.RESPONDIDO),
                    "riesgo": aun_puede(sitios.de(f.op.destino)) if sitios.de(f.op.destino).remoto and op.puede_seguir(f.op) else ""})
    return out


def del_turno(turno: str) -> list[str]:
    """Lo que un turno llego a hacer en planos y modelos, segun consta en el disco: vale aunque LIV se haya cerrado."""
    return [f"{f.tarjeta.get('que') or 'Un cambio'}, en «{f.tarjeta.get('dibujo') or 'sin nombre'}»: {como_quedo(f.op)}"
            for f in reversed(almacen.lista(60)) if turno and f.tarjeta.get("turno") == turno][:12]


def cuenta(args: dict) -> str:
    """Lo que se contesta a «¿que le hiciste al plano?»."""
    try:
        cuantas = min(40, max(1, int(args.get("cuantos") or CUANTAS)))
    except (TypeError, ValueError):
        cuantas = CUANTAS
    busca, cual = str(args.get("dibujo") or "").strip().lower(), str(args.get("programa") or "").strip().lower()
    suyos = sitios.MONDAY if cual == "monday" else (cual,) if cual in (*PLANOS, "correo") else ()
    filas = [f for f in almacen.lista(400 if busca else cuantas, de=suyos) if busca in str(f.tarjeta.get("dibujo") or "").lower()][:cuantas]
    lineas = []
    for f in filas:
        otro = {"autocad": "", "correo": " (correo)"}.get(sitios.de(f.op.destino).id, f" ({sitios.de(f.op.destino).nombre})")
        lineas.append(f"\n{_cuando(f.op.creada)} · «{f.tarjeta.get('dibujo') or 'sin nombre'}»{otro} · {f.tarjeta.get('que') or f.op.accion}")
        lineas += ["- " + str(p) for p in f.tarjeta.get("puntos") or []]
        if f.tarjeta.get("para"):
            lineas.append("- Para: " + str(f.tarjeta["para"]))
        lineas.append(("- Era repetirlo, y así lo aprobó la persona: ya se había mandado antes. " if f.tarjeta.get("repite") else "- Lo hizo la persona con su mano, en LIV. " if f.tarjeta.get("mano") else "- Lo aprobó la persona. ") + como_quedo(f.op))
        if f.tarjeta.get("copia"):
            lineas.append(f"- El plano de antes está en {copia_plano.DONDE}: «{f.tarjeta['copia']}»")
    if any(f.tarjeta.get("copia") for f in filas):
        lineas.append("\nLa persona tiene esta lista, con un botón para abrir cada copia, en «Trabajar», a la derecha: «Planos y modelos que he cambiado».")
    if not filas:
        lineas.append("No tengo apuntado ningún cambio" + (f" en un dibujo que se llame «{busca}»" if busca else "") + ". El historial empieza en la versión 0.61.0; el de Revit, en la 0.89.0, y el de Monday, en la 0.90.0.")
    if almacen.por_revisar() is not None:
        lineas.append("\nOJO: " + str(almacen.con_marca()))
    if rotas := almacen.ilegibles():
        lineas.append("\nHay cambios que no puedo leer en el historial y que la persona tiene que aclarar en su tarjeta: " + "; ".join(_rota(r) for r in rotas[:6]) + ".")
    if almacen.apartadas():
        lineas.append("\nHubo un historial anterior que apareció dañado. No está en esta lista, pero el archivo sigue guardado aparte.")
    return "Lo que he cambiado, lo más nuevo primero:\n" + "\n".join(lineas).strip() + (_sueltas() if cual in ("", "autocad") else "")


# ───── La lista de la ventana, por plano ─────

def _dia(iso: str) -> str:
    try:
        cuando = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone()
    except ValueError:
        return "sin fecha"
    dias = (datetime.now().astimezone().date() - cuando.date()).days
    return {0: "Hoy", 1: "Ayer"}.get(dias, cuando.strftime("%d/%m/%Y")) + cuando.strftime(", %H:%M")


def _color(o: op.Operacion) -> str:
    if o.estado == "completada" or (o.estado == "resuelta_por_ti" and o.declarado != "no_se_hizo"):
        return "bien"
    return "ojo" if o.estado == "parcial" or o.ocupa or op.no_consta(o) else "no"


def _obras(planos: list[dict]) -> None:
    """De que obra es cada plano: el proyecto que tiene esa carpeta; si no, su carpeta «ID-…»; si no la hay, la que lo distingue de otro con el mismo nombre."""
    suyos = proyectos._todo()["proyectos"]
    partes = {p["clave"]: [x for x in re.split(r"[\\/]", p["carpeta"]) if x] for p in planos}
    for p in planos:
        suyas = partes[p["clave"]][::-1]
        otras = [partes[q["clave"]] for q in planos if q is not p and q["nombre"].lower() == p["nombre"].lower() and q["carpeta"]]
        de = proyectos.de_ruta(p["carpeta"], suyos)
        p["obra"] = de["nombre"] if de else next((x for x in suyas if re.match(r"ID-", x, re.I)), "") or next((x for x in suyas if otras and all(x not in o for o in otras)), "") \
            or (suyas[0] if suyas else "Carpeta sin apuntar")


def por_plano(programa: str = "") -> list[dict]:
    """Los planos y modelos que LIV ha cambiado, el ultimo primero, cada uno con sus cambios. Con `programa`, solo los suyos. Lo de
    Monday no son planos: se ve en su pestana.

    Se separan por su archivo: hay un «Planta.dwg» en cada obra. De los cambios antiguos solo consta el nombre: van con su
    plano si no hay mas que uno con ese nombre, y si no, aparte."""
    filas, quedan = almacen.lista(400, de=(programa,) if programa else PLANOS), copia_plano.nombres()
    titulo = lambda f: str(f.tarjeta.get("dibujo") or "sin nombre")
    donde = collections.defaultdict(set)
    for f in filas:
        if f.tarjeta.get("archivo"):
            donde[titulo(f).lower()].add(str(f.tarjeta["archivo"]).lower())
    grupos: dict[str, list] = {}
    for f in filas:
        suyo, mismos = str(f.tarjeta.get("archivo") or "").lower(), donde[titulo(f).lower()]
        grupos.setdefault(suyo or (next(iter(mismos)) if len(mismos) == 1 else titulo(f).lower()), []).append(f)
    out = []
    for clave, suyas in grupos.items():
        archivo = next((str(f.tarjeta["archivo"]) for f in suyas if f.tarjeta.get("archivo")), "")
        cambios = []
        for i, f in enumerate(suyas):
            copia = str(f.tarjeta.get("copia") or "")
            cambios.append({"id": f.op.id, "que": f.tarjeta.get("que") or "Un cambio", "cuando": _dia(f.op.creada), "puntos": [str(p) for p in f.tarjeta.get("puntos") or []],
                            "dice": como_quedo(f.op), "color": _color(f.op), "copia": ("si" if copia in quedan else "ya_no") if copia else "",
                            "misma": bool(copia) and any(g.tarjeta.get("copia") == copia for g in suyas[i + 1:]),
                            "sin_carpeta": bool(archivo) and not f.tarjeta.get("archivo"),
                            "vista": next((v for v in (str(f.tarjeta.get("vista") or "") + "d",) if vista_plano.hay(v)), "")})
        out.append({"clave": hashlib.sha256(clave.encode("utf-8")).hexdigest()[:12], "nombre": titulo(suyas[0]), "carpeta": re.sub(r"[\\/][^\\/]*$", "", archivo),
                    "hechos": sum(c["color"] == "bien" or f.op.estado == "parcial" for c, f in zip(cambios, suyas)),
                    "duda": any(f.op.estado == "incierta" for f in suyas), "ultimo": cambios[0]["cuando"], "cambios": cambios})
    _obras(out)
    return out


def de_monday(cuantos: int = 40) -> list[dict]:
    """Lo ultimo que LIV ha cambiado en Monday, para su pestana."""
    try:
        filas = [f for f in almacen.lista(cuantos * 5, de=sitios.MONDAY) if f.tarjeta.get("tablero") != sitios.PRUEBA][:cuantos]
    except Fallo:
        return []
    return [{"id": f.op.id, "que": f.tarjeta.get("que") or "Un cambio", "tarea": f.tarjeta.get("dibujo") or "", "tablero": f.tarjeta.get("tablero") or "", "cuando": _dia(f.op.creada),
             "puntos": [str(p) for p in f.tarjeta.get("puntos") or []], "dice": como_quedo(f.op), "color": _color(f.op), "mano": bool(f.tarjeta.get("mano"))} for f in filas]


def de_proyecto(n: int, lista: list[dict], tarea: str = "", tablero: str = "", cuantos: int = 12, del_correo=None) -> list[dict]:
    """Lo ultimo que LIV ha cambiado de un proyecto: los planos que estan en su carpeta, en Monday su tarea o las de su tablero, y los
    correos que han salido por ella (`del_correo` dice de que proyecto es uno, por su conversacion y su asunto)."""
    try:
        filas = almacen.lista(400)
    except Fallo:
        return []
    alli, out = {f"monday::{tarea}"} if tarea else set(), []
    if tablero:
        alli |= {f"tablero::{tablero}", sitios.todo_el_tablero(tablero), sitios.ENTERO + sitios.todo_el_tablero(tablero)}
    for f in filas:
        if sitios.de(f.op.destino).id in sitios.MONDAY:
            suyo = bool(alli & set(almacen.recursos(f.op))) and f.tarjeta.get("tablero") != sitios.PRUEBA
        elif sitios.de(f.op.destino).id == "correo":
            suyo = bool(n and del_correo) and del_correo(str(f.tarjeta.get("hilo") or ""), str(f.tarjeta.get("dibujo") or "")) == n
        else:
            de = proyectos.de_ruta(f.tarjeta.get("archivo"), lista) if n and f.tarjeta.get("archivo") else None
            suyo = bool(de) and de["id"] == n
        if suyo:
            out.append({"id": f.op.id, "donde": str(f.tarjeta.get("dibujo") or "sin nombre"), "que": f.tarjeta.get("que") or "Un cambio", "cuando": _dia(f.op.creada), "dice": como_quedo(f.op), "color": _color(f.op)})
            if len(out) == cuantos:
                break
    return out


def breve(cuantos: int = 5, programa: str = "") -> dict:
    """Para el lado de «Trabajar». Si el historial no se puede leer, el resto del panel sale igual."""
    try:
        todos = por_plano(programa)
    except Fallo:
        return {"filas": [], "total": 0}
    return {"filas": [{k: p[k] for k in ("clave", "nombre", "carpeta", "obra", "hechos", "duda", "ultimo")} for p in todos[:cuantos]], "total": len(todos)}


def abre_copia(cual) -> str:
    """El plano de antes de un cambio. Se dice por su numero, nunca por una ruta."""
    fila = next((f for f in almacen.lista(400) if f.op.id == cual), None)
    if fila is None or not fila.tarjeta.get("copia"):
        raise Fallo("De ese cambio no hay copia.", "COPIA_NADA", 404)
    return copia_plano.abre(str(fila.tarjeta["copia"]))


def _sueltas() -> str:
    """Las ordenes de una en una de antes de la 0.72.0, y las que no escriben en el dibujo, no estan en la base: se dicen aparte."""
    primera = next((datetime.fromisoformat(f.op.creada.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d %H:%M:%S")
                    for f in reversed(almacen.lista(400, accion=SUELTA, de=("autocad",)))), "9")
    suyas = [a for a in programas.actos(200, "autocad") if a.get("permiso") and (a.get("accion") in autocad.NO_ESCRIBEN or str(a.get("cuando") or "") < primera)][:6]
    if not suyas:
        return ""
    return ("\n\nAdemás, órdenes sueltas en AutoCAD (de estas solo consta la orden y si salió bien, no el dibujo):\n"
            + "\n".join(f"- {str(a.get('cuando') or '')[:16]} · {a.get('accion')} · {'bien' if a.get('bien') else 'falló'}" for a in suyas))


def ve(args: dict) -> str:
    if args.get("resuelve"):
        return "Planos y modelos · apuntar cómo quedó un cambio"
    cual = args.get("programa")
    return "Correo · lo que ha salido por LIV" if cual == "correo" else ("Monday" if cual == "monday" else "Planos y modelos") + " · lo que he cambiado"
