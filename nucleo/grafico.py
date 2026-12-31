"""Un grafico de verdad, de los que Excel y Word dejan cambiar: columnas, barras, lineas, circular, areas o puntos."""
from __future__ import annotations

from .cirugia import x
from .errores import Fallo

C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
TIPO = "application/vnd.openxmlformats-officedocument.drawingml.chart+xml"
CLASES = ("columnas", "columnas_apiladas", "barras", "barras_apiladas", "lineas", "circular", "anillo", "areas", "puntos")
COLORES = ("2F5597", "ED7D31", "70AD47", "FFC000", "5B9BD5", "7030A0", "A5A5A5", "C00000")


def dicho(c: dict) -> str:
    clase = str(c.get("clase") or "columnas").replace("_", " ")
    return "gráfico circular" if clase == "circular" else f"gráfico de {clase}"


def _tinta(c: str) -> str:
    return f'<a:solidFill><a:srgbClr val="{c}"/></a:solidFill>'


def _letra(mide: int, negrita: bool = False, color: str = "404040") -> str:
    return f'<a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="{mide}" b="{int(negrita)}">{_tinta(color)}</a:defRPr></a:pPr>'


def _titulo(dicho: str, mide: int) -> str:
    return (f'<c:title><c:tx><c:rich>{_letra(mide, True)}<a:r><a:rPr lang="es-ES" sz="{mide}" b="1">{_tinta("404040")}</a:rPr><a:t>{x(dicho)}</a:t></a:r></a:p></c:rich></c:tx>'
            '<c:overlay val="0"/></c:title>')


def _datos(etiqueta: str, valores: list, donde: str, texto: bool) -> str:
    """Los valores, con la celda de la que salen (para que cambien solos) y una copia para verlos sin abrir el libro."""
    clase = "str" if texto else "num"
    puntos = "".join(f'<c:pt idx="{i}"><c:v>{x(v if texto else repr(float(v)))}</c:v></c:pt>' for i, v in enumerate(valores) if v not in (None, ""))
    cache = f'<c:{clase}Cache>' + ("" if texto else "<c:formatCode>General</c:formatCode>") + f'<c:ptCount val="{len(valores)}"/>{puntos}</c:{clase}Cache>'
    dentro = f"<c:{clase}Ref><c:f>{x(donde)}</c:f>{cache}</c:{clase}Ref>" if donde else f"<c:{clase}Lit>" + cache.split(">", 1)[1].rsplit("<", 1)[0] + f"</c:{clase}Lit>"
    return f"<c:{etiqueta}>{dentro}</c:{etiqueta}>"


def xml(clase: str, titulo: str, categorias: tuple[list, str], series: list[dict], ejes: tuple[str, str] = ("", ""), etiquetas: bool = False, colores=(), libro: str = "") -> bytes:
    """`categorias`: (textos, de donde). Cada serie: {nombre, de (su celda), valores, donde}."""
    if clase not in CLASES:
        raise Fallo(f"`clase` es una de estas: {', '.join(CLASES)}.", "GRAFICO_CLASE", 400)
    if not series or not any(isinstance(v, (int, float)) for s in series for v in s["valores"]):
        raise Fallo("Ahí no hay números que dibujar.", "GRAFICO_NADA", 404)
    redondo, tinta = clase in ("circular", "anillo"), [*colores, *COLORES]
    if redondo:
        series = series[:1]
    trozos = []
    for i, s in enumerate(series):
        c = tinta[i % len(tinta)]
        nombre = (f'<c:tx><c:strRef><c:f>{x(s["de"])}</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>{x(s["nombre"])}</c:v></c:pt></c:strCache></c:strRef></c:tx>' if s.get("de")
                  else f'<c:tx><c:v>{x(s["nombre"])}</c:v></c:tx>' if s.get("nombre") else "")
        if redondo:
            pinta = "".join(f'<c:dPt><c:idx val="{k}"/><c:bubble3D val="0"/><c:spPr>{_tinta(tinta[k % len(tinta)])}<a:ln w="12700">{_tinta("FFFFFF")}</a:ln></c:spPr></c:dPt>' for k in range(len(s["valores"])))
        elif clase == "lineas":
            pinta = f'<c:spPr><a:ln w="28575" cap="rnd">{_tinta(c)}<a:round/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="5"/><c:spPr>{_tinta(c)}</c:spPr></c:marker>'
        elif clase == "puntos":
            pinta = f'<c:spPr><a:ln w="19050"><a:noFill/></a:ln></c:spPr><c:marker><c:symbol val="circle"/><c:size val="6"/><c:spPr>{_tinta(c)}</c:spPr></c:marker>'
        else:
            pinta = f"<c:spPr>{_tinta(c)}</c:spPr>" + ('<c:invertIfNegative val="0"/>' if clase.startswith(("columnas", "barras")) else "")
        dice = ('<c:dLbls>' + ('<c:numFmt formatCode="0%" sourceLinked="0"/>' if redondo else "") + '<c:spPr><a:noFill/><a:ln><a:noFill/></a:ln></c:spPr>'
                f'<c:txPr>{_letra(1000 if redondo else 900, redondo, "FFFFFF" if redondo else "404040")}<a:endParaRPr lang="es-ES"/></a:p></c:txPr><c:showLegendKey val="0"/><c:showVal val="{int(not redondo)}"/><c:showCatName val="0"/>'
                f'<c:showSerName val="0"/><c:showPercent val="{int(redondo)}"/><c:showBubbleSize val="0"/></c:dLbls>') if etiquetas or redondo else ""
        if clase == "puntos":
            valen = _datos("xVal", categorias[0], categorias[1], not all(isinstance(v, (int, float)) for v in categorias[0])) + _datos("yVal", s["valores"], s["donde"], False) + '<c:smooth val="0"/>'
        else:
            valen = (_datos("cat", [str(v) if v is not None else "" for v in categorias[0]], categorias[1], True) if categorias[0] else "") + _datos("val", s["valores"], s["donde"], False)
            valen += '<c:smooth val="0"/>' if clase == "lineas" else ""
        trozos.append(f'<c:ser><c:idx val="{i}"/><c:order val="{i}"/>{nombre}{pinta}{dice}{valen}</c:ser>')
    juntas, varia, ids = "".join(trozos), f'<c:varyColors val="{int(redondo)}"/>', '<c:axId val="111111111"/><c:axId val="222222222"/>'
    if redondo:
        cuerpo = f'<c:doughnutChart>{varia}{juntas}<c:firstSliceAng val="0"/><c:holeSize val="55"/></c:doughnutChart>' if clase == "anillo" else f'<c:pieChart>{varia}{juntas}<c:firstSliceAng val="0"/></c:pieChart>'
    elif clase.startswith(("columnas", "barras")):
        junto = clase.endswith("apiladas")
        cuerpo = (f'<c:barChart><c:barDir val="{"col" if clase.startswith("columnas") else "bar"}"/><c:grouping val="{"stacked" if junto else "clustered"}"/>{varia}{juntas}<c:gapWidth val="80"/>'
                  + ('<c:overlap val="100"/>' if junto else "") + ids + "</c:barChart>")
    elif clase == "lineas":
        cuerpo = f'<c:lineChart><c:grouping val="standard"/>{varia}{juntas}<c:marker val="1"/>{ids}</c:lineChart>'
    elif clase == "areas":
        cuerpo = f'<c:areaChart><c:grouping val="standard"/>{varia}{juntas}{ids}</c:areaChart>'
    else:
        cuerpo = f'<c:scatterChart><c:scatterStyle val="lineMarker"/>{varia}{juntas}{ids}</c:scatterChart>'
    if not redondo:
        tumbado = clase.startswith("barras")
        linea = f'<c:spPr><a:ln w="9525">{_tinta("BFBFBF")}</a:ln></c:spPr><c:txPr>{_letra(900)}<a:endParaRPr lang="es-ES"/></a:p></c:txPr>'
        rejilla = f'<c:majorGridlines><c:spPr><a:ln w="6350">{_tinta("E3E3E3")}</a:ln></c:spPr></c:majorGridlines>'
        uno = "valAx" if clase == "puntos" else "catAx"
        cuerpo += (f'<c:{uno}><c:axId val="111111111"/><c:scaling><c:orientation val="{"maxMin" if tumbado else "minMax"}"/></c:scaling><c:delete val="0"/><c:axPos val="{"l" if tumbado else "b"}"/>'
                   + (_titulo(ejes[0], 1000) if ejes[0] else "") + '<c:numFmt formatCode="General" sourceLinked="1"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/>'
                   + linea + '<c:crossAx val="222222222"/><c:crosses val="autoZero"/>' + ("" if clase == "puntos" else '<c:auto val="1"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/><c:noMultiLvlLbl val="0"/>') + f"</c:{uno}>"
                   + f'<c:valAx><c:axId val="222222222"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="{"b" if tumbado else "l"}"/>{rejilla}'
                   + (_titulo(ejes[1], 1000) if ejes[1] else "") + '<c:numFmt formatCode="General" sourceLinked="1"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/>'
                   + linea + f'<c:crossAx val="111111111"/><c:crosses val="{"max" if tumbado else "autoZero"}"/>' + ('<c:crossBetween val="midCat"/>' if clase == "puntos" else '<c:crossBetween val="between"/>') + "</c:valAx>")
    leyenda = f'<c:legend><c:legendPos val="b"/><c:overlay val="0"/><c:txPr>{_letra(900)}<a:endParaRPr lang="es-ES"/></a:p></c:txPr></c:legend>' if redondo or len(series) > 1 else ""
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            f'<c:chartSpace xmlns:c="{C}" xmlns:a="{A}" xmlns:r="{R}"><c:roundedCorners val="0"/><c:chart>' + (_titulo(titulo, 1400) if titulo else "")
            + f'<c:autoTitleDeleted val="{int(not titulo)}"/><c:plotArea><c:layout/>{cuerpo}</c:plotArea>{leyenda}<c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/></c:chart>'
            f'<c:spPr>{_tinta("FFFFFF")}<a:ln><a:noFill/></a:ln></c:spPr>' + (f'<c:externalData r:id="{libro}"><c:autoUpdate val="0"/></c:externalData>' if libro else "") + "</c:chartSpace>").encode()
