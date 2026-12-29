"""Todas las pruebas de Python, repartidas en grupos que van a la vez: python -E -s -B -m tests.en_grupos [cuantos]

Son las mismas que con `unittest discover`, ni una menos: se cuentan antes de repartirlas y se vuelven a contar al acabar. Cada
grupo es un proceso, y dentro van seguidas y por orden, para que una que ensucie lo de la siguiente se siga notando.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def modulos() -> list[str]:
    return sorted(f"tests.{p.stem}" for p in (RAIZ / "tests").glob("test_*.py"))


def reparte(son: list[str], cuantos: int) -> list[list[str]]:
    """Seguidos y por orden: ninguno se queda fuera ni va dos veces."""
    return [g for i in range(cuantos) if (g := son[len(son) * i // cuantos:len(son) * (i + 1) // cuantos])]


def main() -> int:
    cuantos = int(sys.argv[1]) if len(sys.argv) > 1 else min(3, max(1, (os.cpu_count() or 2) - 1))
    hay = unittest.defaultTestLoader.discover(str(RAIZ / "tests"), top_level_dir=str(RAIZ)).countTestCases()
    grupos, empezo = reparte(modulos(), cuantos), time.time()
    print(f"{hay} pruebas en {len(grupos)} grupos", flush=True)
    van = []
    for g in grupos:
        sale = tempfile.TemporaryFile()                       # a un archivo: una tuberia llena pararia al grupo
        van.append((g, sale, subprocess.Popen([sys.executable, "-E", "-s", "-B", "-m", "unittest", *g], cwd=RAIZ, stdout=sale, stderr=subprocess.STDOUT)))
    hechas, mal = 0, 0
    for g, sale, p in van:
        codigo = p.wait()
        sale.seek(0)
        dicho = sale.read().decode("utf-8", "replace")
        contadas = re.findall(r"^Ran (\d+) tests?", dicho, re.M)
        hechas += int(contadas[-1]) if contadas else 0
        mal += bool(codigo)
        print(f"{g[0]} ... {g[-1]}: {'bien' if not codigo else 'MAL'} ({contadas[-1] if contadas else 0} pruebas)", flush=True)
        if codigo:
            print(dicho.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8"), flush=True)
    print(f"{hechas} de {hay} pruebas en {time.time() - empezo:.0f} s", flush=True)
    if hechas != hay:
        print("No se han hecho todas.")
    return 1 if mal or hechas != hay else 0


if __name__ == "__main__":
    raise SystemExit(main())
