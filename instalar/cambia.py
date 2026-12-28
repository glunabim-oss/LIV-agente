"""Cambia los archivos del programa por los de la version nueva, o los devuelve a como estaban.

Lo llama INICIAR_LIV.cmd con LIV cerrada:
  cambia.py pon      si hay una version preparada, guarda la que hay y pone la nueva. Si se pidio volver, vuelve.
  cambia.py vuelve   la version nueva no ha arrancado: deja la de antes.

No usa nada de LIV a proposito: tiene que funcionar aunque la version recien puesta este rota.
Sale con 0 si el programa ha quedado entero, sea cual sea la version.
"""
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

PROGRAMA = Path(__file__).resolve().parent.parent
INSISTE, PAUSA = 60, 0.25          # quince segundos: lo que tarda un antivirus en soltar un archivo


def casa() -> Path:
    if os.environ.get("LIV_CASA"):
        return Path(os.environ["LIV_CASA"])
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share") / "GELA"
    return base / "ALPHA" if (base / "ALPHA").is_dir() and not (base / "LIV").is_dir() else base / "LIV"


SITIO = casa() / "agente" / "actualiza"


def insiste(trabajo):
    for vez in range(INSISTE):
        try:
            return trabajo()
        except PermissionError:
            if vez == INSISTE - 1:
                raise
            time.sleep(PAUSA)


def lee(nombre):
    try:
        dato = json.loads((SITIO / nombre).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return dato if isinstance(dato, dict) else None


def apunta(nombre, dato):
    nuevo = SITIO / (nombre + ".nuevo")
    nuevo.write_text(json.dumps(dato, ensure_ascii=False), encoding="utf-8")
    insiste(lambda: os.replace(nuevo, SITIO / nombre))


def quita(nombre):
    insiste(lambda: (SITIO / nombre).unlink(missing_ok=True))


def copia(de, a):
    """Entero o nada: primero al lado, luego se cambia."""
    a.parent.mkdir(parents=True, exist_ok=True)
    al_lado = a.with_name(a.name + ".liv-nuevo")
    insiste(lambda: shutil.copyfile(de, al_lado))
    insiste(lambda: os.replace(al_lado, a))


def es_este(programa):
    """Si esa carpeta es la de este programa. Windows escribe la misma de varias formas (el nombre corto, otra
    letra, un enlace): se mira si es la misma, no si se escribe igual."""
    try:
        return os.path.samefile(str(programa), PROGRAMA)
    except (OSError, ValueError):
        return False


def huella(ruta):
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def dentro(nombre):
    ruta = (PROGRAMA / nombre).resolve()
    if PROGRAMA not in ruta.parents:
        raise ValueError(nombre)
    return ruta


def vuelve(por_fallo):
    antes = lee("anterior.json")
    if not antes or not es_este(antes.get("programa")):
        return False
    for nombre in antes["archivos"]:
        copia(SITIO / "anterior" / nombre, dentro(nombre))
    for nombre in antes["nuevos"]:                 # lo que solo tenia la nueva
        insiste(lambda n=nombre: dentro(n).unlink(missing_ok=True))
    if por_fallo:
        apunta("fallo.json", {"version": antes.get("nueva"), "sha": antes.get("sha")})
    quita("recien.json")
    quita("anterior.json")
    print("LIV ha vuelto a la version " + str(antes.get("version")) + ".")
    return True


def pon():
    if lee("vuelve.json") is not None:
        quita("vuelve.json")
        vuelve(False)
        return
    lista = lee("lista.json")
    if not lista:
        return
    quita("lista.json")                            # se intenta una vez: si algo va mal, no se repite en bucle
    nueva = SITIO / "nueva"
    if not es_este(lista.get("programa")) or any(huella(nueva / n) != h for n, h in lista["archivos"].items()):
        print("La version nueva no ha llegado entera. Sigue la de antes.")
        apunta("no_puesta.json", {"version": lista.get("version")})      # LIV se lo cuenta a la persona al abrirse
        return
    print("Poniendo la version " + lista["version"] + " de LIV...")
    hay = [n for n in lista["archivos"] if dentro(n).is_file()]
    shutil.rmtree(SITIO / "anterior", ignore_errors=True)
    for nombre in hay:
        copia(dentro(nombre), SITIO / "anterior" / nombre)
    apunta("anterior.json", {"version": lista["antes"], "nueva": lista["version"], "sha": lista["sha"], "programa": str(PROGRAMA),
                             "archivos": hay, "nuevos": [n for n in lista["archivos"] if n not in set(hay)]})
    apunta("recien.json", {"version": lista["version"]})      # desde aqui, si algo se corta, se vuelve
    for nombre in lista["archivos"]:
        copia(nueva / nombre, dentro(nombre))
    shutil.rmtree(nueva, ignore_errors=True)
    print("Puesta. Abriendo LIV otra vez...")


def main(que):
    try:
        if que == "vuelve":
            return 0 if lee("recien.json") is not None and vuelve(True) else 1
        try:
            pon()
        except (OSError, ValueError, KeyError) as exc:
            print("No se ha podido poner la version nueva: " + ascii(exc))
            # No es que la nueva este rota: no se ha dejado poner. Se vuelve, se dice, y se podra probar otra vez.
            dejada = (lee("recien.json") or {}).get("version")
            if dejada and not vuelve(False):
                return 1
            if SITIO.is_dir():
                apunta("no_puesta.json", {"version": dejada})
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print("No se ha podido volver a la version de antes: " + ascii(exc))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
