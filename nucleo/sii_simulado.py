"""Un SII de mentira, para practicar y para las pruebas. No sale de este PC y nada de lo que emite existe.

Sus numeros empiezan en 900001 y sus boletas van marcadas (`prueba`): no se mezclan con las de verdad ni cuentan en ningun total. Se le puede
pedir que falle la vez siguiente, para ver que hace LIV: los mismos cortes que daria uno de verdad, tambien el que pasa DESPUES de emitir.
"""
from __future__ import annotations

import threading

from . import honorarios as h, lugar
from .boletas_informe import ANULADA, PENDIENTE, VIGENTE
from .errores import Fallo
from .sii_conector import Sabe, fallo

CERROJO = threading.RLock()
PRIMERA, CUPO = 900001, 100
FALLOS = {"": "Todo bien", "corte_despues": "Se corta después de emitir", "corte_antes": "Se corta sin llegar a emitir", "clave": "Credencial revocada", "cupo": "Cupo agotado",
          "caido": "El SII está caído", "raro": "Contesta algo raro"}


def _todo() -> dict:
    got = lugar.lee(lugar.BOLETAS_PRUEBA, {})
    got = got if isinstance(got, dict) else {}
    return {"boletas": [b for b in got.get("boletas") or [] if isinstance(b, dict)], "falla": got.get("falla") if got.get("falla") in FALLOS else "",
            "usadas": got["usadas"] if isinstance(got.get("usadas"), int) else 0}


def _guarda(todo: dict) -> None:
    try:
        lugar.guarda(lugar.BOLETAS_PRUEBA, todo)
    except OSError as exc:
        raise fallo("SII_SIN_SALIR") from exc


def falla(como: str) -> None:
    """La proxima vez que se emita o se anule. Solo una."""
    if como not in FALLOS:
        raise Fallo("Ese fallo no lo sé hacer.", "SII_PRUEBA", 400)
    with CERROJO:
        todo = _todo()
        todo["falla"] = como
        _guarda(todo)


def vacia() -> None:
    with CERROJO:
        _guarda({"boletas": [], "falla": "", "usadas": 0})


class Simulado:
    id, nombre, real = "sii_prueba", "El SII de práctica", False
    sabe = Sabe(consulta=True, emite=True, anula=True, pdf=False)

    def falta(self) -> list[str]:
        return []

    def _escribe(self, trabajo):
        """Una escritura, con el fallo que se haya pedido. El corte de despues lo hace y no lo dice."""
        with CERROJO:
            todo = _todo()
            como, todo["falla"] = todo["falla"], ""
            if como in ("clave", "cupo", "corte_antes", "caido"):
                _guarda(todo)
                raise fallo({"clave": "SII_CREDENCIAL", "cupo": "SII_LIMITE", "corte_antes": "SII_CORTE", "caido": "SII_CAIDO"}[como])
            if todo["usadas"] >= CUPO:
                raise fallo("SII_LIMITE")
            sale = trabajo(todo)
            todo["usadas"] += 1
            _guarda(todo)
        if como in ("corte_despues", "raro"):
            raise fallo("SII_CORTE" if como == "corte_despues" else "SII_RARO")
        return sale

    def lista(self, periodo: str) -> list[dict]:
        return [{k: v for k, v in b.items() if k != "intento"} for b in _todo()["boletas"] if h.periodo(b["fecha"]) == periodo]

    def emite(self, boleta: dict, intento: str) -> dict:
        n = h.importes(boleta["bruto"], boleta["modalidad"], boleta["fecha"])

        def trabajo(todo):
            fila = {"folio": max([PRIMERA - 1, *(b["folio"] for b in todo["boletas"])]) + 1, "fecha": boleta["fecha"], "emitida": h.hoy().isoformat(), "rut": boleta["receptor"]["rut"],
                    "nombre": boleta["receptor"]["nombre"], "bruto": n.bruto, "ret_receptor": n.ret_receptor, "ret_emisor": n.ppm, "liquido": n.liquido, "modalidad": boleta["modalidad"],
                    "estado": VIGENTE, "anulada": "", "intento": intento}
            todo["boletas"].append(fila)
            return {k: v for k, v in fila.items() if k != "intento"}
        return self._escribe(trabajo)

    def anula(self, folio: int, periodo: str, causa: int, intento: str) -> str:
        def trabajo(todo):
            b = next((b for b in todo["boletas"] if b["folio"] == folio and h.periodo(b["fecha"]) == periodo), None)
            if b is None or b["estado"] != VIGENTE:
                raise fallo("SII_RECHAZADO")
            hoy = h.hoy()
            sola = h.anulable(b["fecha"], hoy) == "sola"
            b.update(estado=ANULADA if sola else PENDIENTE, anulada=hoy.isoformat() if sola else "")
            return b["estado"]
        return self._escribe(trabajo)

    def consumo(self) -> dict:
        n = _todo()["usadas"]
        return {"usadas": n, "quedan": max(0, CUPO - n)}
