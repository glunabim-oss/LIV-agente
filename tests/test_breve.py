"""Que una orden se cumpla y se confirme en corto.

Pasó de verdad: pidió crear los proyectos de sus carpetas. LIV lo mandó a un encargo, que no puede crear proyectos; leyó en
alto el fallo entero, con todos los códigos, y acabó preguntando si le parecía bien.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agente, archivos, encargos, herramientas, proyectos
from nucleo.errores import Fallo
from nucleo.habla import CONFIRMA, Hablador
from tests.apoyo import Red, casa_de_prueba, respuesta

T = lambda t: {"type": "text", "text": t}                                                     # noqa: E731
U = lambda nombre, datos, n=1: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}     # noqa: E731


class RecadoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def pide(self, nombre, datos, **mas):
        red = Red(respuesta([U(nombre, datos)], "tool_use"), respuesta([T("Hecho.")]))
        sale = []
        agente.Agente(cliente=red.cliente(), **mas).turno("x", sale.append)
        return red.pedidos[1]["messages"][-1]["content"], [e for e in sale if e["t"] == "accion"][0]

    def test_an_order_is_followed_by_a_reminder_to_be_brief(self):
        dicho, paso = self.pide("apuntar_tarea", {"texto": "Llamar a Luis"}, diario=True)
        self.assertEqual([b["type"] for b in dicho], ["tool_result", "text"])          # el orden que pide la API
        self.assertIn("una sola frase de menos de doce palabras", dicho[1]["text"])
        self.assertTrue(paso["breve"])

    def test_a_list_on_screen_is_not_read_aloud(self):
        dicho, paso = self.pide("tareas", {}, diario=True)
        self.assertIn("tiene la lista en pantalla", dicho[1]["text"])
        self.assertNotIn("breve", paso)

    def test_talking_and_background_work_carry_no_reminder(self):
        self.assertEqual(len(self.pide("tiempo_que_hace", {}, diario=True)[0]), 1)
        self.assertEqual(len(self.pide("tareas", {})[0]), 1)                            # quien no conversa: un encargo

    def test_every_tool_named_exists(self):
        self.assertEqual((herramientas.ORDENES | herramientas.A_LA_VISTA) - set(herramientas.por_nombre()), set())

    def test_she_is_told_to_do_it_and_not_to_ask_again(self):
        sistema = agente.Agente().sistema
        for regla in ("menos de doce palabras", "«¿te parece bien?»", "un encargo no puede"):
            self.assertIn(regla, " ".join(sistema.split()))


class TopeTests(unittest.TestCase):
    def dice(self, *frases, breve=True):
        dichas, sale = [], []
        h = Hablador(sale.append, lambda t: dichas.append(t) or b"x", lambda _a: 1)
        if breve:
            h.breve()
        h.alimenta(" ".join(frases))
        h.cierra()
        h.hilo.join(5)
        return dichas

    def test_after_an_order_the_voice_stops_soon_but_a_question_is_always_asked(self):
        larga = "He creado los siete proyectos y cada uno lleva su carpeta puesta para que los abras desde aquí cuando los necesites."
        relleno = "Empecé por mirar todas las carpetas de tu nube una por una."
        self.assertGreater(len(larga) + len(relleno), CONFIRMA)
        self.assertEqual(self.dice(larga, relleno, relleno, "Y luego seguí con lo demás.", "¿Los pongo en marcha?"),
                         [larga, relleno, "¿Los pongo en marcha?"])

    def test_a_conversation_is_not_cut(self):
        frases = ["Esta es una frase larga de una explicación que se ha pedido con detalle."] * 6
        self.assertEqual(len(self.dice(*frases, breve=False)), 6)


class EncargoTests(unittest.TestCase):
    def test_only_the_first_sentence_is_spoken(self):
        self.assertEqual(encargos.corto("El resumen está en Documentos. Lleva 14 páginas y tres tablas."), "El resumen está en Documentos.")
        larga = encargos.corto("ID-0131, " * 60)
        self.assertLessEqual(len(larga), encargos.CORTO + 1)
        self.assertTrue(larga.endswith("…"))
        self.assertEqual(encargos.corto(""), "")

    def test_a_routine_still_says_all_it_has_to_say(self):
        self.assertIn("primera frase es lo único", encargos.ACABA)
        self.assertNotIn("primera frase", encargos.ACABA_RUTINA)


class CarpetasTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        casa = Path(tempfile.mkdtemp(prefix="liv-casa-")).resolve()
        self.addCleanup(shutil.rmtree, casa, True)
        parche = mock.patch.object(Path, "home", return_value=casa)
        parche.start()
        self.addCleanup(parche.stop)
        self.base = archivos.casa() / "Documents" / "Trabajo"
        for nombre in ("ID-0131 Hospital de Talca", "ID-0142_Nave Hidrotec", "ID-0159", "Varios", "2026/ID-0160 Torre Norte",
                       "ID-0131 Hospital de Talca/ID-planos", ".ID-oculta"):
            (self.base / nombre).mkdir(parents=True)
        (self.base / "ID-0999.txt").write_text("no es una carpeta", encoding="utf-8")

    def nombres(self):
        return [p["nombre"] for p in proyectos._todo()["proyectos"]]

    def test_one_order_makes_them_all_with_their_folder(self):
        dicho = proyectos.de_carpetas("ID-", str(self.base))
        self.assertEqual(sorted(self.nombres()), ["ID-0131 Hospital de Talca", "ID-0142 Nave Hidrotec", "ID-0159", "ID-0160 Torre Norte"])
        self.assertTrue(dicho.startswith("4 proyectos creados, con su carpeta: "), dicho)
        uno = next(p for p in proyectos._todo()["proyectos"] if p["nombre"].startswith("ID-0131"))
        self.assertEqual((uno["codigo"], uno["carpeta"]), ("ID-0131", str((self.base / "ID-0131 Hospital de Talca").resolve())))
        self.assertIn("4 ya estaban apuntados", proyectos.de_carpetas("id-", str(self.base)))      # otra vez no los repite
        self.assertEqual(len(self.nombres()), 4)

    def test_without_a_beginning_each_folder_inside_is_one(self):
        proyectos.de_carpetas(donde=str(self.base))
        self.assertEqual(len(self.nombres()), 5)                                                   # y no entra en ellas
        self.assertNotIn("ID-planos", self.nombres())

    def test_it_says_when_it_could_not_look_everywhere(self):
        with mock.patch.object(proyectos.time, "monotonic", side_effect=[0.0] + [99.0] * 50):
            self.assertIn("puede faltar alguno", proyectos.de_carpetas("ID-", str(self.base)))

    def test_nothing_found_and_nothing_said(self):
        with self.assertRaisesRegex(Fallo, "No encuentro carpetas que empiecen por «XX»"):
            proyectos.de_carpetas("XX", str(self.base))
        with self.assertRaises(Fallo):
            proyectos.de_carpetas()
        with self.assertRaises(Fallo):
            proyectos.de_carpetas("ID", "/etc")

    def test_she_has_the_tool_and_an_errand_does_not(self):
        mano = herramientas.por_nombre()["proyectos_de_carpetas"]
        self.assertIn("proyectos creados", mano.hace({"empieza": "ID-"}))                          # sin decir dónde, la busca
        self.assertNotIn("proyectos_de_carpetas", encargos.PUEDE)
        self.assertIn("proyectos", json.dumps(mano.esquema(), ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
