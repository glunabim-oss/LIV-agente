"""Como quedaria un Word o un Excel, antes de tocarlo: el cambio se hace en memoria, se cuenta en palabras y se puede ver la pagina.

No se guarda nada al lado del documento. Lo que se ensena sale del mismo codigo que luego lo hace, no de lo que cuente el modelo. Si el
cambio no se puede hacer, se sabe aqui: no se le pide a nadie permiso para algo que iba a fallar.
"""
from __future__ import annotations

import tempfile
import threading
import uuid
from pathlib import Path

from . import edita, edita_excel, edita_word, lugar, miniatura, ofertas, papel, sumas
from .cirugia import Paquete
from .errores import Fallo
from .hechura import en_palabras

CABEN, PESA = 8, 15_000_000     # los que se recuerdan, y lo que pesa como mucho uno que se ensena
MIRA, ENSENA = 15, 6            # paginas que se comparan, y que se ensenan
_CERROJO = threading.Lock()
_HAY: dict[str, dict] = {}      # clave -> {antes, datos, clase}


def ensaya(herramienta: str, args: dict) -> dict:
    """{real, destino, mia, hechos, id}. Falla igual que fallaria al hacerlo de verdad."""
    word = herramienta == "editar_word"
    clases, que = (edita.WORD, "Word") if word else (edita.EXCEL, "Excel")
    van = args.get("cambios")
    if not isinstance(van, list) or not van:
        raise Fallo("Hace falta qué cambiar, en `cambios`.", "EDITA_CAMBIOS", 400)
    real = edita._coge(args.get("archivo"), clases, que)
    paquete = Paquete(real, que)
    antes, mia = paquete.crudo, edita._mia(real, paquete.crudo)
    sale = {"real": real, "destino": real if mia else edita._hueco(real), "mia": mia, "hechos": None, "id": "", "ojo": []}
    if any(isinstance(c, dict) and c.get("que") == "xml" for c in van):
        return sale                               # lo de por dentro solo vale si Word lo abre, y eso se mira al hacerlo
    datos, sale["hechos"], _notas = edita_word.edita(paquete, edita._con_membrete(van), edita.trae) if word else edita_excel.edita(paquete, van)
    if word and ofertas.es(real):
        sale["ojo"] = ["Las cuentas no cuadran. " + m for m in sumas.word(datos)[:3]]
    if len(datos) <= PESA:
        sale["id"] = "v_" + uuid.uuid4().hex[:12]
        with _CERROJO:
            _HAY[sale["id"]] = {"antes": antes, "datos": datos, "clase": real.suffix.lower()}
            while len(_HAY) > CABEN:
                _HAY.pop(next(iter(_HAY)))
    return sale


def _uno(cual) -> dict:
    x = _HAY.get(str(cual or ""))
    if x is None:
        raise Fallo("Esa vista ya no la tengo.", "PREVIA_NADA", 404)
    return x


def _pdf(cual: str, x: dict, antes: bool) -> Path:
    vista = lugar.PAPEL / f"{cual}-{'antes' if antes else 'despues'}.pdf"
    if vista.is_file():
        return vista
    with tempfile.TemporaryDirectory(prefix="liv-previa-", ignore_cleanup_errors=True) as carpeta:
        suyo = Path(carpeta) / ("mira" + x["clase"])
        suyo.write_bytes(x["antes" if antes else "datos"])
        datos = edita._a_pdf(suyo, Path(carpeta)).read_bytes()
    if not datos.startswith(b"%PDF"):
        raise Fallo("No he podido preparar la vista.", "PREVIA_VISTA", 502)
    lugar.PAPEL.mkdir(parents=True, exist_ok=True)
    lugar.pon(vista, datos)
    return vista


def mira(cual) -> dict:
    """Las paginas que cambian: {paginas, de}. Convierte los dos, el de ahora y el cambiado."""
    x = _uno(cual)
    with papel._HACE:                             # una conversion cada vez: cada una arranca un Word
        for vieja in lugar.PAPEL.glob("v_*.pdf"):
            if vieja.name.split("-")[0] not in _HAY:
                papel._fuera(vieja)
        ahora, luego = _pdf(cual, x, True), _pdf(cual, x, False)
    eran, son = miniatura.saca(ahora, 1)[1], miniatura.saca(luego, 1)[1]
    cambian = [n for n in range(1, min(son, MIRA) + 1) if n > eran or miniatura.saca(ahora, n)[0] != miniatura.saca(luego, n)[0]]
    return {"paginas": cambian[:ENSENA] or [1], "de": son, "eran": eran, "iguales": not cambian}


def imagen(cual, pagina, antes=False) -> bytes:
    x = _uno(cual)
    n = pagina if isinstance(pagina, int) and not isinstance(pagina, bool) and pagina > 0 else 1
    with papel._HACE:
        ruta = _pdf(cual, x, antes is True)
    return miniatura.saca(ruta, n)[0]


def claro(ensayo: dict, args: dict) -> dict:
    """La tarjeta: que cambia, dicho con lo que hay en el documento, y donde queda."""
    real, son = ensayo["real"], ensayo["hechos"]
    if son is None:
        son = edita.detalle(args).split("\n")[2:]
    clase = papel.CLASES[real.suffix.lower()]
    return {"que": f"cambiar «{real.name}»", "donde": f"{clase} · carpeta «{real.parent.name}» · {len(son)} {'cambio' if len(son) == 1 else 'cambios'}",
            "puntos": [p[:1].upper() + p[1:] for p in map(en_palabras, son)], "previa": ensayo["id"], "ojo": ensayo["ojo"], "si": "Sí, cambiar",
            "vuelta": f"Sigo en la copia que ya había hecho yo, «{real.name}»." if ensayo["mia"] else f"Lo hago en una copia, «{ensayo['destino'].name}». Tu original no se toca."}


