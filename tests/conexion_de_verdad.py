"""Abrir un conector de verdad con los paquetes de la carpeta de LIV y hablar con el.

Lo lanza el CI en el Windows limpio, con el Python que se trae LIV: es el camino entero que recorre
«Conectar» en el PC de una persona, sin cuentas ni programas de fuera. No entra en las pruebas normales.
"""
import sys
from pathlib import Path

from nucleo import conectores, enlaces, paquetes


def main() -> None:
    paquetes.asegura("mcp")
    import mcp
    print("cliente:", mcp.__file__)
    assert str(paquetes.carpeta()) in mcp.__file__, "no usa el de la carpeta de LIV"
    receta = {"command": sys.executable,
              "args": ["-E", "-s", "-B", "-c", paquetes.PONER + "; sys.path.insert(0, sys.argv.pop(1)); "
                       "from nucleo.gela_mcp import main; main()", str(paquetes.carpeta()),
                       str(Path(__file__).resolve().parents[1])]}
    enlace = enlaces.ACTIVOS.abre("prueba", receta, 90)
    nombres = [t.name for t in enlace["herramientas"]]
    print("herramientas:", ", ".join(nombres))
    assert "gela.validate_inputs" in nombres
    dicho = conectores._resultado(enlaces.ACTIVOS.llama("prueba", "gela.validate_inputs",
                                                        {"modulo": "tramo", "datos": {}}, 60))
    print("contesta:", " ".join(str(dicho).split())[:200])
    assert "caudal_m3h" in str(dicho), "no dice qué dato falta"
    enlaces.ACTIVOS.cierra_todo()


if __name__ == "__main__":
    main()
    print("BIEN: el conector abre y contesta.")
