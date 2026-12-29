"""Modelar aparte, entre dos: uno busca la ficha y dibuja, y otro lo compara con las fotos antes de ensenarlo.

LIV se lo encarga y sigue atendiendo a la persona. El que revisa no ha visto trabajar al que dibuja: solo lo que se
pidio, las fotos y el dibujo, que es como lo va a mirar la persona. Si lo ve pobre, lo devuelve con lo que hay que
arreglar.

Ninguno de los dos puede tocar el modelo de SketchUp: lo que hacen es un boceto. Ponerlo lo decide la persona, con su
clic (maquetas.pon).
"""
from __future__ import annotations

import base64
import dataclasses
import json

from . import habilidades, lugar, nube, paginas, revisa3d, sketchup_mcp
from .errores import Fallo

TOPE = 3.00                # dolares por modelado, contando a los dos, si la persona no ha dicho otro
PASOS = 45                 # vueltas de quien dibuja, cada vez
PASOS_REVISA = 8
ARREGLOS = 2               # veces que se le devuelve, como mucho
FOTOS = 6                  # de las que ha visto quien dibuja, las que ve quien revisa
VISTAS = ("frente", "iso", "derecha")
LEE = ("leer_pagina", "mirar_web", "guardar_catalogo", "buscar_archivos", "leer_archivo", "mirar_archivo")

DIBUJA = """[Eres la parte de LIV que modela. La persona sigue con otra cosa: no puedes preguntarle nada. Tu trabajo acaba en un \
BOCETO bien hecho, no en su modelo: no tienes SketchUp delante ni te hace falta. Usa la herramienta `boceto` donde las \
instrucciones dicen `usar_programa` con boceto, y sáltate el paso 4 y lo de cargar otras habilidades. Cuando acabes, otro lo va a comparar con las fotos \
y con las medidas, y te lo devolverá si se ve pobre: no lo des por bueno hasta que quien conozca el equipo lo reconozca.
Al acabar, contesta en pocas líneas: la primera, una frase con lo que has modelado y sus medidas; debajo, de qué \
documento salen las medidas, qué partes son por proporción y qué no has encontrado.]

INSTRUCCIONES
"""
REVISA = """[Revisas el trabajo de otro. A una persona que es ingeniera le van a enseñar este modelo 3D y tú decides si está para \
enseñarse. Te llegan las fotos o los planos que usó quien lo ha hecho, y detrás el dibujo del modelo ({vistas}). Si ninguna foto es del \
equipo pedido, busca tú una con internet y `mirar_web`. Con `ver_boceto` puedes verlo desde otro lado o de cerca.
Compara, por este orden: la forma general y las proporciones; las medidas que da el fabricante ({medidas} mm de ancho, fondo y alto tiene el modelo); lo que \
distingue a este equipo de otros de su clase (frontal, mandos, pantalla, rejillas, marca); las conexiones, si están y donde toca. \
Las cuentas ya están hechas y son exactas, no las repitas a ojo:
{cuentas}
Una cota que no cuadra se devuelve siempre. De lo demás, di en `arreglos` lo que sea un fallo y calla lo que esté así a propósito. \
Sé exigente con lo que se ve de lejos y no con lo que nadie echaría en falta. Un modelo con las medidas bien y aspecto de caja no vale.
Termina siempre con `veredicto`. En `arreglos`, como mucho seis, del más importante al menos, cada uno concreto y con su medida si la hay: «el frontal \
es abombado y aquí es plano: 30 mm de flecha», no «mejorar el frontal». No inventes defectos: si está bien, dilo y ninguno.]

LO QUE SE PIDIÓ
"""


def tope() -> float:
    try:
        dicho = float(lugar.ajustes().get("tope_modelo"))
    except (TypeError, ValueError):
        return TOPE
    return min(20.0, max(0.25, dicho)) if dicho == dicho else TOPE


def _imagen(datos: bytes) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(datos).decode("ascii")}}


def _foto(datos: bytes, nombre: str, tipo: str = "image/png") -> dict:
    return {"n": 0, "nombre": nombre, "tipo": tipo, "datos": datos}


class Pareja:
    """Quien dibuja y quien revisa, vistos desde fuera como un solo agente: tiene `turno` y `gastado`."""

    def __init__(self, principal, imagenes=(), base: str = "", ensena=None, sustituye=None):
        from . import agente as cerebro           # aqui, que agente importa las herramientas y estas llegan hasta aqui
        self.cerebro, self.principal = cerebro, principal
        self.imagenes, self.base = list(imagenes), str(base or "")
        self.sustituye = sustituye                # el que ya esta en el modelo, si este va en su lugar
        self.ensena = ensena or (lambda _imagen: None)
        self.modelo = nube.CAPAZ if principal.elegido == nube.RAPIDO else principal.fondo    # con el rapido salen cajas
        self.vistas: list[dict] = []              # las fotos que ha visto quien dibuja
        self.ultimo: dict | None = None           # el boceto que vale
        self.boceto: dict | None = None           # lo que se entrega, con lo que ha dicho quien revisa
        self.dicho: dict | None = None            # el veredicto
        self.agentes: list = []

    @property
    def gastado(self) -> float:
        return sum(a.gastado for a in self.agentes)

    # ───── Con que trabaja cada uno ───────────────────────────────────────

    def _mano(self, nombre: str, para: str, pide: dict, hace, ve, obligado=()):
        from .herramientas import Herramienta
        return Herramienta(nombre, para, pide, hace, ve, obligado, entrega=True)      # dibuja en lo de LIV: el modelo no se toca

    def _las_de_mirar(self, nombres) -> tuple:
        suyas = []
        for h in self.principal.base:
            if h.nombre not in nombres:
                continue
            if h.recela is not None:              # una direccion que no ha salido en ninguna busqueda no se abre
                h = paginas.sin_nadie(h)
            if h.nombre == "mirar_web":
                h = self._con_fotos(h)
            suyas.append(h)
        return tuple(suyas)

    def _con_fotos(self, mano):
        def mira(a):
            sale = mano.hace(a)
            for b in sale if isinstance(sale, list) else ():
                if b.get("type") == "image":
                    self.vistas.append(_foto(base64.b64decode(b["source"]["data"]), str(a.get("direccion") or a.get("fotos_de") or "foto")[:80],
                                             b["source"]["media_type"]))
            del self.vistas[:-FOTOS]
            return sale
        return dataclasses.replace(mano, hace=mira)

    def _boceta(self, a: dict) -> list:
        dato, imagen = sketchup_mcp.boceto(a.get("nombre"), a.get("piezas"), a.get("base"), a.get("quita"), a.get("vistas"), a.get("solo"),
                                           a.get("descripcion"), buzon=_buzon(), cotas=a.get("cotas"))
        self.ultimo = dato
        self.ensena(_imagen(imagen))
        dato = {**dato, "ahora": "Arregla lo que diga `revision`, compáralo con las fotos y el plano, y corrige lo que no se parezca con `base` y solo las piezas que cambian."}
        return [{"type": "text", "text": json.dumps(dato, ensure_ascii=False)}, _imagen(imagen)]

    def _ve(self, a: dict) -> list:
        return [_imagen(self.dibuja(a.get("vistas"), a.get("solo")))]

    def dibuja(self, vistas=None, solo=None) -> bytes:
        return sketchup_mcp.dibujo(self.ultimo["boceto"], vistas or list(VISTAS), solo, _buzon())

    def _dicta(self, a: dict) -> str:
        arreglos = [" ".join(str(x).split())[:400] for x in a.get("arreglos") or [] if str(x).strip()][:6]
        self.dicho = {"vale": a.get("vale") is True, "arreglos": arreglos, "resumen": " ".join(str(a.get("resumen") or "").split())[:400]}
        return "Apuntado. Termina con una palabra."

    def _quien_dibuja(self):
        texto, lista = {"type": "string"}, {"type": "array", "items": {"type": "string"}}
        boceto = self._mano("boceto", sketchup_mcp.COMO_BOCETO, {
            "nombre": texto, "piezas": {"type": "array", "items": {"type": "object"}}, "base": texto, "quita": lista, "vistas": lista, "solo": lista,
            "descripcion": texto, "cotas": {"type": "array", "items": {"type": "object"}}}, self._boceta, lambda a: "boceto · " + (f"corrige {len(a.get('piezas') or [])} piezas" if a.get("base")
                                                                        else f"{len(a.get('piezas') or [])} piezas"))
        return self._agente((*self._las_de_mirar(LEE), boceto), PASOS, "high")

    def _quien_revisa(self):
        texto, lista = {"type": "string"}, {"type": "array", "items": {"type": "string"}}
        ver = self._mano("ver_boceto", "El modelo desde donde digas. `vistas`, hasta tres: frente, atras, derecha, izquierda, planta, abajo, iso, "
                         "iso_izquierda, iso_atras, iso_abajo. `solo`: nombres de piezas, para verlas de cerca.", {"vistas": lista, "solo": lista},
                         self._ve, lambda a: "mira el boceto · " + ", ".join(map(str, a.get("vistas") or VISTAS)))
        dicta = self._mano("veredicto", "Lo que decides, una sola vez y al final.", {
            "vale": {"type": "boolean", "description": "Si se le puede enseñar ya a la persona."}, "arreglos": lista,
            "resumen": {**texto, "description": "Una frase: en qué se parece y en qué no."}}, self._dicta,
            lambda a: "lo da por bueno" if a.get("vale") is True else "lo devuelve con arreglos", ("vale", "arreglos", "resumen"))
        return self._agente((*self._las_de_mirar(("mirar_web",)), ver, dicta), PASOS_REVISA, "medium")

    def _agente(self, manos, pasos, esfuerzo):
        otro = self.cerebro.Agente(cliente=self.principal._cliente, catalogo=manos, modelo=self.modelo, esfuerzo=esfuerzo,
                                   internet=self.principal.internet, pasos=pasos, sitio=self.cerebro.SITIO_DISENO)
        self.agentes.append(otro)
        return otro

    # ───── El trabajo ─────────────────────────────────────────────────────

    def turno(self, que: str, emite) -> dict:
        def cuenta(quien, revisa=False):
            antes = self.gastado

            def pasa(ev):
                if ev.get("t") == "sigue":
                    ev = {**ev, "usd": antes + float(ev.get("usd") or 0.0)}
                elif ev.get("t") == "accion" and revisa:
                    ev = {**ev, "ve": "revisión · " + str(ev.get("ve") or "")}
                elif ev.get("t") == "nota" and revisa:
                    return
                emite(ev)
            return pasa

        dibuja = self._quien_dibuja()
        texto = DIBUJA + habilidades.carga("modelar-equipo") + "\n\nLO QUE HAY QUE MODELAR\n" + que
        if self.base:
            self.ultimo = {"boceto": self.base, **sketchup_mcp.resumen(self.base, _buzon())}
            texto += f"\n\nYa hay un boceto suyo, el {self.base}: parte de él con `base`. Sus piezas: {', '.join(self.ultimo['piezas'])}."
        dijo, pegas, revisado, corte = "", [], False, ""
        try:
            dijo = str(dibuja.turno(texto, cuenta(dibuja), imagenes=self.imagenes).get("dijo") or "").strip()
            if self.ultimo is None:
                raise Fallo("No he llegado a dibujarlo. " + dijo[:600], "MODELA_NADA", 502)
            revisa = self._quien_revisa()
            for vuelta in range(ARREGLOS + 1):
                self.dicho = None
                if vuelta == 0:
                    pide, van = (REVISA.format(vistas=", ".join(VISTAS), medidas=self._medidas(), cuentas=self._cuentas()) + que,
                                 (self.imagenes + self.vistas)[-FOTOS:] + [_foto(self.dibuja(), "el modelo")])
                else:
                    pide, van = ("[Lo ha corregido. Este es el dibujo de ahora; tiene " + self._medidas() + " mm. Las cuentas ahora:\n"
                                 + self._cuentas() + "\nMira si lo que pediste está hecho y termina con `veredicto`.]"), [_foto(self.dibuja(), "el modelo corregido")]
                revisa.turno(pide, cuenta(revisa, True), imagenes=van)
                if self.dicho is None:            # no ha dicho nada claro: se entrega, y se cuenta que nadie lo ha dado por bueno
                    break
                # Lo que dice quien revisa es una opinion; una cota que no cuadra, no.
                revisado, pegas = True, self._no_cuadran() + ([] if self.dicho["vale"] else self.dicho["arreglos"])
                self.dicho["vale"] = self.dicho["vale"] and not pegas
                if not pegas or vuelta == ARREGLOS:
                    break
                dijo = str(dibuja.turno("[Quien revisa lo ha comparado con las fotos y te lo devuelve. Arregla esto con `boceto` y `base`, "
                                        "mira cómo queda y vuelve a contestar igual que antes.]\n- " + "\n- ".join(pegas),
                                        cuenta(dibuja)).get("dijo") or "").strip() or dijo
        except Fallo as exc:
            # Con un dibujo hecho, nada lo tira salvo que la persona lo pare: se entrega diciendo como esta.
            if self.ultimo is None or exc.code == "ENCARGO_PARADO":
                raise
            corte = "He parado al llegar al tope de gasto. " if exc.code in ("ENCARGO_TOPE", nube.TOPE_CODIGO) else f"Se ha cortado a medias: {exc} "
        self.boceto = {"boceto": self.ultimo["boceto"], "nombre": sketchup_mcp.resumen(self.ultimo["boceto"], _buzon())["nombre"], "medidas": self._medidas(),
                       "revisado": revisado and not corte, "vale": bool(self.dicho and self.dicho["vale"]) and not corte, "pegas": pegas,
                       "sustituye": self.sustituye}
        if corte:
            emite({"t": "nota", "d": corte + "El boceto se puede ver, pero no está terminado de revisar."})
        elif not revisado:
            emite({"t": "nota", "d": "No he podido compararlo con las fotos: míralo tú antes de ponerlo."})
        elif pegas:
            emite({"t": "nota", "d": "Quien lo revisa aún le ve pegas: " + "; ".join(pegas) + "."})
        return {"dijo": f"{dijo or 'El boceto está hecho.'}\n[Boceto {self.ultimo['boceto']}: aún no está en su modelo de SketchUp.]"}

    def _resumen(self) -> dict:
        return sketchup_mcp.resumen(self.ultimo["boceto"], _buzon())

    def _no_cuadran(self) -> list[str]:
        return [revisa3d.en_claro(c) for c in self._resumen()["cotas"] if not c["bien"]]

    def _cuentas(self) -> str:
        r = self._resumen()
        bien = [f"{c['que']}: {c['mm']:g} mm" for c in r["cotas"] if c["bien"]]
        return "\n".join(["- Cotas de la ficha que cuadran: " + ("; ".join(bien) or "ninguna dicha") + ".",
                          *(f"- NO CUADRA. {x}." for x in self._no_cuadran()), *(f"- {a['dice']}" for a in r["avisos"][:12])])

    def _medidas(self) -> str:
        return str(self.ultimo.get("medidas_mm") or "").removesuffix(" mm")


def _buzon():
    from . import programas
    return programas._buzon_su()
