"""Donde guarda LIV sus cosas. Todo en la carpeta del usuario, nada en el programa."""
import json
import os
import sys
import threading
import time
from pathlib import Path

from .errores import Fallo

ANTES = "ALPHA"                           # como se llamaba LIV hasta la version 0.13


def casa(base: Path | str | None = None) -> Path:
    """La carpeta de LIV dentro de la del usuario: GELA\\LIV.

    Pero LIV se llamo ALPHA, y quien ya la tenia guarda en GELA\\ALPHA el oido y la voz
    instalados (unos 9 GB) y todo lo suyo: la clave, lo que recuerda, la agenda. En ese PC
    se sigue usando esa carpeta, sin mover nada. La nueva manda en cuanto existe.
    Hacen la misma cuenta sentidos/voice.py, sentidos/audio.py e instalar/casa.cmd.
    """
    base = Path(base or os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "GELA"
    nueva, vieja = base / "LIV", base / ANTES
    return vieja if vieja.is_dir() and not nueva.is_dir() else nueva


# La misma raiz que usan el oido y la voz ya instalados: no hay que reinstalarlos.
CASA = casa()
AGENTE = CASA / "agente"
CLAVE = AGENTE / "clave.txt"
CLAVE_VOZ = AGENTE / "clave-voz.txt"       # la de la voz profesional, si la persona pone una
MEMORIA = AGENTE / "memoria.json"
AVISOS = AGENTE / "avisos.json"
AJUSTES = AGENTE / "ajustes.json"
GASTO = AGENTE / "gasto.json"
TURNOS = AGENTE / "turnos.jsonl"
DIARIO = AGENTE / "diario.jsonl"          # lo hablado, para recordarlo otro dia
COBROS = AGENTE / "cobros.json"           # los pagos que han llegado por correo, y como quiere la persona que se lleven
PEDIDOS = AGENTE / "pedidos.json"         # las observaciones y las solicitudes de presupuesto que llegan por correo
COBROS_HOJAS = AGENTE / "cobros"          # el comprobante de cada uno, mientras no se registra
INICIATIVA = AGENTE / "iniciativa.json"   # lo que ya ha contado sin que le pregunten
APRENDIDO = AGENTE / "aprendido.json"    # lo que LIV ha aprendido sola: nucleo/aprendido.py
RUTINAS = AGENTE / "rutinas.json"         # lo que hace sola a su hora, y las carpetas que vigila
CORREO = AGENTE / "correo.json"           # la cuenta de correo; la contrasena va cifrada por Windows
CORREOS = AGENTE / "correos.json"         # las demas, si hay mas de una (nucleo/buzones.py)
FIRMA = AGENTE / "firma.json"             # la imagen que va al pie de los correos, como se guardaba hasta la 1.12
FIRMAS = AGENTE / "firmas.json"           # las de ahora: una por cuenta, con la imagen dentro
AGENDA = AGENTE / "agenda.json"           # las citas de la persona
TAREAS = AGENTE / "tareas.json"           # lo que tiene pendiente de hacer
CONTACTOS = AGENTE / "contactos.json"     # la gente con la que trabaja: su correo y su telefono
PROYECTOS = AGENTE / "proyectos.json"     # sus proyectos: cliente, entrega, gente, carpeta y bitacora
EMPRESAS = AGENTE / "empresas.json"       # las empresas que lleva, y de cual es cada proyecto
MEMBRETES = AGENTE / "membretes.json"     # el logo y los textos fijos de cada una, con la imagen dentro
VINCULOS = AGENTE / "vinculos.json"       # cual es cada proyecto en Monday y en el correo, segun la persona
REUNIONES = AGENTE / "reuniones.json"     # sus reuniones: cuando fueron, de que proyecto y su acta
ACUERDOS = AGENTE / "acuerdos.json"       # de cada acta, que puntos ha aprobado la persona y que tarea salio de cada uno
POR_ACABAR = AGENTE / "por-acabar.json"   # los cambios que tocan varios de estos archivos y se quedaron a medias. Al acabar se borra
PAGADO = AGENTE / "pagos.json"           # los pagos registrados: de que proyecto, con que comprobante y que se cambio en Monday
PAGADO_PAPELES = AGENTE / "comprobantes"  # el comprobante de cada uno
ENTREGADO = AGENTE / "entregado.json"     # que documentos ha entregado, en que revision, a quien y cuando
SALA = AGENTE / "reuniones"               # y la carpeta con su audio y lo que se dijo
REVISIONES = AGENTE / "revisiones.json"   # las copias de Word y Excel que ha hecho LIV, y su huella
PERSONALIDAD = AGENTE / "personalidad.txt"
HABILIDADES = AGENTE / "habilidades"
MCP = AGENTE / "mcp.json"
CONEXIONES = AGENTE / "conexiones.json"   # los programas conectados; sus llaves van cifradas por Windows
BIMCOLLAB = AGENTE / "bimcollab.json"     # el permiso de BIMcollab: lo renueva su conector, que es otro proceso
MONDAY = AGENTE / "monday.json"           # el mapa de su Monday y las notas de para que sirve cada cosa
MONDAY_GUIA = AGENTE / "monday-guia.json"        # como se trabaja alli, escrito por la persona
MONDAY_AGENTES = AGENTE / "monday-agentes.json"  # sus agentes de alli, y los encargos que le ponen a LIV
MONDAY_PROYECTOS = AGENTE / "monday-proyectos.json"  # los proyectos que lleva alli, para el cuaderno
MONDAY_ENSAYO = AGENTE / "monday-ensayo.json"  # el tablero de prueba, y como fue el ultimo ensayo
MONDAY_SISTEMA = AGENTE / "monday-sistema.json"  # como se unen sus tableros, y en que no cuadran con su guia
MONDAY_ESTADO = AGENTE / "monday-estado.json"    # como iban sus tableros la ultima vez que se miraron
ACTOS = AGENTE / "conexiones.jsonl"       # lo que LIV ha hecho en ellos: que, cuando y como acabo
OPERACIONES = AGENTE / "operaciones.db"   # los cambios que ha hecho en tus planos, con su permiso y como quedaron
REVISAR = AGENTE / "planos-por-revisar.marca"   # si existe, aunque no se entienda, LIV no cambia nada en AutoCAD
A_MEDIAS = AGENTE / "a-medias.json"       # lo que se le ha pedido hablando con ella y aun no ha acabado. Al acabar se borra
TRABAJOS = AGENTE / "trabajos.json"       # las carpetas y los chats de «Trabajar»: sus nombres, no lo hablado
MANDADAS = AGENTE / "mandadas"            # las imagenes que manda en cada chat: se borran con el
INFORMES = AGENTE / "informes"            # el borrador del informe que lleva cada chat, y sus versiones
CHATS = AGENTE / "chats"                  # y lo hablado y hecho en cada uno, un archivo por chat
COLA = AGENTE / "en-cola"                 # los trabajos repartidos que aun no han empezado, un archivo por cada uno
PAPELES = AGENTE / "papeles.json"         # los documentos que ha dejado en cada chat, para verlos ahi: donde estan
PAPEL = AGENTE / "papel"                  # y sus vistas, que se vuelven a hacer
FORMATOS = AGENTE / "formatos.json"       # los Word y Excel suyos sobre los que se hacen los siguientes: como se llaman
FORMATOS_HOJAS = AGENTE / "formatos"      # y ellos, enteros
BOLETAS = AGENTE / "boletas.json"         # las boletas de honorarios, las que se preparan y cada mes del F29, con su historia
BOLETAS_DOCS = AGENTE / "boletas"         # sus documentos originales: los informes del SII, los PDF y los comprobantes
BOLETAS_PRUEBA = AGENTE / "boletas-de-prueba.json"  # el SII de mentira con el que se practica
CUENTAS = AGENTE / "cuentas-de-proyecto.json"  # de cada proyecto, sus honorarios y los estados de pago hechos
COTEJOS = AGENTE / "cotejos.json"         # de cada documento hecho sobre otro, que datos traia aquel, para marcar los que sigan
MAQUETAS = AGENTE / "maquetas"            # los modelos que ha preparado en cada chat, esten puestos en SketchUp o no
PROGRAMAS = AGENTE / "programas"          # los conectores que instala LIV, cada uno en su carpeta
CAPTURAS = AGENTE / "capturas"
RECADOS = AGENTE / "recados.json"         # lo que LIV tiene que decirle y no consta que haya visto. Al confirmarlo la ventana, se quita
ENCARGOS = AGENTE / "encargos"            # los encargos aparte y las rutinas que aun no se han contado, un archivo por cada uno
AVERIAS = AGENTE / "averias.jsonl"        # los fallos de dentro: donde, y con que herramienta. Sin claves
VENTANA = AGENTE / "ventana"
DANADOS = AGENTE / "danados"              # los originales de los archivos que han aparecido rotos
OBSERVADO = AGENTE / "observado.json"      # de que planos hay copia, de los que han observado
PLANOS_VISTOS = AGENTE / "planos-vistos"  # el antes y el despues de los ultimos cambios en planos, para verlos en la ventana
ENSAYO = AGENTE / "ensayo"                # las copias de un plano con que se ensaya AutoCAD, y su informe
TABLERO = AGENTE / "tablero.json"        # lo que mas se abre y los ultimos archivos, para los paneles
PESTILLO = AGENTE / "pestillo.json"       # el PIN de la ventana en este PC, si hay: solo su huella
APARATOS = AGENTE / "aparatos.json"       # en el servidor: la tablet y los PC que pueden entrar. De sus llaves, solo la huella
ENLACE = AGENTE / "enlace.json"           # en el PC: con que servidor comparte sus datos; su llave va cifrada
PARA_PC = AGENTE / "para-pc.json"         # lo pedido desde la tablet que tiene que hacer el PC, y por donde va
PARA_PC_FOTOS = AGENTE / "para-pc"        # en el servidor: sus fotos, hasta que un PC lo empieza
APP_FIRMA = AGENTE / "app-firma.json"    # en el servidor: con que firma la app de Android que entrega
LLEGADO = AGENTE / "llegado.json"         # hasta que correo se ha avisado en cada cuenta, en este sitio
EMPUJA = AGENTE / "empuja.json"           # en el servidor: los avisos por mandar a la tablet y el telefono
JUNTANDO = AGENTE / "gemela" / "juntos.json"      # lo que se esta poniendo de una vez en varios (nucleo/lote.py)
JUNTA_DE = AGENTE / "gemela" / "juntos-de.txt"      # y que PC lo mando. Si esta y lo otro no, es que se daño
GEMELA = AGENTE / "gemela"                # y como estaba cada archivo la ultima vez que los dos estuvieron de acuerdo
# El paquete de la nube va en una carpeta propia, una por version de Python:
# LIV arranca sin mirar los paquetes del usuario, y un paquete compilado para
# 3.12 no carga en 3.13.
PAQUETES = AGENTE / "paquetes" / f"py{sys.version_info.major}{sys.version_info.minor}"


def nube() -> bool:
    """Si esta LIV es la del servidor: no hay PC, ni sus programas, ni sus carpetas."""
    return os.environ.get("LIV_SERVIDOR") == "1"


# El PC y el servidor apuntan cosas nuevas cada uno por su lado. Cada sitio usa sus propios numeros (el servidor los multiplos de ocho;
# cada PC enlazado, otro hueco), y asi dos tareas distintas no estrenan el mismo. Sin enlazar, todos valen, como siempre.
HUECOS = 8
_HUECO: list = [None]


def hueco(cual: int | None) -> None:
    _HUECO[0] = cual


def numero(n: int) -> int:
    """El primer numero libre desde ese que le toca a este sitio."""
    return n if _HUECO[0] is None else n + (_HUECO[0] - n) % HUECOS


_ESCRIBE = threading.RLock()
_SIN_LEER: set[Path] = set()       # lo que esta en el disco pero no se dejo leer la ultima vez

# Que se hace si uno de estos archivos aparece roto (un corte de luz a media escritura, un disco que falla).
# SUYO: lo ha puesto o decidido la persona y no se puede rehacer. Se queda como esta, sin escribir encima, hasta que ella elija.
# SIGUE: se rehace solo o se vuelve a poner. El roto se aparta y LIV continua, avisando.
# En los dos casos se conserva el original en DANADOS, con su fecha. Aqui va como se le llama a cada uno en pantalla.
SUYO = {"POR_ACABAR": "lo que se quedó a medias de guardar", "MEMORIA": "lo que recuerdo de ti", "APRENDIDO": "lo que he aprendido", "AVISOS": "tus avisos", "RUTINAS": "tus rutinas", "AGENDA": "tu agenda",
        "TAREAS": "tus tareas", "CONTACTOS": "tus contactos", "PROYECTOS": "tus proyectos", "VINCULOS": "los enlaces de tus proyectos", "EMPRESAS": "tus empresas", "MEMBRETES": "los logos y textos de tus empresas", "CUENTAS": "la cuenta de tus proyectos", "BOLETAS": "tus boletas de honorarios", "FORMATOS": "tus formatos de documento", "REUNIONES": "tus reuniones y sus actas", "ACUERDOS": "lo que has aprobado de tus actas", "ENTREGADO": "lo que has entregado",
        "FIRMA": "la firma de tus correos", "FIRMAS": "la firma de tus correos", "COBROS": "los pagos que llegan", "PAGADO": "los pagos registrados", "PEDIDOS": "lo que piden por correo", "MONDAY": "tus notas sobre Monday",
        "MONDAY_GUIA": "tu guía de Monday", "MONDAY_AGENTES": "los encargos de Monday", "TRABAJOS": "tus carpetas y chats de «Trabajar»"}
SIGUE = {"OBSERVADO": "de qué planos observados guardé copia", "COTEJOS": "qué datos traía cada formato", "BOLETAS_PRUEBA": "las boletas de práctica", "AJUSTES": "tus ajustes", "PAPELES": "los documentos que enseño en los chats", "PARA_PC": "lo que has pedido para tu PC", "EMPUJA": "los avisos que mando a tus aparatos", "APP_FIRMA": "la firma de la app de Android", "GASTO": "la cuenta de lo gastado", "CORREO": "tu cuenta de correo", "CORREOS": "tus otras cuentas de correo", "CONEXIONES": "los programas conectados",
         "BIMCOLLAB": "el permiso de BIMcollab", "A_MEDIAS": "lo que estaba haciendo al cerrarme", "INICIATIVA": "lo que ya te he contado", "RECADOS": "lo que me quedaba por decirte", "LLEGADO": "hasta qué correo te he avisado", "REVISIONES": "las revisiones que he guardado",
         "TABLERO": "tus accesos y favoritos", "MONDAY_PROYECTOS": "los proyectos de Monday", "MONDAY_SISTEMA": "el diagnóstico de Monday", "MONDAY_ENSAYO": "el ensayo de Monday",
         "MONDAY_ESTADO": "el estado de Monday", "ENLACE": "el enlace con tu servidor", "APARATOS": "los aparatos que pueden entrar",
         "PESTILLO": "tu PIN de entrada", "JUNTANDO": "lo que estaba juntando con tu servidor"}
INTACTO = ("MCP",)                 # lo escribe la persona a mano y LIV nunca: si no se entiende, no se toca
LISTAS = ("MEMORIA", "AVISOS")     # los demas son un objeto
_ROTOS: dict[str, dict] = {}       # los que se han encontrado asi y siguen sin resolver
INSISTE, PAUSA = 40, 0.025         # un segundo en total


def insiste(trabajo):
    """Windows niega un archivo mientras otro lo tiene abierto (la ventana que lo lee, el antivirus). Dura
    un instante: se vuelve a probar un segundo antes de darlo por fallado."""
    for vez in range(INSISTE):
        try:
            return trabajo()
        except PermissionError:
            if vez == INSISTE - 1:
                raise
            time.sleep(PAUSA)


def suma(ruta: Path, dato: dict, firme: bool = False) -> None:
    """Una linea mas en un .jsonl. `firme`: no se sigue hasta que este en el disco de verdad, por si se va la luz. Quien llama
    pone su cerrojo."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    linea = json.dumps({"t": int(time.time()), **dato}, ensure_ascii=False) + "\n"
    with ruta.open("a", encoding="utf-8") as f:
        f.write(("" if _entera(ruta) else "\n") + linea)
        if firme:
            f.flush()
            os.fsync(f.fileno())


def _entera(ruta: Path) -> bool:
    """Si lo ultimo que hay acaba en su linea. Con el disco lleno puede quedar media: lo siguiente no se escribe pegado a ella."""
    try:
        with ruta.open("rb") as f:
            f.seek(-1, os.SEEK_END)
            return f.read(1) == b"\n"
    except OSError:                                # no esta, o vacia
        return True


def lee(ruta: Path, defecto):
    """Un JSON del disco. Si falta o esta roto, lo de por defecto: nunca revienta.

    Con el mismo cerrojo que guardar: leer a la vez que otro guarda daria «no hay nada», y quien
    guardase despues partiendo de eso borraria lo que habia.
    """
    with _ESCRIBE:
        if ruta not in _ENCIMA:
            return del_disco(ruta, defecto)
        if _ENCIMA[ruta] is None:
            _SIN_LEER.add(ruta)
            return defecto
        _SIN_LEER.discard(ruta)
        return json.loads(_ENCIMA[ruta])


# Lo que ya esta decidido y al disco aun no ha llegado (nucleo/lote.py): se lee esto y no lo que hay escrito. None: no se sabe si lo
# escrito vale, y hasta saberlo es como si no se dejara leer.
_ENCIMA: dict[Path, bytes | None] = {}


def encima(ruta: Path, dato) -> None:
    _ENCIMA[ruta] = _en_bytes(dato)


def esta_encima(ruta: Path) -> bool:
    return _ENCIMA.get(ruta) is not None


def tapa(ruta: Path) -> None:
    _ENCIMA[ruta] = None


def tapada(ruta: Path) -> bool:
    return ruta in _ENCIMA and _ENCIMA[ruta] is None


def destapa(ruta: Path | None = None) -> None:
    with _ESCRIBE:
        if ruta is None:
            _ENCIMA.clear()
        else:
            _ENCIMA.pop(ruta, None)


def sin_que_lean():
    """Para cambiar varias cosas sin que nadie lea ni guarde entre medias."""
    return _ESCRIBE


def existe(ruta: Path) -> bool:
    """Si ese dato esta, haya llegado al disco o no. Uno que no se deja leer tambien esta: leerlo dara un fallo, no «no hay»."""
    with _ESCRIBE:
        return ruta in _ENCIMA or ruta.is_file()


def crudo(ruta: Path) -> bytes:
    """Los bytes de un archivo tal como vale ahora. Para copiarlo."""
    with _ESCRIBE:
        if tapada(ruta):
            raise PermissionError(f"{ruta.name} esta a medias")
        return _ENCIMA[ruta] if ruta in _ENCIMA else insiste(ruta.read_bytes)


def del_disco(ruta: Path, defecto):
    """Lo que hay escrito, sin mas."""
    with _ESCRIBE:
        nombre = _cual(ruta)
        try:
            crudo = insiste(ruta.read_bytes)
        except (FileNotFoundError, NotADirectoryError):
            _SIN_LEER.discard(ruta)
            if nombre in SUYO:
                _ROTOS.pop(nombre, None)          # lo ha quitado la persona a mano
            return defecto
        except OSError:
            _SIN_LEER.add(ruta)
            return defecto
        _SIN_LEER.discard(ruta)
        try:
            dato = entiende(nombre, crudo)
        except ValueError:
            if nombre:
                _roto(nombre, ruta, crudo)
            return defecto
        if nombre in SUYO:
            _ROTOS.pop(nombre, None)
        return dato


def _cual(ruta: Path) -> str:
    """Que archivo de LIV es, por su nombre de aqui arriba. Vacio, uno que no lleva cosas de la persona."""
    return next((n for n in (*SUYO, *SIGUE) if globals()[n] == ruta), "")


def entiende(nombre: str, crudo: bytes):
    """Lo que dice un archivo, o ValueError si esta roto: ni a medias, ni vacio, ni otra cosa donde iba una lista."""
    dato = json.loads(crudo.decode("utf-8-sig"))
    if nombre and not isinstance(dato, list if nombre in LISTAS else dict):
        raise ValueError("no es lo que deberia")
    if nombre == "POR_ACABAR":
        from . import por_acabar
        if not por_acabar.vale(dato):
            raise ValueError("hay un cambio que no se entiende")
    if nombre == "JUNTANDO":
        from . import lote
        if not lote.vale(dato):
            raise ValueError("hay un archivo que no se entiende")
    return dato


def _roto(nombre: str, ruta: Path, crudo: bytes) -> None:
    """Guardar aparte el original y decidir si se sigue. Pase lo que pase, lo que habia no se pierde."""
    if nombre in SUYO and nombre in _ROTOS and _ROTOS[nombre]["huella"] == hash(crudo):
        return                                    # ya se sabia: se lee muchas veces
    aparte = ""
    try:
        DANADOS.mkdir(parents=True, exist_ok=True)
        igual = next((r for r in DANADOS.glob(f"{ruta.stem} *{ruta.suffix}") if r.stat().st_size == len(crudo) and r.read_bytes() == crudo), None)
        if igual is None:
            base, n = f"{ruta.stem} {time.strftime('%Y-%m-%d %H%M%S')}", 1
            igual = DANADOS / f"{base}{ruta.suffix}"
            while igual.exists():
                n += 1
                igual = DANADOS / f"{base} {n}{ruta.suffix}"
            _escribe(igual, crudo)
        aparte = igual.name
        if nombre in SIGUE:
            insiste(ruta.unlink)
    except OSError:
        if nombre in SIGUE:                       # no se ha podido apartar: tampoco se escribe encima
            _SIN_LEER.add(ruta)
            return
    _ROTOS[nombre] = {"huella": hash(crudo), "aparte": aparte, "cuando": int(time.time())}


def _escribe(ruta: Path, datos: bytes) -> None:
    """Hasta el disco, no solo hasta la memoria de Windows: si se va la luz, esta entero."""
    with open(ruta, "wb") as f:
        f.write(datos)
        f.flush()
        os.fsync(f.fileno())


def pon(ruta: Path, datos: bytes) -> None:
    """Cambiar un archivo por otro ya entero: o queda el de antes, o queda el nuevo."""
    with _ESCRIBE:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        nuevo = ruta.with_suffix(ruta.suffix + ".nuevo")
        insiste(lambda: _escribe(nuevo, datos))
        insiste(lambda: os.replace(nuevo, ruta))
        _ENCIMA.pop(ruta, None)                   # quien guarda ha leido lo de encima: lo suyo es lo que vale


def danado(nombre: str) -> bool:
    """Si ese archivo suyo esta roto y espera a que la persona elija. Lo que se lea de el (nada) no es verdad."""
    return nombre in SUYO and nombre in _ROTOS


def sin_leer(ruta: Path) -> bool:
    """Si esta ahi y la ultima vez no se dejo leer: lo que se crea que dice (nada) no es verdad."""
    return ruta in _SIN_LEER


def danados() -> list[dict]:
    """Lo que se ha encontrado roto y sigue sin resolver. `espera`: no se escribe en el hasta que la persona elija."""
    return [{"nombre": n, "que": SUYO.get(n) or SIGUE[n], "espera": n in SUYO, "aparte": r["aparte"], "cuando": r["cuando"]}
            for n, r in list(_ROTOS.items())]


def revisa() -> list[dict]:
    """Al abrir: mirar todos, para saberlo antes de que haga falta."""
    for nombre in (*SUYO, *SIGUE):
        lee(globals()[nombre], None)
    return danados()


def resuelto(nombre: str) -> None:
    _ROTOS.pop(nombre, None)


def guarda(ruta: Path, dato) -> None:
    """Escribir entero o no escribir: primero a un archivo al lado, luego se cambia.

    De uno en uno: un encargo aparte y la conversacion pueden querer guardar a la vez. Y nunca encima
    de algo que esta ahi y no se ha podido leer: lo que se iba a guardar no lo tendria.
    """
    with _ESCRIBE:
        if ruta in _SIN_LEER or tapada(ruta):
            _SIN_LEER.discard(ruta)               # la proxima vez se lee de nuevo
            raise PermissionError(f"{ruta.name} no se ha podido leer, asi que no se escribe encima")
        nombre = _cual(ruta)
        if danado(nombre):
            raise Fallo(f"El archivo con {SUYO[nombre]} está dañado en el disco. El original está a salvo y no escribo encima hasta que "
                        "elijas, en Ajustes, «Versión y copia de seguridad»: recuperar la copia o empezar de cero.", "DATOS_DANADOS", 409)
        pon(ruta, _en_bytes(dato))


def _en_bytes(dato) -> bytes:
    return json.dumps(dato, ensure_ascii=False, indent=1).encode("utf-8")


def ajustes() -> dict:
    got = lee(AJUSTES, {})
    return got if isinstance(got, dict) else {}


# Cómo oye y habla LIV. «linea»: con el servicio de voz del navegador; no
# instala nada ni carga el PC, y lo que se dice pasa por ese servicio. «local»:
# con los motores de este PC; nada de la voz sale de él, pero pesan y tardan.
# «fluida»: una conversación de verdad, que se puede interrumpir: ElevenLabs pone el
# oído en directo y la voz, que son de pago; quien piensa y trabaja es Claude.
# Vacío: la persona todavía no ha elegido, y la pantalla se lo pregunta.
MODOS = ("linea", "local", "fluida")


def modo() -> str:
    dicho = os.environ.get("LIV_MODO") or ajustes().get("modo") or ""
    if nube():                               # en el servidor no hay motores ni nada que preguntar: con la clave de ElevenLabs, conversacion de verdad
        return dicho if dicho in ("linea", "fluida") else "fluida" if CLAVE_VOZ.is_file() else "linea"
    return dicho if dicho in MODOS else ""


# A qué ritmo habla LIV. 1 es la voz tal cual sale; al natural las voces
# sintéticas van despacio y suenan a lectura, no a conversación.
VELOCIDAD = 1.15
VELOCIDAD_MIN, VELOCIDAD_MAX = 0.8, 1.6


def velocidad() -> float:
    try:
        dicha = float(ajustes().get("velocidad", VELOCIDAD))
    except (TypeError, ValueError):
        return VELOCIDAD
    if dicha != dicha:                             # NaN
        return VELOCIDAD
    return min(VELOCIDAD_MAX, max(VELOCIDAD_MIN, dicha))


def voz_pc() -> bool:
    """La persona quiere que LIV hable con la voz de este PC aunque escuche en línea."""
    return bool(ajustes().get("voz_pc"))


HABLA = ("consulta", "breve", "callada")


def cuando_habla() -> str:
    """Cuando contesta en voz alta: solo si se le dice «consulta» (de fabrica); siempre, y al trabajar una frase; o siempre
    menos al trabajar, si ha salido bien."""
    dicho = ajustes().get("cuando_habla")
    return dicho if dicho in HABLA else HABLA[0]


def ajusta(**cambios) -> dict:
    now = ajustes()
    now.update(cambios)
    guarda(AJUSTES, now)
    return now
