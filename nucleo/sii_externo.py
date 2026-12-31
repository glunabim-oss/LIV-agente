"""El conector con un proveedor de verdad. APAGADO: con este codigo no puede salir ninguna llamada.

Esta escrito contra lo que SimpleAPI publica de sus boletas de honorarios con certificado (su coleccion publica, mirada el 2026-12-31), y no se
ha probado con ellos: no tienen entorno de pruebas, y una boleta de prueba seria real. Aqui estan las dos cosas que se pueden comprobar sin
llamar a nadie: que se mandaria, y como se entiende lo que contestan.

Encenderlo es otra version de LIV, y antes hace falta lo que dice `falta()`. No lee ni guarda ninguna credencial: hoy no hay donde ponerla.
Por que no su SDK ni otro ya hecho: algunos repiten solos una emision que no contesta. Aqui una escritura es una llamada, y nunca se repite.
"""
from __future__ import annotations

from . import honorarios as h
from .boletas_informe import ANULADA, PENDIENTE, VIGENTE
from .errores import Fallo
from .sii_conector import Sabe, fallo

ENCENDIDO = False                                 # solo lo cambia una version nueva, cuando la persona haya aceptado proveedor y condiciones
PROVEEDOR, SITIO, RUTA = "SimpleAPI", "servicios.simpleapi.cl", "/api/bhe-certificado"
MIRADO = "2026-12-31"
FALTA = ("que aceptes el proveedor, su precio y sus condiciones", "tu certificado digital y su contraseña, guardados cifrados desde la ventana de LIV (nunca en el chat)",
         "una versión de LIV que lo encienda", "una primera consulta que solo lee, para comprobar que contesta como dice su documentación")
_ESTADO = {"VIG": VIGENTE, "ANUL": ANULADA, "VCA": PENDIENTE}


# ───── Lo que se mandaria ─────

def pedido_de_emision(boleta: dict, direccion_mia: str = "0") -> dict:
    """Sin credencial: se anade al mandar y no pasa por aqui. El importe del impuesto no se manda, lo calcula el SII."""
    r, region = boleta["receptor"], str(boleta["receptor"].get("region") or "")
    if not region.isdigit() or not 1 <= int(region) <= 16 or not r.get("comuna") or not r.get("direccion"):
        raise Fallo("Para emitirla desde LIV faltan la dirección, la comuna y el número de región (1 a 16) de quien paga.", "SII_RECHAZADO", 400)
    anio, mes, dia = boleta["fecha"].split("-")
    return {"Retencion": {h.RECEPTOR: 1, h.EMISOR: 2}[boleta["modalidad"]], "FechaEmision": f"{dia}-{mes}-{anio}", "Emisor": {"Direccion": direccion_mia},
            "Receptor": {"Rut": r["rut"], "Nombre": r["nombre"], "Direccion": r["direccion"], "Region": int(region), "Comuna": r["comuna"]},
            "Detalles": [{"Nombre": boleta["glosa"], "Valor": boleta["bruto"]}]}


def ruta_de_lista(periodo: str) -> str:
    return f"{RUTA}/listado/emitidas/{periodo[5:7]}/{periodo[:4]}"


def ruta_de_anulacion(folio: int, causa: int) -> str:
    return f"{RUTA}/anular/{folio}/{causa}"


# ───── Lo que contestan ─────

def entiende_fallo(codigo: int) -> Fallo:
    """Por el numero de la respuesta. Un error de los de dentro (5xx) no dice si llego a emitir."""
    if codigo in (401, 403):
        return fallo("SII_CREDENCIAL")
    if codigo in (402, 429):
        return fallo("SII_LIMITE")
    return fallo("SII_RECHAZADO" if 400 <= codigo < 500 and codigo != 408 else "SII_CAIDO")


def entiende_lista(dicho) -> list[dict]:
    """El informe del mes. Si algo no cuadra no se toma a medias."""
    try:
        out = []
        for b in dicho["boletas"]:
            c, n, r = b["encabezado"], b["honorarios"], b["receptor"]
            rr, re_, bruto = int(n["retencionReceptor"]), int(n["retencionEmisor"]), int(n["brutos"])
            if rr and re_ or min(rr, re_) < 0 or bruto <= max(rr, re_):
                raise ValueError("retenciones")
            out.append({"folio": int(c["numero"]), "fecha": h.fecha(c["fechaBoleta"]), "emitida": "", "rut": h.rut(r["rut"]), "nombre": str(r["razonSocial"] or "")[:120], "bruto": bruto, "ret_receptor": rr,
                        "ret_emisor": re_, "liquido": bruto - rr, "modalidad": h.RECEPTOR if rr else h.EMISOR if re_ else "", "estado": _ESTADO[c["estado"]], "anulada": ""})
        if int(dicho["cantidadDocumentos"]) != len(out):
            raise ValueError("faltan")
        return out
    except (KeyError, TypeError, ValueError, Fallo) as exc:
        raise fallo("SII_RARO") from exc


def entiende_emision(dicho, boleta: dict) -> dict:
    """Solo da el numero y la fecha: las cifras son las calculadas aqui hasta que el informe las confirme."""
    try:
        folio, n = int(dicho["folio"]), h.importes(boleta["bruto"], boleta["modalidad"], boleta["fecha"])
        if folio < 1:
            raise ValueError("folio")
        return {"folio": folio, "fecha": boleta["fecha"], "emitida": h.fecha(str(dicho["fechaEmision"])), "rut": boleta["receptor"]["rut"], "nombre": boleta["receptor"]["nombre"], "bruto": n.bruto,
                "ret_receptor": n.ret_receptor, "ret_emisor": n.ppm, "liquido": n.liquido, "modalidad": boleta["modalidad"], "estado": VIGENTE, "anulada": ""}
    except (KeyError, TypeError, ValueError, Fallo) as exc:
        raise fallo("SII_RARO") from exc


class Externo:
    id, nombre, real = "sii", "El SII", True
    sabe = Sabe(consulta=True, emite=True, anula=True, pdf=True)

    def falta(self) -> list[str]:
        return [] if ENCENDIDO else list(FALTA)

    def _apagado(self):
        # No hay codigo de red en este modulo: encenderlo es escribirlo, probarlo y publicarlo.
        raise fallo("SII_APAGADO")

    def lista(self, periodo: str) -> list[dict]:
        self._apagado()

    def emite(self, boleta: dict, intento: str) -> dict:
        self._apagado()

    def anula(self, folio: int, periodo: str, causa: int, intento: str) -> str:
        self._apagado()

    def consumo(self) -> dict:
        return {}
