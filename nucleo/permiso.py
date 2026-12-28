"""Lo que se le pregunta a la persona al pedir permiso, para que sepa que acepta.

Una tarjeta con lo que va a pasar en palabras: que hace, donde, a que afecta y si se puede deshacer. Se saca de los
datos de la orden, no de lo que cuente el modelo: lo que el diga va aparte y con su nombre («Para qué»). La orden
exacta no se pierde: va entera en los detalles, a un clic. Si aqui no se sabe decir, se devuelve {} y la tarjeta
ensena el texto de siempre.

Cuando es codigo, lo que se quiere hacer solo lo sabe quien lo ha escrito: eso lo dice el, y al lado va lo que LIV ha leido
en el codigo por su cuenta (nucleo/lee_codigo.py), con su nombre cada cosa.
"""
from __future__ import annotations

import collections
import json

from . import entrega, historial, lee_codigo, plano, programas
from .errores import Fallo
from .propuesta import Propuesta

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
LIMITE, FILAS = 160, 8
MIRA = 400                                        # de cuantos objetos se pregunta que son; de mas, solo cuantos


def _corto(x, tope: int = LIMITE) -> str:
    dicho = " ".join(str(x or "").split())
    return dicho if len(dicho) <= tope else dicho[:tope - 1].rstrip() + "…"


def _frases(x, tope: int) -> str:
    """Hasta donde quepa, pero por frases enteras."""
    dicho = " ".join(str(x or "").split())
    if len(dicho) <= tope:
        return dicho
    fin = max(dicho.rfind(c, 0, tope) for c in (". ", "; "))
    return dicho[:fin].rstrip(" .;") + "." if fin > 40 else _corto(dicho, tope)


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
        hay = programas._dwg("dwg_get_entity_properties", {"handles": json.dumps([str(m) for m in manijas])})
    except Fallo:
        return []
    suyos = [e["entity"] for e in hay.get("entities") or [] if isinstance(e, dict) and isinstance(e.get("entity"), dict)]
    if not suyos:
        return []
    clases = collections.Counter(_clase(e.get("type")) for e in suyos).most_common()
    capas = collections.Counter(_corto(e.get("layer"), 40) for e in suyos).most_common()
    out = ["Son: " + ", ".join(f"{n} {uno if n == 1 else varios}" for (uno, varios), n in clases[:5]),
           ("De la capa: " if len(capas) == 1 else "De las capas: ") + ", ".join(c for c, _n in capas[:6]) + (f" y {len(capas) - 6} más" if len(capas) > 6 else "")]
    textos = [_corto(e.get("text"), 40) for e in suyos if str(e.get("text") or "").strip()]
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
        return _hace("autocad", cual) or "Cambiar algo del dibujo"
    valores = collections.defaultdict(lambda: "…", {k: _corto(v, 60) for k, v in datos.items() if isinstance(v, (str, int, float))})
    valores["n"] = _cuantos(n) if n else "objetos"
    return plan[0].format_map(valores)


def _hace(programa: str, herramienta: str) -> str:
    from . import fichas
    return fichas.HACE.get(programa, {}).get(herramienta, "").split(":")[0]


def orden_de_autocad(herramienta: str, datos: dict, como: str) -> tuple[str, list[str]]:
    """Como queda en el historial una orden suelta: lo mismo que dice su tarjeta, sin volver a preguntarle al dibujo."""
    if como == "script":
        return "Ejecutar un programa escrito por LIV", []
    dice = _autocad(herramienta, datos, False)
    return dice["que"], dice["puntos"]


def _autocad(herramienta: str, datos: dict, mira: bool = True) -> dict:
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
        puntos.append("Archivo: " + _corto(sitio, 220))
    if guarda and datos.get("overwrite_existing"):
        ojo.append("Si ya hay un archivo con ese nombre, lo reemplaza.")
    elif herramienta == "dwg_save_drawing" and not sitio:
        ojo.append("Guarda encima del archivo que tienes abierto.")
    if borra and herramienta == "dwg_batch_execute":
        ojo.append(f"Borra {_cuantos(len(borra))}.")
    if raro:
        ojo.append("Lleva código libre: puede cambiar cualquier cosa del dibujo.")
    vuelta = "" if guarda or raro or herramienta in ("dwg_open_drawing", "dwg_set_system_variable") else plano.VUELTA_CAD
    return {"que": que, "puntos": puntos, "ojo": ojo, "vuelta": vuelta, "si": si}


def _programa(args: dict, propuesta: Propuesta | None) -> dict:
    p, herramienta, datos, como, _enlace = programas._mira(args)
    donde = p.nombre
    if como == "script":
        e = programas.explicado(args)
        campo = next((c for c in ("code", "script", "lisp") if isinstance(datos.get(c), str)), "")
        hace, ojo = lee_codigo.lee(p.id, datos.get(campo) or "", campo == "lisp" or "lisp" in herramienta)
        titulo = programas._proyecto(args) or (propuesta.dibujo.get("titulo") if propuesta else "")
        return {"que": e["titulo"], "donde": donde + (f" · {titulo}" if titulo else ""), "puntos": e["cambia"], "no_toca": e["no_toca"], "leido": hace, "ojo": ojo,
                "vuelta": "", "si": "Sí, hazlo", "codigo": True}
    if p.id == "autocad":
        titulo = propuesta.dibujo.get("titulo") if propuesta else ""
        return {**_autocad(herramienta, datos), "donde": donde + (f" · {titulo}" if titulo else "")}
    ojo = [o[:1].upper() + o[1:] for o in (p.avisa(herramienta, datos) if p.avisa else [])]
    puntos = []
    if p.id == "monday":
        from . import monday, monday_reglas
        puntos = monday.en_claro(herramienta, datos)
        ojo += ["Según tu guía: " + o for o in monday_reglas.del_conector(datos)]
    return {"que": _hace(p.id, herramienta) or f"Cambiar algo en {p.nombre}", "donde": donde, "puntos": puntos, "ojo": ojo, "vuelta": "", "si": "Sí, hazlo"}


def claro(herramienta: str, args: dict, propuesta: Propuesta | None = None) -> dict:
    """Lo que ensena la tarjeta de permiso, o {} si se ensena como siempre. `propuesta` es la de esa tarjeta."""
    try:
        if herramienta == "usar_programa":
            sale = _programa(args, propuesta)
        elif herramienta == "plano_autocad":
            sale = plano.claro(propuesta)
        elif herramienta == "cambios_en_planos":
            sale = historial.claro(propuesta)
        elif herramienta == "informe":
            sale = entrega.claro(propuesta)
        elif herramienta == "ejecutar":
            sale = {"que": _corto(args.get("para_que")) or "Ejecutar una orden", "donde": "Tu PC, con una orden de Windows", "puntos": [], "vuelta": "", "si": "Sí, ejecutar",
                    "ojo": ["Es una orden libre: puede cambiar cosas de tu PC. La tienes entera en los detalles."], "abre": True}
        else:
            return {}
    except Exception:                             # noqa: BLE001 - sin tarjeta clara se ensena la orden entera, nunca nada
        return {}
    if sale and "codigo" not in sale and herramienta in ("usar_programa", "plano_autocad") and str(args.get("para_que") or "").strip():
        sale["para"] = _frases(args["para_que"], 300)
    return {k: v for k, v in sale.items() if v}
