"""Para el ensayo de la app: la LIV del servidor de verdad, con su app de ensayo, una voz de mentira y los avisos guardados en un archivo
en vez de dados a Google (o las dos cosas, si se le pide). Siembra un recordatorio cuando el aparato ya puede recibirlo.

  python -E -s -B tests/android/servidor.py <carpeta> <la app sin firmar>     con LIV_DIRECCION, LIV_PUERTO, LIV_LLAVE y HOME
"""
import datetime as dt
import io
import json
import sys
import threading
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import liv_nube  # noqa: E402
from nucleo import app_android, aparatos, empuja, red, tareas, vozpro  # noqa: E402

DONDE = Path(sys.argv[1])
app_android.BASE = Path(sys.argv[2])
de_verdad = red.manda


def apunta(**que):
    with open(DONDE / "servidor.jsonl", "a", encoding="utf-8") as a:
        a.write(json.dumps({"t": time.time(), **que}) + "\n")


def manda(direccion, datos, cab, espera=15):
    if (DONDE / "google").exists():
        como = de_verdad(direccion, datos, cab, espera)
        apunta(google=como)
        return como
    n = len(list(DONDE.glob("aviso-*.bin")))
    (DONDE / f"aviso-{n}.tmp").write_bytes(datos)
    (DONDE / f"aviso-{n}.tmp").rename(DONDE / f"aviso-{n}.bin")
    return 201


def di(texto):
    apunta(voz=texto)
    sale = io.BytesIO()
    with wave.open(sale, "wb") as w:
        w.setparams((1, 2, 8000, 0, "NONE", ""))
        w.writeframes(b"\x00\x20\x00\xe0" * 8000)
    return sale.getvalue()


def siembra():
    while not aparatos.con_avisos() or not (DONDE / "siembra").exists():
        time.sleep(0.3)
    tareas.pon("Llamar a Marta", dt.date.today().isoformat())
    cual = tareas._todo()["tareas"][-1]["id"]            # el servidor no numera desde el uno
    empuja._encola("e_tarea", "Llamar a Marta", "Hoy", True, va={"tarea": cual, "dicho": "Recordatorio: Llamar a Marta."})
    antes = None
    while True:
        t = tareas.una(cual)
        if (ahora := (t["hecha"], t["aviso"])) != antes:
            antes = ahora
            apunta(hecha=t["hecha"], aviso=t["aviso"])
        time.sleep(0.3)


red.manda, vozpro.di, empuja.NOCHE = manda, di, (25, -1)
threading.Thread(target=siembra, daemon=True).start()
sys.argv[1:] = []
sys.exit(liv_nube.main())
