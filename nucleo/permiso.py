"""Lo que se le pregunta a la persona al pedir permiso, para que sepa que acepta.

Una tarjeta con lo que va a pasar en palabras: que hace, donde, a que afecta y si se puede deshacer. Se saca de los
datos de la orden, no de lo que cuente el modelo: lo que el diga va aparte y con su nombre («Para qué»). La orden
exacta no se pierde: va entera en los detalles, a un clic. Si aqui no se sabe decir, se devuelve {} y la tarjeta
ensena el texto de siempre.

Cuando es codigo, lo que se quiere hacer solo lo sabe quien lo ha escrito: eso lo dice el, y al lado va lo que LIV ha leido
en el codigo por su cuenta (nucleo/lee_codigo.py), con su nombre cada cosa.
"""
from __future__ import annotations

from . import agenda, control, declara, ejecuta_boleta, entrega, lee_codigo, maquetas, orden_cad, orden_revit, plano, previa, programas, reuniones
from .orden_cad import corto as _corto, hace as _hace
from .propuesta import Propuesta


def _frases(x, tope: int) -> str:
    """Hasta donde quepa, pero por frases enteras."""
    dicho = " ".join(str(x or "").split())
    if len(dicho) <= tope:
        return dicho
    fin = max(dicho.rfind(c, 0, tope) for c in (". ", "; "))
    return dicho[:fin].rstrip(" .;") + "." if fin > 40 else _corto(dicho, tope)


def _programa(args: dict, propuesta: Propuesta | None) -> dict:
    """Si es repetir algo que no consta como quedo, es lo primero que se dice, y el boton tambien."""
    sale, repite = _orden(args, propuesta), propuesta.dibujo.get("repite") if propuesta else None
    return {**sale, "ojo": [repite["dice"], *(sale.get("ojo") or [])], "si": control.boton(repite)} if repite else sale


def _orden(args: dict, propuesta: Propuesta | None) -> dict:
    p, herramienta, datos, como, _enlace = programas.valida(args)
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
        return {**orden_cad.tarjeta(herramienta, datos), "donde": donde + (f" · {titulo}" if titulo else "")}
    ojo = [o[:1].upper() + o[1:] for o in (p.avisa(herramienta, datos) if p.avisa else [])]
    if p.id == "revit":
        titulo = propuesta.dibujo.get("titulo") if propuesta else ""
        donde += f" · {titulo}" if titulo else ""
        if herramienta == "apply_changes":        # lo que hay en la cola solo lo sabe quien la ha leido: sin eso, la tarjeta de siempre
            suya = propuesta.dibujo["claro"]
            return {**suya, "donde": donde, "ojo": [*suya["ojo"], *ojo]}
        return {**orden_revit.tarjeta(herramienta, datos), "donde": donde, "ojo": ojo, "vuelta": ""}
    puntos = []
    if p.id == "monday":
        from . import monday, monday_reglas
        suyo = propuesta.dibujo if propuesta else {}
        puntos = monday.en_claro(herramienta, datos, suyo.get("antes"))
        ojo += [suyo["aclarado"]] if suyo.get("aclarado") else []
        ojo += ["Según tu guía: " + o for o in monday_reglas.del_conector(datos)]
    # Un modelo se aprueba viendolo: va en la misma tarjeta, para girarlo.
    suya = maquetas.se_pone(datos.get("boceto"), datos.get("sustituye")) if p.id == "sketchup" and herramienta == "crear_equipo" else ""
    return {"que": _hace(p.id, herramienta) or f"Cambiar algo en {p.nombre}", "donde": donde, "puntos": puntos, "ojo": ojo, "vuelta": "", "si": "Sí, hazlo",
            **({"maqueta": suya} if suya else {})}


# ───── Cuando se pregunta por precaucion ─────

PORQUE = "Te lo pregunto porque en esta conversación leí algo que escribió otra persona. Si no me lo pediste tú, déjalo."
CON_TILDE = {"accion": "acción", "categoria": "categoría", "codigo": "código", "descripcion": "descripción", "dia": "día", "direccion": "dirección", "duracion": "duración", "numero": "número",
             "pagina": "página", "paginas": "páginas", "razon": "razón", "repeticion": "repetición", "telefono": "teléfono", "titulo": "título", "ubicacion": "ubicación", "que": "qué", "quien": "quién",
             "cuando": "cuándo", "donde": "dónde", "como": "cómo", "musica": "música", "revision": "revisión", "ultima": "última"}
LARGO = 700


def _dato(v) -> str:
    """Un valor, como lo diria una persona."""
    if isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, dict):
        return "; ".join(f"{_nombre(k)} {_dato(x)}" for k, x in v.items() if x not in (None, "", [], {}))
    if isinstance(v, list):
        return ", ".join(map(_dato, v))
    dicho = str(v).strip()
    if len(dicho) == 10:
        try:
            return agenda.fecha_larga(agenda.dt.date.fromisoformat(dicho))
        except ValueError:
            pass
    if len(dicho) > 3 and dicho[1:3] == ":\\":
        partes = [p for p in dicho.split("\\") if p]
        return f"«{partes[-1]}», en la carpeta «{partes[-2]}»" if len(partes) > 2 else dicho
    return dicho


def _nombre(k) -> str:
    return " ".join(CON_TILDE.get(p, p) for p in str(k).split("_"))


def por_precaucion(herramienta: str, ve: str, args: dict, ensayo: dict | None = None) -> dict:
    """La tarjeta de lo que LIV haria sin preguntar si no hubiera leido algo ajeno. Los datos, todos y con su nombre: la orden puede venir
    de quien escribio aquello, y lo que se callara aqui seria justo lo que habria que ver. {} si se ensena como siempre."""
    if herramienta == "repartir":
        return {}                                 # cada trabajo se lee entero, uno a uno
    try:
        if ensayo:
            sale = previa.claro(ensayo, args)
        else:
            verbo, _, resto = str(ve).partition(" · ")
            puntos = []
            for k, v in args.items():
                if v in (None, "", [], {}) or str(v) == resto:       # lo que ya dice la pregunta, entero, no se repite
                    continue
                if isinstance(v, list) and any(isinstance(x, dict) for x in v):
                    puntos += [f"{_nombre(k)[:1].upper()}{_nombre(k)[1:]} {i}: {_dato(x)}" for i, x in enumerate(v, 1)]
                else:
                    puntos.append(f"{_nombre(k)[:1].upper()}{_nombre(k)[1:]}: {_dato(v)}")
            sale = {"que": verbo + (f" «{resto}»" if resto else ""), "puntos": [p if len(p) <= LARGO else p[:LARGO].rstrip() + "… (sigue en la orden exacta)" for p in puntos], "si": "Sí, hazlo"}
    except Exception:                             # noqa: BLE001 - sin tarjeta clara se ensena la orden entera, nunca nada
        return {}
    return {k: v for k, v in {**sale, "ojo": [*sale.get("ojo", []), PORQUE]}.items() if v}


def vista(herramienta: str, propuesta: Propuesta | None) -> str:
    """El dibujo de como quedo lo que se aprobo, si lo tiene."""
    return plano.vista_de(propuesta) if herramienta == "plano_autocad" else ""


def claro(herramienta: str, args: dict, propuesta: Propuesta | None = None) -> dict:
    """Lo que ensena la tarjeta de permiso, o {} si se ensena como siempre. `propuesta` es la de esa tarjeta."""
    try:
        if herramienta == "usar_programa":
            sale = _programa(args, propuesta)
        elif herramienta == "plano_autocad":
            sale = plano.claro(propuesta)
        elif herramienta == "cambios_en_planos":
            sale = declara.claro(propuesta)
        elif herramienta == "emitir_boleta":
            sale = ejecuta_boleta.claro(propuesta)
        elif herramienta == "informe":
            sale = entrega.claro(propuesta)
        elif herramienta == "usar_acta":
            sale = reuniones.claro(propuesta)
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
