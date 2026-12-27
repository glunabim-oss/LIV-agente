"""El servidor MCP de Dalux: leer las obras, las incidencias y los archivos de Dalux Build, para LIV.

    proyectos       las obras a las que llega la llave
    resumen         como va una obra: incidencias por estado, por empresa, vencidas y sin mover
    incidencias     la lista, filtrada
    incidencia      una, con su historia y sus fotos
    foto            una foto de una incidencia
    formularios     protocolos y controles, abiertos y cerrados
    archivos        planos, modelos y documentos, con su revision
    bajar_archivo   dejar uno en Documentos\\LIV\\Dalux (pide permiso en LIV)

En Dalux solo se lee. Su API (la 4.16, de diciembre de 2026) no tiene con que crear, contestar ni
cerrar una incidencia, asi que aqui no hay ninguna herramienta que lo aparente.

El estado de una incidencia no viene en la incidencia: viene en la lista de cambios de la obra. Aqui se
pone cada cambio encima del anterior, por fecha, y lo que queda es como esta hoy.

La llave la guarda LIV cifrada y se lee en cada llamada; solo viaja a direcciones de dalux.com. Tambien
vale para otros asistentes: es un servidor MCP normal, por stdio.
"""
from __future__ import annotations

import datetime as dt
import http.client
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from pathlib import Path

from . import archivos, correo, llaves, medida, pc
from .errores import Fallo

REVISADA = "4.16"
# Cada servicio de Dalux lleva su version delante, y cambian casi en cada entrega: estan todas aqui.
OBRAS = "/6.0/projects"
OBRA = "/6.0/projects/{obra}"
PERSONAS = "/1.2/projects/{obra}/users"
EMPRESAS = "/3.1/projects/{obra}/companies"
PAQUETES = "/1.0/projects/{obra}/workpackages"
TAREAS = "/5.2/projects/{obra}/tasks"
CAMBIOS = "/3.0/projects/{obra}/tasks/changes"
FOTOS = "/1.1/projects/{obra}/tasks/attachments"
FORMULARIOS = "/2.3/projects/{obra}/forms"
AREAS = "/5.1/projects/{obra}/file_areas"
CARPETAS = "/5.1/projects/{obra}/file_areas/{area}/folders"
ARCHIVOS = "/6.1/projects/{obra}/file_areas/{area}/files"
CONTENIDO = "/2.0/projects/{obra}/file_areas/{area}/files/{archivo}/revisions/{revision}/content"

ESPERA = 40                       # segundos por peticion
PLAZO = 100                       # por lista entera: algo menos de lo que LIV espera (enlaces.llama)
FRESCO = 120                      # segundos que vale una lista ya bajada
JSON_CABE = 40 * 1024 * 1024
FOTO_CABE = 3_500_000             # lo que cabe en un mensaje a Claude, ya en base64
QUIETA = 14                       # dias sin un cambio para decir que una incidencia esta parada
CLASES = {"task": "tarea", "approval": "aprobación", "safetyissue": "seguridad", "safetyobservation": "observación de seguridad",
          "goodpractice": "buena práctica"}
ACCIONES = {"approve": "aprobada", "assign": "asignada", "complete": "completada", "reject": "rechazada",
            "update": "cambiada", "other": "otro cambio"}
# El estado es un texto libre de cada empresa. Estas palabras son las que se cuentan como cerradas, y se dice cuales han sido.
CERRADA = re.compile(r"\b(closed|cerrad[ao]s?|completed|completad[ao]s?|complet[ao]s?|approved|aprobad[ao]s?|finali[sz]ed|finalizad[ao]s?|"
                     r"terminad[ao]s?|done|resolved|resuelt[ao]s?|accepted|aceptad[ao]s?|anulad[ao]s?|cancell?ed|cancelad[ao]s?)\b")
# Delante de una de esas palabras, estas dicen que todavia no: «no cerrada», «to be approved», «parcialmente completada».
NIEGA = re.compile(r"\b(no|not|sin|por|nunca|never|be|ser|parcialmente|partially|pendiente|pending)$")
SIN_ESTADO = ("desconocido", "sin estado", "sin estado conocido", "(sin dato)")
IMAGENES = ((b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"), (b"GIF8", "gif"))
_GUARDADO: dict[str, tuple[float, list]] = {}
_CERROJO = threading.RLock()
_PROBADA = [""]                   # la direccion con la que ya se ha entrado en una obra


# ───── Hablar con Dalux ───────────────────────────────────────────────

def es_dalux(direccion: str) -> bool:
    """Si es una direccion a la que se le puede ensenar la llave."""
    try:
        trozos = urllib.parse.urlsplit(str(direccion))
        sitio = (trozos.hostname or "").lower().rstrip(".")
        return trozos.scheme == "https" and trozos.port in (None, 443) and not trozos.username and sitio.endswith(".dalux.com")
    except ValueError:
        return False


def direccion(dicha) -> str:
    """La direccion de la API que copia la persona, limpia, o por que no vale."""
    texto = str(dicha or "").strip().strip("\"'<>").rstrip("/")
    if texto and "://" not in texto:
        texto = "https://" + texto
    texto = re.sub(r"/\d+\.\d+(/.*)?$", "", texto.split("?")[0].split("#")[0])     # si la copian con un servicio detras
    if not es_dalux(texto):
        raise Fallo("Esa no es la dirección de la API de Dalux: empieza por https:// y es de dalux.com. Está en Dalux, en los "
                    "ajustes de la empresa, junto a las identidades de API.", "DALUX_DIRECCION", 400)
    return texto


class _Salto(urllib.request.HTTPRedirectHandler):
    """Si Dalux manda a otro sitio a por un archivo, se va sin la llave."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise Fallo("Dalux ha mandado a una dirección sin cifrar y no he seguido.", "DALUX_SALTO", 502)
        nueva = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nueva is not None and es_dalux(newurl):
            nueva.add_unredirected_header("X-API-KEY", _llave())
        return nueva


def _llave() -> str:
    llave = llaves.saca("dalux", "token")
    if not llave:
        raise Fallo("Falta la llave de Dalux. Ponla en «Conexiones».", "DALUX_LLAVE", 409)
    return llave


def _base() -> str:
    base = str(llaves.lee("dalux").get("base") or "")
    if not es_dalux(base):
        raise Fallo("Falta la dirección de la API de Dalux. Ponla en «Conexiones».", "DALUX_DIRECCION", 409)
    return base


def _abre(url: str, acepta: str = "application/json"):
    """Una peticion GET, siempre GET, con la llave solo si va a Dalux."""
    if not es_dalux(url):
        raise Fallo("Dalux ha dado una dirección que no es suya y no la he abierto.", "DALUX_SALTO", 502)
    pedido = urllib.request.Request(url, headers={"Accept": acepta, "User-Agent": "LIV"})
    pedido.add_unredirected_header("X-API-KEY", _llave())      # «unredirected»: no se copia sola a otro sitio
    try:
        return urllib.request.build_opener(_Salto).open(pedido, timeout=ESPERA)
    except urllib.error.HTTPError as exc:
        raise _porque(exc) from None
    except (urllib.error.URLError, OSError) as exc:
        raise Fallo(f"No he podido llegar a Dalux ({type(getattr(exc, 'reason', exc)).__name__}).", "DALUX_RED", 502) from None


def _porque(exc: urllib.error.HTTPError) -> Fallo:
    try:
        dicho = json.loads(exc.read(200_000).decode("utf-8", "replace"))
    except (OSError, ValueError):
        dicho = {}
    dicho = dicho if isinstance(dicho, dict) else {}
    codigo = str(dicho.get("errorCode") or "")
    suyo = " ".join(str(dicho.get("message") or "").split())[:200]
    if exc.code == 401:
        return Fallo("Dalux no acepta la llave: está mal copiada, ha caducado o la han retirado. Pon otra en «Conexiones».",
                     "DALUX_LLAVE", 401)
    if exc.code == 403:
        return Fallo("Dalux no deja ver eso en esta obra: le falta el módulo o el permiso a la identidad de API."
                     + (f" Dice: «{suyo}»." if suyo else ""), "DALUX_PERMISO", 403)
    if exc.code == 404:
        return Fallo("Dalux dice que no hay nada de eso." if codigo == "E40402" else "Dalux no encuentra eso.",
                     "DALUX_VACIO" if codigo == "E40402" else "DALUX_NADA", 404)
    if exc.code == 429:
        return Fallo("Dalux pide ir más despacio. Espera un minuto y vuelve a pedirlo.", "DALUX_DESPACIO", 429)
    return Fallo(f"Dalux ha contestado con un error {exc.code}." + (f" Dice: «{suyo}»." if suyo else ""), "DALUX_ERROR", 502)


def _pide(url: str) -> dict:
    with _abre(url) as papel:
        crudo = medida.trae(papel, JSON_CABE, "Dalux")
    if len(crudo) > JSON_CABE:
        raise Fallo("La respuesta de Dalux es demasiado grande.", "DALUX_GRANDE", 502)
    try:
        dato = json.loads(crudo.decode("utf-8-sig"))
    except ValueError:
        raise Fallo("Dalux no ha contestado lo que se esperaba. ¿Es esa la dirección de la API?", "DALUX_RARO", 502) from None
    if not isinstance(dato, dict):
        raise Fallo("Dalux no ha contestado lo que se esperaba.", "DALUX_RARO", 502)
    return dato


def _pon(ruta: str, **trozos) -> str:
    return _base() + ruta.format(**{k: urllib.parse.quote(str(v), safe="") for k, v in trozos.items()})


def _lista(ruta: str, **trozos) -> list[dict]:
    """Una lista entera, hoja a hoja. Entera o nada: media lista de cambios daria estados falsos."""
    url = _pon(ruta, **trozos)
    with _CERROJO:
        hay = _GUARDADO.get(url)
        if hay and time.monotonic() - hay[0] < FRESCO:
            return hay[1]
        sale, vistas, hoja, limite = [], {url}, url, time.monotonic() + PLAZO
        while True:
            try:
                dato = _pide(hoja)
            except Fallo as fallo:
                if fallo.code == "DALUX_VACIO":   # «no hay ninguna» llega como un error
                    break
                raise
            for x in dato.get("items") or []:
                if isinstance(x, dict):           # unas listas traen {data, links} y otras la cosa a secas
                    sale.append(x["data"] if isinstance(x.get("data"), dict) else x)
            lazos = {str(z.get("rel")): str(z.get("href") or "") for z in dato.get("links") or [] if isinstance(z, dict)}
            sigue = urllib.parse.urljoin(hoja, lazos.get("nextPage") or "") if lazos.get("nextPage") else ""
            # En las listas que se actualizan, la ultima hoja se senala a si misma como siguiente.
            if not sigue or lazos.get("nextPage") == lazos.get("self") or sigue in vistas:
                break
            if time.monotonic() > limite:
                raise Fallo(f"Esa lista es muy larga y no ha dado tiempo a traerla entera (iba por {len(sale)}). No te doy media, "
                            "porque los números no cuadrarían.", "DALUX_LENTO", 504)
            vistas.add(sigue)
            hoja = sigue
        _GUARDADO[url] = (time.monotonic(), sale)
        return sale


def _quiza(ruta: str, **trozos) -> list[dict]:
    """Una lista que ayuda pero no hace falta: si la llave no llega a ella, vacia."""
    try:
        return _lista(ruta, **trozos)
    except Fallo as fallo:
        if fallo.code in ("DALUX_PERMISO", "DALUX_NADA"):
            return []
        raise


# ───── Fechas y nombres ─────────────────────────────────────────────

def _momento(texto) -> dt.datetime | None:
    try:
        cuando = dt.datetime.fromisoformat(str(texto or ""))
    except ValueError:
        return None
    return cuando if cuando.tzinfo else cuando.replace(tzinfo=dt.timezone.utc)


def _dia(texto) -> str:
    """El dia, en la hora de aqui."""
    cuando = _momento(texto)
    if cuando is None:
        return ""
    return str(texto)[:10] if len(str(texto)) == 10 else cuando.astimezone().date().isoformat()


def _limpio(dato: dict) -> dict:
    return {k: v for k, v in dato.items() if v not in (None, "", [], {})}


def _tope(n, mas: int, de_fabrica: int) -> int:
    try:
        return max(1, min(int(n), mas))
    except (TypeError, ValueError):
        return de_fabrica


def _obras() -> list[dict]:
    todas = [o for o in _lista(OBRAS) if o.get("projectId")]
    base = _base()
    if todas and _PROBADA[0] != base:
        # Con la direccion de otra empresa las obras salen, pero ninguna se abre. Se mira una vez.
        try:
            _pide(_pon(OBRA, obra=todas[0]["projectId"]))
        except Fallo as fallo:
            if fallo.code == "DALUX_NADA":
                raise Fallo("La llave vale, pero las obras no se abren: la dirección de la API no es la de tu empresa. Cópiala de "
                            "los ajustes de la empresa en Dalux.", "DALUX_DIRECCION", 409) from None
            if fallo.code != "DALUX_PERMISO":
                raise
        _PROBADA[0] = base
    return todas


def _obra(dicho) -> dict:
    """La obra que se dice: por su nombre, su numero o su identificador."""
    busca, todas = pc.plano(str(dicho or "")).strip(), _obras()
    if not busca:
        raise Fallo("Falta decir qué obra. Las que hay, con `proyectos`.", "DALUX_OBRA", 400)
    for vale in (lambda o: str(o["projectId"]) == str(dicho).strip(),
                 lambda o: busca in (pc.plano(str(o.get("projectName") or "")), pc.plano(str(o.get("number") or ""))),
                 lambda o: all(p in pc.plano(f"{o.get('projectName') or ''} {o.get('number') or ''}") for p in busca.split())):
        suyas = [o for o in todas if vale(o)]
        if len(suyas) == 1:
            return suyas[0]
        if suyas:
            raise Fallo("Hay varias obras así: " + "; ".join(str(o.get("projectName") or o["projectId"])[:80] for o in suyas[:8])
                        + ". Di cuál.", "DALUX_OBRA", 409)
    raise Fallo(f"No veo ninguna obra «{str(dicho)[:60]}» con esta llave. Mira las que hay con `proyectos`.", "DALUX_OBRA", 404)


class _Gente:
    """Quien es quien en una obra. Solo nombres y empresas: los correos no hacen falta."""

    def __init__(self, obra: str):
        self.negada = False
        try:
            personas = _lista(PERSONAS, obra=obra)
        except Fallo as fallo:
            if fallo.code not in ("DALUX_PERMISO", "DALUX_NADA"):
                raise
            personas, self.negada = [], True
        self.empresas = {str(e.get("companyId")): str(e.get("name") or "") for e in _quiza(EMPRESAS, obra=obra)}
        self.personas, self.de = {}, {}
        for p in personas:
            quien = str(p.get("userId"))
            self.personas[quien] = " ".join(f"{p.get('firstName') or ''} {p.get('lastName') or ''}".split())
            self.de[quien] = self.empresas.get(str(p.get("companyId")), "")
        self.paquetes = {str(p.get("workpackageId")): p for p in _quiza(PAQUETES, obra=obra)}

    def persona(self, dato) -> str:
        quien = str((dato or {}).get("userId") or "") if isinstance(dato, dict) else ""
        no = "alguien: Dalux no deja ver quién con esta llave" if self.negada else "alguien que no está en la lista de la obra"
        return (self.personas.get(quien) or no) if quien else ""

    def empresa(self, responsable, paquete) -> str:
        quien = str((responsable or {}).get("userId") or "") if isinstance(responsable, dict) else ""
        return self.de.get(quien) or self.empresas.get(str((self.paquetes.get(str(paquete)) or {}).get("companyId")), "")


# ───── Las incidencias ────────────────────────────────────────────

def _sitio(donde) -> str:
    """Edificio, nivel, recinto, plano: lo que haya, en una linea."""
    donde = donde if isinstance(donde, dict) else {}
    trozos = [str((donde.get(k) or {}).get("name") or "") for k in ("building", "level", "room")]
    trozos += [str((z.get("zone") or {}).get("name") or "") for z in donde.get("zones") or [] if isinstance(z, dict)]
    return " · ".join(dict.fromkeys(t for t in trozos if t))


def _valor(v, gente: _Gente) -> str:
    if not isinstance(v, dict):
        return ""
    otro = v.get("relation") if isinstance(v.get("relation"), dict) else {}      # el campo senala a una persona o a una empresa
    if otro:
        return gente.persona(otro) or gente.empresas.get(str(otro.get("companyId")), "") or "algo que no sé leer"
    if v.get("datetime") and _momento(v["datetime"]):
        return _momento(v["datetime"]).astimezone().strftime("%Y-%m-%d %H:%M")
    for campo in ("text", "date", "datetime", "number", "integer"):
        if v.get(campo) is not None:
            return str(v[campo])
    return str((v.get("reference") or {}).get("value") or "")


def _campos(dato, gente: _Gente) -> dict:
    """Los campos propios de la empresa: nombre y valor."""
    sale = {}
    for campo in ((dato or {}).get("items") or []) if isinstance(dato, dict) else []:
        valores = [t for t in (_valor(v, gente) for v in campo.get("values") or []) if t]
        if valores:
            sale[str(campo.get("name") or campo.get("key") or "?")] = medida.corta(", ".join(valores), 400)
    return sale


def _estados(obra: str) -> dict[str, dict]:
    """Como esta cada incidencia hoy: sus cambios, uno encima de otro, del mas viejo al mas nuevo."""
    por: dict[str, list] = {}
    for cambio in _lista(CAMBIOS, obra=obra):
        por.setdefault(str(cambio.get("taskId")), []).append(cambio)
    nunca, sale = dt.datetime.min.replace(tzinfo=dt.timezone.utc), {}
    for cual, cambios in por.items():
        cambios.sort(key=lambda c: _momento(c.get("timestamp")) or nunca)
        hoy: dict = {"cambios": cambios, "ultimo": cambios[-1].get("timestamp")}
        for cambio in cambios:
            campos = cambio.get("fields") if isinstance(cambio.get("fields"), dict) else {}
            for suyo, nuestro in (("title", "titulo"), ("status", "estado"), ("assignedTo", "rol"), ("workpackageId", "paquete"),
                                  ("currentResponsible", "responsable")):
                if campos.get(suyo) not in (None, ""):
                    hoy[nuestro] = campos[suyo]
            for suyo, nuestro in (("deadline", "vence"), ("location", "sitio")):
                dato = campos.get(suyo)
                if isinstance(dato, dict):
                    if dato.get("empty") is True:
                        hoy[nuestro] = {}         # lo han quitado: no vale el de antes
                    elif dato.get("value") is not None:
                        hoy[nuestro] = dato["value"]
        sale[cual] = hoy
    return sale


def cerrada(estado) -> bool | None:
    """Si ese estado suena a terminado. Sin estado no se sabe."""
    texto = pc.plano(str(estado or "")).strip()
    if not texto:
        return None
    if re.match(r"(pendiente|pending|falta)\b", texto):
        return False
    return any(not NIEGA.search(texto[:m.start()].rstrip()) for m in CERRADA.finditer(texto))


def _donde(ahora: dict, tarea: dict) -> dict:
    """Donde esta hoy: lo que dice su ultimo cambio y, si no se ha movido, lo de siempre."""
    sitio = ahora["sitio"] if "sitio" in ahora else tarea.get("location")
    return sitio if isinstance(sitio, dict) else {}


def _todas(obra: str) -> list[dict]:
    """Las incidencias de una obra, cada una como esta hoy."""
    gente, hoy, sale = _Gente(obra), _estados(obra), []
    fecha = dt.date.today().isoformat()
    for t in _lista(TAREAS, obra=obra):
        cual = str(t.get("taskId"))
        ahora = hoy.get(cual, {})
        estado, vence = str(ahora.get("estado") or ""), str(ahora.get("vence") or "")[:10]
        cierre = cerrada(estado)
        clase = str(t.get("usage") or "")
        rol = ahora.get("rol") if isinstance(ahora.get("rol"), dict) else {}
        movida = str(ahora.get("ultimo") or t.get("created") or "")
        sale.append({
            "id": cual, "numero": str(t.get("number") or ""), "asunto": medida.corta(ahora.get("titulo") or t.get("subject"), 200),
            "clase": CLASES.get(clase.lower(), clase), "tipo": str((t.get("type") or {}).get("name") or ""),
            "estado": estado, "cerrada": cierre, "responsable": gente.persona(ahora.get("responsable")) or str(rol.get("roleName") or ""),
            "empresa": gente.empresa(ahora.get("responsable"), ahora.get("paquete")), "vence": vence,
            "vencida": bool(vence and vence < fecha and cierre is False),
            "sitio": _sitio(_donde(ahora, t)), "creada": _dia(t.get("created")), "movida": _dia(movida)})
    return sale


def _cuentas(filas, campo: str, tope: int = 12) -> dict:
    suma = Counter(str(f.get(campo) or "(sin dato)") for f in filas)
    sale = dict(suma.most_common(tope))
    if len(suma) > tope:
        sale["(otros)"] = sum(suma.values()) - sum(sale.values())
    return sale


NOTA = ("El estado sale de la lista de cambios de Dalux. Se cuentan como cerradas las que su estado lo dice con palabras "
        "(«cerrada», «aprobada», «completada»…); si tu empresa usa otras, fíjate en el nombre del estado.")


FORMA = {"open": "abierto", "closed": "cerrado"}


def proyectos() -> dict:
    with _CERROJO:
        _GUARDADO.pop(_pon(OBRAS), None)          # se pregunta de verdad: con esto se comprueba que la llave sigue valiendo
    todas = [_limpio({
        "nombre": o.get("projectName"), "numero": o.get("number"), "id": o["projectId"], "direccion": o.get("address"),
        "tipo": {"building": "edificio", "infrastructure": "infraestructura"}.get(str(o.get("type")), o.get("type")),
        "creada": _dia(o.get("created")), "cierre": _dia(o.get("closing")),
        "modulos": [f"{m.get('type')} {m.get('tier') or ''}".strip() + (f" ({m['restriction']})" if m.get("restriction") else "")
                    for m in o.get("modules") or [] if isinstance(m, dict)]}) for o in _obras()]
    n = medida.caben(todas, {}, len(todas))
    return {"cuantas": len(todas), **({"quedan": len(todas) - n, "ojo": "No caben todas: pide una por su nombre o su número."} if n < len(todas) else {}),
            "obras": todas[:n]}


def resumen(proyecto) -> dict:
    """Los numeros de una obra, para un informe."""
    obra = _obra(proyecto)
    filas = _todas(obra["projectId"])
    abiertas = [f for f in filas if f["cerrada"] is False]         # las de estado desconocido van aparte: no son ni unas ni otras
    sin_estado = sum(f["cerrada"] is None for f in filas)
    hoy = dt.date.today()
    hace = lambda dias: (hoy - dt.timedelta(days=dias)).isoformat()      # noqa: E731
    estados = {e: {"cuantas": n, "cuenta_como": "varios" if e == "(otros)" else
                   {True: "cerrada", False: "abierta", None: "sin estado"}[cerrada("" if e == "(sin dato)" else e)]}
               for e, n in _cuentas(filas, "estado", 30).items()}
    try:
        papeles = {str(f.get("formId")): f for f in _lista(FORMULARIOS, obra=obra["projectId"])}.values()
        papeles = _cuentas([{"estado": FORMA.get(str(f.get("status")), f.get("status"))} for f in papeles if f.get("deleted") is not True], "estado")
    except Fallo as fallo:
        if fallo.code not in ("DALUX_PERMISO", "DALUX_NADA"):
            raise
        papeles = "Dalux no deja verlos con esta llave"
    return _limpio({
        "obra": obra.get("projectName"), "fecha": hoy.isoformat(), "incidencias": len(filas), "abiertas": len(abiertas),
        "cerradas": sum(f["cerrada"] is True for f in filas), "sin_estado_conocido": sin_estado, "vencidas": sum(f["vencida"] for f in filas),
        "sin_fecha_limite": sum(not f["vence"] for f in abiertas),
        f"sin_mover_en_{QUIETA}_dias": sum(bool(f["movida"]) and f["movida"] < hace(QUIETA) for f in abiertas),
        "creadas_en_7_dias": sum(f["creada"] >= hace(7) for f in filas if f["creada"]), "por_estado": estados,
        "abiertas_por_clase": _cuentas(abiertas, "clase"), "abiertas_por_tipo": _cuentas(abiertas, "tipo"),
        "abiertas_por_empresa": _cuentas(abiertas, "empresa"), "abiertas_por_responsable": _cuentas(abiertas, "responsable"),
        "formularios": papeles, "nota": NOTA})


def _desde(texto) -> str:
    if texto in (None, ""):
        return ""
    cuando = _momento(texto)
    if cuando is None:
        raise Fallo("La fecha se escribe como 2026-12-24.", "DALUX_FECHA", 400)
    return cuando.date().isoformat()


def _busca(filas: list[dict], estado="", clase="", responsable="", texto="", vencidas=False, desde="") -> list[dict]:
    tiene = lambda f, busca, *campos: all(p in pc.plano(" ".join(str(f.get(c) or "") for c in campos)) for p in busca.split())  # noqa: E731
    como, desde = pc.plano(str(estado or "")).strip(), _desde(desde)
    if como in ("abierta", "abiertas"):
        filas = [f for f in filas if f["cerrada"] is False]
    elif como in ("cerrada", "cerradas"):
        filas = [f for f in filas if f["cerrada"] is True]
    elif como in SIN_ESTADO:
        filas = [f for f in filas if f["cerrada"] is None]
    elif como:
        filas = [f for f in filas if tiene(f, como, "estado")]
    for busca, campos in ((clase, ("clase", "tipo")), (responsable, ("responsable", "empresa")),
                          (texto, ("numero", "asunto", "sitio", "tipo"))):
        busca = pc.plano(str(busca or "")).strip()
        if busca:
            filas = [f for f in filas if tiene(f, busca, *campos)]
    if vencidas is True:
        filas = [f for f in filas if f["vencida"]]
    return [f for f in filas if f["movida"] >= desde] if desde else filas


def _fila(f: dict) -> dict:
    return _limpio({**{k: v for k, v in f.items() if k not in ("id", "cerrada", "vencida", "creada")}, "numero": f["numero"] or f["id"],
                    "estado": f["estado"] or "desconocido",
                    "vencida": f["vencida"] or None})


def incidencias(proyecto, estado="", clase="", responsable="", texto="", vencidas=False, desde="", tope=40, salta=0) -> dict:
    obra = _obra(proyecto)
    todas = _todas(obra["projectId"])
    filas = _busca(todas, estado, clase, responsable, texto, vencidas, desde)
    filas.sort(key=lambda f: (not f["vencida"], f["vence"] or "9999", f["numero"]))
    tope = _tope(tope, 60, 40)
    salta = max(0, int(salta)) if str(salta).lstrip("-").isdigit() else 0
    if not filas:
        suyos = sorted({f["estado"] or "desconocido" for f in todas})
        return {"obra": obra.get("projectName"), "cuantas": 0, "incidencias": [], **({"estados_que_hay": suyos[:30]} if estado and suyos else {})}
    parte, base = [_fila(f) for f in filas[salta:salta + tope]], {"obra": obra.get("projectName"), "cuantas": len(filas), "nota": NOTA}
    parte = parte[:medida.caben(parte, base, tope)]
    quedan = max(0, len(filas) - salta - len(parte))
    return {**base, **({"quedan": quedan, "sigue_en": f"salta: {salta + len(parte)}"} if quedan else {}), "incidencias": parte}


def _una(obra: str, dicho) -> dict:
    texto = str(dicho or "").strip().lstrip("#")
    suyas = [f for f in _todas(obra) if texto and texto in (f["numero"], f["id"])]
    if not suyas:
        raise Fallo(f"No veo la incidencia «{texto[:40]}» en esa obra.", "DALUX_INCIDENCIA", 404)
    if len(suyas) > 1:
        raise Fallo("Hay varias con ese número: " + "; ".join(f"{f['tipo'] or f['clase']} (id {f['id']})" for f in suyas[:6])
                    + ". Di cuál con su id.", "DALUX_INCIDENCIA", 409)
    return suyas[0]


def _fotos(obra: str, cual: str) -> list[dict] | None:
    """Sus fotos; None si Dalux no deja verlas, que no es lo mismo que no tener."""
    try:
        todas = _lista(FOTOS, obra=obra)
    except Fallo as fallo:
        if fallo.code not in ("DALUX_PERMISO", "DALUX_NADA"):
            raise
        return None
    suyas = [f for f in todas if str(f.get("taskId")) == cual and (f.get("mediaFile") or {}).get("fileDownload")]
    return sorted(suyas, key=lambda f: str(f.get("created") or ""))


def incidencia(proyecto, numero) -> dict:
    """Una, entera: como esta, que le ha pasado y que fotos tiene."""
    obra = _obra(proyecto)
    fila = _una(obra["projectId"], numero)
    gente, historia, hoy = _Gente(obra["projectId"]), [], _estados(obra["projectId"]).get(fila["id"], {})
    for cambio in hoy.get("cambios", []):
        campos = cambio.get("fields") if isinstance(cambio.get("fields"), dict) else {}
        vence = campos.get("deadline") if isinstance(campos.get("deadline"), dict) else {}
        historia.append(_limpio({
            "dia": _dia(cambio.get("timestamp")), "que": ACCIONES.get(str(cambio.get("action")), str(cambio.get("action") or "")),
            "quien": gente.persona(campos.get("modifiedBy")), "dice": medida.corta(cambio.get("description"), 1500), "estado": campos.get("status"),
            "responsable": gente.persona(campos.get("currentResponsible")), "vence": "sin fecha" if vence.get("empty") is True else vence.get("value"),
            "a": str((campos.get("assignedTo") or {}).get("roleName") or "") if isinstance(campos.get("assignedTo"), dict) else "",
            "campos": _campos(campos.get("userDefinedFields"), gente)}))
    suya = next((t for t in _lista(TAREAS, obra=obra["projectId"]) if str(t.get("taskId")) == fila["id"]), {})
    donde = _donde(hoy, suya)
    objeto, plano, fotos = donde.get("bimObject") or {}, donde.get("drawing") or {}, _fotos(obra["projectId"], fila["id"])
    ficha = _limpio({
        "obra": obra.get("projectName"), **_fila(fila), "id": fila["id"], "creada": fila["creada"], "la_creo": gente.persona(suya.get("createdBy")),
        "plano": plano.get("name"), "objeto_del_modelo": " · ".join(str(objeto[k]) for k in ("categoryName", "name") if objeto.get(k)),
        "campos": _campos(suya.get("userDefinedFields"), gente),
        "fotos": "Dalux no deja verlas con esta llave: no sé si tiene" if fotos is None else
                 [_limpio({"foto": n, "nombre": (f["mediaFile"].get("name")), "dia": _dia(f.get("created"))}) for n, f in enumerate(fotos[:60], 1)],
        "mas_fotos": max(0, len(fotos or []) - 60)})
    n = medida.caben(historia[::-1], ficha, len(historia))      # si no cabe toda, se quedan los cambios nuevos
    return {**ficha, **_limpio({"cambios_anteriores": len(historia) - n, "historia": historia[len(historia) - n:]})}


def foto(proyecto, numero, cual=1) -> tuple[bytes, str]:
    obra = _obra(proyecto)
    fila = _una(obra["projectId"], numero)
    suyas = _fotos(obra["projectId"], fila["id"])
    if suyas is None:
        raise Fallo("Dalux no deja ver los adjuntos de esta obra con esta llave: no sé si tiene fotos.", "DALUX_FOTO", 403)
    if not suyas:
        raise Fallo("Esa incidencia no tiene fotos.", "DALUX_FOTO", 404)
    if not str(cual).isdigit() or not 1 <= int(cual) <= len(suyas):
        raise Fallo(f"Tiene {len(suyas)} foto(s): di cuál, del 1 al {len(suyas)}.", "DALUX_FOTO", 404)
    enlace = urllib.parse.urljoin(_base() + "/", str(suyas[int(cual) - 1]["mediaFile"]["fileDownload"]))
    with _abre(enlace, "image/*") as papel:
        crudo = medida.trae(papel, FOTO_CABE, "Dalux")
    if len(crudo) > FOTO_CABE:
        raise Fallo("Esa foto pesa demasiado para enseñártela aquí. Ábrela en Dalux.", "DALUX_FOTO", 413)
    clase = next((c for cabeza, c in IMAGENES if crudo.startswith(cabeza)), "webp" if crudo[:4] == b"RIFF" and crudo[8:12] == b"WEBP" else "")
    if not clase:
        raise Fallo("Ese adjunto no es una imagen. Ábrelo en Dalux.", "DALUX_FOTO", 415)
    return crudo, clase


def formularios(proyecto, estado="", texto="", tope=40) -> dict:
    obra = _obra(proyecto)
    como = pc.plano(str(estado or "")).strip()
    busca, como, sale = pc.plano(str(texto or "")).split(), re.sub(r"[oa]s?$", "", FORMA.get(como, como)), []
    gente = _Gente(obra["projectId"])
    # Lista que se actualiza: si uno viene dos veces, vale el ultimo.
    for f in {str(f.get("formId")): f for f in _lista(FORMULARIOS, obra=obra["projectId"])}.values():
        if f.get("deleted") is True:
            continue
        fila = _limpio({
            "numero": f.get("number") or f.get("formId"), "nombre": (f.get("template") or {}).get("name"),
            "estado": FORMA.get(str(f.get("status")), f.get("status")), "sitio": _sitio(f.get("location")),
            "lo_creo": gente.persona(f.get("createdBy")), "creado": _dia(f.get("created")), "cambiado": _dia(f.get("modified"))})
        if como and not pc.plano(str(fila.get("estado") or "")).startswith(como):
            continue
        if all(p in pc.plano(" ".join(str(v) for v in fila.values())) for p in busca):
            sale.append(fila)
    sale.sort(key=lambda f: str(f.get("cambiado") or f.get("creado") or ""), reverse=True)
    tope = _tope(tope, 80, 40)
    base = {"obra": obra.get("projectName"), "cuantos": len(sale), "por_estado": _cuentas(sale, "estado")}
    n = medida.caben(sale, base, tope)
    return {**base, "quedan": len(sale) - n, "formularios": sale[:n]}


# ───── Los archivos ──────────────────────────────────────────────

def _ruta(carpetas: dict, cual) -> str:
    trozos, vistas = [], set()
    while cual and str(cual) in carpetas and str(cual) not in vistas:
        vistas.add(str(cual))
        trozos.append(str(carpetas[str(cual)].get("folderName") or "?"))
        cual = carpetas[str(cual)].get("parentFolderId")
    return " / ".join(reversed(trozos))


def _papeles(obra: str, area="") -> tuple[list[dict], list[str]]:
    """Los archivos de la obra, con la carpeta en la que estan."""
    areas, busca = [a for a in _lista(AREAS, obra=obra) if a.get("fileAreaId")], pc.plano(str(area or "")).strip()
    nombres = [str(a.get("fileAreaName") or a["fileAreaId"]) for a in areas]
    suyas = [a for a in areas if not busca or busca in pc.plano(str(a.get("fileAreaName") or "")) or str(area).strip() == str(a["fileAreaId"])]
    if busca and not suyas:
        raise Fallo("No hay esa área de archivos. Las que hay: " + "; ".join(nombres) + ".", "DALUX_AREA", 404)
    sale = []
    for a in suyas:
        carpetas = {str(c.get("folderId")): c for c in _lista(CARPETAS, obra=obra, area=a["fileAreaId"])}
        for f in {str(f.get("fileId")): f for f in _lista(ARCHIVOS, obra=obra, area=a["fileAreaId"])}.values():
            if f.get("deleted") is not True:
                sale.append({**f, "area": str(a.get("fileAreaName") or ""), "areaId": str(a["fileAreaId"]), "ruta": _ruta(carpetas, f.get("folderId"))})
    return sale, nombres


def los_archivos(proyecto, texto="", area="", carpeta="", clase="", tope=40) -> dict:
    obra = _obra(proyecto)
    papeles, areas = _papeles(obra["projectId"], area)
    clases = {"documento": "document", "plano": "drawing", "modelo": "model"}
    como, busca, donde = pc.plano(str(clase or "")).rstrip("s"), pc.plano(str(texto or "")).split(), pc.plano(str(carpeta or "")).split()
    suyos = [f for f in papeles if (not como or str(f.get("fileType")) == clases.get(como, como))
             and all(p in pc.plano(str(f.get("fileName") or "")) for p in busca) and all(p in pc.plano(f["ruta"]) for p in donde)]
    suyos.sort(key=lambda f: str(f.get("lastModified") or f.get("uploaded") or ""), reverse=True)
    tope = _tope(tope, 80, 40)
    al_reves = {v: k for k, v in clases.items()}
    base = {"obra": obra.get("projectName"), "areas": areas, "cuantos": len(suyos)}
    lista = [_limpio({
        "nombre": f.get("fileName"), "id": f.get("fileId"), "area": f["area"] if len(areas) > 1 else "", "carpeta": f["ruta"], "version": f.get("version"),
        "clase": al_reves.get(str(f.get("fileType")), f.get("fileType")), "dia": _dia(f.get("lastModified") or f.get("uploaded")),
        "mb": round(int(f["fileSize"]) / 1e6, 1) if str(f.get("fileSize") or "").isdigit() else None}) for f in suyos[:tope]]
    n = medida.caben(lista, base, tope)
    return {**base, "quedan": len(suyos) - n, "archivos": lista[:n]}


_BAJANDO = threading.Lock()


def _en_nombre(texto, si_no: str) -> str:
    # Una barra en el nombre de una obra («Etapa 1/2») no es una carpeta.
    return correo._nombre_limpio(re.sub(r"[\\/]", " ", str(texto or "")).strip() or si_no)


def _hueco(carpeta: Path, nombre: str) -> Path:
    """Un nombre libre, y ya ocupado: dos bajadas a la vez no pueden quedarse con el mismo."""
    base, extension = os.path.splitext(nombre)
    n = 1
    while True:
        ruta = carpeta / (nombre if n == 1 else f"{base} ({n}){extension}")
        try:
            ruta.open("xb").close()
            return ruta
        except FileExistsError:
            n += 1


def bajar(proyecto, archivo) -> dict:
    """Un archivo de Dalux, en una carpeta de la persona. Nunca encima de otro."""
    obra = _obra(proyecto)
    papeles, _areas = _papeles(obra["projectId"])
    dicho = str(archivo or "").strip()
    suyos = [f for f in papeles if str(f.get("fileId")) == dicho] or [f for f in papeles if dicho and pc.plano(str(f.get("fileName") or "")) == pc.plano(dicho)]
    if not suyos:
        raise Fallo(f"No veo «{dicho[:80]}» en esa obra. Búscalo antes con `archivos`.", "DALUX_ARCHIVO", 404)
    if len(suyos) > 1:
        raise Fallo("Hay varios con ese nombre: " + "; ".join(f"{f['area']} / {f['ruta']} (id {f.get('fileId')})" for f in suyos[:6])
                    + ". Di cuál con su id.", "DALUX_ARCHIVO", 409)
    f = suyos[0]
    nombre = _en_nombre(f.get("fileName"), "archivo")
    if {correo._clase(nombre), correo._clase(str(f.get("fileName") or "").strip(" ."))} & correo.PELIGROSOS:
        raise Fallo("Ese archivo puede ejecutar cosas y no lo bajo.", "DALUX_PELIGRO", 415)
    carpeta = (pc.carpeta("documentos") or archivos.casa()) / "LIV" / "Dalux" / _en_nombre(obra.get("projectName"), "Obra")
    medias, limite, van = carpeta / f"bajando-{uuid.uuid4().hex}.parte", time.monotonic() + PLAZO, 0
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        for vieja in carpeta.glob("bajando-*.parte"):          # de una bajada que se corto a medias
            try:
                if time.time() - vieja.stat().st_mtime > 3600:
                    vieja.unlink(missing_ok=True)
            except OSError:                       # era de otra bajada, que acaba de terminar
                continue
        with _abre(_pon(CONTENIDO, obra=obra["projectId"], area=f["areaId"], archivo=f.get("fileId"), revision=f.get("fileRevisionId")),
                   "application/octet-stream") as papel, medias.open("wb") as hoja:
            while True:
                try:
                    trozo = papel.read(1 << 20)
                except (OSError, http.client.HTTPException):
                    raise Fallo("La conexión con Dalux se ha cortado a medias y no lo he guardado. Vuelve a pedirlo.", "DALUX_RED", 502) from None
                if not trozo:
                    break
                hoja.write(trozo)
                van += len(trozo)
                if time.monotonic() > limite:
                    raise Fallo(f"Pesa demasiado para bajarlo por aquí (iba por {van // 1_000_000} MB). Bájalo desde Dalux.", "DALUX_LENTO", 504)
        pesa = str(f.get("fileSize") or "")
        if (pesa.isdigit() and int(pesa) and int(pesa) != van) or getattr(papel, "length", None):
            raise Fallo("El archivo ha llegado a medias y no lo he guardado. Vuelve a pedirlo.", "DALUX_MEDIAS", 502)
        with _BAJANDO:
            ruta = _hueco(carpeta, nombre)
            try:
                os.replace(medias, ruta)
            except OSError:
                ruta.unlink(missing_ok=True)
                raise
        correo._de_internet(ruta)                 # como un adjunto: Office lo abre protegido y sin macros
    except OSError as exc:
        raise Fallo(f"No se ha podido guardar ({type(exc).__name__}).", "DALUX_GUARDA", 500) from exc
    finally:
        medias.unlink(missing_ok=True)
    return _limpio({"guardado_en": str(ruta), "version": f.get("version"), "carpeta_en_dalux": f"{f['area']} / {f['ruta']}".strip(" /"),
                    "mb": round(van / 1e6, 1)})


# ───── El servidor ──────────────────────────────────────────────

def servidor():
    from mcp.server.mcpserver import Image, MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations
    mira = ToolAnnotations(read_only_hint=True)
    su = MCPServer("Dalux", version="1.0")

    def hace(que, *args):
        try:
            return que(*args)
        except Fallo as fallo:
            raise ToolError(f"{fallo} [{fallo.code}]") from None

    def dice(que, *args) -> str:
        return json.dumps(hace(que, *args), ensure_ascii=False)

    @su.tool(name="proyectos", annotations=mira, description="Las obras de Dalux a las que llega la llave, con su número y sus módulos.")
    def _proyectos() -> str:
        return dice(proyectos)

    @su.tool(name="resumen", annotations=mira, description=(
        "Los números de una obra para un informe: incidencias abiertas, cerradas, vencidas y paradas, por estado, clase, tipo, empresa y "
        "responsable, y los formularios. `proyecto`: nombre, número o id."))
    def _resumen(proyecto: str) -> str:
        return dice(resumen, proyecto)

    @su.tool(name="incidencias", annotations=mira, description=(
        "Las incidencias de una obra, las vencidas primero. Filtros, todos opcionales: `estado` («abiertas», «cerradas» o el nombre de "
        "un estado), `clase` (tarea, aprobación, seguridad… o el tipo de la empresa), `responsable` (persona o empresa), `texto` (número, "
        "asunto o sitio), `vencidas`, `desde` (con cambios desde esa fecha, AAAA-MM-DD). `salta` para seguir donde quedó."))
    def _incidencias(proyecto: str, estado: str = "", clase: str = "", responsable: str = "", texto: str = "", vencidas: bool = False,
                     desde: str = "", tope: int = 40, salta: int = 0) -> str:
        return dice(incidencias, proyecto, estado, clase, responsable, texto, vencidas, desde, tope, salta)

    @su.tool(name="incidencia", annotations=mira, description=(
        "Una incidencia entera: cómo está, quién la lleva, el plano y el objeto, toda su historia y qué fotos tiene."))
    def _incidencia(proyecto: str, numero: str) -> str:
        return dice(incidencia, proyecto, numero)

    @su.tool(name="foto", annotations=mira, description="Una foto de una incidencia. `cual`: su número en la lista `fotos` de `incidencia`.")
    def _foto(proyecto: str, numero: str, cual: int = 1):
        crudo, clase = hace(foto, proyecto, numero, cual)
        return Image(data=crudo, format=clase)

    @su.tool(name="formularios", annotations=mira, description=(
        "Los formularios de una obra (protocolos, controles, inspecciones), los últimos primero. `estado`: abierto o cerrado; `texto`: "
        "parte del nombre, número, sitio o persona."))
    def _formularios(proyecto: str, estado: str = "", texto: str = "", tope: int = 40) -> str:
        return dice(formularios, proyecto, estado, texto, tope)

    @su.tool(name="archivos", annotations=mira, description=(
        "Los archivos de una obra, los últimos primero, con su versión y su carpeta. `texto`: parte del nombre (por ejemplo «ifc» o "
        "«clima»); `clase`: plano, modelo o documento; `area` y `carpeta` para acotar."))
    def _archivos(proyecto: str, texto: str = "", area: str = "", carpeta: str = "", clase: str = "", tope: int = 40) -> str:
        return dice(los_archivos, proyecto, texto, area, carpeta, clase, tope)

    @su.tool(name="bajar_archivo", annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False), description=(
        "Baja un archivo de Dalux a Documentos\\LIV\\Dalux, sin pisar otro. `archivo`: su id o su nombre exacto. En Dalux no cambia nada."))
    def _bajar(proyecto: str, archivo: str) -> str:
        return dice(bajar, proyecto, archivo)
    return su


def main() -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    servidor().run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
