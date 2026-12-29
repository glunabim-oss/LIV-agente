"""Quien puede llamar a quien en lo de AutoCAD, Revit y Monday. Si esto se tuerce, se vuelve a escribir en un plano, un modelo o un tablero por dos caminos."""
import ast
import re
import unittest
from pathlib import Path
from unittest import mock

from nucleo import ejecuta_cad, ejecuta_revit, montaje, programas
from nucleo.errores import Fallo

RAIZ = Path(programas.__file__).parent
CAD = ("autocad", "orden_cad", "control_cad", "ejecuta_cad", "plano", "historial")
REVIT = ("revit", "evidencia_revit", "orden_revit", "ejecuta_revit")


def conoce(modulo: str, dentro: bool = True) -> set[str]:
    """Los modulos de LIV que ese importa. `dentro`: tambien los que solo se importan al llamar a una funcion."""
    out, arbol = set(), ast.parse((RAIZ / f"{modulo}.py").read_text(encoding="utf-8"))
    for n in ast.walk(arbol) if dentro else arbol.body:
        if isinstance(n, ast.ImportFrom) and n.level == 1:
            out |= {n.module.split(".")[0]} if n.module else {a.name for a in n.names}
    return {m for m in out if (RAIZ / f"{m}.py").is_file()} - {modulo}


def alcanza(modulo: str) -> set[str]:
    """Todo lo que se carga al cargar ese."""
    visto, faltan = set(), [modulo]
    while faltan:
        for m in conoce(faltan.pop(), False) - visto:
            visto.add(m)
            faltan.append(m)
    return visto


class CapasTests(unittest.TestCase):
    def test_nothing_of_autocad_goes_round_in_circles(self):
        for m in CAD:
            self.assertNotIn(m, alcanza(m), m)
        orden = ("autocad", "historial", "orden_cad", "control_cad", "ejecuta_cad", "plano")      # cada uno solo conoce a los de antes
        for i, m in enumerate(orden):
            self.assertFalse(conoce(m) & set(orden[i:]), m)

    def test_revit_neither_and_the_two_programs_do_not_mix(self):
        orden = ("sitios", "evidencia_revit", "revit", "orden_revit", "camino", "ejecuta_revit")
        for i, m in enumerate(orden):
            self.assertNotIn(m, alcanza(m), m)
            self.assertFalse(conoce(m) & set(orden[i:]), m)
        self.assertFalse(conoce("ejecuta_revit") & {"autocad", "ejecuta_cad", "plano"})
        self.assertFalse(conoce("ejecuta_cad") & set(REVIT))
        for m in ("revit", "evidencia_revit", "orden_revit"):
            self.assertFalse(conoce(m) & {"control_cad", "almacen", "historial"}, f"{m} no decide ni apunta nada")

    def test_programs_do_not_know_who_uses_them(self):
        self.assertFalse((alcanza("programas") | conoce("programas")) & {*CAD, *REVIT, "camino"})

    def test_the_history_only_reads(self):
        """Contar lo que se hizo no puede cambiarlo, ni decidir si un dibujo queda libre."""
        texto = (RAIZ / "historial.py").read_text(encoding="utf-8")
        self.assertFalse(re.findall(r"almacen\.(?:nueva|cambia|cierra_ilegible|revisado)\b|\bop\.(?:crea|reclama|resuelve|suelta|cancela|observa|envia)\(", texto))
        self.assertFalse(conoce("historial") & {"control_cad", "ejecuta_cad", "plano"})

    def test_only_one_place_sends_a_change(self):
        """Anotar que se manda y anotar que se contesto solo lo hace el camino comun."""
        for m in RAIZ.glob("*.py"):
            if m.stem not in ("camino", "control_cad"):
                self.assertNotRegex(m.read_text(encoding="utf-8"), r"\bapunte\.(?:envia|responde|no_sale)\(", m.name)

    def test_without_who_controls_it_nothing_is_touched(self):
        montaje.monta()
        self.assertIs(programas._EJECUTORES["autocad"], ejecuta_cad)
        self.assertIs(programas._EJECUTORES["revit"], ejecuta_revit)
        self.assertEqual(set(programas._EJECUTORES), programas.CON_EJECUTOR)
        for cual, h in (("autocad", "dwg_erase_entities"), ("revit", "apply_changes")):
            with mock.patch.dict(programas._EJECUTORES, clear=True), mock.patch.object(programas, "valida", return_value=(
                    programas.POR_ID[cual], h, {"handles": ["A"]}, "cambia", {"version": "", "herramientas": []})), mock.patch.object(programas.enlaces.ACTIVOS, "llama") as llama:
                for haz in (programas.usa, programas.propone):
                    with self.assertRaises(Fallo) as f:
                        haz({"programa": cual, "herramienta": h, "datos": {}})
                    self.assertEqual(f.exception.code, "PROGRAMA_SIN_CONTROL")
            llama.assert_not_called()

    def test_who_controls_each_program_is_said_when_starting_and_nowhere_else(self):
        """Ni por cargar un archivo, ni por el orden en que se cargan."""
        for m in RAIZ.glob("*.py"):
            if m.stem != "montaje":
                self.assertNotRegex(m.read_text(encoding="utf-8"), r"programas\.pon_ejecutor|programas\._EJECUTORES", m.name)
        arranque = (RAIZ.parent / "liv.py").read_text(encoding="utf-8")
        self.assertLess(arranque.index("montaje.monta()"), arranque.index("liv = Liv()"))
        for cual, quien in (("blender", ejecuta_cad), ("revit", object())):
            with self.assertRaises(ValueError):
                programas.pon_ejecutor(cual, quien)

    def test_autocad_only_uses_the_open_part_of_programs(self):
        for m in (*CAD, *REVIT):
            self.assertEqual(re.findall(r"\bprogramas\._\w+", (RAIZ / f"{m}.py").read_text(encoding="utf-8")), [], m)



class MondayTests(unittest.TestCase):
    """Todo cambio en una tarea de Monday pasa por `ejecuta_monday.hace`: apuntado antes, mandado una vez y vuelto a mirar."""

    def test_who_knows_whom(self):
        self.assertFalse(conoce("evidencia_monday") & {"control_cad", "almacen", "historial", "monday_api", "programas", "camino"}, "son solo cuentas")
        self.assertFalse(alcanza("programas") & {"ejecuta_monday", "evidencia_monday"}, "el conector no sabe quien lo comprueba")
        self.assertFalse(conoce("ejecuta_monday") & {"monday_tablero", "monday_agentes", "ensayo_monday", "autocad", "revit"})
        for m in ("ejecuta_monday", "evidencia_monday"):
            self.assertNotIn(m, alcanza(m), m)

    def test_nobody_changes_a_task_by_another_way(self):
        """Las consultas de la API que cambian una tarea, solo dentro de una funcion que va por `hace`. El ensayo aparte: es su tablero."""
        CAMBIAN = re.compile(r"""(?:_cambia|pide)\(\s*["'](estado|comenta|sube|sube_a_comentario)["']""")
        usan = {f.stem for f in RAIZ.glob("*.py") if "monday_api" in (t := f.read_text(encoding="utf-8")) and CAMBIAN.search(t)}
        self.assertLessEqual(usan, {"monday_tablero", "monday_agentes", "ensayo_monday"})
        for m in usan - {"ensayo_monday"}:
            arbol = ast.parse((RAIZ / f"{m}.py").read_text(encoding="utf-8"))
            for f in arbol.body:
                texto = ast.unparse(f)
                if isinstance(f, ast.FunctionDef) and CAMBIAN.search(texto):
                    self.assertIn("ejecuta_monday.hace(", texto, f"{m}.{f.name}")


if __name__ == "__main__":
    unittest.main()
