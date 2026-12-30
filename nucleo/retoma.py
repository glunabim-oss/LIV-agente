"""Lo que se ha pedido en los chats y aun no ha acabado: que espera sitio, que se corto, que espera un clic, y que se hace con ello.

Quien trabaja y cuantos a la vez lo lleva coordinador.py. Aqui esta la lista de encargos, con su archivo cada uno (cola.py), y las
reglas para retomarlos:
  se guarda entero antes de empezar, lo pida la persona (`encarga`) o lo reparta LIV (`reparte`); si no se puede, no empieza
  no se retira hasta que en la hoja del chat consta, en el disco, como acabo (`registra`, `cierra`, `por_registrar`)
  si fallo, se corto o esperaba un clic, se queda, y solo lo vuelve a empezar la persona (`empieza`), avisando al agente de lo que
  pudo quedar hecho y de a que se dijo que no (`nota`, `aviso`)

Cada encargo es {chat, que, fotos, turno?} y `parado`: vacio (espera sitio), no_guardado (no cabe en el disco: no empieza), espera,
cortado, fallo, permiso o sin_registrar. Con `suelto`, lo que hay en el disco no es esto: se vuelve a intentar.
"""
from __future__ import annotations

from collections.abc import Callable

from . import cola, hoja, trabajos, trabajos_vista as cuenta
from .errores import Fallo

SIN_REPETIR = "Puede haber quedado algo hecho: antes de cambiar nada comprueba cómo está, y no repitas lo que ya conste hecho."
SIN_CLIC = ("se quedó esperando el permiso de la persona para «{}»: LIV se cerró antes de que contestara, así que ESO NO SE HIZO y aquella tarjeta ya no vale. "
            f"Vuelve a leer cómo está todo ahora y prepáralo otra vez para que lo apruebe. {SIN_REPETIR}")
OTRA_VEZ = f"[Este encargo ya se empezó y no acabó: se cortó o falló. La persona ha mirado cómo quedó y quiere que lo hagas otra vez. {SIN_REPETIR}]"


# ───── Lo que se le dice al agente ────────────────────────────────────────

def limpio(x: dict) -> dict:
    """El encargo, sin en que punto iba."""
    return {k: d for k, d in x.items() if k not in ("parado", "nota", "suelto", "espera", "no", "luego", "iba")}


def _sin_clic(x: dict) -> str:
    return SIN_CLIC.format("», «".join(x.get("espera") or ["seguir"]))


def _lo_demas(x: dict) -> str:
    """Lo que ademas debe saber quien retoma un encargo: lo que se quedo sin contestar, y a que dijo que no la persona."""
    return ((f" Además, esto esperaba su permiso cuando se cerró LIV y NO SE HIZO: «{'», «'.join(x['espera'])}»." if x.get("espera") and x.get("parado") != "permiso" else "")
            + (f" Lo último que se iba a cambiar es «{x['iba']}»: puede estar hecho, o a medias." if x.get("iba") else "")
            + (f" A esto la persona ya dijo que NO, así que no se lo vuelvas a proponer: «{'», «'.join(x['no'])}»." if x.get("no") else ""))


def nota(x: dict) -> str:
    """Al volver a empezarlo: que mire antes como quedo."""
    return (f"[Este encargo {_sin_clic(x)}" if x["parado"] == "permiso" else OTRA_VEZ[:-1]) + _lo_demas(x) + "]"


def aviso(x: dict) -> str:
    """Cuando la persona escribe otra cosa en un chat que tenia uno sin acabar."""
    como = ("no había empezado." if x.get("parado") in SIN_EMPEZAR else _sin_clic(x) if x["parado"] == "permiso"
            else "no acabó: se cortó o falló. " + SIN_REPETIR) + _lo_demas(x)
    return (f"[Este chat tenía este encargo de la persona y {como} Lo que te dice ahora va con él: si solo te dice que "
            f"sigas, hazlo; si cambia algo, hazlo con el cambio. El encargo: {x['que']}]")


SIN_EMPEZAR = (None, "", "espera", "no_guardado")
NO_CABE = "Sigo sin poder guardar este trabajo en el disco, y no lo empiezo sin guardarlo. Mira si queda sitio."


def _fotos(fotos) -> list[dict]:
    return [{k: f[k] for k in ("nombre", "tipo", "datos")} for f in fotos]


class Retoma:
    """`cerrojo`: el de quien lleva los turnos, que los dos cambian a la vez. `esperan` y `marchan`: los chats con una tarjeta delante,
    y aquellos en los que se esta trabajando."""

    def __init__(self, cerrojo, esperan: Callable[[], set[str]], marchan: Callable[[], set[str]]):
        self._cerrojo, self._esperan, self._marchan = cerrojo, esperan, marchan
        # Sin `parado`, esperan sitio. Los parados los empieza la persona: los que quedaron de otra vez que LIV estuvo abierta, y
        # los que han fallado.
        self._lista: list[dict] = cola.quedaron()
        self._sin_registrar: dict[str, list[tuple]] = {}      # de cada chat, como acabaron los turnos que el disco no ha dejado escribir

    def _suyo(self, chat: str) -> dict | None:
        return next((x for x in self._lista if x["chat"] == chat), None)

    def _chats(self, *puntos) -> list[str]:
        with self._cerrojo:
            return [x["chat"] for x in self._lista if (x.get("parado") or "") in puntos]

    # ───── En que punto estan ─────

    def en_cola(self) -> list[str]:
        return self._chats("")

    def parados(self) -> list[str]:
        """Los que no llegaron a empezar."""
        return self._chats("espera")

    def no_guardados(self) -> list[str]:
        """Los que ha repartido LIV y el disco no ha dejado guardar: no empiezan, y se perderian al cerrarla."""
        return self._chats("no_guardado")

    def cortados(self) -> list[str]:
        """Los que empezaron y no acabaron bien: pudieron hacer cosas."""
        return self._chats("cortado", "fallo")

    def sin_guardar(self) -> list[str]:
        """Los que han acabado, y el disco no ha dejado escribir como."""
        return self._chats("sin_registrar")

    def esperaban(self) -> list[str]:
        """Los que esperaban un clic cuando se cerro LIV: su tarjeta ya no esta. Los que la tienen delante son `esperan`."""
        with self._cerrojo:
            vivos = self._esperan()
            return [c for c in self._chats("permiso") if c not in vivos]

    def como_espera(self, chat: str) -> str:
        """Lo que se dice en un chat que esta en la lista."""
        with self._cerrojo:
            x = self._suyo(chat)
            if x is None:
                return ""
            parado = x.get("parado") or ""
            if parado in ("sin_registrar", "no_guardado"):
                return cuenta.SIN_REGISTRAR if parado == "sin_registrar" else cuenta.SIN_GUARDAR
            if parado == "permiso" or parado in ("cortado", "fallo") and x.get("espera"):
                return "" if chat in self._esperan() else (cuenta.SIN_CLIC if parado == "permiso" else cuenta.Y_ESPERABA).format("», «".join(x.get("espera") or ["seguir"]))
        return "" if parado in ("cortado", "fallo") else cuenta.SE_QUEDO if parado else cuenta.ESPERA_SITIO

    def pedido(self, chat: str) -> str:
        """Lo que se le pidio a uno que no se ha podido guardar: puede no estar ni en su hoja."""
        with self._cerrojo:
            x = self._suyo(chat)
            return x["que"] if x is not None and x.get("parado") == "no_guardado" else ""

    def lleva(self, chat: str) -> bool:
        with self._cerrojo:
            return self._suyo(chat) is not None

    # ───── Entran ─────

    def reparte(self, hechos: list[dict]) -> None:
        """Los que ha repartido LIV: a la cola, cada uno guardado entero antes de que empiece ninguno. El que no se puede guardar no
        entra: se queda parado, a la vista, hasta que la persona pulse «Empezar» y quepa."""
        for x in hechos:
            if not self._a_salvo(x):
                x["parado"] = "no_guardado"
        with self._cerrojo:
            self._lista.extend(hechos)

    @staticmethod
    def _a_salvo(x: dict) -> bool:
        """Lo pedido en la hoja de su chat y el encargo entero, los dos en el disco."""
        try:
            if not hoja.consta_pedido(x["chat"], "tu_cola"):
                hoja.en_cola(x["chat"], x["que"])
            cola.guarda(x)
            return True
        except (OSError, Fallo):
            return False

    @staticmethod
    def estrena(chat: str, que: str, fotos, turno: str) -> dict:
        """El de un chat que nace con el turno ya empezado."""
        x = {"chat": chat, "que": que, "fotos": _fotos(fotos), "turno": turno}
        cola.guarda(x)
        return x

    def encarga(self, chat: str, turno: str, dicho: str, van) -> tuple[dict, dict | None]:
        """Lo que se pide directamente en un chat, guardado entero y con sus fotos antes de empezarlo. Si el chat esperaba, o no
        acabo, el encargo va con lo que se dice ahora y no se hace otra vez: da tambien el de antes."""
        with self._cerrojo:
            x = self._suyo(chat)
            vivo = chat in self._esperan()         # la tarjeta sigue delante, y el agente se acuerda de todo
        fotos = list(x["fotos"]) if x else []
        fotos += [f for f in van if all(f["datos"] != g["datos"] for g in fotos)]
        # Volver a pedir lo mismo tras un fallo no es anadir nada.
        que = dicho if x is None else x["que"] if x["que"].endswith(dicho) else f"{x['que']}\n\nDespués añadió: {dicho}"
        nuevo = {**(limpio(x) if x else {"chat": chat}), "que": que, "fotos": _fotos(fotos), "turno": turno}
        try:
            cola.guarda(nuevo)
        except OSError:
            raise Fallo("No he podido guardar en el disco lo que me pides" + (", con sus imágenes," if fotos else "") + " y no empiezo sin guardarlo. Mira si queda sitio.",
                        "TRABAJOS_DISCO", 500) from None
        with self._cerrojo:
            if x is not None:
                self._lista.remove(x)
        return nuevo, None if vivo else x

    # ───── Salen ─────

    def siguiente(self, ocupado: Callable[[str], bool]) -> dict | None:
        """El primero que espera sitio, si su chat no esta trabajando. Deja de estar en la lista: lo lleva su turno."""
        with self._cerrojo:
            while True:
                x = next((x for x in self._lista if not x.get("parado") and not ocupado(x["chat"])), None)
                if x is None:
                    return None
                self._lista.remove(x)
                if trabajos.hay(x["chat"]):
                    return x

    def coge(self, chat: str) -> tuple[dict | None, str]:
        """El de un chat, para seguir con el tras un clic, y en que punto estaba."""
        with self._cerrojo:
            x = self._suyo(chat)
            if x is None:
                return None, ""
            self._lista.remove(x)
            return limpio(x), str(x.get("luego") or x.get("parado") or "")

    def empieza(self, cual: str = "") -> None:
        """A la cola lo que dice la persona. Sin decir cual, todos los que no habian empezado: uno que se corto a medias se vuelve a
        hacer de uno en uno, cuando ella ha mirado como quedo."""
        with self._cerrojo:
            vivos = self._esperan()                # con su tarjeta delante, lo que hace falta es el clic
            van = [x for x in self._lista if x.get("parado") not in (None, "", "sin_registrar") and x["chat"] not in vivos and (x["chat"] == cual if cual else x["parado"] == "espera")]
            if not van:
                raise Fallo("Ese trabajo ya no está esperando.", "TRABAJO_YA", 409)
            for x in van:
                if x["parado"] == "no_guardado" and not self._a_salvo(x) or not self._entero(x):
                    raise Fallo(NO_CABE, "TRABAJOS_DISCO", 500)
                if x["parado"] not in SIN_EMPEZAR:
                    x["nota"] = nota(x)
                x["parado"] = ""

    def da_por_acabado(self, chat: str) -> None:
        """La persona ha mirado uno que no acabo y no hace falta volver a hacerlo."""
        with self._cerrojo:
            x = self._suyo(chat)
            if x is None or x.get("parado") not in ("cortado", "fallo", "permiso") or chat in self._esperan():
                raise Fallo("Ese trabajo ya no está esperando.", "TRABAJO_YA", 409)
            try:
                cola.quita(chat)
            except OSError:
                raise Fallo("No he podido quitarlo de la lista: otro programa tiene abierto su archivo. Vuelve a probar.", "COLA_DISCO", 500) from None
            self._lista.remove(x)

    def olvida(self, chat: str) -> None:
        """Se ha borrado su chat."""
        with self._cerrojo:
            self._sin_registrar.pop(chat, None)
            self._lista = [x for x in self._lista if x["chat"] != chat]
            try:
                cola.quita(chat)
            except (OSError, Fallo):
                pass                               # sin su chat, al abrir LIV se quita

    # ───── Acaban ─────

    def espera_clic(self, encargo: dict | None, chat: str, pedido: str, fotos, espera: list[dict]) -> dict:
        """El turno acaba dejando algo que espera un clic: el encargo se guarda entero hasta que se conteste."""
        if encargo is None:
            with self._cerrojo:
                x = self._suyo(chat)
            encargo = limpio(x) if x else {"chat": chat, "que": pedido or trabajos.titulo(chat) or espera[0]["ve"], "fotos": _fotos(fotos)}
        encargo["espera"] = [x["ve"] for x in espera]
        return self._guarda(encargo)

    @staticmethod
    def _guarda(encargo: dict) -> dict:
        try:
            cola.guarda(encargo)
        except (OSError, Fallo):
            encargo["suelto"] = True
        return encargo

    def _entero(self, x: dict) -> bool:
        """Que lo que hay en el disco sea este encargo, si antes no se pudo escribir. Con el cerrojo."""
        if x.get("suelto"):
            try:
                cola.guarda(x)
            except (OSError, Fallo):
                return False
            del x["suelto"]
        return True

    def a_salvo(self, chat: str) -> bool:
        """Antes de seguir con el encargo de un chat: que este guardado."""
        with self._cerrojo:
            x = self._suyo(chat)
            return x is None or self._entero(x)

    def registra(self, chat: str, turno: str, eventos: list, espera: list[dict]) -> bool:
        """Como ha acabado un turno, hasta el disco. Si no se puede, se vuelve a intentar: que LIV sepa como acabo no sirve si se
        cierra y no consta."""
        with self._cerrojo:
            self._sin_registrar.setdefault(chat, []).append((turno, eventos, espera))
            return self._registra(chat)

    def conserva(self, chat: str, pedido: str, fotos) -> dict | None:
        """El de un turno que no se ha podido registrar y no llevaba ninguno. Si el chat ya tiene el suyo, basta con ese."""
        with self._cerrojo:
            if self._suyo(chat) is not None:
                return None
        return self._guarda({"chat": chat, "que": pedido or trabajos.titulo(chat) or "seguir", "fotos": _fotos(fotos)})

    def _registra(self, chat: str) -> bool:
        """Lo que falte por escribir de un chat, en su orden. Con el cerrojo."""
        faltan = self._sin_registrar.get(chat, [])
        while faltan:
            try:
                trabajos.acaba(chat, *faltan[0])
            except (OSError, Fallo):
                return False
            faltan.pop(0)
        self._sin_registrar.pop(chat, None)
        return True

    def cierra(self, encargo: dict | None, guardado: bool, luego: str) -> None:
        """Ha acabado su turno. `luego`: «fallo» o «permiso» si lo pedido no ha acabado; vacio si si, y solo entonces, y si consta en
        el disco, se retira."""
        if encargo is None:
            return
        chat = encargo["chat"]
        with self._cerrojo:
            self._lista = [x for x in self._lista if x["chat"] != chat]
            if not guardado:
                self._lista.append({**encargo, "parado": "sin_registrar", "luego": luego})
            elif luego:
                self._lista.append({**encargo, "parado": luego})
            else:
                self._retira(chat)

    @staticmethod
    def _retira(chat: str) -> None:
        try:
            cola.quita(chat)
        except OSError:
            pass                                   # en su hoja consta que acabo: se quita al abrir LIV

    def por_registrar(self, cual: str = "") -> bool:
        """Volver a intentarlo: con cada latido de la ventana, al acabar otro turno, al cerrar, y antes de escribir nada mas en
        ese chat. Solo cuando ha quedado escrito se retira el encargo que ya habia acabado. Da si no falta nada."""
        with self._cerrojo:
            marchan = self._marchan()
            for x in self._lista:
                if x.get("suelto") and (not cual or x["chat"] == cual):
                    self._entero(x)
            for chat in [cual] if cual else list(self._sin_registrar):
                if chat in marchan and not cual or not self._registra(chat):
                    continue
                x = self._suyo(chat)
                if x is None or x.get("parado") != "sin_registrar":
                    continue
                x["parado"] = x.pop("luego", "")
                if not x["parado"]:
                    self._lista.remove(x)
                    self._retira(chat)
            return not (self._sin_registrar.get(cual) if cual else self._sin_registrar)

    def sin_escribir(self, chat: str) -> dict[str, list]:
        """Lo que paso en los turnos de un chat que aun no estan en el disco, para que se vea igual."""
        with self._cerrojo:
            return {turno: eventos for turno, eventos, _espera in self._sin_registrar.get(chat, ())}
