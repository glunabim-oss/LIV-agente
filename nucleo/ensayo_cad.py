"""El ensayo de AutoCAD: siete preguntas que solo se contestan en el PC de la persona, y siempre sobre una copia.

Lo lanza ella con ENSAYO_AUTOCAD.cmd. Hace dos copias del plano en la carpeta de LIV y trabaja solo en ellas: antes de
cada cambio comprueba que el dibujo que tiene delante es su copia, y al final, que el original sigue byte a byte igual.
No guarda ningun dibujo.

El informe no lleva nombres: ni del plano, ni de las capas, ni textos. Solo cuantos objetos hay, de que tipo, cuanto
tarda y que contesto AutoCAD.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter
from pathlib import Path

from . import VERSION, enlaces, evidencia_cad as ev, guion_cad, lugar, operaciones as op, pc, plano, programas
from .errores import Fallo

LARGO = 40                                        # segundos: mas de lo que espera el conector (30)
CORTE = 8                                         # lo que dura el trabajo que se corta a la mitad
PACIENCIA = 600                                   # lo mas que se espera a que AutoCAD vuelva a contestar
DESPACIO = 40                                     # si leer el plano cuesta mas, se pregunta antes de seguir
VISIBLES = 300                                    # objetos que se mueven para que la persona vea el cambio
LECTURAS = 17                                     # las veces que se lee entero en todo el ensayo
INFORME = "informe-ensayo-autocad.json"
# Cuando una pregunta esta contestada, para no repetirla. Leer el plano se hace siempre.
CONTESTADA = {"1_contador": lambda p: p.get("en_modelo") is True and "deshacer" in p, "atomico": lambda p: "sabido" in p,
              "5_protegida": lambda p: "con_el_dibujo_aprobado" in p, "4_otro_delante": lambda p: "sabido" in p,
              "6_desvio": lambda p: "por_1000" in p, "3_largo": lambda p: "sabido" in p, "7_cortada": lambda p: "sabido" in p,
              "7_reabierta": lambda p: "sesion_nueva" in p}


class Sale(Exception):
    """La persona no quiere seguir, o no se puede."""


def _suma(ruta: Path) -> str:
    cuenta = hashlib.sha256()
    with open(ruta, "rb") as f:
        while trozo := f.read(1 << 20):
            cuenta.update(trozo)
    return cuenta.hexdigest()


def _codigo(exc: BaseException) -> str:
    """El codigo y nada mas: el texto de un error puede llevar el nombre del plano o su ruta."""
    if isinstance(exc, Fallo):
        return ev.codigo(exc)
    sitio = exc.__traceback__
    while sitio and sitio.tb_next:
        sitio = sitio.tb_next
    return type(exc).__name__ + (f"@{Path(sitio.tb_frame.f_code.co_filename).name}:{sitio.tb_lineno}" if sitio else "")


class Ensayo:
    def __init__(self, di=print, pregunta=input, duerme=time.sleep):
        self.di, self.pregunta, self.duerme = di, pregunta, duerme
        self.informe = {"liv": VERSION, "cuando": op.ahora(), "pasos": {}}
        self.uno: dict = {}                       # la copia en la que se trabaja: id, pid, titulo y ruta
        self.dos: dict = {}
        self.base: ev.Foto | None = None          # la ultima lectura entera de la copia
        self.tarda = 0.0                          # lo que cuesta leerla
        self.guion = False
        self.unidad = ""
        self.rutas: tuple = ()
        self.va = ""                              # por donde va el paso: si se rompe, se sabe donde

    # ───── Hablar con AutoCAD ─────

    def _pide(self, h, datos=None, plazo=60):
        return plano._pide(h, datos, plazo)

    def _documentos(self) -> list[dict]:
        return [d for d in self._pide("dwg_list_open_documents").get("documents") or [] if isinstance(d, dict)]

    @staticmethod
    def _el_de_delante() -> int:
        """El conector solo abre o cambia de dibujo si tiene fijado el que hay delante. Con esto no se escribe en nada."""
        try:
            return programas._confirma_dibujo(sin_dibujo=True)["pid"]
        except Fallo as fallo:                    # tenia fijado otro; al decirlo ya se ha pasado al de ahora
            if fallo.code != "AUTOCAD_OTRO":
                raise
            return programas._confirma_dibujo(sin_dibujo=True)["pid"]

    def _espera_autocad(self) -> None:
        """Antes de hacer copias o de preguntar nada: que AutoCAD conteste. Si no, se dice que hacer y se espera."""
        while True:
            try:
                self._el_de_delante()
                return
            except Fallo as exc:
                self.di("\n" + self._por_que(exc))
            if not self._pide_mano("Cuando esté listo"):
                raise Sale("Lo dejo aquí. No he hecho nada.")

    @staticmethod
    def _por_que(exc: Fallo) -> str:
        """Lo que pasa y como se arregla. El codigo solo no le sirve a nadie."""
        if _codigo(exc) in ("HOST_BUSY", "ACAD_BUSY"):
            return "AutoCAD está ocupado: tiene un comando a medias o un cuadro abierto. Pulsa Esc en AutoCAD y cierra los cuadros."
        if exc.code == "AUTOCAD_CUAL":
            return "Hay más de un AutoCAD abierto. Deja solo uno."
        if exc.code != "PROGRAMA_CERRADO":
            return str(getattr(exc, "claro", "") or exc)[:400]
        if pc.corre("acad.exe") is False:
            return "AutoCAD no está abierto. Ábrelo y espera a que termine de cargar."
        return ("AutoCAD está abierto, pero no contesta a LIV. Lo normal es que aún esté cargando: espera a ver la pantalla de inicio.\n"
                "Si sigue igual, escribe MCPSTART en la línea de comandos de AutoCAD y pulsa Enter. Si dice que no conoce ese comando,\n"
                "le falta el complemento: instálalo en LIV, en «Conexiones», y reinicia AutoCAD. Y si lo abriste como administrador,\n"
                "ciérralo y ábrelo normal.")

    def _pasa_a(self, copia: dict) -> None:
        self._libre("dwg_activate_document", {"document_id": copia["id"]})

    def _libre(self, h, datos, plazo=60) -> int:
        """Abrir o cambiar de dibujo. Si AutoCAD dice que esta con otro comando no lo ha empezado: se le espera."""
        for vuelta in range(6):
            try:
                pid = self._el_de_delante()
                self._pide(h, datos, plazo)
                return pid
            except Fallo as exc:
                if vuelta == 5 or _codigo(exc) not in ("COMMAND_IN_PROGRESS", "NOT_IN_CONTEXT", "HOST_BUSY"):
                    raise
                self.duerme(2)

    def _abre(self, ruta: Path) -> dict:
        """Abre una copia y la reconoce por su nombre, que no puede tener ningun otro dibujo."""
        pid = self._libre("dwg_open_drawing", {"path": str(ruta), "activate": True, "read_only": False, "timeout_seconds": 600}, 630)
        suyo = next((d for d in self._documentos() if str(d.get("name") or "").casefold() == ruta.name.casefold()), None)
        if not suyo or not suyo.get("document_id"):
            raise Fallo("AutoCAD no ha abierto la copia.", "ENSAYO_COPIA", 502)
        return {"id": str(suyo["document_id"]), "pid": pid, "titulo": ruta.name, "ruta": ruta}

    def _fija(self) -> None:
        """Antes de cada cambio: que lo que hay delante sea la copia. Si no, no se hace."""
        programas._fija_dibujo(self.uno)
        delante = next((d for d in self._documentos() if d.get("active")), {})
        if str(delante.get("document_id")) != self.uno["id"] or str(delante.get("name") or "").casefold() != self.uno["titulo"].casefold():
            raise Fallo("El dibujo que está delante no es la copia del ensayo.", "ENSAYO_NO_ES_LA_COPIA", 409)

    def _lee(self) -> ev.Foto:
        self._fija()
        for vuelta in range(4):
            try:
                foto = ev.foto(self._pide)
                break
            except Fallo as exc:                  # algo ha cambiado mientras se leia: se lee otra vez, y se cuenta
                if vuelta == 3 or _codigo(exc) not in ("QUERY_CHANGED", "FOTO_MOVIDA"):
                    raise
                self.informe.setdefault("relecturas", []).append(self.va)
                self.duerme(1)
        if foto.dibujo != self.uno["id"]:
            raise Fallo("He leído otro dibujo.", "ENSAYO_NO_ES_LA_COPIA", 409)
        return foto

    def _contador(self) -> str:
        dibujo, contador = ev.contador(self._pide)
        if dibujo != self.uno["id"]:
            raise Fallo("El dibujo que está delante no es la copia del ensayo.", "ENSAYO_NO_ES_LA_COPIA", 409)
        return contador

    def _manda(self, ordenes=None, datos_guion=None, plazo=120) -> dict:
        """Un cambio, UNA vez, y lo que consta de el."""
        fallo, dentro, desde = None, None, time.monotonic()
        with programas.CAD:
            self._fija()
            desde = time.monotonic()
            try:
                if datos_guion is not None:
                    dentro = guion_cad.resultado(self._pide("dwg_send_code", guion_cad.orden(**datos_guion), plazo))
                else:
                    self._pide("dwg_batch_execute", {"commands": json.dumps(ordenes), "atomic": True}, plazo)
            except Fallo as exc:
                fallo = exc
        return {"sabido": ev.sabido(fallo), "codigo": _codigo(fallo) if fallo else "", "segundos": round(time.monotonic() - desde, 1), "dentro": dentro}

    def _espera(self) -> dict:
        """Leer hasta que conteste. Es lo unico que se repite: una lectura no cambia nada."""
        desde, negadas = time.monotonic(), Counter()
        while time.monotonic() - desde < PACIENCIA:
            try:
                ev.contador(self._pide)
                return {"contesta_a_los": round(time.monotonic() - desde, 1), "antes_dijo": dict(negadas)}
            except Fallo as exc:
                negadas[_codigo(exc)] += 1
                if exc.code in ("ENLACE_CERRADO", "ENLACE_CAIDO"):
                    plano._abre()
                self.duerme(1)
        return {"contesta_a_los": None, "antes_dijo": dict(negadas)}

    def _observa(self, antes: ev.Foto, debe: dict) -> dict:
        """Como queda, con las mismas reglas que usara LIV."""
        ahora = self._lee()
        que, como = ev.observa(antes, debe, ahora)
        self.base = ahora
        return {"observado": que, **({"comprobados": [como.por_caja, como.por_sitio, como.solo_capa],
                                      "mal": len(como.distintos) + len(como.faltan) + len(como.vuelven)} if como else {})}

    # ───── De que objetos se puede tirar ─────

    def _libres(self) -> list[str]:
        cerradas = {c for c, x in plano._capas().items() if x.get("is_locked")}
        return [h for h, o in self.base.objetos.items() if o.capa not in cerradas]

    def _uno_facil(self) -> str:
        """Un objeto cualquiera cuya caja se pueda comprobar."""
        for h in self._libres():
            o = self.base.objetos[h]
            if o.caja and not o.recalcula:
                return h
        raise Fallo("El plano no tiene ningún objeto con el que ensayar.", "ENSAYO_VACIO", 409)

    def _a_la_vista(self) -> tuple[list[str], float]:
        """Un cambio que se vea en la pantalla: las piezas mas grandes, un 10 % de lo ancho del plano. Un milimetro no lo ve nadie."""
        van = [(h, self.base.objetos[h].caja) for h in self._libres() if self.base.objetos[h].caja and not self.base.objetos[h].recalcula]
        if not van:
            raise Fallo("El plano no tiene ningún objeto con el que ensayar.", "ENSAYO_VACIO", 409)
        ancho = max(c[3] for _h, c in van) - min(c[0] for _h, c in van)
        van.sort(key=lambda x: (x[1][3] - x[1][0]) + (x[1][4] - x[1][1]), reverse=True)
        return [h for h, _c in van[:VISIBLES]], max(1.0, float(round(ancho / 10)))

    @staticmethod
    def _corre(ids, dx) -> dict:
        return {"cmd": "move_entities", "params": {"handles": list(ids), "vector": {"x": dx, "y": 0, "z": 0}}}

    # ───── Las siete preguntas ─────

    def lectura(self) -> dict:
        """2. Cuanto tarda en leer un plano entero."""
        desde = time.monotonic()
        self.base = self._lee()
        self.tarda = time.monotonic() - desde
        tipos = Counter(o.tipo or "?" for o in self.base.objetos.values())
        info = self._pide("dwg_get_drawing_info")
        self.unidad = plano.SUYAS.get(str(info.get("insunits") or "").lower(), "")
        return {"objetos": len(self.base.objetos), "segundos": round(self.tarda, 1), "tipos": dict(tipos.most_common(40)),
                "sin_caja": sum(o.caja is None for o in self.base.objetos.values()),
                "se_recalculan": sum(o.recalcula for o in self.base.objetos.values()),
                "coordenada_mayor": f"{ev.lejos(self.base.objetos):.3g}", "unidad": self.unidad or "ninguna"}

    def _en_modelo(self) -> tuple[bool, bool]:
        """Si se ve Modelo, y si ha habido que cambiar. El cambio va en Modelo: desde una presentacion se ve por una ventana y Ctrl+Z puede
        deshacer lo de la presentacion. Se le pide a la persona: hacerlo LIV seria otro cambio mas en la lista de deshacer."""
        for vuelta in range(4):
            if str(self._pide("dwg_get_drawing_info").get("current_space") or "").lower() != "paper":
                return True, vuelta > 0
            if vuelta == 3 or not self._pide_mano("La copia se está viendo en una presentación (Layout) y el cambio va en Modelo.\n"
                                                  "      En AutoCAD, abajo a la izquierda, haz clic en la pestaña «Modelo» (o «Model»)"):
                return False, vuelta > 0
        return False, True

    def contador(self) -> dict:
        """1. Si el contador se esta quieto cuando nadie toca nada, y se mueve al editar, deshacer y rehacer."""
        self.va = "ir a Modelo"
        bien, cambio = self._en_modelo()
        if not bien:
            return {"hecho": False, "en_modelo": False, "por": "la copia estaba en una presentación y no en Modelo"}
        if cambio:
            self.base = self._lee()               # al cambiar de pestana AutoCAD ya ha anotado cosas suyas
        antes, (cuales, dx), out = self.base, self._a_la_vista(), {"en_modelo": True}
        self.va = "contar"
        cero = self._contador()
        out["leer_no_lo_mueve"] = cero == antes.contador
        self.duerme(3)
        out["quieto_a_los_3_s"] = self._contador() == cero
        self._pide("dwg_zoom_extents")
        out["encuadrar_no_lo_mueve"] = self._contador() == cero
        if not self._pide_mano("Pon AutoCAD a la vista, al lado de esta ventana. Voy a mover de golpe una parte del plano hacia la derecha.\n"
                               "      Cuando estés mirando el dibujo"):
            return out
        orden = [self._corre(cuales, dx)]
        hecho = self._manda(orden)
        uno = self._contador()
        out["editar"] = {**{k: hecho[k] for k in ("sabido", "codigo")}, "lo_mueve": uno != cero, **self._observa(antes, ev.espera(antes, orden))}
        out["movidos"] = len(cuales)
        out["se_vio"] = str(self.pregunta(f"   >> He movido {len(cuales)} objetos. ¿Lo has visto en el dibujo? Pon S o N: ")).strip().lower() in ("s", "si", "sí")
        self.va, con = "deshacer", "ctrl_z"
        # Mover la vista con la rueda tambien entra en la lista de deshacer (`_u INTELLIPAN`) y se lleva el Ctrl+Z.
        # Un clic en un hueco vacio abre una seleccion y tambien se lo come: el clic va en la pestana, y Esc por si acaso.
        if not self._pide_mano(f"En AutoCAD, haz clic en la pestaña del dibujo «{self.uno['titulo']}», pulsa Esc y después Ctrl+Z UNA vez.\n"
                               "      No muevas la vista ni uses la rueda del ratón: Ctrl+Z desharía eso y no mi cambio. Cuando lo hayas pulsado"):
            return out
        # Que el contador se mueva no es que lo haya deshecho: puede haber deshecho otra cosa. Manda como queda el dibujo.
        dos, queda = self._contador(), self._observa(antes, ev.espera(antes, orden))
        if queda["observado"] != op.COMO_ANTES and self._pide_mano("El dibujo sigue movido. Ahora sin atajo: en AutoCAD escribe _U y pulsa Enter UNA vez"):
            dos, queda, con = self._contador(), self._observa(antes, ev.espera(antes, orden)), "orden_u"
        volvio = queda["observado"] == op.COMO_ANTES
        out["deshacer"] = {"lo_mueve": dos != uno, "con": con if volvio else "", "volvio": volvio, "vuelve_al_de_antes": dos == cero,
                           "seguia_en_modelo": str(self._pide("dwg_get_drawing_info").get("current_space") or "").lower() != "paper", **queda}
        if not volvio:
            dicho = str(self.pregunta("   >> El dibujo sigue movido. ¿Qué pasó al pulsar? 1: lo pulsé y no hizo nada · 2: deshizo otra cosa · 3: no llegué a pulsarlo: ")).strip()
            out["deshacer"]["dice_la_persona"] = {"1": "no hizo nada", "2": "deshizo otra cosa", "3": "no lo pulsó"}.get(dicho, "")
        elif self._pide_mano("Lo ha deshecho. Ahora pulsa Ctrl+Y UNA vez"):
            out["rehacer"] = {"lo_mueve": self._contador() != dos, **self._observa(antes, ev.espera(antes, orden))}
        return out

    def atomico(self) -> dict:
        """Si un cambio con un paso imposible se deshace entero."""
        antes, cual = self.base, self._uno_facil()
        hecho = self._manda([self._corre([cual], 1), self._corre(["FFFFFFFFFF"], 1)])
        self.base = ahora = self._lee()
        igual = ev.compara(antes.objetos, ahora.objetos, ev.tolerancia(ev.lejos(antes.objetos), None) or 0).iguales
        return {"sabido": hecho["sabido"], "codigo": hecho["codigo"], "queda_como_estaba": igual, "el_contador_se_mueve": ahora.contador != antes.contador}

    def protegida(self) -> dict:
        """5. Si el guion fijo se niega cuando el dibujo no es el aprobado."""
        if not self.guion:
            return {"hecho": False, "por": "sin permiso para el guion, o el código está apagado en AutoCAD"}
        cual, desde = self._uno_facil(), time.monotonic()
        self.va = "mirar con el guion"
        visto = self._manda(datos_guion={"modo": "mira"})
        if not visto["dentro"]:
            self.guion = False
            return {"hecho": False, "por": visto["codigo"]}
        out = {"mirar": round(time.monotonic() - desde, 1), "objetos_iguales": visto["dentro"].get("objetos") == len(self.base.objetos)}
        cambio = {"modo": "cambia", "espera": visto["dentro"]["huella"], "solo": [cual], "pasos": [{"que": "mueve", "x": 1}]}
        antes = self.base
        self.va = "leer tras mover"
        self._manda([self._corre([cual], 5)])     # lo que haria la persona entre la propuesta y el permiso
        self.base = movido = self._lee()
        negado = self._manda(datos_guion=cambio)
        self.va = "leer tras la negativa"
        out["con_el_dibujo_cambiado"] = {"dice": (negado["dentro"] or {}).get("resultado") or negado["codigo"],
                                         "no_toca_nada": self._lee().objetos == movido.objetos}
        self.va = "leer tras devolverlo"
        self._manda([self._corre([cual], -5)])
        self.base = antes = self._lee()
        de_nuevo = self._manda(datos_guion={"modo": "mira"})["dentro"] or {}
        self.va = "leer tras el cambio"
        bien = self._manda(datos_guion={**cambio, "espera": de_nuevo.get("huella") or ""})
        out["con_el_dibujo_aprobado"] = {"dice": (bien["dentro"] or {}).get("resultado") or bien["codigo"], "segundos": bien["segundos"],
                                         **self._observa(antes, ev.espera(antes, [self._corre([cual], 1)]))}
        return out

    def otro_delante(self) -> dict:
        """4. Si se niega una orden para la copia 1 con la copia 2 delante."""
        antes, cual = self.base, self._uno_facil()
        self._fija()
        self.dos = self._abre(self.rutas[1])
        # `_abre` no cambia el dibujo fijado, que sigue siendo la copia 1. Se manda sin volver a fijar, a proposito: si
        # el conector no se negara, lo peor es que se mueva un objeto de la copia 2.
        fallo = None
        try:
            self._pide("dwg_batch_execute", {"commands": json.dumps([self._corre([cual], 1)]), "atomic": True})
        except Fallo as exc:
            fallo = exc
        out = {"sabido": ev.sabido(fallo), "codigo": _codigo(fallo) if fallo else ""}
        try:
            programas._fija_dibujo(self.uno)
            out["fijar_la_1_con_la_2_delante"] = "lo permite"
        except Fallo as exc:
            out["fijar_la_1_con_la_2_delante"] = exc.code
        self._pasa_a(self.uno)
        self.base = ahora = self._lee()
        out["la_1_sigue_igual"] = ahora.objetos == antes.objetos
        return out

    def desvio(self) -> dict:
        """6. Cuanto se desvia cada tipo de objeto al escalar y mover todo el plano."""
        antes, ids = self.base, self._libres()
        marco, _sueltos = plano._marco([{"caja": (o.caja[0], o.caja[1], o.caja[3], o.caja[4]) if o.caja else None} for o in antes.objetos.values()])
        if not marco or not ids:
            return {"hecho": False, "por": "no hay nada que medir"}
        cx, cy = (marco[0] + marco[2]) / 2, (marco[1] + marco[3]) / 2
        trozos = plano._trozos(ids, 9)
        escala = [{"cmd": "scale_entities", "params": {"handles": t, "basePoint": {"x": cx, "y": cy, "z": 0}, "scale": 1000}} for t in trozos]
        mueve = [{"cmd": "move_entities", "params": {"handles": t, "vector": {"x": -cx, "y": -cy, "z": 0}}} for t in trozos]
        out = {"objetos": len(ids), "bloqueados": len(antes.objetos) - len(ids)}
        out["por_1000"] = self._transforma(antes, escala + mueve)
        if out["por_1000"]["sabido"] == op.REVERTIDO:
            out["tipos_que_no_se_dejan"] = self._culpables(ids, cx, cy)
        elif self.tarda < DESPACIO:
            vuelta = [{"cmd": "scale_entities", "params": {"handles": t, "basePoint": {"x": 0, "y": 0, "z": 0}, "scale": 0.001}} for t in trozos]
            out["por_0_001"] = self._transforma(self.base, vuelta)
        return out

    def _transforma(self, antes: ev.Foto, ordenes: list) -> dict:
        debe, hecho = ev.espera(antes, ordenes), self._manda(ordenes)
        espera = self._espera() if hecho["sabido"] == op.SIN_RESPUESTA else {}
        self.base = ahora = self._lee()
        lejos = ev.lejos(antes.objetos, debe, ahora.objetos)
        que, como = ev.observa(antes, debe, ahora)
        return {**{k: hecho[k] for k in ("sabido", "codigo", "segundos")}, **espera, "observado": que, "coordenada_mayor": f"{lejos:.3g}",
                "tolerancia": ev.tolerancia(lejos, None), "mal": len(como.distintos) if como else None,
                "por_tipo": ev.agrupa(debe, ahora.objetos)}

    def _culpables(self, ids, cx, cy) -> list[str]:
        """Con el cambio entero deshecho, cuales son los tipos que lo impiden."""
        por: dict[str, list] = {}
        for h in ids:
            por.setdefault(self.base.objetos[h].tipo, []).append(h)
        malos = []
        for tipo, suyos in list(por.items())[:30]:
            orden = [{"cmd": "scale_entities", "params": {"handles": suyos, "basePoint": {"x": cx, "y": cy, "z": 0}, "scale": 1000}}]
            if self._manda(orden)["sabido"] != op.RESPONDIDO:
                malos.append(tipo)
        self.base = self._lee()
        return malos

    def _pesado(self, segundos: float) -> tuple[list | None, dict | None, dict]:
        """Un cambio que dure eso: con el guion se le dice cuanto; sin el, moviendo el plano entero muchas veces."""
        antes = self.base
        if self.guion:
            cual, visto = self._uno_facil(), self._manda(datos_guion={"modo": "mira"})["dentro"]
            if visto:
                datos = {"modo": "cambia", "espera": visto["huella"], "solo": [cual], "pasos": [{"que": "mueve", "x": 1}], "tarda_ms": int(segundos * 1000)}
                return None, datos, ev.espera(antes, [self._corre([cual], 1)])
        ids = self._libres()
        ordenes = [self._corre(ids, 1 if i % 2 == 0 else -1) for i in range(19)]
        return ordenes, None, ev.espera(antes, ordenes)

    def largo(self) -> dict:
        """3. Que contesta un cambio de mas de 30 segundos, y cuando vuelve a contestar una lectura."""
        por_vez = (self.informe["pasos"].get("6_desvio") or {}).get("por_1000", {}).get("segundos") or 0
        if not self.guion and por_vez * 9 < 35:
            return {"hecho": False, "por": "sin el guion, este plano no da para 30 segundos de trabajo"}
        self.di(f"   AutoCAD se va a quedar quieto unos {LARGO} segundos. Es a propósito: no lo toques.")
        antes = self.base
        ordenes, datos, debe = self._pesado(LARGO)
        hecho = self._manda(ordenes, datos)
        return {**{k: hecho[k] for k in ("sabido", "codigo", "segundos")}, "lectura": self._espera(), **self._observa(antes, debe)}

    def cortada(self) -> dict:
        """7. Como queda si el conector se cierra a la mitad (que es lo que pasa si se cierra LIV)."""
        antes = self.base
        ordenes, datos, debe = self._pesado(CORTE)
        hecho: dict = {}

        def manda():
            try:
                hecho.update(self._manda(ordenes, datos, 45))
            except Exception as exc:              # noqa: BLE001 - con el enlace cortado puede romperse por cualquier sitio
                hecho.update(sabido=op.SIN_RESPUESTA, codigo=_codigo(exc))
        hilo = threading.Thread(target=manda, daemon=True)
        hilo.start()
        self.duerme(3 if self.guion else 1)
        a_medias = hilo.is_alive()
        enlaces.ACTIVOS.cierra("autocad", 3)
        hilo.join(50)
        plano._abre()                             # otro conector, como al volver a abrir LIV
        espera = self._espera()
        return {"cortado_a_medias": a_medias, "sabido": hecho.get("sabido") or op.SIN_RESPUESTA, "codigo": hecho.get("codigo") or "SIN_VOLVER",
                "lectura": espera, **self._observa(antes, debe)}

    def reabierta(self) -> dict:
        """7. Y si se cierra el dibujo: el contador que habia ya no vale."""
        self.va = "ponerla delante"
        if self.dos:
            self._pasa_a(self.dos)
        else:
            self.dos = self._abre(self.rutas[1])
        self.va = "contar antes"
        viejo = ev.contador(self._pide)
        if not self._pide_mano(f"En AutoCAD, cierra el dibujo «{self.dos['titulo']}» SIN guardar"):
            return {"hecho": False, "por": "no se quiso"}
        self.va = "ver que se ha cerrado"
        if any(str(d.get("document_id")) == self.dos["id"] for d in self._documentos()):
            return {"hecho": False, "por": "seguía abierto"}
        self.va = "volver a abrirla"
        self.dos = self._abre(self.dos["ruta"])
        nuevo = ev.contador(self._pide)
        return {"dibujo_nuevo": nuevo[0] != viejo[0], "sesion_nueva": nuevo[1].split(":")[0] != viejo[1].split(":")[0]}

    # ───── Llevarlo ─────

    def _pide_mano(self, que: str) -> bool:
        self.di("")
        dicho = self.pregunta(f"   >> {que}, vuelve aquí y pulsa Enter (o escribe N para saltarlo): ")
        return str(dicho).strip().lower() not in ("n", "no")

    def _paso(self, nombre: str, dice: str, trabajo) -> None:
        if nombre in self.informe.get("de_antes", ()):
            return
        self.di(f"\n- {dice}")
        desde, self.va = time.monotonic(), ""
        try:
            hecho = trabajo()
        except Fallo as exc:
            hecho = {"fallo": _codigo(exc), "nuestro": exc.code, "en": self.va, "pista": ev.pista(exc) if exc.code == "MCP_FALLO" else ""}
        except Exception as exc:                  # noqa: BLE001 - un paso roto no se lleva por delante a los demas
            hecho = {"fallo": _codigo(exc)}
        self.informe["pasos"][nombre] = hecho
        self.di("   " + ("no ha salido: " + hecho["fallo"] if "fallo" in hecho else "no se ha hecho: " + str(hecho["por"]) if hecho.get("hecho") is False else "hecho")
                + f" ({time.monotonic() - desde:.0f} s)")

    def _compensa(self) -> bool:
        """Con un plano enorme esto puede ser cosa de horas: se dice cuanto y lo decide la persona."""
        if self.tarda < DESPACIO:
            return True
        veces = 9 if self.informe.get("de_antes") else LECTURAS
        self.di(f"\nLeer este plano una vez cuesta {self.tarda:.0f} segundos, y hay que leerlo unas {veces} veces: serían unos "
                f"{max(1, round(self.tarda * veces / 60))} minutos.\nEse dato ya me sirve. El resto se puede hacer con otro plano más pequeño.")
        sigue = str(self.pregunta("¿Sigo con este? Escribe SI para seguir, o Enter para dejarlo aquí: ")).strip().lower() in ("si", "sí", "s")
        self.informe["seguir_con_uno_lento"] = sigue
        return sigue

    def _lo_que_falta(self) -> None:
        """Si hay un informe de otra vez con el mismo conector, se conserva lo contestado y se pregunta lo demas."""
        try:
            viejo = json.loads((lugar.ENSAYO / INFORME).read_text(encoding="utf-8"))
            pasos = viejo["pasos"] if viejo.get("conector") == self.informe["conector"] else {}
            hechas = [n for n, vale in CONTESTADA.items() if isinstance(pasos.get(n), dict) and vale(pasos[n])]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return
        if not hechas or len(hechas) == len(CONTESTADA):
            return
        self.di(f"\nDe la otra vez ya hay {len(hechas)} respuestas de {len(CONTESTADA)}. Lo que falta son unos 3 minutos.")
        if str(self.pregunta("Pulsa Enter para hacer solo lo que falta, o escribe T para repetirlo todo: ")).strip().lower() in ("t", "todo"):
            return
        self.informe["de_antes"] = hechas
        self.informe["pasos"] = {n: pasos[n] for n in hechas}

    def _elige(self, dicho: str) -> Path:
        if dicho:
            return Path(dicho)
        suyos = [d for d in self._documentos() if d.get("path")]
        if not suyos:
            raise Sale("No hay ningún plano guardado abierto en AutoCAD. Abre uno, o arrastra un .dwg encima de ENSAYO_AUTOCAD.cmd.")
        self.di("\nPlanos abiertos en AutoCAD. De cuál hago la copia:")
        for n, d in enumerate(suyos, 1):
            self.di(f"  {n}. {d.get('name')}")
        cual = str(self.pregunta("Número (o Enter para salir): ")).strip()
        if not cual.isdigit() or not 1 <= int(cual) <= len(suyos):
            raise Sale("No he hecho nada.")
        return Path(str(suyos[int(cual) - 1]["path"]))

    def _copia(self, original: Path) -> tuple[Path, Path]:
        if original.suffix.lower() != ".dwg" or not original.is_file():
            raise Sale("Eso no es un plano .dwg que pueda leer.")
        lugar.ENSAYO.mkdir(parents=True, exist_ok=True)
        for vieja in lugar.ENSAYO.glob("LIV-ensayo-*"):       # las de otra vez; solo las que hizo esto
            try:
                vieja.unlink()
            except OSError:
                pass                              # sigue abierta en AutoCAD
        marca = uuid.uuid4().hex[:6]
        rutas = tuple(lugar.ENSAYO / f"LIV-ensayo-{marca}-{n}.dwg" for n in (1, 2))
        for ruta in rutas:
            shutil.copyfile(original, ruta)
        return rutas

    def corre(self, dicho: str = "") -> dict:
        plano._abre()
        enlace = enlaces.ACTIVOS._vivos.get("autocad") or {}
        self.informe["conector"] = enlace.get("version") or ""
        self._espera_autocad()
        self.di("\nAutoCAD contesta.")
        self._lo_que_falta()
        original = self._elige(dicho)
        rutas = self.rutas = self._copia(original)
        antes = _suma(original)
        if {_suma(r) for r in rutas} != {antes}:
            raise Sale("La copia no ha salido igual que el original. No sigo.")
        sin_guardar = self._sin_guardar(original)
        self.informe["mb"] = round(original.stat().st_size / 1e6, 1)
        self.di(f"\nCopias hechas en {lugar.ENSAYO}. Desde aquí solo se tocan las copias.")
        if sin_guardar:
            self.di("OJO: el original tiene cambios sin guardar. La copia es de lo último guardado.")
        self._permiso()
        try:
            self.uno = self._abre(rutas[0])
            self._paso("2_lectura", "Leer el plano entero y medir cuánto tarda", self.lectura)
            if self.base is not None and self._compensa():
                self._paso("1_contador", "Ver si AutoCAD lleva bien la cuenta de los cambios", self.contador)
                self._paso("atomico", "Un cambio con un paso imposible: ¿se deshace entero?", self.atomico)
                self._paso("5_protegida", "Mover un objeto antes del permiso: ¿el guion se niega?", self.protegida)
                self._paso("4_otro_delante", "Una orden para la copia 1 con la copia 2 delante: ¿se niega?", self.otro_delante)
                self._paso("6_desvio", "Escalar y mover el plano entero, y medir cada objeto", self.desvio)
                self._paso("3_largo", "Un cambio de más de 30 segundos", self.largo)
                self._paso("7_cortada", "Cortar el conector a la mitad de un cambio", self.cortada)
                self._paso("7_reabierta", "Cerrar y volver a abrir un dibujo", self.reabierta)
        except (Fallo, KeyboardInterrupt) as exc:
            self.informe["cortado"] = _codigo(exc)
            self.di("\nLo he dejado aquí. " + (self._por_que(exc) if isinstance(exc, Fallo) else "Lo has parado tú."))
        ahora = self._sin_guardar(original)
        self.informe["original_intacto"] = _suma(original) == antes and (None in (ahora, sin_guardar) or ahora == sin_guardar)
        self.informe["copias_sin_guardar"] = all(r.is_file() and _suma(r) == antes for r in rutas)
        self.informe["capacidades"] = self.capacidades() if self.informe["pasos"] else None      # sin probar no se dice nada
        return self.informe

    def _sin_guardar(self, original: Path):
        """Si el original esta abierto, si tiene cambios sin guardar: tiene que acabar igual que empezo."""
        try:
            return next((d.get("has_unsaved_changes") for d in self._documentos()
                         if d.get("path") and os.path.normcase(str(d["path"])) == os.path.normcase(str(original))), None)
        except Fallo:
            return None

    def _permiso(self) -> None:
        """El guion fijo es codigo, y su regla es que el codigo esta apagado: se pregunta cada vez."""
        if {"5_protegida", "3_largo", "7_cortada"} <= set(self.informe.get("de_antes", ())):
            return                                # nada de lo que falta lo usa: no se pregunta
        if not programas._con_scripts(programas.POR_ID["autocad"]):
            self.di("\nEl código está apagado en la conexión de AutoCAD: me salto las pruebas del guion fijo.")
            return
        lugar.ENSAYO.mkdir(parents=True, exist_ok=True)
        texto = lugar.ENSAYO / "guion-fijo.txt"
        texto.write_text(guion_cad.GUION, encoding="utf-8")
        self.di("\nHay una forma más segura de cambiar un plano: un guion de LIV, siempre el mismo, que comprueba el dibujo\n"
                "y lo cambia en un solo paso. Es código, y por eso te lo pregunto. Solo se usaría en las copias.\n"
                f"Puedes leerlo entero en {texto}")
        while True:                               # una tecla de mas no es un si, pero tampoco un no
            dicho = str(self.pregunta("¿Lo pruebo en las copias? Escribe SI para permitirlo, o Enter para saltarlo: ")).strip().lower()
            if dicho in ("", "n", "no", "si", "sí", "s"):
                break
            self.di("Eso no lo entiendo. Escribe solo SI, o pulsa Enter para saltarlo.")
        self.guion = dicho in ("si", "sí", "s")
        self.informe["guion_permitido"] = self.guion

    def capacidades(self) -> dict:
        """Lo que AutoCAD permite asegurar, segun lo que se ha visto y no segun lo que dicen sus papeles."""
        pasos = self.informe["pasos"]
        otro, entera, protegida = (pasos.get(k) or {} for k in ("4_otro_delante", "atomico", "5_protegida"))
        destino = otro.get("sabido") == op.RECHAZADO and otro.get("la_1_sigue_igual") is True
        cambiado, bueno = protegida.get("con_el_dibujo_cambiado") or {}, protegida.get("con_el_dibujo_aprobado") or {}
        estado = (cambiado.get("dice") == "OTRO_DIBUJO" and cambiado.get("no_toca_nada") is True
                  and bueno.get("dice") == "CAMBIADO" and bueno.get("observado") == op.COMO_EL_RESULTADO)
        sin_ver = "con_el_dibujo_aprobado" not in protegida
        atomico = entera.get("sabido") == op.REVERTIDO and entera.get("queda_como_estaba") is True
        return {"con_el_conector": {"al_escribir": "destino" if destino else "nada", "atomico": atomico},
                "con_el_guion": {"al_escribir": "sin determinar" if sin_ver else "estado" if destino and estado else "destino" if destino else "nada"} if self.guion or not sin_ver else None}


def _imprime(*que) -> None:
    texto = " ".join(str(q) for q in que)
    try:
        print(texto, flush=True)
    except UnicodeEncodeError:                    # una consola que no pinta tildes
        print(texto.encode("ascii", "replace").decode("ascii"), flush=True)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ensayo = Ensayo(di=_imprime, pregunta=input, duerme=time.sleep)
    try:
        informe = ensayo.corre((argv[0] if argv else "").strip().strip('"'))
    except Sale as exc:
        _imprime("\n" + str(exc))
        return 1
    except (Fallo, OSError, EOFError, KeyboardInterrupt) as exc:
        if getattr(exc, "code", "") == "PROGRAMA_SIN_CONECTAR":
            exc = Fallo("AutoCAD no está conectado con LIV. Abre LIV, conéctalo en «Conexiones» y vuelve a probar.", exc.code, 409)
        _imprime("\nNo he podido empezar: " + str(getattr(exc, "claro", "") or exc or type(exc).__name__))
        return 1
    finally:
        enlaces.ACTIVOS.cierra_todo()
    destino = lugar.ENSAYO / INFORME
    destino.write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    _imprime("\nEl original " + ("sigue exactamente igual." if informe["original_intacto"] else "NO está como al empezar: míralo antes de guardar nada."))
    if ensayo.uno:
        _imprime("Ya puedes cerrar en AutoCAD los dibujos «LIV-ensayo-…» sin guardarlos.")
    _imprime("\nEl informe, sin nombres ni textos de tu plano, está en:\n  " + str(destino))
    if os.name == "nt":
        subprocess.Popen(["explorer", "/select,", str(destino)])
    return 0 if informe["original_intacto"] else 2


if __name__ == "__main__":
    sys.exit(main())
