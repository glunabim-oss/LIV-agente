"""Los contactos para la ventana, cada uno con lo que ya se sabe de el en otros sitios de este PC.

`contactos` guarda a la persona; aqui se le juntan sus proyectos, sus citas, las reuniones en que estuvo, lo que quedo
en hacer en ellas y sus ultimos correos vistos. No toca la red ni pasa por Claude. Una cita o una reunion es suya si dice
su nombre entero: con solo el de pila se mezclaria a dos personas.
"""
from __future__ import annotations

import datetime as dt
import time

from . import acuerdos, agenda, aprueba_acta, contactos, proyectos, reunion, reuniones_vista, tareas

DIAS = 90                       # citas que se miran hacia delante
DE_CADA = 12


def _nombra(suyas: list[str], dichas: list[str]) -> bool:
    """Su nombre entero, seguido. De un contacto con un solo nombre no se busca nada."""
    n = len(suyas)
    return n > 1 and any(dichas[i:i + n] == suyas for i in range(len(dichas) - n + 1))


def _citas(ahora: dt.datetime) -> list[tuple[list[str], dict]]:
    salen, vistas = [], set()
    for inicio, _fin, c in agenda._entre(agenda._todo()["citas"], ahora, ahora + dt.timedelta(days=DIAS)):
        if c["id"] not in vistas:                             # la que se repite, una vez
            vistas.add(c["id"])
            dia = inicio.date().isoformat()
            salen.append((contactos._palabras(" ".join((c["titulo"], c["lugar"], c["notas"]))),
                          {"n": c["id"], "titulo": c["titulo"], "dia": dia, "cuando": tareas._corto(dia, ahora.date()), "hora": f"{inicio:%H:%M}" if c["hora"] else ""}))
    return salen


def _reunidas(hoy: dt.date) -> list[tuple[list[list[str]], list[tuple[list[str], dict]], dict]]:
    salen = []
    for r in sorted(reunion.lee()["reuniones"], key=lambda r: (r["cuando"], r["id"]), reverse=True):
        acta = r["acta"] or {}
        fila = {**reuniones_vista.fila(r, hoy), "momento": r["cuando"]}
        como = [acuerdos.vista(p, hoy) for p in aprueba_acta.sus_puntos(r)[1]["puntos"] if p["clase"] == "pendiente"] if acta else []
        quedo = [(contactos._palabras(p["quien"]), {"que": p["que"], "dia": p["cuando"], "plazo": tareas._corto(p["cuando"], hoy) if p["cuando"] else "",
                                                   "en": r["titulo"], "reunion": r["id"], "revisar": v["estado"] == "revisar", "hecha": v["como"] == "hecha"})
                 for p, v in zip(acta.get("pendientes") or [], como)]
        salen.append(([contactos._palabras(r["titulo"])] + [contactos._palabras(a) for a in acta.get("asistentes") or []] + [q for q, _ in quedo], quedo, fila))
    return salen


def viste(base: dict, ahora: dt.datetime | None = None) -> dict:
    ahora = ahora or dt.datetime.now()
    hoy, citas, reunidas = ahora.date(), _citas(ahora), _reunidas(ahora.date())
    guardados = {c["id"]: c for c in contactos._todo()["contactos"]}
    obras = sorted(proyectos._todo()["proyectos"], key=proyectos._orden)
    salen = []
    for c in base["contactos"]:
        suyas = contactos._palabras(c["nombre"])
        de_su_empresa = contactos._palabras(c["empresa"])
        mias = [r for r in reunidas if any(_nombra(suyas, d) for d in r[0])]
        apuntes = sorted((guardados.get(c["n"]) or {}).get("apuntes") or [], key=lambda a: (a["cuando"], a["id"]), reverse=True)
        salen.append({**c, "favorito": bool((guardados.get(c["n"]) or {}).get("favorito")),
                      "proyectos": [{"n": p["id"], "nombre": p["nombre"], "codigo": p["codigo"], "estado": proyectos.ESTADOS[p["estado"]], "suyo": c["n"] in p["gente"]}
                                    for p in obras if c["n"] in p["gente"] or de_su_empresa and contactos._palabras(p["cliente"]) == de_su_empresa][:DE_CADA],
                      "citas": [d for dichas, d in citas if _nombra(suyas, dichas)][:DE_CADA],
                      "reuniones": [f for _, _, f in mias][:DE_CADA],
                      "quedo": [q for _, quedo, _ in mias for quien, q in quedo if _nombra(suyas, quien) and not q["hecha"] and (not q["dia"] or q["dia"] >= hoy.isoformat())][:DE_CADA],
                      "apuntes": [{"k": a["id"], "texto": a["texto"], "momento": a["cuando"], "cuando": proyectos._cuando_nota(a["cuando"], hoy)} for a in apuntes]})
    return {**base, "contactos": salen, "ahora": time.time()}


def panel() -> dict:
    return viste(contactos.panel())


def desde_ventana(dato: dict) -> dict:
    return viste(contactos.desde_ventana(dato))
