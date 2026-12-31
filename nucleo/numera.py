"""El documento y su revision, segun el nombre del archivo. Sale del nombre y de nada mas: quien lo use, que lo diga asi."""
from __future__ import annotations

import re
from pathlib import Path

from . import pc

# «Memoria_Rev02», «Plano-RevB», «C-101 R01». Una R suelta solo cuenta con numero: «Sector» no es la revision «tor».
REVISION = re.compile(r"(?i)^(.+?)[ _.\-(]+(?:rev(?:isi[oó]n)?[ _.-]*(\d{1,3}|[a-y])|r[ _.-]?(\d{1,3}))\)?$")


def revision(nombre: str) -> tuple[str, str]:
    """El documento y su revision, segun el nombre del archivo: («memoria», «2»). Sin revision, vacia."""
    m = REVISION.match(Path(nombre).stem)
    if not m:
        return pc.plano(Path(nombre).stem), ""
    dicha = m[2] or m[3]
    return " ".join(re.split(r"[ _.-]+", pc.plano(m[1]))).strip(), dicha.lstrip("0") or "0" if dicha.isdigit() else dicha.upper()


def raiz(nombre: str) -> str:
    """El documento, sin su revision: el mismo para «CL-03.dwg», «CL 03_RevB.dwg» y «CL-03 R02.dwg»."""
    return " ".join(re.split(r"[ _.-]+", revision(nombre)[0])).strip()


def mayor(a: str, b: str) -> bool:
    """Si la revision `a` va despues de la `b`. Un numero y una letra no se comparan."""
    return a.isdigit() == b.isdigit() and ((int(a) > int(b)) if a.isdigit() else a > b)
