"""Lo que comparten las pruebas: una carpeta de datos de usar y tirar, y una API de mentira.

La API falsa no sustituye al paquete de Claude: lo usa entero. Lo unico falso
es la red. Asi lo que se comprueba es lo que el paquete de verdad enviaria.
"""
import collections
import json
import queue
import shutil
import struct
import tempfile
import time
import zlib
from pathlib import Path
from unittest import mock

from nucleo import (actualiza, al_terminar, aprende, autocad, averias, bimcollab, bimcollab_mcp, cierre, cobros, contactos, copia, copia_plano, correo, cuaderno, dalux_mcp, ejecuta_monday, encargos, enlaces, google, lote,
                    graba_reunion, hilo, iniciativa, lugar, monday_api, monday_proyectos, montaje, paginas, pedidos, plano, procesa_reunion, programas, proyectos, respuestas, reunion, rutinas, taller,
                    tiempo, transcribe)


def _http():
    """La biblioteca de red que usa el paquete de Claude instalado. Ha cambiado de nombre
    entre versiones, asi que se le pregunta al paquete en vez de suponerla."""
    import importlib
    for nombre in ("httpx2", "httpx"):
        try:
            return importlib.import_module(nombre)
        except ImportError:
            continue
    raise ImportError("el paquete de Claude no trae su biblioteca de red")


def llama_a(servidor, herramienta: str, **datos):
    """Una herramienta de un servidor MCP propio, como la usa LIV: los campos por su nombre, y ninguno que no tenga.
    Devuelve lo que contesta ya leido, o (imagen, clase)."""
    import asyncio
    import base64
    import json

    async def hace():
        suya = next(t for t in await servidor.list_tools() if t.name == herramienta)
        programas._encaja(programas.POR_ID["monday"], suya, datos)
        return await servidor.call_tool(herramienta, datos)
    uno, = asyncio.run(hace()).content
    return json.loads(uno.text) if uno.type == "text" else (base64.b64decode(uno.data), uno.mime_type)


def _nada_cogido(caso) -> None:
    """Un programa que se queda cogido dejaria esperando a la prueba siguiente que lo use, y a ninguna de las dos se le veria."""
    from nucleo import reparto
    quedan = sorted(reparto._TIENE)
    reparto._TIENE.clear()
    caso.assertEqual(quedan, [], "esta prueba deja un programa cogido")


def _en_ningun_chat():
    hilo.entra("")
    hilo.turno("")
    hilo._ANTES.set(None)


def casa_de_prueba(caso):
    """Mandar todo lo que LIV guarda a una carpeta que se borra al acabar."""
    _en_ningun_chat()                                  # en LIV cada turno lo deja como estaba; aqui todo corre en el mismo hilo
    # Las que llaman a un agente a mano hacen de quien lleva el turno, y ponen donde se apunta lo que va a cambiar. Solo en este
    # hilo: los que abre LIV empiezan sin nada, y sin nada no cambian nada (tests/test_ejecucion.py).
    hilo._ANTES.set(lambda _ve: None)
    caso.addCleanup(_en_ningun_chat)
    caso.addCleanup(_nada_cogido, caso)                # la primera: corre la ultima
    montaje.monta()
    raiz = Path(tempfile.mkdtemp(prefix="liv-prueba-"))
    caso.addCleanup(shutil.rmtree, raiz, True)
    for nombre, valor in (("AGENTE", raiz), ("CLAVE", raiz / "clave.txt"), ("CLAVE_VOZ", raiz / "clave-voz.txt"),
                          ("MEMORIA", raiz / "memoria.json"), ("APRENDIDO", raiz / "aprendido.json"), ("AVISOS", raiz / "avisos.json"),
                          ("AJUSTES", raiz / "ajustes.json"), ("GASTO", raiz / "gasto.json"), ("TURNOS", raiz / "turnos.jsonl"),
                          ("DIARIO", raiz / "diario.jsonl"), ("RUTINAS", raiz / "rutinas.json"), ("INICIATIVA", raiz / "iniciativa.json"),
                          ("COBROS", raiz / "cobros.json"), ("COBROS_HOJAS", raiz / "cobros"), ("PEDIDOS", raiz / "pedidos.json"),
                          ("CORREO", raiz / "correo.json"), ("CORREOS", raiz / "correos.json"), ("FIRMA", raiz / "firma.json"), ("FIRMAS", raiz / "firmas.json"),
                          ("AGENDA", raiz / "agenda.json"),
                          ("TAREAS", raiz / "tareas.json"),
                          ("CONTACTOS", raiz / "contactos.json"),
                          ("PROYECTOS", raiz / "proyectos.json"), ("VINCULOS", raiz / "vinculos.json"), ("EMPRESAS", raiz / "empresas.json"), ("MEMBRETES", raiz / "membretes.json"), ("FORMATOS", raiz / "formatos.json"), ("FORMATOS_HOJAS", raiz / "formatos"), ("COTEJOS", raiz / "cotejos.json"), ("OBSERVADO", raiz / "observado.json"), ("CUENTAS", raiz / "cuentas.json"), ("BOLETAS", raiz / "boletas.json"), ("BOLETAS_DOCS", raiz / "boletas"), ("BOLETAS_PRUEBA", raiz / "boletas-de-prueba.json"),
                          ("REUNIONES", raiz / "reuniones.json"), ("ACUERDOS", raiz / "acuerdos.json"), ("ENTREGADO", raiz / "entregado.json"), ("PAGADO", raiz / "pagos.json"), ("PAGADO_PAPELES", raiz / "comprobantes"), ("POR_ACABAR", raiz / "por-acabar.json"), ("SALA", raiz / "reuniones"),
                          ("PERSONALIDAD", raiz / "personalidad.txt"), ("HABILIDADES", raiz / "habilidades"),
                          ("MCP", raiz / "mcp.json"), ("CONEXIONES", raiz / "conexiones.json"),
                          ("MONDAY", raiz / "monday.json"), ("MONDAY_ESTADO", raiz / "monday-estado.json"), ("MONDAY_SISTEMA", raiz / "monday-sistema.json"), ("MONDAY_ENSAYO", raiz / "monday-ensayo.json"),
                          ("MONDAY_AGENTES", raiz / "monday-agentes.json"), ("MONDAY_PROYECTOS", raiz / "monday-proyectos.json"), ("MONDAY_GUIA", raiz / "monday-guia.json"),
                          ("ACTOS", raiz / "conexiones.jsonl"), ("OPERACIONES", raiz / "operaciones.db"), ("REVISAR", raiz / "planos-por-revisar.marca"), ("A_MEDIAS", raiz / "a-medias.json"), ("PROGRAMAS", raiz / "programas"),
                          ("TRABAJOS", raiz / "trabajos.json"), ("CHATS", raiz / "chats"), ("COLA", raiz / "en-cola"), ("ENCARGOS", raiz / "encargos"), ("RECADOS", raiz / "recados.json"), ("LLEGADO", raiz / "llegado.json"), ("AVERIAS", raiz / "averias.jsonl"), ("INFORMES", raiz / "informes"), ("MANDADAS", raiz / "mandadas"), ("MAQUETAS", raiz / "maquetas"), ("PAPELES", raiz / "papeles.json"), ("PAPEL", raiz / "papel"), ("PLANOS_VISTOS", raiz / "planos-vistos"),
                          ("BIMCOLLAB", raiz / "bimcollab.json"),
                          ("CAPTURAS", raiz / "capturas"), ("ENSAYO", raiz / "ensayo"), ("DANADOS", raiz / "danados"), ("VENTANA", raiz / "ventana"),
                          ("TABLERO", raiz / "tablero.json"), ("REVISIONES", raiz / "revisiones.json"),
                          ("APARATOS", raiz / "aparatos.json"), ("PESTILLO", raiz / "pestillo.json"), ("ENLACE", raiz / "enlace.json"), ("PARA_PC", raiz / "para-pc.json"), ("EMPUJA", raiz / "empuja.json"), ("APP_FIRMA", raiz / "app-firma.json"), ("PARA_PC_FOTOS", raiz / "para-pc"), ("JUNTANDO", raiz / "gemela" / "juntos.json"), ("JUNTA_DE", raiz / "gemela" / "juntos-de.txt"), ("GEMELA", raiz / "gemela"),
                          ("PAQUETES", raiz / "paquetes")):
        parche = mock.patch.object(lugar, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    lote.olvida()
    caso.addCleanup(lote.olvida)
    parche = mock.patch.object(aprende, "mira", lambda *_: None)                  # el repaso de despues llama a Claude: solo en tests/test_aprende.py
    parche.start()
    caso.addCleanup(parche.stop)
    parche = mock.patch.dict(lugar._ROTOS, clear=True)                            # lo roto de otra prueba no cuenta aqui
    parche.start()
    caso.addCleanup(parche.stop)
    parche = mock.patch.object(monday_api, "PUERTA", "http://127.0.0.1:9/v2")     # ninguna prueba sale a Monday
    parche.start()
    caso.addCleanup(parche.stop)
    for nombre in ("TRAS_EL_SI", "TRAS_SUBIR", "TRAS_EL_NO", "TRAS_CALLAR"):      # ni espera a que Monday lo ensene
        parche = mock.patch.object(ejecuta_monday, nombre, (0.0, 0.01))
        parche.start()
        caso.addCleanup(parche.stop)
    # El cuaderno vive en Documentos: en las pruebas, en su carpeta, y sin lo que recuerde de otra.
    for nombre, valor in (("carpeta", lambda: raiz / "Cuaderno"), ("_VISTAS", {}), ("_SELLO", [None]), ("_HECHO", [None]), ("_MAL", []),
                          ("_ULTIMO", {"id": "", "vez": 0})):
        parche = mock.patch.object(cuaderno, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    for nombre, valor in (("_VA", {}), ("_VIEJO", [False]), ("_MIRADO", [0.0])):
        parche = mock.patch.object(monday_proyectos, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # La copia de seguridad va a Documentos: en las pruebas, a su carpeta, y solo cuando la prueba la pide. Y ninguna
    # pregunta si hay una version nueva.
    for donde, nombre, valor in ((copia, "carpeta", lambda: raiz / "Copias"), (copia, "_MIRADO", [time.monotonic()]), (copia, "_MAL", [""]),
                                 (actualiza, "_VISTO", [time.monotonic()]), (actualiza, "_VA", {"que": "", "mal": ""}), (cierre, "_VA", {"van": {}, "cerrando": False}),
                                 (al_terminar, "_ESPERAN", collections.deque(maxlen=20))):
        parche = mock.patch.object(donde, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # Las copias de los planos, a su carpeta; y sin esperas de verdad a AutoCAD.
    for donde, nombre, valor in ((copia_plano, "carpeta", lambda: raiz / "Copias de planos"), (plano, "_SIN_GUION", []), (autocad, "PAUSA", 0.0), (autocad, "PACIENCIA", 0.2)):
        parche = mock.patch.object(donde, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    parche = mock.patch.dict(averias._YA, clear=True)
    parche.start()
    caso.addCleanup(parche.stop)
    # Los encargos aparte: los de otra prueba no cuentan, y al acabar esta se paran los suyos.
    for nombre, valor in (("TODOS", []), ("_NUMERO", [0]), ("_PRINCIPAL", [None])):
        parche = mock.patch.object(encargos, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    caso.addCleanup(encargos.cierra)
    # Las rutinas y vigilancias: lo cargado y lo que esperaba de otra prueba no vale aqui.
    for nombre, valor in (("_CACHE", [None, None]), ("_ESPERA", {}), ("_MIRADA", [0.0])):
        parche = mock.patch.object(rutinas, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    parche = mock.patch.object(iniciativa, "_MIRADA", [time.monotonic()])      # el pulso de otra prueba no saca el resumen del dia
    parche.start()
    caso.addCleanup(parche.stop)
    for donde, nombre, valor in ((cobros, "_NUEVAS", []), (cobros, "_VIVOS", set()), (cobros, "_CAPTURAS", {}),      # ni lo que esperaba en otra
                                 (pedidos, "_NUEVOS", []), (pedidos, "_VIVOS", set()), (respuestas, "_MIRADO", [0.0]),
                                 (taller, "_PUESTAS", []), (taller, "_ULTIMAS", {})):
        parche = mock.patch.object(donde, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # Lo ultimo mirado del correo y el ultimo contacto tocado viven en memoria: los de otra prueba no valen aqui.
    for modulo, nombre, valor in ((correo, "_VISTO", {}), (correo, "_ABIERTO", {}), (contactos, "_ULTIMO", {"n": None}),
                                  (proyectos, "_ULTIMO", {"n": None, "vez": 0}),
                                  (paginas, "_BAJADO", {}), (paginas, "_SABIDAS", {})):
        parche = mock.patch.object(modulo, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # Las reuniones: su cola, lo que se estaba grabando y lo que quedaba por contar son de otra prueba.
    for modulo, nombre, valor in ((graba_reunion, "GRABANDO", {}), (graba_reunion, "_PEDIDO", [None]), (procesa_reunion, "_COLA", queue.Queue()), (procesa_reunion, "_HILO", [None]),
                                  (procesa_reunion, "EN_ELLO", set()), (procesa_reunion, "BORRADAS", {}), (procesa_reunion, "_NUEVAS", []), (transcribe, "PARA", set()), (transcribe, "VA", {}),
                                  (reunion, "ULTIMA", {"n": None, "vez": 0})):
        parche = mock.patch.object(modulo, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    caso.addCleanup(procesa_reunion.cierra)
    # Las conexiones: ni una abierta ni una llave de otra prueba, y ninguna llega a sus servidores ni abre el navegador.
    abiertos, no_llama = enlaces.Enlaces(), mock.Mock(side_effect=AssertionError("una prueba ha intentado salir a Dalux o a BIMcollab"))
    for donde, nombre, valor in (
            (enlaces, "ACTIVOS", abiertos), (programas, "_HACE", {}), (programas, "_FALLO", {}), (programas, "_VISTA", {}), (programas, "_VISTAS", {}),
            (google, "_ACCESO", {}), (google, "_CURSO", {}),
            (google, "_pide", mock.Mock(side_effect=AssertionError("una prueba ha intentado llamar a Google"))),
            (bimcollab, "_ACCESO", ["", 0.0]), (bimcollab, "_CURSO", [{}]), (bimcollab_mcp, "_GUARDADO", {}),
            (dalux_mcp, "_GUARDADO", {}), (dalux_mcp, "_PROBADA", [""]), (bimcollab, "_abre", no_llama), (dalux_mcp, "_abre", no_llama),
            (google.webbrowser, "open", mock.Mock(side_effect=AssertionError("una prueba ha abierto el navegador")))):
        parche = mock.patch.object(donde, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    caso.addCleanup(abiertos.cierra_todo)
    # El tiempo: lo que se tenga leido es de otra prueba, y ninguna sale a internet por descuido.
    for nombre, valor in (("ESTADO", tiempo._Estado()), ("_pide", mock.Mock(side_effect=AssertionError(
            "una prueba ha intentado salir a internet a por el tiempo")))):
        parche = mock.patch.object(tiempo, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    # El correo: ninguna prueba sale a un servidor de verdad por descuido, y lo bajado es de otra prueba.
    no_sale = mock.Mock(side_effect=AssertionError("una prueba ha intentado salir a internet a por el correo"))
    for donde, nombre, valor in ((correo, "_abre_imap", no_sale), (correo, "_abre_smtp", no_sale),
                                 (correo, "_ULTIMO", {}), (correo, "_SITIOS", {}), (correo, "_SERIES", {}), (correo, "_HOJA", {}), (correo, "_BANDEJA", []),
                                 (correo, "_ORDEN", [0])):
        parche = mock.patch.object(donde, nombre, valor)
        parche.start()
        caso.addCleanup(parche.stop)
    return raiz


# ───── Imagenes de prueba ─────────────────────────────────────────────────

def png(ancho=4, alto=3, color=(30, 120, 200)) -> bytes:
    """Un PNG de verdad, de un solo color y del tamano que se pida: un navegador lo pinta."""
    def trozo(clase, datos):
        return struct.pack(">I", len(datos)) + clase + datos + struct.pack(">I", zlib.crc32(clase + datos) & 0xFFFFFFFF)
    fila = b"\x00" + bytes(color) * ancho
    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(fila * alto, 9)) + trozo(b"IEND", b""))


def jpeg(ancho=1600, alto=1200, relleno=3000) -> bytes:
    """La cabecera de un JPEG de ese tamano, con una nota larga delante: dice cuanto mide, aunque no
    hay dibujo detras. Vale para lo que mira los bytes sin pintarlos."""
    nota = b"\xff\xfe" + struct.pack(">H", relleno + 2) + b"x" * relleno
    return (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00" + nota
            + b"\xff\xc0\x00\x11\x08" + struct.pack(">HH", alto, ancho) + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01"
            + b"\xff\xd9")


# Un GIF de verdad de un punto: lo que mete en un correo quien quiere saber si se ha abierto.
GIF_PUNTO = (b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
             b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;")


def gif(ancho=120, alto=80) -> bytes:
    """Un GIF que dice medir eso."""
    return b"GIF89a" + struct.pack("<HH", ancho, alto) + GIF_PUNTO[10:]


def _evento(nombre, dato):
    return f"event: {nombre}\ndata: {json.dumps(dato)}\n\n"


def respuesta(bloques, razon="end_turn", uso=None):
    """Una respuesta de la API, en el formato en que llega por la red (SSE).

    `bloques` son los bloques de contenido tal como los devuelve la API.
    """
    uso = {"input_tokens": 100, "output_tokens": 20, **(uso or {})}
    out = _evento("message_start", {"type": "message_start", "message": {
        "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6",
        "content": [], "stop_reason": None, "stop_sequence": None,
        "usage": {"input_tokens": uso["input_tokens"], "output_tokens": 0,
                  **{k: v for k, v in uso.items() if k.startswith("cache")}}}})
    for i, bloque in enumerate(bloques):
        tipo = bloque["type"]
        if tipo == "text":
            inicio, deltas = {"type": "text", "text": ""}, [
                {"type": "text_delta", "text": trozo} for trozo in _trozos(bloque["text"])]
        elif tipo == "thinking":
            inicio = {"type": "thinking", "thinking": "", "signature": ""}
            deltas = [{"type": "signature_delta", "signature": bloque["signature"]}]
        elif tipo in ("tool_use", "server_tool_use"):
            inicio = {**bloque, "input": {}}
            deltas = [{"type": "input_json_delta", "partial_json": json.dumps(bloque["input"])}]
        else:                                     # llega entero: resultados de busqueda
            inicio, deltas = bloque, []
        out += _evento("content_block_start", {"type": "content_block_start", "index": i,
                                               "content_block": inicio})
        for delta in deltas:
            out += _evento("content_block_delta", {"type": "content_block_delta", "index": i,
                                                   "delta": delta})
        out += _evento("content_block_stop", {"type": "content_block_stop", "index": i})
    out += _evento("message_delta", {"type": "message_delta",
                                     "delta": {"stop_reason": razon, "stop_sequence": None},
                                     "usage": {"output_tokens": uso["output_tokens"]}})
    return out + _evento("message_stop", {"type": "message_stop"})


def _trozos(texto, largo=7):
    return [texto[i:i + largo] for i in range(0, len(texto), largo)] or [""]


class Red:
    """La red de mentira: contesta por orden lo que se le prepare, y guarda lo que le llega."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.pedidos, self.cabeceras = [], []

    def atiende(self, peticion):
        httpx = _http()
        self.pedidos.append(json.loads(peticion.content))
        self.cabeceras.append(dict(peticion.headers))
        if not self.respuestas:
            raise AssertionError("LIV llamó a la API más veces de las previstas")
        siguiente = self.respuestas.pop(0)
        if isinstance(siguiente, int):
            return httpx.Response(siguiente, json={"type": "error", "error": {
                "type": "api_error", "message": "fallo preparado por la prueba"}})
        return httpx.Response(200, content=siguiente.encode("utf-8"),
                              headers={"content-type": "text/event-stream"})

    def cliente(self):
        import anthropic
        httpx = _http()
        return anthropic.Anthropic(
            api_key="sk-ant-prueba", max_retries=0,
            http_client=httpx.Client(transport=httpx.MockTransport(self.atiende)))
