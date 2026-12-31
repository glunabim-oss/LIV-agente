"""Lo que un documento nuevo arrastra del anterior: el cliente de antes, su fecha, su numero, un monto que nadie cambio.

Al hacer un documento sobre un formato se apunta que datos traia. Cada vez que se cambia, o que se mira su tarjeta, se leen los
que lleva ahora y se dicen los que siguen igual. No lo decide Claude ni cuesta nada: son los datos, comparados uno a uno.

No es un error que un dato siga igual, y por eso no se corrige solo: se marca. Lo propio de la persona (los textos de sus
empresas) y lo del proyecto de ese documento no se marca nunca; lo que ella diga que esta bien, tampoco.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import re
import threading
import time
from difflib import SequenceMatcher
from pathlib import Path

from . import agenda, archivos, coteja_plano, edita_word, empresas, lugar, membrete, obra_chats, vinculos
from .cirugia import Paquete
from .cuentas import letras
from .edita_excel import Libro
from .errores import Fallo
from .hechura_word import Hechura

CERROJO = threading.RLock()
GUARDA, CABEN, MARCA, MONTOS, CELDAS = 200, 400, 40, 12, 40_000
_LEIDOS: dict = {}                       # los ultimos documentos leidos: la tarjeta pregunta cada vez que se vuelve a la ventana
WORD, EXCEL = (".docx", ".docm"), (".xlsx", ".xlsm")
ALTO = ("rotulo", "fecha", "numero", "codigo", "otro")          # los que casi nunca son iguales en dos documentos
MESES = {m: n for n, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split(), 1)} | {"setiembre": 9}
_MES = "|".join(MESES)
ROTULOS = re.compile(r"(?:nombre (?:del |de la )?)?(cliente|mandante|senor(?:es|a)?|sr\.?a?|sres\.?|atencion|at\.?n?\.?|obra|proyecto|direccion|ubicacion|domicilio|comuna|ciudad|contrato|orden de compra|"
                     r"o\.?c\.?|factura|boleta|cotizacion|presupuesto|referencia|ref\.?|asunto|periodo|mes|fecha|vencimiento|plazo|validez|rut|r\.u\.t\.?|contacto|correo|e-?mail|telefono|fono|"
                     r"solicitado por|licitacion|razon social|giro|estado de pago)\b[\w\s./()º°-]{0,24}")
DEL_DIA = re.compile(r"fecha|periodo|mes\b|vencimiento|plazo|estado de pago|factura|boleta")
CON_LETRAS = re.compile(r"(?:nombre|cliente|mandante|sen|sr|sres|at|obra|proyecto|direccion|ubicacion|domicilio|comuna|ciudad|asunto|contacto|solicitado|razon|giro)\b")
CABEZA = re.compile(r"(?:partida|descripcion|detalle|item|cantidad|cant|unidad|un|avance|monto|valor|total|subtotal|precio|importe|observacion(?:es)?|estado|fecha|n|numero|cliente|obra|proyecto|"
                    r"especialidad|responsable|porcentaje|acumulado|anterior|actual|saldo|iva|neto)\b[\w\s.%$()/º°-]{0,20}")
DE_DINERO = re.compile(r"monto|valor|total|precio|importe|costo|neto|iva|honorario|pago|saldo|anticipo|\$|\buf\b|clp|usd|€")
FALTA = re.compile(r"\[\s*por confirmar[^\]]{0,60}\]", re.I)
BUSCA = (
    ("contacto", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("rut", re.compile(r"\b\d{1,2}(?:\.\d{3}){2}-[\dkK]\b")),
    ("fecha", re.compile(r"\b(?:\d{1,2}[/.-]\d{1,2}[/.-](?:20)?\d{2}|20\d{2}-\d{2}-\d{2})\b|\b(?:\d{1,2}\s+de\s+)?(?:" + _MES + r")(?:\s+del?|,)?\s+(?:de\s+)?20\d{2}\b", re.I)),
    ("codigo", re.compile(r"\b(?:ID|P|OT|PR|PROY)-\d{2,6}\b")),
    ("numero", re.compile(r"\b(?:n\s?\.?\s?[º°]\.?|n\.\s?o\.?|nro\.?|n[uú]mero)\s*\d[\w/-]*|\b(?:EP|OC|COT|PPTO|FAC|INF)[-_ ]?\d{1,6}\b", re.I)),
    ("contacto", re.compile(r"\+\d[\d\s-]{7,16}\d")),
    ("monto", re.compile(r"(?:US\$|\$|€|\bUF|\bCLP|\bUSD)\s?\d[\d.,]*\d|(?:US\$|\$|€|\bUF)\s?\d\b|\b\d[\d.,]*\s?(?:UF|CLP|USD|pesos|€)\b|\b[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?\b", re.I)),
)


# ───── Los trozos de un documento, con su sitio ─────

def _de_word(paquete: Paquete) -> list[dict]:
    doc, sale = edita_word.Word(paquete, proteje=False), []
    for parte in (doc.parte, *doc.margenes):
        if not paquete.hay(parte):
            continue
        pieza = doc.pieza(parte)
        base = "" if parte == doc.parte else "encabezado" if "header" in parte else "pie"
        for p in doc._parrafos(pieza):
            if p.sube("tbl") is None and (texto := edita_word.Letras(pieza, p).texto.strip()):
                sale.append({"donde": base, "de": "", "texto": texto, "fila": texto})
        raiz = pieza.raiz.hijo("body") or pieza.raiz
        for n, tabla in enumerate(raiz.todos("tbl"), 1):
            filas = [[doc._dice_celda(pieza, c) for c in doc._celdas(f)] for f in tabla.hijos if f.nombre == "tr"]
            titulos = _es_cabeza(filas[0]) if filas else False
            for i, fila in enumerate(filas):
                entera = " | ".join(" ".join(c.split()) for c in fila)
                for k, texto in enumerate(fila):
                    if texto.strip():
                        arriba = filas[0][k] if titulos and i and k < len(filas[0]) else ""
                        sale.append({"donde": f"{base + ', ' if base else ''}tabla {n}, fila {i + 1}", "de": _rotulo(fila[k - 1] if k else "", arriba, texto), "arriba": arriba,
                                     "al_lado": next((c for c in fila[:k] if re.search(r"[^\W\d_]{3}", c)), ""), "texto": texto.strip(), "fila": entera if k == 0 or not fila[0].strip() and texto == next(t for t in fila if t.strip()) else ""})
    return sale


def _de_excel(paquete: Paquete) -> list[dict]:
    libro, sale = Libro(paquete), []
    for nombre, parte in libro.nombres_hojas:
        if "worksheets" not in parte:
            continue
        hoja = libro.hoja(nombre)
        _, fechas, *_ = libro._estilos()
        texto = lambda f, c: v if isinstance(v := hoja.valor(f, c), str) else ""      # noqa: E731, B023
        filas, encima = {}, {}                    # encima: el titulo de columna que manda hasta ahora
        for f, c in sorted(hoja.celdas):
            filas.setdefault(f, []).append(c)
        for f, suyas in filas.items():
            es_cabeza, izquierda = _es_cabeza([texto(f, c) for c in suyas]), ""
            dichas = {c: libro._dice(hoja, f, c, hoja.valor(f, c)).strip("«»") for c in suyas}
            dichas = {c: d for c, d in dichas.items() if d != "vacía"}
            for i, c in enumerate(dichas):
                v = hoja.valor(f, c)
                arriba = "" if es_cabeza else encima.get(c, "")
                cifra = isinstance(v, (int, float)) and not isinstance(v, bool)
                de_fecha = cifra and int(hoja.celdas[f, c].attrs.get("s") or 0) in fechas
                sale.append({"donde": (f"{nombre}!" if len(libro.nombres_hojas) > 1 else "") + f"{letras(c)}{f}", "de": _rotulo(izquierda, arriba, str(v)), "arriba": arriba, "al_lado": izquierda,
                             "texto": v if isinstance(v, str) else dichas[c], "cifra": float(v) if cifra and not de_fecha else None, "cuenta": (f, c) in hoja.formulas,
                             "fila": " | ".join(dichas.values()) if i == 0 else ""})
                izquierda = v if isinstance(v, str) else izquierda
            if es_cabeza:
                encima.update({c: texto(f, c) for c in suyas if texto(f, c)})
        if len(sale) > CELDAS:                    # una base de datos no es un documento hecho sobre otro
            raise Fallo("Ese Excel es demasiado grande para compararlo.", "COTEJA_GRANDE", 413)
    return sale


def _es_cabeza(fila: list[str]) -> bool:
    """Una fila de titulos de columna, y no «Cliente | Acme»: mas de la mitad son palabras de las que encabezan."""
    llanas = [agenda._plano(c).strip(" :") for c in fila if str(c).strip()]
    son = [x for x in llanas if CABEZA.fullmatch(x) or ROTULOS.fullmatch(x)]
    # Con titulos que no estan en la lista («Recinto | Caudal | Monto»): sin cifras, y el ultimo tambien es un titulo y no un valor.
    return len(son) >= 2 and len(son) * 2 > len(llanas) or len(llanas) >= 3 and bool(son) and son[-1] == llanas[-1] and not re.search(r"\d", " ".join(llanas))


def _rotulo(al_lado: str, arriba: str, texto: str) -> str:
    """Que dato es, por lo que tiene al lado o encima; vacio si no se sabe."""
    suyo = agenda._plano(texto).strip(" :")
    if CABEZA.fullmatch(suyo) and not re.search(r"\d", suyo):               # una cabecera al lado de otra
        return ""
    for dicho in (al_lado, arriba):
        llano = agenda._plano(dicho).strip(" :")
        if llano and ROTULOS.fullmatch(llano) and (re.search(r"[^\W\d_]{2}", texto) or not CON_LETRAS.match(llano)):
            return " ".join(dicho.split()).strip(" :")
    return ""


def _de_pdf(ruta: Path) -> list[dict]:
    try:
        import pypdf
        with open(ruta, "rb") as f:
            paginas = [p.extract_text() or "" for p in pypdf.PdfReader(f).pages[:200]]
    except Exception as exc:                      # noqa: BLE001 - el lector falla de muchas formas, y ninguna es de aqui
        raise Fallo("Ese PDF no se deja leer.", "COTEJA_PDF", 422) from exc
    return [{"donde": f"pág. {n}", "de": "", "texto": linea, "fila": linea} for n, t in enumerate(paginas, 1) for linea in (" ".join(x.split()) for x in t.splitlines()) if linea]


def trozos(origen, clase: str) -> list[dict]:
    clase = clase.lower()
    if clase in WORD:
        return _de_word(Paquete(origen, "Word"))
    if clase in EXCEL:
        return _de_excel(Paquete(origen, "Excel"))
    if clase == ".pdf":
        return _de_pdf(Path(origen))
    raise Fallo("Sé comparar Word, Excel y PDF.", "COTEJA_TIPO", 415)


# ───── Los datos que hay en ellos ─────

def _fecha(dicho: str) -> str:
    llano = agenda._plano(dicho)
    if m := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})", llano):
        return f"{int(m[3]) % 100 + 2000}-{int(m[2]):02d}-{int(m[1]):02d}"
    if m := re.fullmatch(r"(?:(\d{1,2}) de )?([a-z]+)[a-z ,]*?(20\d{2})", llano):
        return f"{m[3]}-{MESES.get(m[2], 0):02d}" + (f"-{int(m[1]):02d}" if m[1] else "")
    return llano


def _monto(dicho: str) -> float | None:
    try:
        return float(Hechura._numero(re.sub(r"(?i)us\$|\$|€|uf|clp|usd|pesos", "", dicho)))
    except ValueError:
        return None


def _vale(clase: str, dicho: str) -> str:
    if clase == "fecha":
        return _fecha(dicho)
    if clase == "monto":
        n = _monto(dicho)
        return "" if n is None or n == 0 else f"{n:g}" if n < 1e6 else str(round(n, 2))
    if clase == "numero":
        return re.sub(r"^(n\W*o?\W*|nro\W*|numero\s*)(?=\d)", "", agenda._plano(dicho)).replace(" ", "").replace("_", "-")
    return re.sub(r"[\s-]+", "", agenda._plano(dicho)) if clase == "contacto" else agenda._plano(dicho)


def _alrededor(texto: str, m) -> str:
    """Una cifra suelta en una frase no dice nada: con las palabras de al lado, si."""
    antes, detras = re.split(r"\s+", texto[:m.start()])[-4:], re.split(r"\s+", texto[m.end():])[:3]
    dicho = " ".join(" ".join(antes + [m[0]]).split()) + " ".join(detras)[:24].rstrip(".,;:") if texto[m.end():m.end() + 1].strip() else " ".join(" ".join([*antes, m[0], *detras]).split())
    return dicho.strip(" .,;:")[:80]


def datos(lista: list[dict]) -> list[dict]:
    """Los datos que identifican a un documento: {clase, vale, dice, donde, de}. `vale` es lo que se compara."""
    sale = []

    def pon(clase, vale, dice, t, de="", en=""):
        if vale:
            sale.append({"clase": clase, "vale": vale, "dice": " ".join(str(dice).split())[:90], "donde": t["donde"], "de": de, "trozo": t["texto"], "en": en})
    for t in lista:
        if t.get("cuenta"):                       # lo que sale de una formula cambia con lo suyo
            continue
        if t["de"] and not FALTA.search(t["texto"]) and len(t["texto"]) <= 160:
            pon("rotulo", f"{agenda._plano(t['de'])}|{agenda._plano(t['texto'])}", f"{t['de']}: {t['texto']}", t, t["de"])
        elif not t["de"]:
            for linea in re.split(r"\n|\t+| {3,}", t["texto"]):
                m = re.match(r"\s*([^:\n]{2,42}?)\s*:\s*(\S.{0,158})$", linea)
                if m and ROTULOS.fullmatch(agenda._plano(m[1])) and not FALTA.search(m[2]):
                    pon("rotulo", f"{agenda._plano(m[1])}|{agenda._plano(m[2])}", f"{m[1].strip()}: {m[2].strip()}", t, m[1].strip())
        junto = t.get("al_lado") or ""
        if t.get("cifra") is not None:
            n = t["cifra"]
            if n and (DE_DINERO.search(agenda._plano(f"{t.get('arriba')} {junto}")) or abs(n) >= 1000 and not (n == int(n) and 1900 <= n <= 2100)):
                pon("monto", _vale("monto", f"{n:.6f}".rstrip("0").rstrip(".").replace(".", ",")), t["texto"], t, junto)
            continue
        queda = t["texto"]
        for clase, cual in BUSCA:
            for m in cual.finditer(queda):
                pon(clase, _vale(clase, m[0]), m[0], t, junto, _alrededor(t["texto"], m) if clase == "monto" else "")
            queda = cual.sub(lambda m: " " * len(m[0]), queda)
        if re.fullmatch(r"\s*\d[\d.,]*\s*", queda) and DE_DINERO.search(agenda._plano(t.get("arriba") or "")):
            pon("monto", _vale("monto", queda), queda, t, junto)
    return sale


# ───── Lo que no se marca ─────

def _propios() -> str:
    """Lo que la persona dejo escrito de sus empresas: su RUT, su direccion, su correo. Van iguales en todos."""
    dichos = []
    for e in empresas.lista():
        dichos += [str(v) for v in membrete.de(e["id"]).values() if isinstance(v, str)]
    return re.sub(r"\s+", " ", agenda._plano(" ".join(dichos)))


def _suyo(proyecto="") -> dict:
    """El proyecto del documento: el que se dijo, o el del chat donde se hace."""
    obras, o = vinculos.obras(), None
    if str(proyecto or "").strip():
        try:
            o = obra_chats._halla(proyecto, obras)
        except Fallo:
            return {}
    else:
        o = obra_chats.en_curso(obras)
    return {k: str(o.get(k) or "") for k in ("nombre", "codigo", "cliente")} if o else {}


def _sin_codigo(o: dict) -> str:
    return agenda._plano(re.sub(r"^\s*\S*\d\S*\s+", "", o["nombre"]) if o.get("codigo") else o["nombre"])


def _otros(lista: list[dict], suyo: dict, habia: str) -> list[dict]:
    """Los proyectos que LIV conoce y se nombran aqui sin ser el del documento."""
    sale, mio = [], f"{agenda._plano(suyo.get('nombre'))} {agenda._plano(suyo.get('cliente'))}"
    llanos = [(t, f" {re.sub(r'[^a-z0-9-]+', ' ', agenda._plano(t['texto']))} ") for t in lista]
    for o in vinculos.obras():
        nombre, codigo = re.sub(r"[^a-z0-9-]+", " ", _sin_codigo(o)).strip(), agenda._plano(o["codigo"])
        if o["nombre"] == suyo.get("nombre"):
            continue
        busca = [x for x in (codigo if len(codigo) >= 4 else "", nombre if len(nombre) >= 8 or " " in nombre and len(nombre) >= 6 else "") if x and x not in mio]
        for t, llano in llanos:
            if any(f" {x} " in llano and (suyo or f" {x} " in habia) for x in busca):
                sale.append({"clase": "otro", "vale": agenda._plano(o["nombre"]), "dice": o["nombre"], "donde": t["donde"], "de": "", "trozo": t["texto"], "en": "", "corto": _sin_codigo(o)})
                break
    return sale


# ───── Apuntar y mirar ─────

def _todos() -> dict:
    hay = lugar.lee(lugar.COTEJOS, {})
    return {k: v for k, v in hay.items() if isinstance(v, dict) and isinstance(v.get("datos"), list)} if isinstance(hay, dict) else {}


def _guarda(todos: dict) -> None:
    try:
        lugar.guarda(lugar.COTEJOS, dict(list(todos.items())[-GUARDA:]))
    except OSError:
        pass                                      # lo peor que pasa es que ese documento no se compare


def _sello(lista: list[dict]) -> str:
    return hashlib.sha256("\n".join(t["texto"] for t in lista).encode("utf-8")).hexdigest()[:16]


def _id(d: dict) -> str:
    return hashlib.sha1(f"{d['clase']}|{d['vale']}".encode("utf-8")).hexdigest()[:10]


def _llano(lista: list[dict]) -> str:
    return " " + " ".join(re.sub(r"[^a-z0-9-]+", " ", agenda._plano(t["texto"])) for t in lista) + " "


def apunta(destino: Path, base, clase: str, con: str, formato="", proyecto="", mismo=False) -> None:
    """Este documento se acaba de hacer sobre ese otro. Que no se pueda comparar no impide hacerlo."""
    try:
        lista = trozos(base, clase)
        suyos = list(dict.fromkeys((d["clase"], d["vale"]) for d in datos(lista)))[:CABEN]
        nombra = sorted({o["vale"] for o in _otros(lista, {}, _llano(lista))})
        uno = {"con": str(con)[:80], "formato": str(formato or ""), "datos": [list(s) for s in suyos], "nombra": nombra[:40], "sello": _sello(lista), "suyo": _suyo(proyecto), "bien": [], "mismo": bool(mismo), "t": int(time.time())}
    except Fallo:
        return
    with CERROJO:
        todos = _todos()
        todos.pop(str(destino), None)
        _guarda({**todos, str(destino): uno})


def sigue(de: Path, a: Path) -> None:
    """La revision siguiente de un documento sigue viniendo del mismo."""
    with CERROJO:
        todos = _todos()
        if str(de) in todos and str(a) != str(de):
            _guarda({**todos, str(a): dict(todos[str(de)])})


def _fijos(uno: dict) -> set[str]:
    from . import formatos
    f = next((f for f in formatos._todos() if f["id"] == uno.get("formato")), None)
    return set(f["fijos"]) if f else set()


def _iguales(uno: dict, lista: list[dict]) -> list[dict]:
    """Los datos de ahora que ya estaban, sin lo que es suyo, lo del proyecto y lo que se dio por bueno."""
    habia, propio, suyo = {tuple(x) for x in uno["datos"] if isinstance(x, list) and len(x) == 2}, _propios(), uno.get("suyo") if isinstance(uno.get("suyo"), dict) else {}
    del_proyecto = [x for x in (agenda._plano(suyo.get("nombre")), _sin_codigo(suyo) if suyo.get("nombre") else "", agenda._plano(suyo.get("cliente")), agenda._plano(suyo.get("codigo"))) if len(x) > 2]
    bien, hoy, vistos, sale = set(uno.get("bien") or ()) | _fijos(uno), dt.date.today().isoformat(), set(), []
    nombra = " " + " ".join(f" {x} " for x in uno.get("nombra") or ()) + " "
    otros = [o for o in _otros(lista, suyo, nombra)]
    for d in sorted([*datos(lista), *otros], key=lambda d: ("rotulo", "otro").index(d["clase"]) if d["clase"] in ("rotulo", "otro") else 2):
        clave = d["clase"], d["vale"]
        if clave in vistos or d["clase"] != "otro" and clave not in habia:
            continue
        solo = d["vale"].partition("|")[2] or d["vale"]
        if any(x == solo or x in solo and d["clase"] in ("rotulo", "codigo") for x in del_proyecto) or d["clase"] == "fecha" and d["vale"] == hoy:
            continue
        if d["clase"] in ("rotulo", "rut", "contacto") and re.sub(r"\s+", " ", solo) in propio or d["clase"] == "contacto" and solo in propio.replace(" ", "").replace("-", ""):
            continue
        # Lo que ya se dijo entero con su rotulo no se repite suelto.
        if d["clase"] != "rotulo" and any((s["donde"] == d["donde"] or d["clase"] == "otro" and s["clase"] == "rotulo") and (d.get("corto") or agenda._plano(d["dice"])) in agenda._plano(s["dice"]) for s in sale):
            continue
        vistos.add(clave)
        sale.append({**d, "id": _id(d)})
    if uno.get("mismo"):                          # sigue al suyo de antes: el cliente y sus datos son los mismos, y los montos los mira cuenta_obra
        sale = [d for d in sale if d["clase"] in ("fecha", "numero", "otro") or d["clase"] == "rotulo" and DEL_DIA.match(d["vale"])]
    return [d for d in sale if d["id"] not in bien]          # al final: lo dado por bueno tapa tambien lo que lo repite


def _de_ahora(ruta: Path) -> list[dict]:
    e = ruta.stat()
    clave = str(ruta), e.st_mtime_ns, e.st_size
    lista = _LEIDOS.get(clave)
    if lista is None:
        lista = trozos(ruta, ruta.suffix)
        with CERROJO:
            while len(_LEIDOS) >= 4:
                _LEIDOS.pop(next(iter(_LEIDOS)))
            _LEIDOS[clave] = lista
    return lista


def mira(ruta) -> dict | None:
    """Como esta ahora frente al que le dio origen; None si no viene de ninguno."""
    ruta = Path(ruta)
    uno = _todos().get(str(ruta))
    if uno is None or not ruta.is_file():
        return None
    try:
        lista = _de_ahora(ruta)
        faltan = sum(len(FALTA.findall(t["texto"])) for t in lista)
        if _sello(lista) == uno.get("sello"):
            return {"con": uno["con"], "sin_tocar": True, "datos": [], "mas": 0, "faltan": faltan, "fijo": False}
        todos = _iguales(uno, lista)
    except (Fallo, OSError):
        return None                               # a medio guardar, o con algo que no se lee: se mira la vez siguiente
    altos, montos = [d for d in todos if d["clase"] in ALTO], [d for d in todos if d["clase"] not in ALTO]
    van = [*altos, *montos[:MONTOS]][:MARCA]
    return {"con": uno["con"], "sin_tocar": False, "faltan": faltan, "mas": len(todos) - len(van), "fijo": any(f == uno.get("formato") for f in _ids()),
            "datos": [{"id": d["id"], "dice": _dice(d), "donde": d["donde"], "alto": d["clase"] in ALTO} for d in van]}


def _ids() -> list[str]:
    from . import formatos
    return [f["id"] for f in formatos._todos()]


def _dice(d: dict) -> str:
    if d["clase"] == "otro":
        return f"Nombra otro proyecto: {d['dice']}"
    if d["clase"] == "rotulo" or not d["de"] or len(d["de"]) > 60:
        return d["dice"] if not d.get("en") or d["en"] == d["dice"] else f"«{d['en']}»"
    return f"{d['de'].strip(' :')}: {d['dice']}"


def bien(ruta, cual, siempre: bool = False) -> None:
    """«Esta bien asi»: en este documento, o en todos los de su formato."""
    with CERROJO:
        todos = _todos()
        uno = todos.get(str(ruta))
        hay = {d["id"] for d in (mira(ruta) or {}).get("datos", [])}
        if uno is None or str(cual) not in hay:
            raise Fallo("Ese dato ya no está marcado.", "COTEJA_CUAL", 404)
        if siempre:
            from . import formatos
            formatos.fija(uno.get("formato"), str(cual))
        else:
            uno["bien"] = [*uno.get("bien", []), str(cual)][-200:]
            _guarda(todos)


# ───── Para Claude ─────

def nota(ruta) -> str:
    """Lo que se le dice tras cambiar un documento hecho sobre otro: lo que aun arrastra."""
    v = mira(ruta)
    if v is None or v["sin_tocar"]:
        return ""
    if not v["datos"]:
        return f"\nComparado con «{v['con']}», del que salió: no veo que le quede ningún dato suyo." + (f" Faltan {v['faltan']} por confirmar: dilo." if v["faltan"] else "")
    lineas = [f"- {d['dice']}" + (f" ({d['donde']})" if d["donde"] else "") for d in v["datos"]]
    return (f"\nOJO, comparado con «{v['con']}», del que salió, SIGUEN IGUAL:\n" + "\n".join(lineas) + (f"\n- y {v['mas']} más" if v["mas"] else "")
            + "\nCambia ahora los que no sean de este documento, sin inventar: si no sabes el valor, «[Por confirmar]» y pregúntalo. Los que sí valgan (un precio que se repite) déjalos. "
            "La persona los ve marcados en la tarjeta: al acabar, dile en una frase cuáles has dejado y por qué.")


def _lee(ruta) -> tuple[Path, list[dict]]:
    real = archivos._dentro(Path(str(ruta or "").strip().strip('"')))
    if not real.is_file():
        raise Fallo("Ese archivo no existe. Búscalo antes con buscar_archivos.", "COTEJA_NADA", 404)
    archivos.baja(real)
    return real, trozos(real, real.suffix)


def _la_de_antes(real: Path) -> Path | None:
    """La revision anterior que haya al lado, o el mismo sin revision."""
    from .edita import _revision
    raiz, suya = _revision(real.stem)
    if not suya:
        return None
    otras = [p for p in real.parent.glob("*" + real.suffix) if p != real and not p.name.startswith("~") and (p.stem == raiz or _revision(p.stem)[0] == raiz and p.stem < real.stem)]
    return max(otras, key=lambda p: (_revision(p.stem)[1] != "", p.stem), default=None)


def compara(nuevo, anterior="", al_tocar=None) -> str:
    """Dos documentos, a peticion: lo que cambia, lo que se ha puesto, lo que se ha quitado y los datos que siguen igual."""
    if any(str(r or "").strip().strip('"').lower().endswith(".dwg") for r in (nuevo, anterior)):
        return coteja_plano.compara(nuevo, anterior, al_tocar)
    real, ahora = _lee(nuevo)
    if str(anterior or "").strip():
        otro, antes = _lee(anterior)
    elif (vieja := _la_de_antes(real)) is not None:
        otro, antes = _lee(vieja)
    elif dicho := nota(real):
        return dicho.strip()
    else:
        raise Fallo("Di con cuál lo comparo, en `anterior`: no tiene una revisión de antes al lado, ni lo hice sobre un formato.", "COTEJA_CON", 400)
    if otro == real:
        raise Fallo("Es el mismo archivo.", "COTEJA_CON", 400)
    for ruta in (otro, real):
        if al_tocar:
            al_tocar(ruta, "leído")
    uno = {"datos": [[d["clase"], d["vale"]] for d in datos(antes)], "suyo": _suyo(), "nombra": [o["vale"] for o in _otros(antes, {}, _llano(antes))]}
    iguales = _iguales(uno, ahora)
    a, b = [t["fila"] for t in antes if t["fila"]], [t["fila"] for t in ahora if t["fila"]]
    cambia, pone, quita = [], [], []
    for que, i, j, k, m in SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if que == "equal":
            continue
        pares = min(j - i, m - k)
        for n in range(pares):
            cerca = SequenceMatcher(None, a[i + n], b[k + n]).ratio() > 0.35
            if cerca:
                cambia.append(f"«{_corto(a[i + n])}» → «{_corto(b[k + n])}»")
            else:
                quita.append(f"«{_corto(a[i + n])}»")
                pone.append(f"«{_corto(b[k + n])}»")
        quita += [f"«{_corto(x)}»" for x in a[i + pares:j]]
        pone += [f"«{_corto(x)}»" for x in b[k + pares:m]]
    sale = [f"«{real.name}» frente a «{otro.name}»."]
    if not (cambia or pone or quita):
        return sale[0] + " Dicen lo mismo, palabra por palabra. El aspecto no se compara."
    for titulo, lista in (("Cambia", cambia), ("Nuevo", pone), ("Ya no está", quita)):
        if lista:
            sale.append(f"{titulo} ({len(lista)}):\n" + "\n".join("- " + x for x in lista[:50]) + (f"\n- y {len(lista) - 50} más" if len(lista) > 50 else ""))
    if iguales:
        van = [*(d for d in iguales if d["clase"] in ALTO), *(d for d in iguales if d["clase"] not in ALTO)][:MARCA]
        sale.append("Datos que siguen igual, por si eran del anterior:\n" + "\n".join(f"- {_dice(d)}" + (f" ({d['donde']})" if d["donde"] else "") for d in van)
                    + (f"\n- y {len(iguales) - len(van)} más" if len(iguales) > len(van) else ""))
    return "\n\n".join(sale)


def _corto(texto: str, largo: int = 160) -> str:
    texto = " ".join(texto.split())
    return texto if len(texto) <= largo else texto[:largo - 1] + "…"
