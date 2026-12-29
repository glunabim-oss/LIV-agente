"""Volver a la version anterior y otra vez a esta, con el programa de verdad de cada una. No debe perderse nada, y la
de antes no puede cambiar planos: no conoce todos los estados en que puede haber quedado un cambio.

Se trabaja con esta, se vuelve a la anterior y se trabaja con ella, y se vuelve a esta. Cada paso es otro proceso, con
su propio codigo y la misma carpeta de datos, como en un PC. La anterior se baja de GitHub, o se da su carpeta:

    python -E -s -B -m tests.vuelta_de_verdad [carpeta de la anterior]
"""
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANTERIOR = "0a7ce341ec468bda126b8085bb43e271767fff6c"          # la 0.71.0

# Lo que hace cada una. Solo con lo que existe en las dos: es lo que haria la persona con ella.
TRABAJA = r'''
import json, os, sys
from nucleo import VERSION, agenda, almacen, contactos, historial, lugar, memoria, proyectos, tareas
try:
    from nucleo.control import Apunte
except ImportError:                                              # hasta la 0.98 se llamaba de otra manera, y hasta la 0.75 estaba con el historial
    Apunte = historial.Apunte
marca, dibujo = sys.argv[1:3]
tareas.pon("Revisar planta " + marca)
agenda.pon("Visita " + marca, "2030-01-0" + dibujo, "10:00")
contactos.pon("Ana " + marca, correo="ana" + dibujo + "@example.com")
proyectos.pon("Torre " + marca)
memoria.recuerda("Prefiere los planos en milímetros (" + marca + ")")
lugar.ajusta(**{"prueba_" + marca: True})
sitio = {"pid": 7, "id": "d" + dibujo, "titulo": marca + ".dwg"}
try:
    a = Apunte(sitio, "plano_autocad", [{"que": "limpiar", "quitar": ["GAS"]}], [{"cmd": "erase_entities", "params": {"handles": ["A"]}}],
                     {"dibujo": marca + ".dwg", "que": "Limpiar el plano", "puntos": ["Borra 1 objetos"]})
    a.envia()
except historial.Fallo as fallo:
    print("no cambia planos:", fallo.code)
print("trabajado con la", VERSION)
sys.stdout.flush()
os._exit(0)                                                      # sin despedirse: el cambio se queda sin saberse
'''
MIRA = r'''
import json
from nucleo import VERSION, agenda, almacen, contactos, historial, lugar, memoria, proyectos, tareas
danados = lugar.revisa()
print(json.dumps({"version": VERSION, "danados": danados, "apartadas": bool(almacen.apartadas()),
    "tareas": tareas.mira(), "agenda": agenda.mira("2030-01-01", "2030-01-31"), "contactos": contactos.mira(), "proyectos": proyectos.mira(),
    "memoria": str(memoria.todo()), "ajustes": sorted(lugar.ajustes()),
    "cambios": [[f.op.id, f.op.estado, f.op.huella, f.tarjeta["dibujo"], len(almacen.eventos(f.op.id))] for f in almacen.lista(50)]}))
'''


def baja(donde: Path) -> Path:
    with urllib.request.urlopen(f"https://codeload.github.com/glunabim-oss/LIV-agente/zip/{ANTERIOR}", timeout=120) as r:
        zipfile.ZipFile(io.BytesIO(r.read())).extractall(donde)
    return next(d for d in donde.iterdir() if (d / "liv.py").is_file())


def corre(programa: Path, casa: Path, guion: str, *mas) -> str:
    r = subprocess.run([sys.executable, "-s", "-B", "-c", guion, *mas], cwd=programa, env={**os.environ, "LOCALAPPDATA": str(casa), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
                       capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert r.returncode == 0, r.stderr[-3000:]
    return r.stdout.strip()


def mira(programa: Path, casa: Path, marcas: list[str], sin_plano: tuple = ("Sur",)) -> dict:
    """Que siga todo lo de antes, y que nada este danado."""
    d = json.loads(corre(programa, casa, MIRA).splitlines()[-1])
    assert not d["danados"] and not d["apartadas"], d
    for marca in marcas:
        for donde in ("tareas", "agenda", "contactos", "proyectos", "memoria"):
            assert marca in d[donde], f"con la {d['version']} falta lo de {marca} en {donde}: {d[donde]}"
        assert "prueba_" + marca in d["ajustes"], d["ajustes"]
        suyos = [c for c in d["cambios"] if c[3] == marca + ".dwg"]
        assert [c[1] for c in suyos] == ([] if marca in sin_plano else ["incierta"]), f"el cambio de {marca}: {suyos}"
    print("con la", d["version"], "esta todo:", ", ".join(marcas), "·", len(d["cambios"]), "cambios en planos")
    return d


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="liv-vuelta-", ignore_cleanup_errors=True) as d:
        casa, sitio = Path(d) / "datos", Path(d) / "antes"
        casa.mkdir()
        sitio.mkdir()
        antes = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else baja(sitio)
        print(corre(RAIZ, casa, TRABAJA, "Norte", "1"))
        uno = mira(RAIZ, casa, ["Norte"])
        mira(antes, casa, ["Norte"])
        dicho = corre(antes, casa, TRABAJA, "Sur", "2")
        print(dicho)
        assert "no cambia planos: ALMACEN_NUEVO" in dicho, "la de antes ha cambiado un plano sin conocer lo que dejo la nueva"
        dos = mira(RAIZ, casa, ["Norte", "Sur"])
        assert dos["version"] != mira(antes, casa, ["Norte", "Sur"])["version"], "hacen falta dos versiones distintas"
        assert uno["cambios"][0] in dos["cambios"], "el historial de antes no se ha tocado"
        print(corre(RAIZ, casa, TRABAJA, "Este", "3"))
        mira(RAIZ, casa, ["Norte", "Sur", "Este"])
    print("Ida y vuelta sin perder nada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
