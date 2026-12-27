"""OpenBIM de principio a fin, como lo usa una persona: instalarlo desde el panel y pedirle cosas a dos modelos.

Lo lanza el CI en el Windows limpio, con el Python que se trae LIV. Baja los paquetes de verdad (unos 80 MB), asi
que no entra en las pruebas normales. Las medidas de los modelos se conocen de antemano: cada numero se comprueba.
"""
import json
import shutil
import site
import sys
import tempfile
import time
from pathlib import Path

from nucleo import conectores, enlaces, llaves, programas
from nucleo.errores import Fallo


def pide(herramienta, programa="OpenBIM", **datos):
    """Por la misma puerta que usa el agente. Lo que devuelve un programa llega con un aviso delante."""
    dicho = programas.usa({"programa": programa, "herramienta": herramienta, "datos": datos})
    if isinstance(dicho, list):
        return dicho
    return json.loads(dicho.split("\n", 1)[1])


def main() -> None:
    p, empezo = programas.POR_ID["openbim"], time.monotonic()
    programas._instala_openbim()
    print(f"instalado y probado en {time.monotonic() - empezo:.0f} s:", llaves.lee("openbim").get("version"))
    assert programas.falta(p) == "" and llaves.lee("openbim").get("puesta") is True
    assert programas._fila(p)["estado"] == "puesta"
    site.addsitedir(str(programas._openbim()))
    from tests import obra_ifc
    obra = Path(tempfile.mkdtemp(prefix="liv-obra-", dir=Path.home()))
    try:
        clima, _ = obra_ifc.clima(obra / "Clima.ifc")
        muros, _ = obra_ifc.estructura(obra / "Estructura.ifc")
        hay = pide("ver_modelo", archivo=str(clima))
        print("modelo:", json.dumps(hay, ensure_ascii=False)[:300])
        dicho = pide("buscar_choques", archivo_a=str(clima), archivo_b=str(muros), cuales_a={"clase": "ductos"}, cuales_b={"clase": "estructura"},
                     minimo_mm=5, holgura_mm=50)
        while "en_marcha" in dicho:
            dicho = pide("seguir_choques")
        print("choques:", dicho["choques"], "· demasiado cerca:", dicho["demasiado_cerca"]["cuantos"])
        metidos = sorted(c["se_meten_mm"] for c in dicho["los_peores"])
        assert [round(m) for m in metidos] == [50, 50, 200], metidos
        assert dicho["demasiado_cerca"]["cuantos"] == 2
        vista = pide("ver", busqueda=dicho["busqueda"], choque=1)
        assert any(b.get("type") == "image" for b in vista), "la imagen no llega"
        hecho = pide("preparar_bcf", nombre="Coordinación clima", busqueda=dicho["busqueda"])
        print("bcf:", hecho["guardado_en"], hecho["incidencias"])
        assert hecho["incidencias"] == 3 and Path(hecho["guardado_en"]).is_file()
        cruce = pide("cruzar_bcf", archivo=hecho["guardado_en"], busqueda=dicho["busqueda"])
        assert cruce["choques"]["ya_tienen_incidencia"] == 3 and cruce["choques"]["sin_incidencia"] == 0, cruce
        reglas = pide("revisar_reglas", archivo=str(clima), reglas=[{"clase": "IfcDuctSegment", "propiedad": "GELA.Material"}])
        print("reglas:", json.dumps(reglas, ensure_ascii=False)[:260])
        Path(hecho["guardado_en"]).unlink()
        # CYPE y Edificius usan el mismo motor: con OpenBIM puesto, se conectan sin instalar nada mas.
        for cual in ("cype", "edificius"):
            assert programas.falta(programas.POR_ID[cual]) == "", cual
            programas._prueba(programas.POR_ID[cual])
        red = pide("preparar_ifc", programa="Edificius", nombre="Red de prueba", tramos=[
            {"id": "P1", "desde": [0, 0, 3], "hasta": [6, 0, 3], "ancho_mm": 600, "alto_mm": 400, "caudal_m3h": 4200},
            {"id": "P2", "desde": [6, 0, 3], "hasta": [6, 5, 3], "ancho_mm": 600, "alto_mm": 400, "caudal_m3h": 4200}])
        print("red:", red["guardado_en"], red["revisada"])
        assert pide("comprobar_vuelta", programa="Edificius", enviado=red["guardado_en"], devuelto=red["guardado_en"])["perdidos"] == []
        tramos = pide("resultados", programa="CYPE", archivo=red["guardado_en"])
        assert [t["caudal_m3h"] for t in tramos["lista"]] == [4200, 4200], tramos
        Path(red["guardado_en"]).unlink()
    finally:
        enlaces.ACTIVOS.cierra_todo()
        shutil.rmtree(obra, ignore_errors=True)
    # Los otros dos conectores propios abren sin cuenta, y dicen que les falta en vez de caerse.
    for cual, falta in (("dalux", "Falta la dirección"), ("bimcollab", "Falta decir cuál es tu espacio")):
        enlace = enlaces.ACTIVOS.abre(cual, programas._receta(programas.POR_ID[cual]), 90)
        print(cual + ":", ", ".join(t.name for t in enlace["herramientas"]))
        try:
            conectores._resultado(enlaces.ACTIVOS.llama(cual, "proyectos", {}, 60))
            raise AssertionError("ha contestado sin cuenta")
        except Fallo as fallo:
            assert falta in str(fallo), str(fallo)
    enlaces.ACTIVOS.cierra_todo()


if __name__ == "__main__":
    main()
    print("BIEN: OpenBIM se instala, mide, dibuja y prepara un BCF; CYPE y Edificius abren con el mismo motor.")
    sys.exit(0)
