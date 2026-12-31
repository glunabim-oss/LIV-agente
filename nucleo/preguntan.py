"""Reconocer, con palabras y sin Claude, un correo que pregunta como va un trabajo o cuando se entrega.

Se mira frase por frase: la que pregunta, y el dia que pide. Se equivoca a veces, y por eso solo senala y ensena lo que consta: no
apunta ni contesta nada. Lo que dice el correo es de fuera: son datos.
"""
from __future__ import annotations

import datetime as dt
import re

from . import agenda

FRASE = 430                                      # letras de lo que preguntan que se ensenan
_COSA = re.compile(r"\b(proyectos?|planos?|laminas?|memorias?|antecedentes|informes?|modelos?|calculos?|especialidad(es)?|documentos?|documentacion|entregables?|expedientes?|"
                   r"ingenierias?|disenos?|cotizacion(es)?|presupuestos?|propuestas?|encargos?|trabajos?|entregas?)\b")
_COMO_VA = re.compile(r"\bestado (de|del) (avance|desarrollo)\b|\bestado (actual )?(de|del|de la|de los|de las) (\w+ )?(proyecto|plano|encargo|trabajo|entrega|antecedente|memoria|informe|modelo|"
                      r"cotizacion|presupuesto)|\bfecha (\w+ )?(de|para) (la |el )?(entrega|envio|termino)\b|\b(novedades|noticias|avances?) (de|del|con|sobre|respecto|en)\b")
_PREGUNTA = re.compile(r"\?|\b(consult\w*|sab(er|es|en)|confirm\w*|indic(ar|a|as|arnos|arme|ame|anos)|inform(ar|arnos|arme|enos|enme)|podri\w*|puedes?|pueden|necesit\w*|quisier\w*|agradec\w*|"
                       r"cont(ar|arnos|arme)|hay|tienen|tienes)\b")
_YA = re.compile(        # estas preguntan ya de por si
    r"\bcuando\b.{0,60}\b(entreg\w+|envia\w*|manda\w*|tendr\w+|tienen|estar\w*|recib\w+|termina\w*|dispon\w+|cont(ar|amos|ariamos))\b|"
    r"\bpara cuando\b|\b(podemos|podremos|podriamos|puedo|podria) contar con\b|"
    r"\b(seguimos|sigo|estamos|estoy|quedamos|continuamos) (aun |todavia )?(a la espera|esperando|pendientes?) (de |del )?|"
    r"\b(aun|todavia) no\b.{0,40}\b(recib\w+|llega\w*|tenemos|contamos|envia\w*|entrega\w*)\b|\bno (hemos|he) recibido\b|"
    r"\bcomo (va|van|vamos|sigue|siguen|estamos|avanza|avanzan)\b|\ben que (estado|etapa|fase|pie|va|van)\b")
_LO_TRAE = re.compile(r"\b(adjunt\w+|(te|les?|os) (envio|enviamos|mando|mandamos|comparto|compartimos|entrego|entregamos)|hago llegar|hacemos llegar|remito|remitimos)\b")
_OTRA_COSA = re.compile(r"\b(tracking|courier|repartidor|paquete|numero de (guia|seguimiento)|seguimiento de (tu|su) (pedido|compra|envio)|tu (pedido|compra)|su (compra|pedido n)|"
                        r"estado de (cuenta|pago)|suscripcion|reserva)\b")
_MESES = tuple(agenda._plano(m) for m in agenda.MESES)
_DIA_MES = re.compile(r"\b(\d{1,2})(?:º|°|ro)? de (" + "|".join(_MESES) + r"|setiembre)(?: (?:de |del )?(\d{4}))?\b")
_CIFRAS = re.compile(r"(?<![\d/.,-])(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}|\d{2}))?(?![\d/-])")
_ANTES_DE_CIFRAS = re.compile(r"\b(el|dia|al|para|hasta|del|" + "|".join(agenda._SEMANA) + r") $")
_SEMANA = re.compile(r"\b(pasado )?(" + "|".join(agenda._SEMANA) + r")( pasado)?(?: (\d{1,2})\b(?! ?(?:de (?:" + "|".join(_MESES) + r")|[/:.]|hrs?|horas)))?")
_PARA = re.compile(r"\b(necesit\w*|tendr\w+|entreg\w*|contar|requer\w*|recib\w*|plazo|enviar\w*|mandar\w*|antes del?|para el|a mas tardar)\b")
_ERA = re.compile(r"\b(entreg\w*|programad\w*|comprometi\w*|acordad\w*|acordamos|pactad\w*|fecha|plazo|prevista?)\b")


def _con_anio(dia: int, mes: int, anio, cerca: dt.date) -> dt.date | None:
    try:
        if anio:
            return dt.date(int(anio) + (2000 if int(anio) < 100 else 0), mes, dia)
        return min((dt.date(a, mes, dia) for a in (cerca.year - 1, cerca.year, cerca.year + 1) if (mes, dia) != (2, 29) or a % 4 == 0), key=lambda d: abs((d - cerca).days), default=None)
    except ValueError:
        return None


def fechas(texto: str, cerca: dt.date) -> list[dt.date]:
    """Los dias que nombra un texto, en orden, contados desde el dia en que se escribio."""
    llano, out, tomado = agenda._plano(texto), [], []

    def pon(m, d: dt.date | None) -> None:
        if d is not None and not any(a < m.end() and m.start() < b for a, b in tomado):
            tomado.append((m.start(), m.end()))
            out.append((m.start(), d))
    for m in _DIA_MES.finditer(llano):
        pon(m, _con_anio(int(m[1]), 9 if m[2] == "setiembre" else _MESES.index(m[2]) + 1, m[3], cerca))
    for m in _CIFRAS.finditer(llano):             # «1/2» puede ser una medida: sin anio, solo detras de «el», «para»…
        if m[3] or _ANTES_DE_CIFRAS.search(llano[:m.start()]):
            pon(m, _con_anio(int(m[1]), int(m[2]), m[3], cerca))
    for m in _SEMANA.finditer(llano):
        if re.match(r",? (dia )?\d{1,2}(º|°|ro)? de |,? \d{1,2}[/-]\d", llano[m.end():]):
            continue                              # «martes 5 de enero»: ya esta dicho entero
        va = (agenda._SEMANA.index(m[2]) - cerca.weekday() - 1) % 7 + 1
        d = cerca + dt.timedelta(days=va - 7 if m[1] or m[3] else va)
        if m[4]:                                  # «el martes 5»: el primer 5 que viene
            d = next((x for k in range(1, 63) if (x := cerca + dt.timedelta(days=k)).day == int(m[4])), None)
        pon(m, d)
    for m in re.finditer(r"\b(para|hasta) (hoy|manana|pasado manana)\b", llano):
        pon(m, cerca + dt.timedelta(days=("hoy", "manana", "pasado manana").index(m[2])))
    return [d for _, d in sorted(out)]


def _frases(texto: str) -> list[str]:
    trozos = re.split(r"\n\s*\n", texto.replace("\r", ""))
    return [f for t in trozos for x in re.split(r"(?<=[.?!])\s+(?=[A-ZÁÉÍÓÚÑ¿¡\d])", " ".join(t.split())) if (f := x.strip())]


def pregunta(asunto: str, cuerpo: str, llego: dt.date) -> dict | None:
    """{frase, dia, era}: lo que preguntan, el dia para el que lo quieren y el que dicen que estaba acordado. None si no preguntan por eso."""
    todo = agenda._plano(asunto) + "\n" + agenda._plano(cuerpo)
    if _OTRA_COSA.search(todo) or not _COSA.search(todo):
        return None
    son = _frases(cuerpo)
    llanas = [agenda._plano(f) for f in son]
    van = [i for i, f in enumerate(llanas) if _YA.search(f) or _COMO_VA.search(f) and _PREGUNTA.search(f) and not (_LO_TRAE.search(f) and "?" not in f)]
    if not van:
        return None
    dias = {i: fechas(f, llego) for i, f in enumerate(son)}
    piden = [d for i in van for d in dias[i] if d >= llego]
    con = [i for i in van if any(d >= llego for d in dias[i])]
    if not piden:                                 # la fecha puede ir en la frase de al lado
        con = [i for i in range(len(son)) if any(abs(i - v) == 1 for v in van) and (_COSA.search(llanas[i]) or _PARA.search(llanas[i])) and any(d >= llego for d in dias[i])][:1]
        piden = [d for i in con for d in dias[i] if d >= llego]
    era = [d for i, f in enumerate(llanas) if _ERA.search(f) for d in dias[i] if d < llego and (llego - d).days < 370]
    ensena = " ".join(son[i] for i in sorted({van[0], *con[:1]}))
    return {"frase": ensena[:FRASE - 1].rstrip() + "…" if len(ensena) > FRASE else ensena, "dia": piden[0].isoformat() if piden else "", "era": era[-1].isoformat() if era else ""}


def habiles(hasta: dt.date, hoy: dt.date) -> int:
    """De lunes a viernes, desde manana y contando ese dia. Los feriados no se descuentan: LIV no los sabe."""
    return sum((hoy + dt.timedelta(days=k)).weekday() < 5 for k in range(1, (hasta - hoy).days + 1))
