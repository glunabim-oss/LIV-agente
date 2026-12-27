"""Hablar mientras se escribe: la respuesta se corta en frases y cada una se dice en cuanto esta.

Esperar a tener la respuesta entera para empezar a hablar es lo que hace que un
asistente parezca lento. Aqui la primera frase suena mientras el modelo sigue
escribiendo las demas.
"""
from __future__ import annotations

import queue
import re
import threading
import time

FIN_DE_FRASE = re.compile(r"(?<=[.!?…])[\"»)]?\s+|\n+")
CORTA = 12                 # una frase mas corta que esto se junta con la siguiente
CONFIRMA = 20              # letras tras una orden: la frase que las pasa se acaba, y las siguientes no se dicen
DATO = 160                 # y tras mirar algo en un programa: el dato que ha pedido, no el informe
ESPERA = 120               # lo que escribe se retiene hasta aqui: mas corto, aun puede ser «voy a mirarlo»
LARGA = 280                # y una mas larga se parte: la voz admite 600 letras
SOBRA = re.compile(r"https?://\S+|[*_#`>|\[\]]")
NOMBRE = re.compile(r"\bLIV\b")
# Una indicacion para la voz: una o dos palabras en ingles entre corchetes ([chuckles], [short
# pause]). Las voces expresivas la interpretan —una risa, un tono— y no la pronuncian. A la
# pantalla, a lo que se guarda y a cualquier otra voz no les llega. Lo que va pegado a un
# parentesis es un enlace, no una indicacion.
MARCA = re.compile(r"\[[A-Za-z][A-Za-z ]{0,28}[A-Za-z]\](?!\()")
_MARCA_Y_HUECO = re.compile(MARCA.pattern + r"[ \t]?")
# Lo ultimo de un trozo que aun puede ser una indicacion: sin cerrar, o recien cerrada.
_A_MEDIAS = re.compile(r"\[[A-Za-z ]{0,29}|\[[A-Za-z][A-Za-z ]{0,28}[A-Za-z]\]")
_HUECOS = re.compile(r"[ \t]{2,}")
# Las que se le proponen a quien escribe, con para que sirve cada una. Pocas y sobrias: ni
# cansancio ni susurros, que la dejan con voz de sueno.
MARCAS = (("chuckles", "una risa corta y suave, cuando algo tiene gracia"),
          ("thoughtful", "cuando lo estás pensando o dudas"),
          ("curious", "al preguntar algo con interés"),
          ("warmly", "al decir algo cercano o amable"))


# Con «consulta» delante, la persona quiere oir la respuesta; sin ella, LIV hace y escribe.
_CONSULTA = re.compile(r"[\W_]*(?:(?:oye|hola|liv|a ver|una|te hago una|tengo una|otra)[\W_]+)*"
                       r"(?:consulta|pregunta|cont[eé]stame|resp[oó]ndeme|h[aá]blame|d[ií]melo|dime en voz alta)\b", re.I)


def consulta(dicho) -> bool:
    """Si lo dicho empieza pidiendo respuesta en voz alta."""
    return any(_CONSULTA.match(renglon) for renglon in str(dicho or "").splitlines())


def nombra(texto: str) -> str:
    """El nombre, como se dice. Escrito en mayusculas, una voz puede deletrearlo o leerlo como
    el numero romano (cincuenta y cuatro): a la voz le llega siempre «Liv»."""
    return NOMBRE.sub("Liv", str(texto))


def sin_marcas(texto) -> str:
    """El texto sin las indicaciones para la voz: lo que se lee en pantalla, lo que se guarda y
    lo que se le da a una voz que las diria en alto. Sin indicaciones, sale tal cual entro."""
    texto = str(texto or "")
    if not MARCA.search(texto):
        return texto
    return _HUECOS.sub(" ", _MARCA_Y_HUECO.sub("", texto)).strip()


class SinMarcas:
    """Lo mismo para un texto que llega a trozos, sin esperar a tenerlo entero.

    Un corchete recien abierto se retiene hasta saber si es una indicacion (se cierra pronto
    y solo lleva letras) o texto corriente, que entonces sale como llego.
    """

    def __init__(self):
        self.pendiente = ""

    def pasa(self, trozo) -> str:
        texto = self.pendiente + str(trozo or "")
        self.pendiente = ""
        abre = texto.rfind("[")
        if abre >= 0 and _A_MEDIAS.fullmatch(texto, abre):
            texto, self.pendiente = texto[:abre], texto[abre:]
        return _MARCA_Y_HUECO.sub("", texto)

    def resto(self) -> str:
        """Lo que quedaba retenido cuando el texto se acaba."""
        texto, self.pendiente = self.pendiente, ""
        return _MARCA_Y_HUECO.sub("", texto)


# Lo que va con formato —una lista, una tabla, un titulo, codigo— es para leerlo: no se dice.
_ESTRUCTURA = re.compile(r"\s*(?:#{1,6}\s|\||[-*•]\s|\d{1,3}[.)]\s|>\s|```)")
_AUN_NO_SE_SABE = re.compile(r"\s*(?:#{1,6}|[-*•]|\d{1,3}[.)]?|`{1,2}|>)?")
ESCRITO = "Te lo dejo escrito en la pantalla."


class SoloLoDicho:
    """De un texto que llega a trozos, solo los renglones que se dicen en voz alta.

    Lo decide el principio de cada renglon, y hasta que se sabe se retiene. `hubo` dice si se ha callado algo.
    """

    def __init__(self):
        self.principio, self.dice, self.codigo, self.hubo = "", None, False, False

    def _decide(self, entero: bool) -> str:
        if not entero and _AUN_NO_SE_SABE.fullmatch(self.principio):
            return ""
        texto, self.principio = self.principio, ""
        valla = texto.lstrip().startswith("```")
        self.dice = not (self.codigo or valla or _ESTRUCTURA.match(texto))
        if valla:
            self.codigo = not self.codigo
        self.hubo = self.hubo or not self.dice
        return texto if self.dice else ""

    def pasa(self, trozo) -> str:
        sale = []
        for parte_ in re.split(r"(\n)", str(trozo or "")):
            if parte_ == "\n":
                sale += [self.resto(), "\n"]
            elif parte_ and self.dice is None:
                self.principio += parte_
                sale.append(self._decide(False))
            elif parte_ and self.dice:
                sale.append(parte_)
        return "".join(sale)

    def resto(self) -> str:
        """Se acaba el renglon: lo que quedara retenido."""
        sale = self._decide(True) if self.dice is None and self.principio else ""
        self.dice = None
        return sale


def limpia(texto: str) -> str:
    """Lo que se puede decir en voz alta: sin direcciones web ni signos de formato, con el nombre
    como se dice y con las indicaciones para la voz enteras (quien habla decide si las entiende)."""
    texto = nombra(texto)
    trozos, ultimo = [], 0
    for hallada in MARCA.finditer(texto):
        trozos += [SOBRA.sub(" ", texto[ultimo:hallada.start()]), hallada.group(0)]
        ultimo = hallada.end()
    trozos.append(SOBRA.sub(" ", texto[ultimo:]))
    return " ".join(" ".join(trozos).split())


def parte(frase: str) -> list[str]:
    """Trozos de un largo que la voz diga bien, cortando por las comas si hace falta."""
    frase = limpia(frase)
    out = []
    while len(frase) > LARGA:
        corte = max(frase.rfind(", ", 0, LARGA), frase.rfind(" ", 0, LARGA))
        corte = corte if corte > 40 else LARGA
        abre = frase.rfind("[", 0, corte + 1)
        if abre > 40 and "]" not in frase[abre:corte + 1] and MARCA.match(frase, abre):
            corte = abre - 1                       # una indicacion no se parte por la mitad
        out.append(frase[:corte + 1].strip())
        frase = frase[corte + 1:].strip()
    return out + [frase] if frase else out


class Hablador:
    """Recibe el texto a trozos y va emitiendo el audio de cada frase, en orden.

    `di(texto)` devuelve los bytes del audio, o None si no hay voz. `emite`
    recibe {"t":"voz","n":k} por cada frase lista y {"t":"_voz_fin"} al acabar.
    """

    def __init__(self, emite, di, guarda):
        self.emite, self.di, self.guarda = emite, di, guarda
        self.resto = ""
        self.cola: queue.Queue = queue.Queue()
        self.callada = threading.Event()
        self.muda = False
        self.consulta = False              # la persona ha pedido oir la respuesta
        self.filtro, self.dichas = SoloLoDicho(), 0
        self.espera, self.sobro = [], []   # lo retenido, y lo ultimo que se callo por ir antes de un paso
        self.queda = None                  # letras que aun se dicen, si lo que toca es confirmar una orden
        self.hilo = threading.Thread(target=self._habla, daemon=True, name="liv-habla")
        self.hilo.start()

    def alimenta(self, trozo: str) -> None:
        self.resto += self.filtro.pasa(trozo)
        while True:
            corte = None
            for hallado in FIN_DE_FRASE.finditer(self.resto):
                if hallado.start() < CORTA:
                    continue
                if self.resto.endswith(("…", "..."), 0, hallado.start()) and "\n" not in hallado.group(0):
                    # Unos puntos suspensivos pueden ser una pausa a media frase («a las diez… y la
                    # visita a las cuatro»): partirla ahi la deja en dos audios y se oye el corte.
                    sigue = self.resto[hallado.end():hallado.end() + 1]
                    if not sigue:
                        return                     # aun no se sabe: se espera a la letra siguiente
                    if sigue.islower():
                        continue
                corte = hallado
                break
            if corte is None:
                return
            frase, self.resto = self.resto[:corte.start()], self.resto[corte.end():]
            self._retiene(frase)

    def _retiene(self, frase: str) -> None:
        """Lo que dice antes de un paso («voy a mirar el modelo») no hace falta oirlo, y se paga. Hasta que no
        se ve que es una respuesta —acaba, o ya es larga— no se dice."""
        if self.espera is None:
            self._encola(frase)
            return
        self.espera.append(frase)
        if sum(map(len, self.espera)) > ESPERA:
            self._suelta()

    def _suelta(self) -> None:
        van, self.espera = self.espera or [], None
        for frase in van:
            self._encola(frase)

    def paso(self) -> None:
        """Ha hecho algo: lo que escribio justo antes era contarlo. Se lee, no se dice."""
        frase, self.resto = self.resto + self.filtro.resto(), ""
        if self.espera is None:
            self._encola(frase)                    # ya lo estaba diciendo: la frase se acaba
        elif self.espera or frase.strip():
            self.sobro = self.espera + [frase]
        self.espera = []

    def corta(self) -> None:
        """Lo que quede, aunque no acabe en punto: el modelo ha parado de escribir."""
        frase, self.resto = self.resto + self.filtro.resto(), ""
        self._suelta()
        self._encola(frase)

    def breve(self, tope: int = CONFIRMA) -> None:
        """Acaba de cumplir una orden: lo que diga desde aqui se confirma en corto. Lo que pase del tope se lee
        en la pantalla y no se paga; una pregunta se dice siempre, que si no se quedaria esperando. Con un tope
        de cero, solo las preguntas."""
        self.queda = tope

    def _encola(self, frase: str) -> None:
        if self.queda is not None:
            if self.queda <= 0 and not sin_marcas(frase).rstrip(' "»').endswith("?"):
                return
            self.queda -= len(frase)
        for trozo in parte(frase):
            if re.search(r"\w", MARCA.sub("", trozo)):   # una indicacion suelta no es una frase
                self.dichas += 1
                self.cola.put(trozo)

    def cierra(self) -> None:
        self.corta()
        if not self.dichas and self.queda != 0:
            for frase in self.sobro:               # no dijo nada mas: aquello era la respuesta
                self._encola(frase)
        if not self.dichas and self.filtro.hubo and self.queda != 0:
            self.cola.put(ESCRITO)                 # todo era para leer: muda del todo pareceria que no ha contestado
        self.cola.put(None)

    def calla(self) -> None:
        self.callada.set()

    def _habla(self) -> None:
        while True:
            frase = self.cola.get()
            if frase is None:
                break
            if self.callada.is_set():
                continue
            audio = None
            if not self.muda:
                empezo = time.monotonic()
                try:
                    audio = self.di(frase)
                except Exception:                 # noqa: BLE001 - la voz no tumba el turno
                    audio = None
                # Cuanto tardo esa frase y si salio: para la caja negra, no para la pantalla.
                self.emite({"t": "_dicha", "s": round(time.monotonic() - empezo, 1),
                            "ok": audio is not None, "letras": len(frase),
                            # la voz de este PC da WAV y no cuesta; la de ElevenLabs, MP3, y cobra cada letra
                            "paga": audio is not None and audio[:4] != b"RIFF"})
            if audio is None:
                # Sin voz natural no se insiste: desde aqui, cada frase se le pasa a la
                # pantalla para que la diga con la voz del sistema. Solo las que faltan:
                # mandar el texto entero repetia en otra voz lo que ya habia sonado.
                self.muda = True
                self.emite({"t": "muda", "d": sin_marcas(frase)})
                continue
            if not self.callada.is_set():
                self.emite({"t": "voz", "n": self.guarda(audio)})
        self.emite({"t": "_voz_fin"})
