"""Las reglas de una boleta de honorarios en Chile: tasas, importes, RUT, periodos y plazos.

Todo son cuentas: ni disco, ni red, ni modelo. Los importes son pesos enteros y las tasas, centesimos de punto (15,25 % es 1525):
aqui no entra un decimal. De un año sin tasa publicada no se calcula nada: se dice que falta.
No tiene que ver con el IVA ni con las boletas de ventas.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

from .errores import Fallo

RECEPTOR, EMISOR = "receptor", "emisor"           # quien entrega el impuesto al SII: quien paga la boleta, o la persona que la emite
QUIEN = {RECEPTOR: "Retiene quien te paga", EMISOR: "Lo pagas tú en el F29"}
CODIGO_PPM = "152"                                # el del F29 donde van los pagos provisionales de honorarios

# Cada version de las reglas dice de donde salio y cuando se miro. Si el SII cambia algo se añade otra: lo ya calculado dice con cual.
VERSION = "2026-12-31"
FUENTES = {
    "tasas": "https://www.sii.cl/destacados/boletas_honorarios/aumento_gradual.html",
    "periodo": "https://www.sii.cl/documentos/resoluciones/2003/reso62.doc",
    "plazos": "https://www.sii.cl/preguntas_frecuentes/impuestos_mensuales/001_130_1060.htm",
}
# Ley 21.133. La misma tasa vale para la retencion y para el pago provisional.
TASAS = {2020: 1075, 2021: 1150, 2022: 1225, 2023: 1300, 2024: 1375, 2025: 1450, 2026: 1525, 2027: 1600, 2028: 1700}
REDONDEO = "al peso más cercano; el SII no publica cómo redondea, y si su cifra es otra manda la suya"
HOLGURA = 1                                       # pesos de diferencia que explica el redondeo
TOPE = 10_000_000_000                             # pesos: mas que esto es un dedo de mas
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")


def hoy() -> dt.date:
    return dt.date.today()


# ───── Lo que se escribe ─────

def pesos(dicho, que: str = "monto") -> int:
    """«$ 1.250.000», «1250000» o 1250000. Con decimales, o si no se entiende, no se adivina."""
    if isinstance(dicho, bool) or isinstance(dicho, float) and not dicho.is_integer():
        raise Fallo(f"El {que} va en pesos enteros.", "BOLETA_MONTO", 400)
    if isinstance(dicho, (int, float)):
        n = int(dicho)
    else:
        limpio = re.sub(r"[\s$\u00a0]|CLP", "", str(dicho or ""), flags=re.I)
        limpio = re.sub(r"[.,]00?$", "", limpio) if re.fullmatch(r"-?\d{1,3}([.,]\d{3})*[.,]00?|-?\d+[.,]00?", limpio) else limpio
        if not re.fullmatch(r"-?(\d+|\d{1,3}(\.\d{3})+|\d{1,3}(,\d{3})+)", limpio):
            raise Fallo(f"No entiendo el {que} «{str(dicho)[:30]}». Escríbelo en pesos enteros, como 1.250.000.", "BOLETA_MONTO", 400)
        n = int(re.sub(r"[.,]", "", limpio))
    if not 0 <= n <= TOPE:
        raise Fallo(f"El {que} no puede ser {en_pesos(n)}.", "BOLETA_MONTO", 400)
    return n


def en_pesos(n: int) -> str:
    return ("-" if n < 0 else "") + "$" + f"{abs(n):,}".replace(",", ".")


def en_tasa(t: int) -> str:
    entero, resto = divmod(t, 100)
    return f"{entero}" + (f",{resto:02d}".rstrip("0") if resto else "") + " %"


def _verificador(cuerpo: int) -> str:
    suma, por = 0, 2
    for cifra in reversed(str(cuerpo)):
        suma, por = suma + int(cifra) * por, 2 if por == 7 else por + 1
    return {11: "0", 10: "K"}.get(11 - suma % 11, str(11 - suma % 11))


def rut(dicho, que: str = "RUT") -> str:
    """Como «12345678-5», con su digito comprobado."""
    limpio = re.sub(r"[.\s]", "", str(dicho or "")).upper().replace("‐", "-").replace("–", "-")
    m = re.fullmatch(r"0*(\d{1,8})-?([\dK])", limpio)
    if not m or not int(m[1]):
        raise Fallo(f"El {que} se escribe como 12.345.678-5.", "BOLETA_RUT", 400)
    if _verificador(int(m[1])) != m[2]:
        raise Fallo(f"El {que} {m[1]}-{m[2]} no existe: su último dígito no cuadra. Míralo otra vez.", "BOLETA_RUT", 400)
    return f"{int(m[1])}-{m[2]}"


def en_rut(r: str) -> str:
    cuerpo, _, dv = r.partition("-")
    return f"{int(cuerpo):,}".replace(",", ".") + "-" + dv if cuerpo.isdigit() else r


def fecha(dicha, que: str = "fecha") -> str:
    """AAAA-MM-DD, o DD/MM/AAAA como la escribe el SII."""
    if isinstance(dicha, dt.date):
        return dt.date(dicha.year, dicha.month, dicha.day).isoformat()
    crudo = str(dicha or "").strip()[:10]
    for forma in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            d = dt.datetime.strptime(crudo, forma).date()
        except ValueError:
            continue
        if 2003 <= d.year <= 2100:                # la boleta electronica no existia antes
            return d.isoformat()
    raise Fallo(f"No entiendo la {que} «{crudo or 'vacía'}». Escríbela como 31/12/2026.", "BOLETA_FECHA", 400)


# ───── Tasas e importes ─────

def tasa(dia: str) -> int:
    """La del año de la boleta, en centesimos de punto."""
    anio = int(dia[:4])
    if anio not in TASAS:
        raise Fallo(f"No tengo publicada la tasa de honorarios de {anio}. No la supongo: hay que mirarla en el SII.", "BOLETA_SIN_TASA", 409)
    return TASAS[anio]


def impuesto(bruto: int, t: int) -> int:
    """Al peso mas cercano; medio peso, hacia arriba."""
    return (bruto * t + 5000) // 10000


@dataclass(frozen=True)
class Importes:
    bruto: int
    tasa: int
    ret_receptor: int                             # lo que se queda quien paga, para entregarlo al SII
    ppm: int                                      # lo que paga la persona en su F29
    liquido: int                                  # bruto menos la retencion del receptor: lo que tiene que entrar en la cuenta


def importes(bruto: int, modalidad: str, dia: str) -> Importes:
    if modalidad not in QUIEN:
        raise Fallo("Falta decir quién paga el impuesto: si te lo retiene quien te paga, o si lo pagas tú en el F29. No lo supongo.", "BOLETA_QUIEN", 400)
    if not bruto:
        raise Fallo("El monto bruto no puede ser cero.", "BOLETA_MONTO", 400)
    t = tasa(dia)
    n = impuesto(bruto, t)
    return Importes(bruto, t, n, 0, bruto - n) if modalidad == RECEPTOR else Importes(bruto, t, 0, n, bruto)


def bruto_para(liquido: int, dia: str) -> int:
    """El bruto con el que, si retiene quien paga, quedan esos pesos. Hay liquidos que ninguno da exacto: entonces, el que se queda mas cerca por arriba."""
    t = tasa(dia)
    n = max(1, liquido * 10000 // (10000 - t) - 2)
    while n - impuesto(n, t) < liquido:
        n += 1
    return n


def difiere(bruto: int, dicho: int, dia: str) -> int:
    """Pesos entre lo que dice el SII y la cuenta de aqui. Cero si lo explica el redondeo."""
    resto = dicho - impuesto(bruto, tasa(dia))
    return 0 if abs(resto) <= HOLGURA else resto


# ───── Periodos y plazos ─────

def periodo(dia: str) -> str:
    """El mes de la FECHA DE LA BOLETA (Res. Ex. 62 de 2003): ni el del dia en que se genero, ni el del cobro que se apunte."""
    return dia[:7]


def valida_periodo(dicho) -> str:
    p = str(dicho or "").strip()
    if not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", p):
        raise Fallo("El mes se escribe como 2026-12.", "BOLETA_PERIODO", 400)
    return p


def en_mes(p: str) -> str:
    return f"{MESES[int(p[5:7]) - 1]} de {p[:4]}"


def siguiente(p: str) -> str:
    anio, mes = int(p[:4]), int(p[5:7])
    return f"{anio + 1}-01" if mes == 12 else f"{anio}-{mes + 1:02d}"


def plazo(p: str, hay_pago: bool) -> dict:
    """Hasta cuando se presenta el F29 de ese mes por internet. El sabado y el domingo se saben; los feriados, no: se dice."""
    s = siguiente(p)
    dia = dt.date(int(s[:4]), int(s[5:7]), 20 if hay_pago else 28)
    dicho = dia
    while hay_pago and dia.weekday() >= 5:
        dia += dt.timedelta(days=1)
    return {"dia": dia.isoformat(), "movido": dia != dicho,
            "nota": "Si ese día es feriado, pasa al siguiente hábil: confírmalo en el SII." if hay_pago else "Sin pago, declarando por internet."}


def anulable(dia: str, hoy: dt.date) -> str:
    """Que pasa si se anula hoy: «sola», «confirma» el receptor, o «tramite»."""
    s = siguiente(periodo(dia))
    if hoy <= dt.date(int(s[:4]), int(s[5:7]), 10):
        return "sola"
    return "confirma" if hoy <= dt.date(int(dia[:4]) + 1, 3, 1) else "tramite"
