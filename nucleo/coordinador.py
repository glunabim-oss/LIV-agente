"""Que trabaja cada agente de LIV, a la vez y sin pisarse: los turnos en marcha, cuantos caben y a quien le toca.

No sabe nada de la ventana ni de como le llegan las cosas: a quien le toca se lo dice `haz`, que recibe un turno y lo pone en
marcha. Lo pedido que no esta en marcha ni ha acabado, y como se retoma, es de retoma.py. Un encargo va asi, y cada paso queda
escrito antes de dar el siguiente:
  pendiente    su archivo en la cola (cola.py); si lo ha repartido LIV, tambien su turno «en cola» en la hoja del chat (hoja.py)
  empezado     lo pedido en su hoja (`consta`), antes de hacer nada
  cambiando    cada cosa que se va a cambiar, antes de cambiarla (`turno.Cuenta._va`), tambien hablando con ella
  esperando    acabo el turno, pero lo que preparo espera un clic: el encargo sigue guardado (`queda_esperando`) hasta que la
               persona conteste, y su respuesta se escribe antes de hacerlo (`contesta`)
  acabado      lo que paso, en su hoja (`registra`); y solo si ha quedado en el disco se retira (`acaba`)
  sin acabar   si fallo, o si LIV se cerro a medias: se queda entero, y solo lo vuelve a empezar la persona
"""
from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable

from . import almacen, cierre, conectores, hilo, historial, hoja, maquetas, repartir, sesion, taller, trabajos, trabajos_vista
from .agente import Agente
from .errores import Fallo
from .retoma import Retoma, aviso

PEDIDOS = 500              # peticiones de la ventana de las que se recuerda que fue
A_LA_VEZ = 4               # chats trabajando a la vez, ademas de hablar con ella
DESPIERTOS = 7             # conversaciones con Claude a la vez en memoria: la de ella y los ultimos chats
POR_AGENTE = 10_000        # la numeracion de los permisos de cada una, para que no se confundan


class Vuelta:
    """Un turno en marcha: de que chat es («» es hablar con ella; None, un chat que aun no tiene nombre), sus lineas y su voz."""

    def __init__(self, chat: str | None, sola: bool = False):
        self.chat = chat
        self.sola = sola                           # la ha puesto en marcha LIV al repartir, no la ventana
        self.sesion = sesion.Sesion()
        self.hablador = None
        self.encargo: dict | None = None           # el trabajo de la cola que hace, si es uno (nucleo/cola.py)
        self.pedido, self.fotos = "", []           # lo que ha pedido la persona en este turno, por si se queda esperando su clic
        self.guardado = True                       # si como acabo esta en el disco: hasta entonces no se retira el encargo
        self.negado = ""                           # solo ha dicho que no a una tarjeta: en que punto estaba el encargo


class Coordinador:
    """Los agentes, sus turnos y los trabajos que esperan."""

    def __init__(self, haz: Callable[[Vuelta], None], agente: Agente | None = None):
        self._haz = haz
        # Uno por conversacion: «» es el que habla con ella; los demas, cada uno con un chat de «Trabajar».
        self._agentes: dict[str, Agente] = {}
        if agente is not None:
            agente.lleva_diario = True     # quien atiende a la persona es quien apunta lo hablado
            self._agentes[""] = agente
        self._muestra = agente             # el primero: de el se copian el modelo y los conectores de los demas
        self._van = len(self._agentes)     # cuantos se han hecho: los permisos de cada uno llevan su numeracion
        self._recados: list[str] = []      # lo que debe saber el que habla con ella cuando se haga otro
        self._reparto = threading.RLock()
        self.activo = ""                   # de quien es el ultimo turno que ha empezado
        self._vueltas: list[Vuelta] = []   # los turnos en marcha: uno por chat, varios chats a la vez
        self._sesiones: dict[str, sesion.Sesion] = {}      # el ultimo turno de cada chat, para volver a el
        self.retoma = Retoma(self._reparto, self.esperan, self.en_marcha)      # lo pedido que no esta en marcha ni ha acabado
        self._pedidos: dict[str, str] = {}         # cada peticion de la ventana: «llega», el turno que hace, o «no» si no se hara
        repartir.LANZA[0] = self.reparte
        self._acabados: list[str] = []     # los que han acabado desde que se lo conto a ella
        self._contado = "ninguno en marcha"
        self._cambiados: set[str] = set()  # los que trabajaban al elegir otro modelo: lo cogen al acabar
        self.contadas: set[str] = set()    # los cambios sin aclarar que ya ha visto la ventana
        self.sesion = sesion.Sesion()              # la del ultimo turno que ha empezado
        self.salir = threading.Event()

    def agente(self, chat: str | None = None) -> Agente:
        """El del ultimo turno, el que habla con ella (`\"\"`) o el de un chat."""
        chat = self.activo if chat is None else chat
        with self._reparto:
            suyo = self._agentes.get(chat)
            if suyo is None:
                if self._muestra is None:
                    self._muestra = suyo = Agente(extra=conectores.herramientas, diario=True, chat=chat)
                else:
                    suyo = self._muestra.otro(chat)
                suyo._numero = POR_AGENTE * self._van
                self._van += 1
                if not chat:
                    suyo.notas, self._recados = suyo.notas + self._recados, []
                self._agentes[chat] = suyo
                self._descansa()
            return suyo

    def _descansa(self) -> None:
        """Los chats que llevan mas rato sin tocar se sueltan: lo suyo esta guardado, y se retoman igual."""
        quietos = sorted((a.ultima, c) for c, a in self._agentes.items()
                         if c and c != self.activo and not a.pendientes and c not in self.en_marcha())
        for _t, chat in quietos[:max(0, len(self._agentes) - DESPIERTOS)]:
            del self._agentes[chat]
            self._sesiones.pop(chat, None)

    # ───── Varios a la vez ─────

    def como_van(self) -> str:
        """Lo que sabe ella de los chats: en cuales se trabaja, cuales esperan un clic y cuales han acabado. Solo si ha cambiado."""
        with self._reparto:
            marchan, esperan = self.en_marcha(), self.esperan()
            acabados, self._acabados = self._acabados, []
        def nombres(cuales):
            return ", ".join(f"«{t}»" for t in (trabajos.titulo(c) for c in cuales) if t)
        partes = [f"{dice}: {hay}" for dice, hay in (("trabajando ahora", nombres(sorted(marchan))), ("en cola", nombres(self.retoma.en_cola())),
                                                     ("en cola de cuando se cerró LIV, sin empezar (se empiezan con el botón «Empezar» de su chat: no los repartas otra vez)", nombres(self.retoma.parados())),
                                                     ("sin empezar, porque no se han podido guardar en el disco (los empieza la persona desde su chat cuando haya sitio: no los repartas otra vez)", nombres(self.retoma.no_guardados())),
                                                     ("sin acabar, porque se cortaron o fallaron (los retoma la persona desde su chat: no los repartas otra vez)", nombres(self.retoma.cortados())),
                                                     ("esperaban su clic cuando se cerró LIV, y no se hizo (los vuelve a preparar la persona desde su chat: no los repartas otra vez)", nombres(self.retoma.esperaban())),
                                                     ("acabados, pero sin poder guardar en el disco cómo", nombres(self.retoma.sin_guardar())),
                                                     ("esperan su clic", nombres(sorted(esperan - marchan))),
                                                     ("han acabado", nombres(c for c in dict.fromkeys(acabados) if c not in marchan | esperan))) if hay]
        dicho = "; ".join(partes) or "ninguno en marcha"
        if dicho == self._contado:
            return ""
        self._contado = dicho
        return (f"[Los chats de «Trabajar», que llevan otros agentes a la vez que tú: {dicho}. Lo que haya dicho cada uno está en `lo_hablado`. "
                "Es para que lo sepas: no lo cuentes si no pregunta.]")

    def en_marcha(self) -> set[str]:
        """Los chats en los que se esta trabajando."""
        with self._reparto:
            return {v.chat for v in self._vueltas if v.chat}

    def van_varios(self) -> bool:
        """Si hay mas de un turno en marcha, el de hablar con ella incluido."""
        with self._reparto:
            return len(self._vueltas) > 1

    def calla(self) -> None:
        """Que ningun turno siga hablando. El trabajo sigue."""
        with self._reparto:
            hablan = [v.hablador for v in self._vueltas if v.hablador is not None]
        for h in hablan:
            h.calla()

    def vuelta(self, chat: str) -> Vuelta | None:
        with self._reparto:
            return next((v for v in self._vueltas if v.chat == chat), None)

    def _cabe(self) -> bool:
        return sum(v.chat != "" for v in self._vueltas) < A_LA_VEZ

    def arranca(self, chat: str | None, dicho: str, donde: str) -> Vuelta:
        """Un turno nuevo. Cada chat hace uno cada vez; ella y varios chats, a la vez."""
        hasta = time.monotonic() + 3
        while True:
            with self._reparto:
                suyo = self._agentes.get(chat) if chat is not None else None
                if not (suyo and suyo.cerrojo.locked()) and (chat is None or self.vuelta(chat) is None):
                    if chat != "" and not self._cabe():
                        raise Fallo(f"Ya hay {A_LA_VEZ} trabajos en marcha a la vez. Espera a que acabe uno, o para alguno.", "TRABAJOS_LLENOS", 409)
                    v = Vuelta(chat)
                    v.sesion.empieza(dicho, donde)
                    self._vueltas.append(v)
                    self.sesion = v.sesion
                    if chat is not None:
                        self.activo, self._sesiones[chat] = chat, v.sesion
                    return v
            # El anterior acaba un instante antes de soltar el sitio: se le espera, para no decir «ocupada» sin estarlo.
            if suyo and suyo.cerrojo.locked() or time.monotonic() > hasta:
                raise Fallo("Todavia estoy con lo anterior.", "OCUPADA", 409)
            time.sleep(0.03)

    def acaba(self, v: Vuelta) -> None:
        with self._reparto:
            self._vueltas.remove(v)
            # Como queda el encargo: con un fallo, entero por si lo quiere otra vez; si lo que preparo espera su clic, no ha acabado.
            luego = "fallo" if v.sesion.como() == "fallo" or v.negado in ("cortado", "fallo") else "permiso" if v.chat in self.esperan() else ""
            self.retoma.cierra(v.encargo, v.guardado, luego)
            if v.chat:
                self._acabados.append(v.chat)
            if v.chat in self._cambiados:
                self._cambiados.discard(v.chat)
                if not self._agentes[v.chat].pendientes:
                    del self._agentes[v.chat]      # el siguiente turno lo hace otro, con el modelo elegido
        self.retoma.por_registrar()
        self._saca()                               # ha quedado un sitio

    def registra(self, v: Vuelta, eventos: list, espera: list[dict]) -> bool:
        """Como ha acabado el turno de un chat, hasta el disco. Si no se puede, su encargo se queda."""
        with self._reparto:
            v.guardado = self.retoma.registra(v.chat, v.sesion.id, eventos, espera)
            if not v.guardado and v.encargo is None:
                v.encargo = self.retoma.conserva(v.chat, v.pedido, v.fotos)
            return v.guardado

    def reparte(self, desde: str, hechos: list | None) -> tuple[set[str], set[str]]:
        """Varios trabajos a la vez, cada uno en su chat. Sin `hechos`, solo dice si desde aqui se puede. Da los que se quedan en
        cola, y los que no empiezan porque no se han podido guardar."""
        va = self.vuelta(desde)
        if va is not None and va.sola:
            raise Fallo("Este trabajo ya te lo ha repartido LIV: hazlo tú entero, sin repartirlo otra vez.", "REPARTIR_OTRA_VEZ", 409)
        if not hechos:
            return set(), set()
        self.retoma.reparte(hechos)
        self._saca()
        return set(self.retoma.en_cola()), set(self.retoma.no_guardados())

    def _saca(self) -> None:
        """De la cola, los que ya caben. Cerrandose, ninguno: siguen en ella."""
        with contextlib.suppress(cierre.Cerrando), cierre.trabaja("liv-cola"):
            self._empieza_los_que_caben()

    def _empieza_los_que_caben(self) -> None:
        salen = []
        with self._reparto:
            while self._cabe() and not self.salir.is_set():      # cerrandose, no se empieza nada: se quedaria a medias
                x = self.retoma.siguiente(lambda chat: self.vuelta(chat) is not None)
                if x is None:
                    break
                v = Vuelta(x["chat"], sola=True)
                v.encargo = x
                v.sesion.empieza(x["que"], x["chat"])
                self._vueltas.append(v)
                self._sesiones[x["chat"]] = v.sesion
                salen.append(v)
        for v in salen:
            self._haz(v)

    def hay_sitio(self) -> bool:
        """Si uno mas empezaria ya, sin hacer cola."""
        with self._reparto:
            return self._cabe() and not self.retoma.en_cola() and not self.salir.is_set() and not cierre.cerrando()

    def sin_empezar(self, chat: str) -> bool:
        """Si ese chat se hizo para un encargo y LIV se cerro antes de ponerlo en la cola: nadie lo lleva, y seguro que no empezo."""
        with self._reparto:
            return self.vuelta(chat) is None and not self.retoma.lleva(chat) and hoja.como_acabo(chat) == "espera"

    def que_espera(self, chat: str) -> list[str]:
        return [t["ve"] for t in self.vivas(chat)]

    def solas(self) -> list[dict]:
        """Los turnos que ha puesto en marcha LIV, para que la ventana los siga."""
        with self._reparto:
            return [{"hilo": v.chat, "turno": v.sesion.id, "dicho": v.sesion.turno()["dicho"]} for v in self._vueltas if v.sola]

    def empieza_parados(self, cual: str = "") -> None:
        """La persona quiere que se haga lo que quedo sin hacer (`Retoma.empieza`): los que quepan, ya."""
        self.retoma.empieza(cual)
        self._saca()

    def contesta(self, v: Vuelta, numero, si: bool) -> str:
        """La persona ha pulsado en una tarjeta: queda escrito antes de hacerlo. Da lo que ha contestado, o vacio si ya no esta.
        Es la respuesta a esa y a ninguna mas: con un «no», el encargo sigue en el punto en que estaba."""
        tarjeta = self.agente(v.chat or "").tarjetas.get(numero) if isinstance(numero, int) else None
        if tarjeta is None:
            return ""
        if v.chat:
            if not self.retoma.por_registrar(v.chat) and si:
                raise Fallo("Todavía no he podido guardar en el disco cómo acabó lo anterior de este chat, y no hago nada más sin guardarlo. Mira si queda sitio.", "TRABAJOS_DISCO", 500)
            if si and not self.retoma.a_salvo(v.chat):
                raise Fallo("Todavía no he podido guardar en el disco el encargo de este chat, y no sigo con él sin guardarlo. Mira si queda sitio.", "TRABAJOS_DISCO", 500)
            if not si and (tarjeta.get("claro") or {}).get("maqueta"):
                maquetas.deja(tarjeta["claro"]["maqueta"])
            hoja.contesta(v.chat, v.sesion.id, tarjeta, si)
            encargo, punto = self.retoma.coge(v.chat)
            if encargo is not None:
                v.encargo, v.negado = encargo, "" if si else punto
        return ("Sí" if si else "No") + f" a «{tarjeta['ve']}»"

    def vivas(self, chat: str) -> list[dict]:
        """Las propuestas de un chat que tienen su tarjeta delante, cada una con su identificador."""
        with self._reparto:
            suyo = self._agentes.get(chat)
            return [{"id": str(t.get("id") or ""), "ve": str(t["ve"])} for _n, t in sorted(suyo.tarjetas.items())] if suyo is not None else []

    def queda_esperando(self, v: Vuelta) -> list[dict]:
        """Lo que este turno deja esperando un clic. Si es de un chat, lo pedido se guarda entero hasta que se conteste: antes
        de escribir que el turno acabo, para que un cierre entre medias no lo pierda."""
        with self._reparto:
            espera = self.vivas(v.chat or "")
            if not v.chat or not espera:
                return espera
        v.encargo = self.retoma.espera_clic(v.encargo, v.chat, v.pedido, v.fotos, espera)
        return espera

    def consta(self, v: Vuelta, dicho: str, fotos=()) -> dict | None:
        """Este turno empieza: queda escrito antes de hacer nada, y en este orden, para que un cierre en cualquier punto no lo
        pierda ni lo haga pasar por no empezado. Si el chat tenia un encargo sin hacer, el agente lo sabe, y se da entero."""
        v.pedido, v.fotos = dicho, list(fotos)
        if not v.chat:
            return None
        if not self.retoma.por_registrar(v.chat):
            raise Fallo("Todavía no he podido guardar en el disco cómo acabó lo anterior de este chat, y no empiezo otra cosa sin guardarlo. Mira si queda sitio.", "TRABAJOS_DISCO", 500)
        suyo = v.encargo is not None               # lo ha sacado LIV de la cola
        espero = None
        if not suyo:
            v.encargo, espero = self.retoma.encarga(v.chat, v.sesion.id, dicho, v.fotos)
        hoja.empieza(v.chat, v.sesion.id, dicho, self.vivas(v.chat))
        nota = v.encargo.pop("nota", "") if suyo else ""
        if nota:
            self.agente(v.chat).anota(nota)
        if espero:
            self.agente(v.chat).anota(aviso(espero), repartir.LARGO + 900)
        return espero

    def llega(self, pedido: str) -> None:
        """Una peticion de la ventana, antes de hacer nada con ella. Cada una vale una vez, y si ya se ha dicho que no se haria, no se hace."""
        if not pedido:
            return
        with self._reparto:
            if pedido in self._pedidos:
                raise Fallo("Esa petición llegó tarde y ya no la hago. Si todavía la quieres, pídemela otra vez.", "PEDIDO_TARDE", 409)
            self._pedidos[pedido] = "llega"
            while len(self._pedidos) > PEDIDOS:
                del self._pedidos[next(iter(self._pedidos))]

    def queda(self, pedido: str, como: str) -> None:
        if pedido:
            with self._reparto:
                self._pedidos[pedido] = como

    def que_fue(self, pedido: str) -> str:
        """Que se hizo con una peticion que la ventana perdio de vista. Si no ha llegado, ya no se hara aunque llegue: asi, lo
        que se le dice a la persona es verdad."""
        with self._reparto:
            return self._pedidos.setdefault(pedido, "no")

    def ocupada(self) -> bool:
        with self._reparto:
            return any(a.cerrojo.locked() for a in self._agentes.values())

    def de_permiso(self, numero) -> str:
        """De que conversacion es algo que espera un clic. Si no es de ninguna, de la ultima: ella dira que ya no esta."""
        with self._reparto:
            return next((c for c, a in self._agentes.items() if isinstance(numero, int) and numero in a.pendientes), self.activo)

    def tarjetas(self) -> list[dict]:
        with self._reparto:
            return [{**t, **({"hilo": c} if c else {})} for c, a in self._agentes.items() for _n, t in sorted(a.tarjetas.items())]

    def esperan(self) -> set[str]:
        with self._reparto:
            return {c for c, a in self._agentes.items() if c and a.pendientes}

    def nuevo_trabajo(self, dicho: str, carpeta: str = "") -> dict:
        """Lo que se pide en «Trabajar» sin ningun chat abierto empieza uno, con el programa que este elegido alli."""
        chat = trabajos.nuevo(dicho, carpeta, taller.elegido())
        return chat

    def nombra(self, v: Vuelta, chat: str) -> None:
        """Lo que esta en marcha resulta ser de este chat."""
        with self._reparto:
            if self._sesiones.get(v.chat) is v.sesion:
                del self._sesiones[v.chat]
            v.chat, self.activo, self._sesiones[chat] = chat, chat, v.sesion
            v.sesion.muda(chat)

    def _sin_chat(self, chat: dict | None) -> None:
        """El chat que no se ha podido guardar entero: fuera de la lista, para que no quede uno vacio."""
        if chat is not None:
            self.retoma.olvida(chat["id"])
            try:
                trabajos.haz({"hace": "borra", "id": chat["id"]})
            except (OSError, Fallo):
                pass

    def pasa_a_trabajo(self, v: Vuelta, suceso: dict, dicho: str) -> dict | None:
        """Hablando con ella ha salido trabajo en un programa: esa conversacion pasa entera a un chat, y ella queda libre
        para otra cosa. Se llama desde el propio turno, asi que lo que siga ya es del chat."""
        quien = self.agente("")
        programa = quien._donde if quien._donde in taller.OFICIO else ""
        if suceso.get("tema") == "charla" and suceso.get("programa"):
            programa = taller.elegido()            # «vamos a trabajar en Revit»: se acaba de elegir
        with self._reparto:
            if not self._cabe():
                return None                        # ya hay bastantes a la vez: este se hace hablando con ella
        chat = None
        try:
            chat = trabajos.nuevo(dicho or suceso.get("ve"), programa=programa)
            encargo = self.retoma.estrena(chat["id"], dicho or chat["titulo"], v.fotos, v.sesion.id)
            hoja.empieza(chat["id"], v.sesion.id, dicho)
        except (OSError, Fallo):
            self._sin_chat(chat)
            return None                            # sigue hablando con ella; si no puede apuntar un cambio, no lo hace (`hilo.va`)
        with self._reparto:
            v.encargo = encargo
            quien.chat = chat["id"]
            self._agentes[quien.chat] = self._agentes.pop("")
            self._recados.append(f"[Lo de «{chat['titulo']}» que te pidió sigue en su propio chat, en «Trabajar».]")
            self.nombra(v, quien.chat)
        hilo.entra(quien.chat)
        return chat

    def trabajos(self) -> dict:
        return trabajos_vista.panel(self.en_marcha(), self.esperan(), self.retoma.en_cola(), self.retoma.parados(), self.retoma.cortados(), self.retoma.esperaban(), self.retoma.sin_guardar(), self.retoma.no_guardados())

    def olvida_lo_hablado(self) -> None:
        """Se empieza de cero con ella: lo ultimo que se hablo ya no vuelve al recargar."""
        with self._reparto:
            suya = self._sesiones.get("")
        if suya is not None:
            suya.olvida()

    def olvida_trabajo(self, chat: str) -> None:
        with self._reparto:
            self._agentes.pop(chat, None)
            self._sesiones.pop(chat, None)
            self.retoma.olvida(chat)
            if self.activo == chat:
                self.activo = ""

    def cambia(self, modelo: str, esfuerzo: str) -> None:
        """Otro modelo: para ella y para todos los chats, que lo cogen al retomarlos."""
        self.agente("").cambia(modelo, esfuerzo)
        with self._reparto:
            self._muestra = self._agentes[""]
            for chat, a in list(self._agentes.items()):
                if chat and chat in self.en_marcha():
                    self._cambiados.add(chat)
                elif chat and a.pendientes:
                    a.cambia(modelo, esfuerzo)
                elif chat:
                    del self._agentes[chat]

    def sigue(self, turno: str, sec, entera: bool, de=None, pedido: str = "") -> dict:
        """Lo que hace falta para seguir donde se estaba. `entera`: al abrir la ventana, tambien lo que quedo sin aclarar y
        los demas turnos que hay en marcha, con lo ultimo que se hablo con ella. `pedido`: la peticion de la que no se llego a
        ver nada; `fue` dice que turno la hace, «no» si no se hara nunca, o «llega» si aun no se sabe."""
        fue = self.que_fue(pedido) if pedido and not turno else ""
        if fue in ("no", "llega"):
            return {"v": sesion.V, "liv": almacen.ARRANQUE, "turno": None, "permisos": self.tarjetas(), "fue": fue}
        turno = turno or fue
        with self._reparto:
            todas = {id(s): s for s in (*self._sesiones.values(), *(v.sesion for v in self._vueltas), self.sesion)}
            marchan = {id(v.sesion) for v in self._vueltas}
            ella = self._sesiones.get("")
            # Sin saber cual (se corto antes de la primera linea): el ultimo de ese chat, si se dice de quien.
            otra = self.sesion if turno or de is None else self._sesiones.get(de if str(de).startswith("t_") else "") if de != "nuevo" else None
        suya = next((s for s in todas.values() if turno and s.id == turno), otra or sesion.Sesion())
        out = {"v": sesion.V, "liv": almacen.ARRANQUE, "turno": suya.turno(turno, sec), "permisos": self.tarjetas(), **({"fue": fue} if fue else {})}
        if turno and suya.id != turno:
            # Ese turno ya no esta aqui: LIV se cerro, o ha venido otro detras. Lo que hizo en los planos si consta.
            try:
                out["consta"] = historial.del_turno(turno)
            except Fallo:
                out["consta"] = []
        if entera and not turno and out["turno"] is None:
            out["turno"] = sesion.cortado()       # nada en marcha ni acabado desde que se abrio: lo que quedo cortado al cerrarse
        if entera:
            out["turnos"] = [t for t in (s.turno() for i, s in todas.items() if s is not suya and (i in marchan or s is ella)) if t]
            out["abiertas"] = self.por_aclarar(todas=True)
            out["quedan"] = [{"hilo": c, "titulo": trabajos.titulo(c)} for c in self.retoma.parados()]
            out["cortados"] = [{"hilo": c, "titulo": trabajos.titulo(c)} for c in self.retoma.cortados()]
            out["esperaban"] = [{"hilo": c, "titulo": trabajos.titulo(c)} for c in self.retoma.esperaban()]
        return out

    def por_aclarar(self, todas: bool = False) -> list[dict]:
        """Los cambios en planos que esperan a la persona: todos, o solo los que la ventana aun no ha visto."""
        try:
            hay = historial.por_aclarar()
        except Fallo:
            return []                              # sin historial, el propio plano lo dira al ir a cambiarlo
        nuevas = [x for x in hay if todas or x["id"] not in self.contadas]
        self.contadas.update(x["id"] for x in hay)
        return nuevas
