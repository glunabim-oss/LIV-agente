"""Lo que se ensena de las reuniones: a Claude en palabras, a la persona en su panel, y el acta en un Word o en un correo. Solo lee, menos el Word, que lo escribe."""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import acuerdos, agenda, aprueba_acta, archivos, correo, encargos, graba_reunion, nube, pc, procesa_reunion, proyectos, redacta, reunion, tareas, transcribe
from .errores import Fallo

LISTA = 30                    # reuniones que se le dan a Claude de una vez
HALLA = 6                     # frases que se citan de cada reunion al buscar en lo dicho
NAVEGADOR = (".webm", ".ogg", ".opus", ".m4a", ".mp4", ".mp3", ".wav", ".aac", ".flac")      # lo que la ventana sabe oir
OIR = 300 * 1024 * 1024       # y hasta donde se le da entero
PROXIMAS = 14                 # dias de agenda que se ensenan
LLAMADA = re.compile(r"videollamada|videoconferencia|\b(teams|meet|zoom|webex)\b|https?://", re.I)


# ───── Lo que lee Claude ─────

def _linea(r: dict) -> str:
    partes = [f"n.º {r['id']}: «{r['titulo']}»", reunion.dia_largo(r)]
    if r["dura"]:
        partes.append(reunion.cuanto_dura(r["dura"]))
    nombre = reunion.nombre_proyecto(r)
    if nombre:
        partes.append(f"proyecto «{nombre}»")
    partes.append(reunion.ESTADOS[r["estado"]])
    return " · ".join(partes)


def _acta_dicha(r: dict) -> str:
    acta, lineas = r["acta"], []
    if acta["resumen"]:
        lineas.append("Resumen: " + acta["resumen"])
    if acta["asistentes"]:
        lineas.append("Asistentes: " + ", ".join(acta["asistentes"]) + ".")
    if acta["temas"]:
        lineas.append("Temas:")
        lineas += [f"- {t['tema']}: {t['dicho']}" for t in acta["temas"]]
    puntos = aprueba_acta.sus_puntos(r)[1]["puntos"]
    como = lambda p: " · aprobado" if p["estado"] == "aprobado" else " · por revisar"          # noqa: E731
    faltan = sum(1 for p in puntos if p["estado"] == "revisar")
    if puntos:
        lineas.append("La persona ha aprobado todos los puntos." if not faltan else
                      f"La persona ha aprobado {len(puntos) - faltan} de {len(puntos)} puntos: los que ponen «por revisar» los ha escrito la máquina y aún no cuentan.")
    if acta["acuerdos"]:
        lineas.append("Acuerdos:")
        lineas += [f"- {p['que']}{como(p)}" for p in puntos if p["clase"] == "acuerdo"]
    if acta["pendientes"]:
        lineas.append("Pendientes:")
        for p in puntos:
            if p["clase"] == "pendiente":
                cuando = f" · para el {agenda.fecha_larga(dt.date.fromisoformat(p['cuando']))}" if p["cuando"] else ""
                lineas.append(f"- {p['que']}" + (f" · {p['quien']}" if p["quien"] else "") + cuando + como(p) + (" · en sus tareas" if p["tarea"] else ""))
    if acta["dudas"]:
        lineas.append("Por confirmar:")
        lineas += [f"- {d}" for d in acta["dudas"]]
    return "\n".join(lineas)


def dice(cual=None, busca=None) -> str:
    """Lo que LIV le cuenta a Claude: la lista de reuniones, el acta de una, o donde se dijo algo."""
    graba_reunion.recoge()
    todo = reunion.lee()
    if busca not in (None, ""):
        return _halladas(todo, str(busca), cual)
    if cual in (None, "") and len(todo["reuniones"]) != 1:
        if not todo["reuniones"]:
            return "No hay ninguna reunión guardada. Se graban desde la pestaña Reuniones, o diciendo «graba la reunión»."
        nuevas = sorted(todo["reuniones"], key=lambda r: (r["cuando"], r["id"]), reverse=True)
        return (f"Reuniones guardadas ({len(nuevas)}), de la más nueva a la más vieja:\n"
                + "\n".join("- " + _linea(r) for r in nuevas[:LISTA])
                + ("\n(Hay más: pide una por su número o por su título.)" if len(nuevas) > LISTA else ""))
    r = reunion.halla(todo, cual)
    reunion.toca(r["id"])
    cabeza = "Reunión " + _linea(r)
    if r["acta"]:
        return cabeza + "\n" + _acta_dicha(r) + ("\n(" + r["fallo"] + ")" if r["fallo"] else "")
    if r["estado"] in ("cola", "transcribiendo", "redactando"):
        return cabeza + "\nTodavía se está trabajando en ella: LIV avisará cuando esté el acta."
    if r["fallo"]:
        return cabeza + "\nNo tiene acta: " + r["fallo"]
    return cabeza + "\nTodavía no tiene acta. Se pide en la pestaña Reuniones."


def ensena(cual) -> str:
    """La que ensena la ventana, por su numero o por unas palabras. Devuelve su titulo."""
    r = reunion.halla(reunion.lee(), cual)
    reunion.toca(r["id"])
    return r["titulo"]


def _halladas(todo: dict, busca: str, cual) -> str:
    palabras = [w for w in re.findall(r"[a-z0-9]+", agenda._plano(busca)) if len(w) > 2]
    if not palabras:
        raise Fallo("Dime qué palabras buscar en lo que se dijo.", "REUNION_BUSCA", 400)
    donde = [reunion.halla(todo, cual)] if cual not in (None, "") else sorted(todo["reuniones"], key=lambda r: r["cuando"], reverse=True)
    out = []
    for r in donde:
        if not r["texto"]:
            continue
        dichas = [linea for linea in reunion.texto(r["id"]).splitlines() if all(w in agenda._plano(linea) for w in palabras)]
        if dichas:
            out.append("En " + _linea(r) + ":\n" + "\n".join("  " + linea[:400] for linea in dichas[:HALLA])
                       + (f"\n  (y {len(dichas) - HALLA} veces más)" if len(dichas) > HALLA else ""))
        if len(out) >= 5:
            break
    if not out:
        return f"En lo transcrito de las reuniones no sale «{reunion.limpio(busca, 60)}»."
    return "\n".join(out)


# ───── En papel ─────

def _documento(r: dict) -> str:
    """El acta como se escribe en un Word."""
    acta, p = r["acta"], reunion.su_proyecto(r)
    lineas = [f"# Acta: {r['titulo']}", "",
              f"**Fecha:** {reunion.dia_largo(r)}" + (f" · **Duración:** {reunion.cuanto_dura(r['dura'])}" if r["dura"] else "")]
    if p:
        lineas.append(f"**Proyecto:** {p['nombre']}" + (f" ({p['cliente']})" if p["cliente"] else ""))
    if not r["aprobada"]:
        faltan = sum(1 for x in aprueba_acta.sus_puntos(r)[1]["puntos"] if x["estado"] == "revisar")
        lineas.append("**Estado:** borrador, sin aprobar" + (f". Por revisar: {faltan} de {len(acta['acuerdos']) + len(acta['pendientes'])} puntos" if faltan else ""))
    if acta["asistentes"]:
        lineas.append("**Asistentes:** " + ", ".join(acta["asistentes"]))
    if acta["resumen"]:
        lineas += ["", "## Resumen", "", acta["resumen"]]
    if acta["temas"]:
        lineas += ["", "## Temas tratados"]
        for t in acta["temas"]:
            lineas += ["", f"### {t['tema']}", "", t["dicho"]]
    if acta["acuerdos"]:
        lineas += ["", "## Acuerdos", ""] + [f"{i}. {a}" for i, a in enumerate(acta["acuerdos"], 1)]
    if acta["pendientes"]:
        celda = lambda v: str(v).replace("|", "/")                                        # noqa: E731
        lineas += ["", "## Pendientes", "", "| Qué | Quién | Para cuándo |", "|---|---|---|"]
        for q in acta["pendientes"]:
            cuando = agenda.fecha_larga(dt.date.fromisoformat(q["cuando"])) if q["cuando"] else ""
            lineas.append(f"| {celda(q['que'])} | {celda(q['quien'])} | {cuando} |")
    if acta["dudas"]:
        lineas += ["", "## Por confirmar", ""] + [f"- {d}" for d in acta["dudas"]]
    lineas += ["", "*Acta levantada por LIV a partir de la grabación de la reunión.*"]
    return "\n".join(lineas)


def _nombre_word(r: dict) -> str:
    # Lo que Windows no deja en un nombre, fuera: «Obra: planta 2» no puede dejar dos espacios.
    titulo = " ".join(re.sub(r'[<>:"/\\|?*]+', " ", r["titulo"]).split())
    return f"Acta - {titulo} - {reunion.momento(r):%Y-%m-%d}.docx"


def a_word(n: int, al_tocar=None) -> dict:
    """Guardar el acta en un Word, en Documentos\\LIV, y abrirlo."""
    r = reunion.una(reunion.lee(), n)
    if not r["acta"]:
        raise Fallo("Esa reunión todavía no tiene acta.", "REUNION_SIN_ACTA", 409)
    ya = r["hechas"]["word"]
    if ya and Path(ya).is_file():
        destino = Path(ya)
    else:
        destino, _nota = archivos.deja(_nombre_word(r), _documento(r), al_tocar, proyecto=(reunion.su_proyecto(r) or {}).get("nombre", ""))
        with reunion.CERROJO:
            todo = reunion.lee()
            reunion.una(todo, n)["hechas"]["word"] = str(destino)
            reunion.guarda(todo)
    try:
        pc._lanza(str(destino), destino.name)
    except Fallo:
        pass                                     # guardado esta; si no se abre solo, se dice donde quedo
    return {"word": str(destino), "nombre": destino.name}


def al_correo(n: int) -> dict:
    """Poner el Word del acta para adjuntar al proximo correo. Lo hace la persona, con un clic."""
    r = reunion.una(reunion.lee(), n)
    if not r["acta"]:
        raise Fallo("Esa reunión todavía no tiene acta.", "REUNION_SIN_ACTA", 409)
    return correo.adjunta(_nombre_word(r), redacta.word(_documento(r)))


# ───── Lo que ensena la ventana ─────

def _se_oye(ruta: Path | None) -> bool:
    """Si el navegador sabe con ese audio, y no pesa tanto que llene la memoria."""
    try:
        return ruta is not None and ruta.suffix.lower() in NAVEGADOR and ruta.stat().st_size <= OIR
    except OSError:
        return False


def oye(n: int) -> tuple[bytes, str]:
    """El audio de una reunion, para oirlo en la ventana."""
    ruta = reunion.su_audio(reunion.una(reunion.lee(), n))
    if ruta is None:
        raise Fallo("El audio de esa reunión ya no está.", "REUNION_SIN_AUDIO", 404)
    if not _se_oye(ruta):
        raise Fallo("Ese audio no se puede oír aquí: ábrelo con el programa de sonido de tu PC.", "REUNION_AUDIO", 415)
    try:
        return ruta.read_bytes(), reunion.SUENAN[ruta.suffix.lower()]
    except OSError as exc:
        raise Fallo(f"No he podido leer el audio ({type(exc).__name__}).", "REUNION_DISCO", 502) from exc


def abre_audio(n: int) -> dict:
    """Oir la grabacion con el programa de sonido de este PC."""
    ruta = reunion.su_audio(reunion.una(reunion.lee(), n))
    if ruta is None:
        raise Fallo("El audio de esa reunión ya no está.", "REUNION_SIN_AUDIO", 404)
    pc._lanza(str(ruta), "el audio")
    return {"abierto": True}


def proximas(ahora: dt.datetime) -> list[dict]:
    """Las citas con hora de los proximos dias, para grabarlas con su titulo y su proyecto ya puestos."""
    abiertos, salen, vistas = [p for p in proyectos._todo()["proyectos"] if p["estado"] != "cerrado"], [], set()
    for inicio, fin, c in agenda._entre(agenda._todo()["citas"], ahora, ahora + dt.timedelta(days=PROXIMAS)):
        if not c["hora"] or c["id"] in vistas:
            continue
        vistas.add(c["id"])
        dicho = " ".join((c["titulo"], c["lugar"], c["notas"]))
        suyo = next((p for p in abiertos if any(x[2]["id"] == c["id"] for x in proyectos._citas(p, ahora, 50))), None)
        salen.append({"n": c["id"], "titulo": c["titulo"][:reunion.TITULO], "cuando": tareas._corto(inicio.date().isoformat(), ahora.date()), "hora": f"{inicio:%H:%M}",
                      "dura": reunion.cuanto_dura(int((fin - inicio).total_seconds())), "lugar": "" if suyo and c["lugar"] == suyo["nombre"] else c["lugar"], "proyecto": suyo["id"] if suyo else 0,
                      "nombre": suyo["nombre"] if suyo else "", "llamada": bool(LLAMADA.search(dicho))})
        if len(salen) >= 8:
            break
    return salen


def _avance(r: dict):
    va = transcribe.VA.get(r["id"])
    if r["estado"] != "transcribiendo" or not va:
        return None
    de = va["de"] or r["dura"]
    return {"va": va["va"], "de": de, "parte": round(min(1.0, va["va"] / de), 3) if de else None}


def fila(r: dict, hoy: dt.date) -> dict:
    return {"id": r["id"], "titulo": r["titulo"], "cuando": reunion.dia_corto(r, hoy), "dura": reunion.cuanto_dura(r["dura"]),
            "proyecto": reunion.nombre_proyecto(r), "estado": r["estado"], "dicho": reunion.ESTADOS[r["estado"]],
            "fallo": bool(r["fallo"]) and r["estado"] != "lista", "avance": _avance(r), "aprobada": r["aprobada"]}


def eventos(suyas: list[dict], hoy: dt.date) -> list[dict]:
    """Las reuniones con acta de un proyecto, como un hecho mas de su bitacora: con su dia, quien estuvo y el resumen. Se sacan de la
    reunion cada vez: si cambia de proyecto o se corrige su acta, aqui tambien; y si se borra, no queda nada suyo."""
    salen = []
    for r in suyas:
        if r["acta"]:
            a = r["acta"]
            pie = "" if r["aprobada"] else "Acta sin revisar todavía."
            con = "Con " + ", ".join(a["asistentes"]) + "." if a.get("asistentes") else ""
            salen.append({"k": 0, "reunion": r["id"], "titulo": r["titulo"], "t": r["cuando"], "cuando": reunion.dia_corto(r, hoy),
                          "texto": " ".join(x for x in (a.get("resumen") or "", con, pie) if x)})
    return salen


def _de_contactos(asistentes: list[str]) -> list[dict]:
    """Los asistentes, y cual de los contactos es cada uno, si su nombre entero esta."""
    from . import contactos
    gente = [(contactos._palabras(c["nombre"]), c["id"]) for c in contactos._todo()["contactos"]]
    salen = []
    for a in asistentes:
        dichas = contactos._palabras(a)
        suyo = next((n for p, n in gente if len(p) > 1 and any(dichas[i:i + len(p)] == p for i in range(len(dichas)))), 0)
        salen.append({"nombre": a, "n": suyo})
    return salen


def _ficha(r: dict, hoy: dt.date) -> dict:
    ruta = reunion.su_audio(r)
    acta = r["acta"]
    if acta:
        acta = {**acta, "pendientes": [
            {**p, "dia": (f"{agenda.DIAS[d.weekday()][:3]} {d.day} {agenda.MESES[d.month - 1][:3]}"
                          + (f" {d.year}" if d.year != hoy.year else "")) if p["cuando"] else ""}
            for p in acta["pendientes"] for d in [dt.date.fromisoformat(p["cuando"]) if p["cuando"] else hoy]]}
        try:
            reg = aprueba_acta.sus_puntos(r, True)[1]
        except Fallo as exc:                     # sin poder guardarlo no hay marca que valga: el acta se ve, pero no se aprueba
            acta.update(puntos=None, sueltos=[], sena="", no_guarda=str(exc))
            reg = {"puntos": []}
        else:
            acta.update(puntos={lista: [acuerdos.vista(p, hoy, reunion.que_obra(r)) for p in reg["puntos"] if p["clase"] == clase] for clase, lista in acuerdos.CLASES.items()},
                        sueltos=[acuerdos.vista_suelto(p, hoy) for p in reg["sueltos"]], sena=aprueba_acta.version(r, reg))
    word = r["hechas"]["word"]
    return {**fila(r, hoy), "n_proyecto": r["proyecto"] if reunion.su_proyecto(r) else 0, "origen": r["origen"],
            "largo": reunion.dia_largo(r), "acta": acta, "texto": r["texto"], "hablantes": r["hablantes"],
            "a_medias": r["a_medias"], "cortada": r["cortada"], "aviso": r["fallo"],
            "motor": (reunion.MOTORES.get(r["motor"], "") + (f" ({r['oido']})" if r["oido"] and r["motor"] == "pc" else "")),
            "audio": {"hay": ruta is not None, "pesa": reunion.cuanto_pesa(r["bytes"]) if r["bytes"] else "",
                      "fuera": bool(r["ruta"]), "aqui": _se_oye(ruta)},
            "segundos": r["dura"], "carpeta": bool((reunion.su_proyecto(r) or {}).get("carpeta")),
            "gente": _de_contactos(acta["asistentes"] if acta else []),
            "gasto": {"usd": r["gasto"]["usd"], "creditos": r["gasto"]["creditos"]},
            "bitacora": bool(acta) and not aprueba_acta.por_anotar(r, reg) and (r["hechas"]["bitacora"] or any(p["anotado"] for p in reg["puntos"])),
            "por_anotar": len(aprueba_acta.por_anotar(r, reg)) if acta else 0, "word": Path(word).name if word and Path(word).is_file() else "",
            "en_ello": r["id"] in procesa_reunion.EN_ELLO}


def panel(elegida=None, visto=None, ahora: dt.datetime | None = None) -> dict:
    """Lo que pinta la pestaña Reuniones: la lista y la ficha de una. De cual: la que LIV acaba de
    mirar o tocar si la ventana aun no lo sabia (`visto` es la ultima vez que supo); si no, la que
    la ventana tenia elegida; si no, la mas nueva."""
    hoy = (ahora or dt.datetime.now()).date()
    graba_reunion.recoge()
    todo = reunion.lee()
    lista = sorted(todo["reuniones"], key=lambda r: (r["cuando"], r["id"]), reverse=True)
    por_numero = {x["id"]: x for x in lista}
    try:
        pedida = int(elegida)
    except (TypeError, ValueError):
        pedida = None
    if reunion.ULTIMA["n"] in por_numero and str(visto) != str(reunion.ULTIMA["vez"]):
        r = por_numero[reunion.ULTIMA["n"]]
    else:
        r = por_numero.get(pedida) or (lista[0] if lista else None)
    grabando = next((x["id"] for x in lista if x["estado"] == "grabando"), 0)
    try:
        con_correo = correo.cuenta() is not None
    except Exception:                          # noqa: BLE001
        con_correo = False
    principal = encargos._PRINCIPAL[0]() if encargos._PRINCIPAL[0] else None
    return {"vez": reunion.ULTIMA["vez"], "reuniones": [fila(x, hoy) for x in lista], "ficha": _ficha(r, hoy) if r else None,
            "motores": transcribe.motores(), "grabando": grabando, "proximas": proximas(ahora or dt.datetime.now()),
            "proyectos": [{"id": p["id"], "nombre": p["nombre"]} for p in proyectos._todo()["proyectos"] if p["estado"] != "cerrado"],
            "correo": con_correo, "claude": bool(principal is not None and (principal._cliente or nube.hay_clave())),
            "pesan": reunion.cuanto_pesa(sum(x["bytes"] for x in lista if x["audio"])) if any(x["audio"] and x["bytes"] for x in lista) else ""}


def resumen() -> dict:
    """Lo que cabe en la insignia de la pestaña: si se esta grabando y cuantas se estan trabajando."""
    todo = reunion.lee()
    return {"grabando": next((r["id"] for r in todo["reuniones"] if r["estado"] == "grabando"), 0),
            "en_ello": sum(1 for r in todo["reuniones"] if r["estado"] in ("cola", "transcribiendo", "redactando")),
            "total": len(todo["reuniones"])}
