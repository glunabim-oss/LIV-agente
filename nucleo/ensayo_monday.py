"""El ensayo de Monday: los mismos caminos con los que LIV cambia tus tableros, pero en uno suyo.

Lo lanza la persona con un clic. LIV hace en su cuenta un tablero privado, «LIV · Prueba» (o usa el que ya hizo), y prueba alli cada
clase de cambio: que se hace, que se comprueba, que pasa si alguien toca lo mismo entre la tarjeta y el clic, y que se sabe cuando
Monday no contesta. Antes de cada cambio se mira que el tablero es ese. Los suyos no se tocan ni se leen.

El informe no lleva nombres ni datos: solo que se probo, como fue, cuanto tardo y como escribe Monday lo que puso LIV.
"""
from __future__ import annotations

import json
import re
import struct
import threading
import time
import zlib
from pathlib import Path

from . import almacen, control_cad, ejecuta_monday as em, lugar, monday_agentes as ma, monday_api, monday_tablero as mt, pc, programas, sitios
from .errores import Fallo

NOMBRE = sitios.PRUEBA
DICE = "Lo ha hecho LIV para probar sus cambios sin tocar tus tableros. Puedes borrarlo cuando quieras."
COLUMNAS = (("status", "Estado"), ("date", "Fecha"), ("numbers", "Importe"), ("text", "Nota"), ("people", "Persona"), ("checkbox", "Hecho"), ("file", "Archivos"))
GRUPO = "Otro grupo"
_VA: dict = {}
_UNO = threading.Lock()


def _todo() -> dict:
    got = lugar.lee(lugar.MONDAY_ENSAYO, {})
    return got if isinstance(got, dict) else {}


def estado() -> dict:
    d = _todo()
    return {"va": _VA.get("paso") or "", "cuando": d.get("cuando") or 0, "pasos": d.get("pasos") or [], "falla": d.get("falla") or "", "url": d.get("url") or "", "nombre": NOMBRE}


def _png() -> bytes:
    trozo = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))                      # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0)) + trozo(b"IDAT", zlib.compress((b"\0" + b"\x1f\x6f\xeb" * 8) * 8)) + trozo(b"IEND", b"")


# ───── El tablero ─────

def _lee_tablero(cual: str) -> dict | None:
    hay = next(iter(ma._lista(monday_api.pide("que_tablero", em.llave(), t=[cual]).get("boards"))), None) if cual else None
    return hay if hay and hay.get("name") == NOMBRE and hay.get("state") in (None, "active") else None


def _es_el_mio(cual: str) -> dict:
    """Antes de tocar nada: que ese tablero sea el de la prueba. Su numero es el que dio Monday al crearlo LIV."""
    hay = _lee_tablero(cual)
    if hay is None or cual != _todo().get("tablero"):
        raise Fallo("El tablero de prueba ya no está, o le han cambiado el nombre. No he tocado nada: vuelve a lanzar el ensayo y hago otro.", "ENSAYO_TABLERO", 409)
    return hay


def _prepara_tablero() -> dict:
    d = _todo()
    hay = _lee_tablero(str(d.get("tablero") or ""))
    if hay is None:
        nuevo = ma._cambia("tablero_nuevo", "ensayo: crear el tablero de prueba", em.llave(), 60, apuntar={"tablero": NOMBRE}, n=NOMBRE, d=DICE)
        lugar.guarda(lugar.MONDAY_ENSAYO, {"tablero": str(nuevo.get("id") or ""), "url": str(nuevo.get("url") or "")})
        hay = _es_el_mio(str(nuevo.get("id") or ""))
    titulos = {c.get("title") for c in ma._lista(hay.get("columns")) if not c.get("archived")}
    for clase, titulo in COLUMNAS:
        if titulo not in titulos:
            ma._cambia("columna_nueva", "ensayo: añadir una columna", em.llave(), apuntar={"tablero": NOMBRE, "columna": titulo}, t=str(hay["id"]), n=titulo, c=clase, d=None)
    if GRUPO not in {g.get("title") for g in ma._lista(hay.get("groups")) if not g.get("archived")}:
        ma._cambia("grupo_nuevo", "ensayo: añadir un grupo", em.llave(), apuntar={"tablero": NOMBRE, "grupo": GRUPO}, t=str(hay["id"]), n=GRUPO)
    return _es_el_mio(str(hay["id"]))


# ───── Las pruebas ─────

class _Ensayo:
    def __init__(self, hay: dict):
        self.t = {"id": str(hay["id"]), "nombre": NOMBRE}
        self.col = {c["title"]: mt._columna(c) for c in ma._lista(hay.get("columns")) if not c.get("archived")}
        self.grupo = next(str(g["id"]) for g in ma._lista(hay.get("groups")) if g.get("title") == GRUPO and not g.get("archived"))
        self.marca, self.tarea, self.suyas = time.strftime("Prueba %d-%m %H:%M:%S"), None, []

    def conector(self, herramienta: str, entre=None, **datos) -> str:
        """Como lo pide Claude: la tarjeta, el clic y el cambio. `entre`: lo que pasa mientras la persona mira la tarjeta."""
        _es_el_mio(self.t["id"])
        orden = {"programa": "Monday", "herramienta": herramienta, "datos": datos}
        propuesta = programas.propone(orden)
        if entre:
            entre()
        return str(programas.usa(orden, propuesta))

    def pon(self, valores: dict) -> em.Queda:
        """Como lo cambia la persona en una celda: {titulo: (lo que se dice, lo que se manda)}."""
        _es_el_mio(self.t["id"])
        parte = em.celdas(self.t["id"], self.tarea["id"], {self.col[k]["id"]: x for k, (_, x) in valores.items()}, {self.col[k]["id"]: k for k in valores})
        return mt._pon(self.t, self.tarea, parte, {k: d for k, (d, _) in valores.items()}, mano=True)

    def otra_tarea(self) -> None:
        """Si un paso deja la tarea en duda, LIV ya no la toca: los demas se prueban en otra."""
        self.marca += " bis"
        self.crea()

    def crea(self) -> str:
        dicho = self.conector("create_item", boardId=int(self.t["id"]), name=self.marca, columnValues="{}")
        suya = re.search(r'"item_id":\s*"?(\d+)', dicho)
        self.tarea = {"id": suya[1] if suya else em._se_llaman({"tablero": self.t["id"], "nombre": self.marca}, em.llave())[-1], "nombre": self.marca}
        self.suyas.append(self.tarea["id"])
        return self._dicho(dicho, "Creada y vista en el tablero.")

    def celdas(self) -> str:
        estados = [e for e in self.col["Estado"].get("estados") or [] if e][:2]
        yo = str((monday_api.pide("yo", em.llave()).get("me") or {}).get("id") or "")
        pone = {"Fecha": "2027-01-15", "Importe": "1250000,5", "Nota": "Texto de prueba: ñ, á y «comillas»", "Hecho": "si", **({"Estado": estados[0]} if estados else {})}
        valores = {k: (x, mt._valor(self.col[k], x)) for k, x in pone.items()}
        if yo:
            valores["Persona"] = ("tú", {"personsAndTeams": [{"id": int(yo), "kind": "person"}]})
        mal, bien = [], []
        for k, x in valores.items():                          # de una en una: si alguna no se sabe comparar, se sabe cual
            queda = self.pon({k: x})
            (bien if queda.entera and "Comprobado" in queda.dice else mal).append(k if queda.entera and "Comprobado" in queda.dice else f"{k}:{queda.dice}")
        if mal:
            raise Fallo("No ha quedado como lo puse: " + "; ".join(mal), "ENSAYO_NO_CUADRA", 409)
        return "Comprobadas: " + ", ".join(bien) + "."

    def vacia(self) -> str:
        queda = self.pon({"Fecha": ("", None), "Nota": ("", ""), "Persona": ("", {"personsAndTeams": []})})
        return self._bien(queda, "Vaciadas y comprobadas.")

    def comenta(self) -> str:
        queda = mt._comenta({"t": self.t, "tarea": self.tarea}, "Comentario de prueba, con ñ & <signos>.\nEn dos líneas.", mano=True)
        self.conector("create_update", itemId=int(self.tarea["id"]), body="Segundo comentario, por el conector.")
        return self._bien(queda, "Los dos están en la tarea.")

    def sube(self) -> str:
        p = {"t": self.t, "tarea": self.tarea, "nombre": "liv-prueba.png", "datos": _png()}
        queda = mt._sube("sube", {"tablero": NOMBRE, "archivo": p["nombre"]}, p, "image/png", mt._un_archivo(p, self.col["Archivos"]["id"]), mano=True, i=self.tarea["id"], c=self.col["Archivos"]["id"])
        self._bien(queda, "")
        dicho = mt._comenta({"t": self.t, "tarea": self.tarea}, "Con un archivo.", mano=True).nuevo
        return self._bien(mt._sube("sube_a_comentario", {"tablero": NOMBRE, "archivo": p["nombre"]}, p, "image/png", mt._un_archivo(p, "", dicho), mano=True, i=dicho), "En su columna y en un comentario.")

    def mueve(self) -> str:
        return self._dicho(self.conector("move_item_to_group", itemId=int(self.tarea["id"]), groupId=self.grupo), "Movida y vista en el otro grupo.")

    def entre_medias(self) -> str:
        """Alguien cambia la celda mientras la tarjeta esta delante: el clic ya no vale."""
        importe, tarea, llave = self.col["Importe"]["id"], self.tarea["id"], em.llave()
        try:
            self.conector("change_item_column_values", lambda: ma._cambia("estado", "ensayo: cambio de otra persona", llave, i=tarea, t=self.t["id"], v=json.dumps({importe: "7"})),
                          boardId=int(self.t["id"]), itemId=int(tarea), columnValues=json.dumps({importe: "99"}))
        except Fallo as fallo:
            if fallo.code == "MONDAY_CAMBIO":
                return "Me he dado cuenta y no he escrito encima."
            raise
        raise Fallo("He escrito encima de un cambio de otra persona.", "ENSAYO_PISA", 409)

    def _perdida(self, hazlo: bool) -> em.Queda:
        """Lo manda (o no) y hace como si Monday no hubiera contestado."""
        nombre = f"{self.marca} · {'sí' if hazlo else 'no'}"

        def manda():
            if hazlo:
                programas.pide_a("monday", "create_item", {"boardId": int(self.t["id"]), "name": nombre, "columnValues": "{}"})
            raise Fallo("Corte de mentira.", "MONDAY_CORTE", 504)
        _es_el_mio(self.t["id"])
        return em.hace([em._crea(self.t["id"], {"name": nombre})], manda, "Ensayo: crear una tarea sin respuesta", nombre, [], tablero=NOMBRE, mano=True)

    def corte_hecho(self) -> str:
        empezo = time.monotonic()
        queda = self._perdida(True)
        self.suyas.append(queda.nuevo)
        return f"Sin respuesta, la he encontrado hecha en {time.monotonic() - empezo:.0f} s. No la he repetido."

    def corte_sin_hacer(self) -> str:
        try:
            self._perdida(False)
        except Fallo as fallo:
            if fallo.code != "MONDAY_SIN_SABER":
                raise
        else:
            raise Fallo("He dado por hecho algo que no se hizo.", "ENSAYO_INVENTA", 409)
        try:
            self.conector("create_item", boardId=int(self.t["id"]), name=self.marca + " · otra", columnValues="{}")
        except Fallo as fallo:
            if fallo.code != "PLANO_SIN_ACLARAR":
                raise
        else:
            raise Fallo("He seguido creando tareas sin saber cómo quedó la anterior.", "ENSAYO_INVENTA", 409)
        finally:                                  # aqui si consta: no se mando. Se cierra para que no pida nada a la persona
            for f in almacen.abiertas(f"tablero::{self.t['id']}"):
                if f.tarjeta.get("tablero") == NOMBRE and f.op.estado == "incierta":
                    control_cad.cierra(f, "no_se_hizo")
        return "Sin respuesta y sin verse nada, no lo doy por fallido ni lo repito: espero a que se aclare."

    def borra(self) -> str:
        """Solo las tareas que ha hecho este ensayo. Una que quedo en duda no se toca: se queda en el tablero."""
        quedan = 0
        for cual in filter(None, self.suyas):
            try:
                self._dicho(self.conector("delete_item", itemId=int(cual)), "")
            except Fallo as fallo:
                if fallo.code != "PLANO_SIN_ACLARAR":
                    raise
                quedan += 1
        return "Borradas, y comprobado que ya no están." + (f" Quedan {quedan} sin tocar: no sé cómo acabó un cambio en ellas." if quedan else "")

    @staticmethod
    def _bien(queda: em.Queda, dice: str) -> str:
        if not queda.entera or "Comprobado" not in queda.dice:
            raise Fallo(queda.dice.strip(), "ENSAYO_NO_CUADRA", 409)
        return dice

    @staticmethod
    def _dicho(dicho: str, dice: str) -> str:
        if "Comprobado en Monday" not in dicho:
            raise Fallo(dicho[-300:].strip(), "ENSAYO_NO_CUADRA", 409)
        return dice


PASOS = (("crea", "Crear una tarea"), ("celdas", "Cambiar estado, fecha, importe, texto, casilla y persona"), ("vacia", "Vaciar celdas"), ("comenta", "Escribir comentarios"),
         ("sube", "Subir un archivo"), ("mueve", "Mover de grupo"), ("entre_medias", "Alguien cambia lo mismo antes de tu clic"), ("corte_hecho", "Monday lo hace pero no contesta"),
         ("corte_sin_hacer", "Se corta antes de llegar"), ("borra", "Borrar lo que ha creado el ensayo"))


def _haz() -> None:
    pasos: list[dict] = []

    def apunta(**mas):
        lugar.guarda(lugar.MONDAY_ENSAYO, {**_todo(), "cuando": time.time(), "pasos": pasos, "falla": "", **mas})
    _VA["paso"] = "Preparando el tablero de prueba"
    try:
        suyo = _Ensayo(_prepara_tablero())
    except Fallo as fallo:
        return apunta(falla=getattr(fallo, "claro", "") or str(fallo))
    for cual, que in PASOS:
        _VA["paso"], empezo = que, time.monotonic()
        try:
            if cual != "crea" and suyo.tarea is None:
                raise Fallo("Sin la tarea de prueba no se puede probar.", "ENSAYO_SIN_TAREA", 409)
            _es_el_mio(suyo.t["id"])
            dice, bien, codigo = getattr(suyo, cual)(), True, ""
        except Fallo as fallo:
            dice, bien, codigo = getattr(fallo, "claro", "") or str(fallo), False, str(fallo.code)
            if fallo.code == "MONDAY_SIN_SABER" and suyo.tarea:
                try:
                    suyo.otra_tarea()
                except Fallo:
                    pass                                  # los pasos siguientes diran por que no pueden
        except Exception as exc:                  # noqa: BLE001 - una prueba que falla no impide las demas
            dice, bien, codigo = f"No ha salido ({type(exc).__name__}).", False, type(exc).__name__
        pasos.append({"id": cual, "que": que, "bien": bien, "dice": dice[:600], "codigo": codigo, "ms": round((time.monotonic() - empezo) * 1000)})
        apunta()


def empieza() -> None:
    """Por detras. El clic de la persona es el permiso para hacer ese tablero y probar en el; en ningun otro."""
    em.llave()
    if not _UNO.acquire(blocking=False):
        raise Fallo("El ensayo ya está en marcha.", "ENSAYO_YA", 409)
    _VA["paso"] = "Empezando"

    def sola():
        try:
            _haz()
        except Exception as exc:                  # noqa: BLE001
            lugar.guarda(lugar.MONDAY_ENSAYO, {**_todo(), "cuando": time.time(), "falla": f"El ensayo se ha parado ({type(exc).__name__})."})
        finally:
            _VA.clear()
            _UNO.release()
    threading.Thread(target=sola, daemon=True, name="liv-ensayo-monday").start()


def informe() -> str:
    """Para mandarlo: sin nombres, sin numeros de tablero y sin nada que no haya puesto LIV."""
    from . import VERSION
    d = _todo()
    if not d.get("pasos") and not d.get("falla"):
        raise Fallo("Aún no se ha hecho el ensayo.", "ENSAYO_NADA", 404)
    lineas = [f"Ensayo de Monday · LIV {VERSION} · {time.strftime('%d/%m/%Y %H:%M', time.localtime(d['cuando']))}", d.get("falla") or ""]
    lineas += [f"{'BIEN' if p['bien'] else 'FALLA'}  {p['que']} · {p['ms'] / 1000:.1f} s · {p['dice']}" + (f" [{p['codigo']}]" if p["codigo"] and p["codigo"] not in p["dice"] else "") for p in d.get("pasos") or []]
    ruta = Path(pc.carpeta("descargas") or Path.home()) / f"Ensayo de Monday {time.strftime('%Y-%m-%d %H%M', time.localtime(d['cuando']))}.txt"
    try:
        ruta.write_text("\n".join(x for x in lineas if x) + "\n", encoding="utf-8-sig")
    except OSError:
        raise Fallo("No he podido guardarlo en Descargas.", "ENSAYO_INFORME", 500) from None
    return str(ruta)
