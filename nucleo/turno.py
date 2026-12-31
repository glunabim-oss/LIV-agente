"""Un turno de principio a fin: el agente trabaja en su hilo, y aqui se va contando lo que pasa.

Lo mismo da quien mire: la ventana (servidor.Puerta), o nadie, si lo ha puesto en marcha LIV al repartir (SinVentana). Por eso
aqui no se sabe nada de peticiones ni de paginas. Cuantos hay a la vez y quien espera, en nucleo/coordinador.py.
"""
from __future__ import annotations

import queue
import threading
import time

from . import al_terminar, aprende, averias, habla, hilo, lugar, hoja, maquetas, nube, papel, registro, sesion, trabajos, trabajos_vista
from .errores import Fallo


RAROS = ("NUBE_FALLO", "NUBE_RECHAZA")            # lo que Claude no ha entendido de lo que manda LIV: no lo arregla la persona


def _pagado(exc: BaseException) -> dict:
    """Lo que costo un turno que no salio: tambien se ha pagado, y cuenta en lo de su chat."""
    usd = float(getattr(exc, "gastado", 0.0) or 0.0)
    return {"usd": usd} if usd else {}


class Cuenta:
    """Llevar un turno de principio a fin y apuntar lo que pasa. Quien hereda pone `liv`, `_v`, `_dicho` y como se le cuenta a
    la ventana: `_abre` antes de la primera linea y `_sale` con cada una. Si dan OSError, es que no hay nadie mirando."""

    def _abre(self) -> None:
        """Lo que haga falta antes de contar nada."""

    def _sale(self, evento: dict) -> None:
        raise NotImplementedError

    def _linea(self, evento) -> bool:
        """Contarle algo a la ventana. Aunque ya no este, queda apuntado: al volver lo pide."""
        evento = self._v.sesion.apunta(self._v.sesion.id, evento)
        if evento.get("t") == "accion":
            with self._apuntando:
                self._a_medias.append({"ve": evento.get("ve"), "ok": evento.get("ok")})
                if evento.get("ve") in self._iba:
                    self._iba.remove(evento.get("ve"))
            if not self._v.chat:                  # los de «Trabajar» tienen su hoja
                self._apunta()
        if not self._hay:
            return False
        try:
            self._sale(evento)
            return True
        except OSError:
            self._hay = False
            return False

    def _va(self, ve: str) -> None:
        """El agente va a cambiar algo: se escribe antes, en la hoja del chat o en lo que esta a medias. Si no se puede, no se hace."""
        if self._v.chat:
            hoja.va(self._v.chat, self._v.sesion.id, ve)
            return
        with self._apuntando:
            self._iba.append(ve)
        self._apunta(exige=True)

    def _apunta(self, menos: str = "", exige: bool = False) -> None:
        """Lo que se esta haciendo hablando con ella, y las tarjetas que siguen delante. `menos`: la que se acaba de contestar."""
        espera = [x["ve"] for x in self.liv.vivas("") if x["id"] != menos or not menos]
        with self._apuntando:                     # lo llaman el que cuenta y el que trabaja, cada uno en su hilo
            sesion.apunta_a_medias(self._v.sesion.id, self._pedido, self._a_medias, espera, self._solo_no, self._iba, len(self._v.fotos), exige)

    def _entero(self, trabajo):
        a, v = self.liv, self._v
        self._hay, fin, desde = True, {"como": "fallo"}, time.monotonic()
        self._cuenta_al_acabar = ""                # lo que se dira de como ha ido, si acaba con la persona fuera
        self._a_medias, self._pedido, self._solo_no = [], v.sesion.turno("")["dicho"], False
        self._iba, self._apuntando = [], threading.Lock()      # lo que se ha empezado a cambiar y aun no ha dicho como fue
        if not v.chat and self._pedido:            # sin pedido es un clic: se apunta al saber que ha contestado
            self._apunta()
        try:
            self._abre()
        except OSError:
            self._hay = False
        try:
            fin = self._cuenta(trabajo)
        finally:
            for x in a.por_aclarar():
                self._linea({"t": "operacion", "operacion": x})
            suya = maquetas.del_turno(v.chat) if v.chat else None      # lo que ha dibujado y no esta puesto, para verlo
            if suya:
                self._linea({"t": "maqueta", "maqueta": suya})
            for x in papel.del_turno(v.sesion.id, v.chat or ""):      # y los documentos que ha dejado
                self._linea({"t": "papel", "papel": x})
            espera = a.queda_esperando(v)          # acabar el turno no es acabar lo que se pidio
            if v.chat and not a.registra(v, v.sesion.turno("")["eventos"] + [{"t": "fin", **fin}], espera):
                self._linea({"t": "nota", "d": trabajos_vista.SIN_REGISTRAR})
            self._linea({"t": "fin", **fin})
            sesion.acaba_a_medias(v.sesion.id, self._pedido, self._a_medias, () if v.chat else [x["ve"] for x in espera])
            self._avisa(fin.get("como"), espera, time.monotonic() - desde)
            if fin.get("como") == "completo":
                aprende.mira(a.agente(v.chat or ""), v.chat or "")

    def _avisa(self, como, espera: list, segundos: float) -> None:
        """Si ha sido largo y ya no esta delante, que se entere en la tablet o el telefono."""
        chat = self._v.chat or ""
        if chat and trabajos.de_la_tablet(chat):   # de esos ya avisa para_pc.py
            return
        al_terminar.acabo(self._v.sesion.id, trabajos.titulo(chat) if chat else al_terminar.corto(self._pedido) or "Lo que me pediste", str(como or "fallo"),
                          self._cuenta_al_acabar, segundos, espera[0]["ve"] if espera else "", chat=chat)

    def _cuenta(self, trabajo) -> dict:
        """El agente trabaja en su hilo y aqui se va contando lo que pasa. Da lo que lleva el `fin`."""
        a, v = self.liv, self._v
        lineas: queue.Queue = queue.Queue()
        hablador = v.hablador = habla.Hablador(lineas.put, a.sentidos.di, a.guarda)
        visto = habla.SinMarcas()                       # a la pantalla no van las indicaciones para la voz

        def cuenta(evento):
            # Trabajo en un programa pedido hablando con ella: pasa a su propio chat, y la ventana lo sabe antes de verlo.
            if v.chat == "" and (evento.get("trabaja") or evento.get("pedido") and evento.get("tema") == "charla" and evento.get("programa")):
                chat = a.pasa_a_trabajo(v, evento, self._dicho)
                if chat:
                    lineas.put({"t": "trabajo", "trabajo": trabajos_vista.vista(chat, {chat["id"]})})
            lineas.put(evento)

        def corre():
            with hilo.ejecuta(v.sesion.id, self._va, v.chat or ""):      # lo que haga en un plano queda apuntado con este turno
                try:
                    fin = trabajo(cuenta) or {}
                except Fallo as fallo:
                    if fallo.code in RAROS:
                        with hilo.dentro(v.chat or ""):      # el chat ha podido nacer con el turno ya empezado
                            averias.apunta(fallo, "claude", fallo.code)
                    lineas.put({"t": "fallo", "d": str(fallo), "codigo": fallo.code})
                    fin = _pagado(fallo)
                except Exception as exc:          # noqa: BLE001
                    with hilo.dentro(v.chat or ""):
                        lineas.put({"t": "fallo", "d": averias.frase(exc, "turno"), "codigo": "INTERNO"})
                    fin = _pagado(exc)
            lineas.put({"t": "_fin", "fin": fin})
        threading.Thread(target=corre, daemon=True, name="liv-turno").start()
        fin, como = {}, "completo"
        # Cuánto tarda cada parte: sin esto, «va lento» no dice dónde.
        empezo, oido_s, primera, voz, oyo, fallo = time.monotonic(), 0.0, None, None, "", ""
        audio_s, acabo, frases = None, None, []
        while True:
            evento = lineas.get()
            tipo = evento["t"]
            if tipo == "oido":
                oido_s, oyo, audio_s = float(evento.get("s") or 0), evento["d"], evento.get("audio")
            elif tipo == "fallo":
                fallo, como = evento.get("codigo", ""), "fallo"
                self._cuenta_al_acabar = str(evento.get("d") or "")
            elif tipo == "parado":
                como = "parado"
            elif tipo in ("voz", "muda") and voz is None:
                voz = time.monotonic()
            if tipo == "_dicha":
                frases.append({k: v for k, v in evento.items() if k != "t"})
                continue
            suelto = ""
            if tipo == "texto":
                if primera is None:
                    primera = time.monotonic()
                hablador.alimenta(evento["d"])
                evento = {**evento, "d": visto.pasa(evento["d"])}
                if not evento["d"]:
                    continue                      # era una indicacion, o un trozo de una
            elif tipo in ("accion", "permiso"):
                hablador.paso()                   # lo que dijo antes de hacerlo no hace falta oirlo
                if hablador.consulta:
                    pass                          # la ha pedido para oirla: entera
                elif evento.get("breve") == "dato":
                    if hablador.queda is None:
                        hablador.breve(habla.DATO)
                elif evento.get("breve"):
                    # Al trabajar, una frase; o ninguna, si la persona la quiere callada. Un fallo y lo que
                    # espera su clic se dicen siempre: sin oirlo, no se enteraria.
                    hecho = tipo == "accion" and evento.get("ok")
                    hablador.breve(0 if hecho and lugar.cuando_habla() == "callada" else habla.CONFIRMA)
                elif hablador.queda is not None and not evento.get("ok"):
                    hablador.breve()
            elif tipo == "sigue":
                hablador.paso()
                suelto = visto.resto()
            elif tipo == "_fin":
                fin, acabo = evento["fin"], time.monotonic()
                hablador.cierra()
                suelto = visto.resto()
            # Un corchete que se quedo abierto no era una indicacion: sale como texto.
            if suelto and not self._linea({"t": "texto", "d": suelto}):
                hablador.calla()
            if tipo == "_fin":
                continue
            elif tipo == "_voz_fin":
                break
            # Si la ventana se fue, el turno se termina: cortarlo a medias dejaria al agente a mitad de una
            # accion. Sin nadie que lo oiga, no se gasta voz.
            if not self._linea(evento):
                hablador.calla()
        tiempos = {"audio": audio_s, "oido": round(oido_s, 1),
                   "piensa": round(max(0.0, primera - empezo - oido_s), 1) if primera else None,
                   # de la primera palabra a la ultima: lo que tarda Claude en escribirlo todo
                   "escribe": round(acabo - primera, 1) if acabo and primera else None,
                   "voz": round(voz - primera, 1) if voz and primera else None,
                   "muda": any(not f["ok"] for f in frases),
                   "letras": sum(f["letras"] for f in frases if f["paga"]),
                   "total": round(time.monotonic() - empezo, 1)}
        agente = a.agente(v.chat or "")
        if fin or fallo:
            registro.apunta({"turno": v.sesion.id, **({"chat": v.chat} if v.chat else {}), "modelo": agente.modelo, **tiempos, "usd": fin.get("usd", 0),
                             "oyo": oyo[:200], "dijo": str(fin.get("dijo", ""))[:200],
                             "fallo": fallo, "frases": frases, **({"tropiezos": agente.tropiezos} if agente.tropiezos else {}),
                             **{k + "_estado": v for k, v in a.sentidos.estado().items()}})
        self._cuenta_al_acabar = self._cuenta_al_acabar or str(fin.get("dijo") or "")
        fin = {k: v for k, v in fin.items() if k != "dijo"}
        if fin:
            fin["tiempos"] = tiempos
            fin["con"] = nube.NOMBRES.get(agente.modelo, "")
        return {"como": como, **fin}


class SinVentana(Cuenta):
    """Un turno que pone en marcha LIV al repartir: nadie espera su respuesta, y la ventana lo sigue por su sesion."""

    def __init__(self, liv, v):
        self.liv, self._v, self._dicho, self._fotos = liv, v, v.encargo["que"], list(v.encargo["fotos"])

    def _abre(self) -> None:
        raise OSError("sin ventana")

    def haz(self) -> None:
        a, v = self.liv, self._v

        def trabajo(emite):
            a.consta(v, self._dicho)
            v.hablador.calla()
            if self._fotos:
                emite({"t": "con", "d": [f["nombre"] for f in self._fotos]})
            return a.agente(v.chat).turno(self._dicho, emite, imagenes=self._fotos)
        try:
            self._entero(trabajo)
        finally:
            a.acaba(v)
