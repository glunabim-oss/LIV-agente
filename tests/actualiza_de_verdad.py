"""Contra GitHub de verdad, en el Windows de las pruebas: encontrar la ultima version comprobada, bajarla, revisarla y ponerla
sobre una carpeta de mentira. Si GitHub dice que ya se le ha preguntado mucho desde esa maquina, se dice y no cuenta."""
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent


def main() -> int:
    casa = Path(tempfile.mkdtemp(prefix="liv-actualiza-"))
    os.environ.update(LOCALAPPDATA=str(casa), LIV_INICIADOR="1")
    from nucleo import actualiza, lugar
    programa = casa / "LIV (1)"
    (programa / "instalar").mkdir(parents=True)
    (programa / "liv.py").write_text("vieja", encoding="utf-8")
    shutil.copy(RAIZ / "instalar/cambia.py", programa / "instalar/cambia.py")
    with mock.patch.object(actualiza, "VERSION", "0.1.0"), mock.patch.object(actualiza, "PROGRAMA", programa), \
            mock.patch.object(actualiza, "MIRADAS", 12):
        try:
            nueva = actualiza.busca()
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                print("GitHub no contesta mas preguntas desde aqui: sin comprobar esta vez.")
                return 0
            raise
        assert nueva, "no ha encontrado ninguna version comprobada"
        print("ofrece la", nueva["version"], "-", nueva["titulo"])
        lugar.guarda(actualiza.sitio() / "estado.json", {"nueva": nueva})
        try:
            actualiza.prepara()
        except actualiza.Fallo as fallo:
            if "instalar/cambia.py" in str(fallo.__cause__):
                print("la ultima comprobada es de antes de saber actualizarse: hasta aqui, bien")
                return 0
            raise
    r = subprocess.run([sys.executable, "-I", "-B", str(programa / "instalar/cambia.py"), "pon"], env={**os.environ, "LIV_CASA": str(lugar.CASA)},
                       capture_output=True, text=True, timeout=120)
    print(r.stdout, r.stderr)
    assert r.returncode == 0 and "Arranca LIV" in (programa / "liv.py").read_text(encoding="utf-8")
    print("puesta: hay", sum(1 for x in programa.rglob("*") if x.is_file()), "archivos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
