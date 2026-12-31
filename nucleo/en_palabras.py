"""Como quedo un cambio, en palabras, sea en un plano, en Monday o un correo.

De lo que no se sabe se dice que no se sabe: cuando un programa no contesta, el cambio puede estar hecho. Aqui solo se dice: ni se
anota ni se decide nada. No conoce a ningun programa, solo como se llaman (`sitios`).
"""
from __future__ import annotations

import json
from datetime import datetime

from . import almacen, operaciones as op, sitios

SUELTA = "orden_suelta"
REVISAR = "revisar"                               # la tarjeta de la marca: no es de un cambio, es de que falta historial
CON_ERROR = "ERROR: "                             # contesto, pero con un error: no es lo mismo que callarse
PORQUE = {"PLANO_SIN_COPIA": "no pude hacer la copia de antes", "PLANO_SIN_ANOTAR": "no pude anotarlo", "GUION_NO_EMPEZO": "AutoCAD no aceptó el guion de LIV",
          "AUTOCAD_OTRO": "tenías delante otro dibujo", "PLANO_CAMBIO": "el dibujo había cambiado desde que lo aprobaste",
          "PLANO_BLOQUEADA": "había capas bloqueadas", "PROGRAMA_CERRADO": "{} no contestaba", "PLANO_A_MEDIAS": "no pude leer el dibujo entero",
          "DOCUMENT_CHANGED": "cambiaste de dibujo en ese momento", "HOST_BUSY": "AutoCAD estaba ocupado",
          "REVIT_OTRO": "tenías delante otro modelo", "REVIT_CAMBIO": "el modelo, o lo preparado, había cambiado desde que lo aprobaste", "REVIT_OCUPADO": "Revit estaba ocupado",
          "REVIT_VACIO": "no había ningún modelo abierto", "DOC_KEY_MISMATCH": "tenías delante otro modelo", "DOCUMENT_READONLY": "el modelo está abierto solo para leer",
          "SII_CREDENCIAL": "no aceptó la credencial", "SII_LIMITE": "se había acabado el cupo de consultas", "SII_RECHAZADO": "rechazó los datos", "SII_SIN_SALIR": "no pude conectar", "SII_APAGADO": "el conector está apagado",
          "SII_CORTE": "no pude leer antes lo que había", "SII_CAIDO": "estaba caído", "SII_RARO": "contestó algo que no se entiende", "BOLETA_CAMBIADA": "la boleta había cambiado desde que la aprobaste"}
# De un correo no se dice «hecho»: se dice si salio. Que lo lea quien lo recibe es otra cosa.
CORREO = {"CORREO_DESTINO": "el servidor no admitió a quien iba", "CORREO_RECHAZADO": "el servidor no lo aceptó", "CORREO_CLAVE": "el servidor no aceptó la contraseña",
          "CORREO_CORTADO": "se cortó la conexión antes de entregarlo", "CORREO_RED": "no pude hablar con el servidor", "CORREO_SIN_CIFRAR": "el servidor no cifraba la conexión"}
VISTO = {"enviados": "está en «Enviados»", "entrada": "te llegó a ti también", "respuesta": "ya lo han contestado", "devuelto": "pero volvió un aviso de que no se pudo entregar"}


def contesto_mal(intento: op.Intento) -> bool:
    return intento.sabido == op.SIN_RESPUESTA and intento.codigo.startswith(CON_ERROR)


def aun_puede(s: sitios.Sitio) -> str:
    """Lo que hay que saber antes de dar por no hecho algo que se mando a un servicio de internet."""
    return f"{s.nombre} no me confirmó nada y todavía podría hacerlo: si luego llega y ya se ha repetido, quedaría dos veces."


def fecha(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().strftime("%d/%m/%Y a las %H:%M")
    except ValueError:
        return "sin fecha"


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
    return f"«{fila.tarjeta.get('que') or 'un cambio'}», del {fecha(fila.op.creada)}"


def rota(r: dict) -> str:
    return f"«{r['que'] or 'un cambio'}», del {fecha(r['creada'])}"
