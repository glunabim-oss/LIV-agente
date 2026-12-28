"""Una orden de AutoCAD dicha en palabras: para la tarjeta que la pide y para el historial que la recuerda."""
from __future__ import annotations

import collections
import json

from . import autocad, fichas
from .errores import Fallo

# En el ensayo con un AutoCAD de verdad (2026, conector 2.6.1) Ctrl+Z no deshizo el cambio, y no consta por que. Hasta saberlo, no se promete.
# Como se llaman las cosas de un plano, para quien lo dibuja.
TIPOS = {"Line": "una línea", "Polyline": "una polilínea", "Polyline2d": "una polilínea", "Polyline3d": "una polilínea 3D", "BlockReference": "un bloque",
         "Arc": "un arco", "Circle": "un círculo", "Ellipse": "una elipse", "Spline": "una spline", "Hatch": "un sombreado", "DBText": "un texto",
         "MText": "un texto", "Region": "una región", "Solid": "un sólido relleno", "Solid3d": "un sólido 3D", "Face": "una cara 3D", "DBPoint": "un punto",
         "Wipeout": "una máscara (wipeout)", "RasterImage": "una imagen", "Viewport": "una ventana", "ProxyEntity": "un objeto de otro programa",
         "MLine": "una multilínea", "Mline": "una multilínea", "Table": "una tabla", "Leader": "una directriz", "MLeader": "una directriz"}


def _numero(x: float) -> str:
    return f"{x:,.3f}".rstrip("0").rstrip(".").replace(",", " ").replace(".", ",")


def que_le_pasa(c) -> str:
    """Un objeto que no ha quedado como se esperaba, en una frase: cual es y que se ve en el. `c`: un `evidencia_cad.Caso`."""
    que = TIPOS.get(c.tipo) or ("una cota" if "Dimension" in c.tipo else f"un objeto «{c.tipo}»" if c.tipo else "un objeto")
    dice = f"{que} de la capa «{c.capa}» (código {c.id}): "
    if c.pasa == "falta":
        return dice + "ha desaparecido"
    if c.pasa == "vuelve":
        return dice + "tenía que borrarse y sigue ahí"
    if c.pasa == "capa":
        return dice + f"tenía que pasar a «{c.donde}» y sigue en la suya"
    if c.pasa == "igual":
        return dice + "se ha quedado como estaba, sin cambiar"
    if c.pasa == "medida":
        ahora, antes = (" × ".join(_numero(x) for x in m) for m in (c.mide, c.debia))
        return dice + (f"mide {ahora} y debía medir {antes}" if ahora != antes else "su medida se aparta menos de una milésima")
    return dice + f"está a {_numero(c.fuera)} unidades de donde debía"


VUELTA_CAD = "Guarda antes: Ctrl+Z puede no deshacerlo. Para volver atrás, cierra el dibujo sin guardar."
FILAS = 8
# Lo que hace cada herramienta: (accion, el boton). «{n}» es a cuantos objetos afecta.
AUTOCAD = {
    "dwg_erase_entities": ("Borrar {n}", "Sí, borrar"), "dwg_move_entities": ("Mover {n}", "Sí, mover"),
    "dwg_copy_entities": ("Copiar {n}", "Sí, copiar"), "dwg_rotate_entities": ("Girar {n}", "Sí, girar"),
    "dwg_scale_entities": ("Cambiar el tamaño de {n}", "Sí, cambiar"), "dwg_offset_entities": ("Hacer una paralela de {n}", "Sí, hacerla"),
    "dwg_change_color": ("Cambiar el color de {n}", "Sí, cambiar"), "dwg_change_layer": ("Pasar {n} a la capa «{layer}»", "Sí, pasar"),
    "dwg_apply_unicode_style": ("Cambiar el estilo de {n}", "Sí, cambiar"), "dwg_create_layer": ("Crear la capa «{name}»", "Sí, crear"),
    "dwg_insert_block": ("Insertar el bloque «{block_name}»", "Sí, insertar"), "dwg_purge_drawing": ("Limpiar del dibujo lo que no se usa", "Sí, limpiar"),
    "dwg_save_drawing": ("Guardar el dibujo", "Sí, guardar"), "dwg_export_dxf": ("Guardar una copia en DXF", "Sí, guardar"),
    "dwg_open_drawing": ("Abrir un dibujo", "Sí, abrir"), "dwg_create_text": ("Escribir «{text}»", "Sí, escribir"),
    "dwg_create_mtext": ("Escribir «{text}»", "Sí, escribir"),
}
# Las que no cambian el dibujo sino un archivo.
A_DISCO = {"dwg_save_drawing", "dwg_export_dxf"}
CLASES = {"line": ("línea", "líneas"), "polyline": ("polilínea", "polilíneas"), "circle": ("círculo", "círculos"), "arc": ("arco", "arcos"),
          "text": ("texto", "textos"), "mtext": ("texto", "textos"), "dbtext": ("texto", "textos"), "blockreference": ("bloque", "bloques"),
          "insert": ("bloque", "bloques"), "hatch": ("sombreado", "sombreados"), "table": ("tabla", "tablas"), "point": ("punto", "puntos"),
          "ellipse": ("elipse", "elipses"), "spline": ("curva", "curvas"), "mleader": ("directriz", "directrices"), "leader": ("directriz", "directrices")}
MIRA = 400                                        # de cuantos objetos se pregunta que son; de mas, solo cuantos


def corto(x, tope: int = 160) -> str:
    dicho = " ".join(str(x or "").split())
    return dicho if len(dicho) <= tope else dicho[:tope - 1].rstrip() + "…"


def hace(programa: str, herramienta: str) -> str:
    return fichas.HACE.get(programa, {}).get(herramienta, "").split(":")[0]


def _lista(x) -> list:
    """Una lista, venga como lista o escrita en JSON, que es como la pide el conector de AutoCAD."""
    if isinstance(x, str):
        try:
            x = json.loads(x)
        except ValueError:
            return []
    return x if isinstance(x, list) else []


def _cuantos(n: int) -> str:
    return "1 objeto" if n == 1 else f"{n} objetos"


def _clase(tipo) -> tuple[str, str]:
    suyo = str(tipo or "").lower().removeprefix("acdb")
    if "dimension" in suyo:
        return "cota", "cotas"
    return CLASES.get(suyo) or ("objeto de otro tipo", "objetos de otro tipo")


def _son(manijas: list) -> list[str]:
    """Que son esos objetos y en que capas estan, preguntado al dibujo. Si no contesta, no se dice."""
    if not 0 < len(manijas) <= MIRA:
        return []
    try:
        hay = autocad.pregunta("dwg_get_entity_properties", {"handles": json.dumps([str(m) for m in manijas])})
    except Fallo:
        return []
    suyos = [e["entity"] for e in hay.get("entities") or [] if isinstance(e, dict) and isinstance(e.get("entity"), dict)]
    if not suyos:
        return []
    clases = collections.Counter(_clase(e.get("type")) for e in suyos).most_common()
    capas = collections.Counter(corto(e.get("layer"), 40) for e in suyos).most_common()
    out = ["Son: " + ", ".join(f"{n} {uno if n == 1 else varios}" for (uno, varios), n in clases[:5]),
           ("De la capa: " if len(capas) == 1 else "De las capas: ") + ", ".join(c for c, _n in capas[:6]) + (f" y {len(capas) - 6} más" if len(capas) > 6 else "")]
    textos = [corto(e.get("text"), 40) for e in suyos if str(e.get("text") or "").strip()]
    if textos:
        out.append("Entre ellos, los textos: " + ", ".join(f"«{t}»" for t in textos[:3]) + ("…" if len(textos) > 3 else ""))
    if len(suyos) < len(manijas):
        out.append(f"{len(manijas) - len(suyos)} ya no están en el dibujo")
    return out


def _paso(cual: str, datos: dict) -> str:
    """Un cambio de AutoCAD en una frase."""
    n = len(_lista(datos.get("handles")))
    plan = AUTOCAD.get(cual)
    if not plan:
        return hace("autocad", cual) or "Cambiar algo del dibujo"
    valores = collections.defaultdict(lambda: "…", {k: corto(v, 60) for k, v in datos.items() if isinstance(v, (str, int, float))})
    valores["n"] = _cuantos(n) if n else "objetos"
    return plan[0].format_map(valores)


def en_corto(herramienta: str, datos: dict, como: str) -> tuple[str, list[str]]:
    """Como queda en el historial una orden suelta: lo mismo que dice su tarjeta, sin volver a preguntarle al dibujo."""
    if como == "script":
        return "Ejecutar un programa escrito por LIV", []
    dice = tarjeta(herramienta, datos, False)
    return dice["que"], dice["puntos"]


def tarjeta(herramienta: str, datos: dict, mira: bool = True) -> dict:
    puntos, ojo, si = [], [], AUTOCAD.get(herramienta, ("", "Sí, hazlo"))[1]
    if herramienta == "dwg_batch_execute":
        pasos = [("dwg_" + str(o.get("cmd") or ""), o.get("params") if isinstance(o.get("params"), dict) else {}) for o in _lista(datos.get("commands")) if isinstance(o, dict)]
        cuenta = collections.Counter(_paso(c, d) for c, d in pasos)
        que = f"Hacer {len(pasos)} cambios seguidos en el dibujo" if len(pasos) != 1 else _paso(*pasos[0])
        if len(pasos) != 1:
            puntos = [frase + (f" ({n} veces)" if n > 1 else "") for frase, n in cuenta.most_common(FILAS)]
            if len(cuenta) > FILAS:
                puntos.append(f"y {len(cuenta) - FILAS} más: están en los detalles")
        borra = [m for c, d in pasos if c == "dwg_erase_entities" for m in _lista(d.get("handles"))]
        guarda = any(c in A_DISCO for c, _d in pasos)
        raro = any(c in ("dwg_send_code", "dwg_run_lisp") for c, _d in pasos)
    else:
        que, puntos = _paso(herramienta, datos), _son(_lista(datos.get("handles"))) if mira else []
        borra = _lista(datos.get("handles")) if herramienta == "dwg_erase_entities" else []
        guarda, raro = herramienta in A_DISCO, False
    sitio = datos.get("output_path") or datos.get("path")
    if sitio:
        puntos.append("Archivo: " + corto(sitio, 220))
    if guarda and datos.get("overwrite_existing"):
        ojo.append("Si ya hay un archivo con ese nombre, lo reemplaza.")
    elif herramienta == "dwg_save_drawing" and not sitio:
        ojo.append("Guarda encima del archivo que tienes abierto.")
    if borra and herramienta == "dwg_batch_execute":
        ojo.append(f"Borra {_cuantos(len(borra))}.")
    if raro:
        ojo.append("Lleva código libre: puede cambiar cualquier cosa del dibujo.")
    vuelta = "" if guarda or raro or herramienta in ("dwg_open_drawing", "dwg_set_system_variable") else VUELTA_CAD
    return {"que": que, "puntos": puntos, "ojo": ojo, "vuelta": vuelta, "si": si}
