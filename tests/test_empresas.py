"""De que empresa es cada proyecto: por datos fijos, y nunca adivinado."""
from __future__ import annotations

import json
import unittest
from unittest import mock

from nucleo import cartera, copia, empresas, gemela, herramientas, lugar, mezcla, monday_proyectos, proyectos
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba


def fila(i, nombre, codigo=""):
    return {"id": str(i), "nombre": nombre, "codigo": codigo, "cliente": "", "estado": "", "grupo": "", "hecho": False, "dia": "", "datos": [], "etapas": [], "suyo": {}}


class Caso(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)
        self.alli: list = []
        for p in (mock.patch.object(monday_proyectos, "lista", lambda: self.alli),):
            p.start()
            self.addCleanup(p.stop)
        empresas.pon(["Hidrotec", "Acme", "Estudio Ruiz"])
        self.id = {e["nombre"]: e["id"] for e in empresas.lista()}

    def proyecto(self, nombre, carpeta="", **mas):
        proyectos.pon(nombre, **mas)
        if carpeta:
            todo = proyectos._todo()
            todo["proyectos"][-1]["carpeta"] = carpeta
            proyectos._guarda(todo)
        return proyectos._ULTIMO["n"]

    def es(self, n):
        return empresas.por_proyecto()[n]

    def falla(self, codigo, fn, *args, **mas):
        with self.assertRaises(Fallo) as visto:
            fn(*args, **mas)
        self.assertEqual(visto.exception.code, codigo)


class SabeTests(Caso):
    def test_the_folder_it_sits_in_says_whose_it_is(self):
        base = "C:\\Users\\Ana\\OneDrive - Estudio\\"
        for carpeta, es in ((base + "HIDROTEC\\ID-014 Torre Norte", "Hidrotec"), (base + "Proyectos Acme\\2026\\ID-021", "Acme"),
                            (base + "Estudio Ruíz\\Clínica", "Estudio Ruiz"), ("/home/ana/acme/clinica", "Acme"),
                            (base + "ID-030 Nave Hidrotec", ""),                       # el nombre del proyecto no dice de quien es
                            (base + "Hidrotec\\Acme\\ID-031", ""),                    # dos a la vez: ninguna
                            (base + "Acmeco\\ID-032", ""),
                            ("C:\\Users\\Acme\\Documentos\\ID-033", ""),             # la carpeta de la persona se llama como quiera
                            ("C:\\Users\\Ana\\OneDrive - Acme\\ID-034", "")):
            with self.subTest(carpeta=carpeta):
                n = self.proyecto(f"P {abs(hash(carpeta))}", carpeta)
                self.assertEqual(self.es(n), (es, "carpeta" if es else ""))

    def test_what_she_says_wins_and_can_be_forgotten(self):
        n = self.proyecto("Torre Norte", "/x/Hidrotec/torre")
        proyectos.cambia(n, empresa="acme")
        self.assertEqual(self.es(n), ("Acme", "dicho"))
        proyectos.cambia(n, nombre="Torre Sur")
        self.assertEqual(self.es(n), ("Acme", "dicho"))
        proyectos.cambia(n, empresa="")
        self.assertEqual(self.es(n), ("Hidrotec", "carpeta"))

    def test_monday_and_the_folder_against_each_other_is_nobody(self):
        self.alli = [fila(5, "Torre Norte", "ID-014"), fila(6, "Clínica Sur"), fila(7, "Nave Norte")]
        a = self.proyecto("Torre Norte", codigo="ID-014")
        b = self.proyecto("Nave Norte")                              # se llama igual que uno de alli: no lo ha confirmado nadie
        self.assertEqual((self.es(a), self.es(b)), (("", ""), ("", "")))
        empresas.pon_monday(self.id["Acme"])
        self.assertEqual((self.es(a), self.es(b)), (("Acme", "monday"), ("", "")))
        todo = proyectos._todo()
        todo["proyectos"][0]["carpeta"] = "/x/Hidrotec/torre"
        proyectos._guarda(todo)
        self.assertEqual(self.es(a), ("", "choca"))
        self.assertIn("su carpeta dice una y Monday otra", proyectos.ficha(a))

    def test_one_that_is_only_in_monday_keeps_what_she_said_when_it_is_brought(self):
        self.alli = [fila(6, "Clínica Sur")]
        v = cartera.desde_ventana({"empresa": self.id["Hidrotec"], "de": "m6", "n": "m6"})
        self.assertEqual((v["ficha"]["empresa"], v["ficha"]["empresa_como"]), (self.id["Hidrotec"], "Lo dijiste tú."))
        n = cartera.desde_ventana({"trae": "m6"})["ficha"]["n"]
        self.assertEqual(self.es(n), ("Hidrotec", "dicho"))
        cartera.desde_ventana({"empresa": self.id["Acme"], "de": n, "n": n})
        self.assertEqual(self.es(n), ("Acme", "dicho"))
        self.assertEqual(len(empresas._todo()["de"]), 1, "lo de antes no se queda detrás")


class FormatoTests(Caso):
    """Una subcontratada que solo pone su logo: el proyecto es siempre de la principal."""

    def setUp(self):
        super().setUp()
        empresas.depende(self.id["Estudio Ruiz"], self.id["Acme"])

    def test_a_project_with_its_logo_belongs_to_the_main_one(self):
        n = self.proyecto("Torre", empresa="estudio ruiz")
        self.assertEqual(self.es(n), ("Acme, con el formato de Estudio Ruiz", "dicho"))
        otro = self.proyecto("Nave", empresa="Acme")
        self.assertIn("Torre", proyectos.mira(empresa="Acme"))
        self.assertIn("Nave", proyectos.mira(empresa="Acme"))
        self.assertNotIn("Nave", proyectos.mira(empresa="Estudio Ruiz"))
        self.assertIn("El formato es solo el logo con que sale.", proyectos.ficha(n))
        self.assertNotIn("logo", proyectos.ficha(otro))
        v = cartera.panel(n, proyectos._ULTIMO["vez"])["ficha"]
        self.assertEqual((v["empresa"], v["suya"]), (self.id["Acme"], self.id["Estudio Ruiz"]))
        self.assertIn("Hidrotec, Acme (y su formato Estudio Ruiz, que es solo el logo: el proyecto es de Acme)", proyectos.pon("Clínica"))

    def test_folders_and_monday_agree_with_the_main_one(self):
        self.alli = [fila(5, "Torre", "ID-014")]
        empresas.pon_monday(self.id["Estudio Ruiz"])
        self.assertEqual(empresas._todo()["monday"], self.id["Acme"], "lo de Monday es de una principal")
        for i, (carpeta, es) in enumerate((("/x/Estudio Ruiz/a", "Acme, con el formato de Estudio Ruiz"), ("/x/Acme/Estudio Ruiz/a", "Acme, con el formato de Estudio Ruiz"),
                                           ("/x/Acme/a", "Acme"), ("/x/Hidrotec/Estudio Ruiz/a", ""))):
            self.assertEqual(self.es(self.proyecto(f"P{i} x", carpeta))[0], es)
        n = self.proyecto("Torre", "/x/Estudio Ruiz/torre", codigo="ID-014")
        self.assertEqual(self.es(n), ("Acme, con el formato de Estudio Ruiz", "carpeta"), "su carpeta y Monday dicen la misma")

    def test_only_a_main_one_has_formats(self):
        self.falla("EMPRESA_FORMATO", empresas.depende, self.id["Hidrotec"], self.id["Estudio Ruiz"])
        self.falla("EMPRESA_FORMATO", empresas.depende, self.id["Acme"], self.id["Hidrotec"])
        self.falla("EMPRESA_FORMATO", empresas.depende, self.id["Hidrotec"], self.id["Hidrotec"])
        self.falla("EMPRESA_FORMATO", empresas.quita, self.id["Acme"])
        v = cartera.desde_ventana({"empresas": {"formato": self.id["Estudio Ruiz"], "de": ""}})
        self.assertEqual([e["de"] for e in v["empresas"]], ["", "", ""])
        empresas.depende(self.id["Estudio Ruiz"], self.id["Acme"])
        crudo = lugar.lee(lugar.EMPRESAS, {})
        crudo["empresas"] = [e for e in crudo["empresas"] if e["nombre"] != "Acme"]        # la quitaron en el otro sitio a la vez
        lugar.guarda(lugar.EMPRESAS, crudo)
        self.assertEqual([e["de"] for e in empresas.lista()], ["", ""])


class DiceTests(Caso):
    def test_claude_reads_whose_each_one_is_and_never_guesses(self):
        self.proyecto("Torre Norte", empresa="Hidrotec")
        self.proyecto("Clínica Sur")
        todo = proyectos.mira()
        self.assertIn("Torre Norte · empresa Hidrotec ·", todo)
        self.assertIn("Clínica Sur · sin empresa ·", todo)
        solo = proyectos.mira(empresa="hidrotec")
        self.assertIn("Torre Norte", solo)
        self.assertNotIn("Clínica", solo)
        self.assertNotIn("Torre", proyectos.mira(empresa="sin empresa"))
        self.assertEqual(proyectos.mira(empresa="Acme"), "No hay ningún proyecto de Acme.")
        self.assertIn("Empresa: no se sabe. Son Hidrotec, Acme, Estudio Ruiz: pregúntaselo", proyectos.ficha("clínica sur"))
        self.assertIn("No sé de qué empresa es", proyectos.pon("Nave Norte"))

    def test_a_company_that_does_not_exist_changes_nothing(self):
        self.falla("EMPRESA_NADA", proyectos.pon, "Torre", empresa="Hidro")
        self.assertEqual(proyectos._todo()["proyectos"], [])
        n = self.proyecto("Torre")
        self.falla("EMPRESA_NADA", proyectos.cambia, n, nombre="Otra", empresa="Hidro")
        self.assertEqual(proyectos.uno(n)["nombre"], "Torre")
        self.falla("EMPRESA_NADA", proyectos.mira, empresa="Hidro")

    def test_without_companies_nothing_is_said(self):
        for e in empresas.lista():
            empresas.quita(e["id"])
        n = self.proyecto("Torre")
        for dicho in (proyectos.mira(), proyectos.ficha(n), proyectos.pon("Nave")):
            self.assertNotIn("mpresa", dicho)

    def test_the_tools_carry_it(self):
        de = {h.nombre: h for h in herramientas.CATALOGO}
        de["apuntar_proyecto"].hace({"nombre": "Torre", "empresa": "Acme"})
        self.assertIn("empresa Acme", de["proyectos"].hace({}))
        de["cambiar_proyecto"].hace({"proyecto": "Torre", "empresa": "Hidrotec"})
        self.assertIn("Torre", de["proyectos"].hace({"empresa": "Hidrotec"}))


class PonTests(Caso):
    def test_name_rename_and_remove(self):
        n = self.proyecto("Torre", empresa="Acme")
        empresas.pon_monday(self.id["Acme"])
        self.falla("EMPRESA_YA", empresas.cambia, self.id["Acme"], "HIDROTEC")
        empresas.cambia(self.id["Acme"], "Salud Sur")
        self.assertEqual(self.es(n), ("Salud Sur", "dicho"))
        empresas.pon(["Acme", " ", "acme"])                          # la de ahora no es la que se llamaba asi
        self.assertEqual(self.es(n), ("Salud Sur", "dicho"))
        self.assertEqual(len({e["id"] for e in empresas.lista()}), 4)
        self.assertEqual(len({e["color"] for e in empresas.lista()}), 4)
        empresas.quita("Salud Sur")
        self.assertEqual((self.es(n), empresas._todo()["monday"]), (("", ""), ""))
        self.falla("EMPRESAS_LLENO", empresas.pon, [f"E{i}" for i in range(9)])

    def test_a_broken_file_is_not_an_answer(self):
        for raro in ([], {"empresas": 7, "de": []}, {"empresas": [{"id": "a"}, 3, {"id": "b", "nombre": "B", "color": 99}], "de": {"x": 3}, "monday": 4}):
            lugar.EMPRESAS.write_text(json.dumps(raro), encoding="utf-8")
            self.assertLessEqual(len(empresas.lista()), 1)
            empresas.por_proyecto()

    def test_the_window_gets_them_and_changes_them(self):
        n = self.proyecto("Torre")
        v = cartera.desde_ventana({"empresas": {"pon": ["Salud Sur"]}, "n": n})
        self.assertEqual([e["nombre"] for e in v["empresas"]], ["Hidrotec", "Acme", "Estudio Ruiz", "Salud Sur"])
        v = cartera.desde_ventana({"n": n, "cambia": {"nombre": "Torre", "empresa": self.id["Acme"]}})
        self.assertEqual((v["ficha"]["empresa"], v["proyectos"][0]["empresa"]), (self.id["Acme"],) * 2)
        v = cartera.desde_ventana({"pon": {"nombre": "Nave", "empresa": self.id["Hidrotec"]}})
        self.assertEqual(v["ficha"]["empresa"], self.id["Hidrotec"])
        v = cartera.desde_ventana({"empresas": {"monday": self.id["Acme"]}, "n": n})
        self.assertEqual((v["empresa_monday"], v["ficha"]["n"]), (self.id["Acme"], n))
        self.falla("EMPRESA_ORDEN", cartera.desde_ventana, {"empresas": {"x": 1}})
        self.falla("PROYECTO_NADA", cartera.desde_ventana, {"empresa": self.id["Acme"], "de": 99})


class DosSitiosTests(Caso):
    def test_the_same_ones_named_here_and_there_are_the_same(self):
        aqui = lugar.lee(lugar.EMPRESAS, {})
        lugar.EMPRESAS.unlink()
        empresas.pon(["Acme", "Salud Sur"])
        alli = lugar.lee(lugar.EMPRESAS, {})
        lugar.guarda(lugar.EMPRESAS, mezcla.junta({}, aqui, alli))
        self.assertEqual([e["nombre"] for e in empresas.lista()], ["Hidrotec", "Acme", "Estudio Ruiz", "Salud Sur"])

    def test_it_is_shared_and_backed_up(self):
        self.assertIn("EMPRESAS", gemela.COMPARTE)
        self.assertNotIn("EMPRESAS", gemela.JUNTOS, "un servidor de antes no lo conoce, y no puede frenar a los demás")
        self.assertIn("EMPRESAS", copia.ENTRAN)


if __name__ == "__main__":
    unittest.main()
