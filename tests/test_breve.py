"""Que una orden se cumpla y se confirme en corto.

Pasó de verdad: pidió crear los proyectos de sus carpetas. LIV lo mandó a un encargo, que no puede crear proyectos; leyó en
alto el fallo entero, con todos los códigos, y acabó preguntando si le parecía bien.
"""
import json
import shutil
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agente, archivos, consumo, encargos, herramientas, lugar, nube, proyectos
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

    def test_a_step_inside_a_program_carries_one_too(self):
        """Pasó de verdad: en SketchUp y en Revit no había tope, y contaba en alto cada cosa que hacía."""
        self.assertIn("No cuentes los pasos", herramientas.recado(["usar_programa"]))
        paso = herramientas.con_tema({"t": "accion", "ok": False}, herramientas.por_nombre()["usar_programa"])
        self.assertEqual(paso["breve"], "dato")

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
                         [larga, "¿Los pongo en marcha?"])
        self.assertEqual(self.dice("Hecho.", "Mide sesenta por cuarenta.", relleno), ["Hecho. Mide sesenta por cuarenta."])
        self.assertEqual(self.dice("Listo, caldera creada en el modelo.", relleno), ["Listo, caldera creada en el modelo."])

    def test_a_conversation_is_not_cut(self):
        frases = ["Esta es una frase larga de una explicación que se ha pedido con detalle."] * 6
        self.assertEqual(len(self.dice(*frases, breve=False)), 6)


class PasosTests(unittest.TestCase):
    """Lo que escribe entre paso y paso se lee: decirlo se paga."""

    def habla(self, *cosas):
        dichas = []
        h = Hablador(lambda _e: None, lambda t: dichas.append(t) or b"x", lambda _a: 1)
        for c in cosas:
            h.alimenta(c) if isinstance(c, str) else c(h)
        h.cierra()
        h.hilo.join(5)
        return dichas

    def test_what_she_says_before_each_step_is_not_spoken(self):
        self.assertEqual(self.habla("Voy a mirar el modelo.", Hablador.paso, "Ahora creo la caldera. ", Hablador.paso,
                                    Hablador.breve, "Caldera creada."), ["Caldera creada."])

    def test_if_that_was_the_whole_answer_it_is_spoken_at_the_end(self):
        self.assertEqual(self.habla("Encantada, Luis.", Hablador.paso), ["Encantada, Luis."])

    def test_a_long_answer_does_not_wait_until_the_end(self):
        frase = "Esta es una frase larga de una explicación que se ha pedido con detalle. "
        dicho = threading.Event()
        h = Hablador(lambda _e: None, lambda _t: dicho.set() or b"x", lambda _a: 1)
        h.alimenta(frase * 3)
        self.assertTrue(dicho.wait(5))
        h.cierra()

    def test_when_she_is_to_keep_quiet_only_a_question_is_spoken(self):
        self.assertEqual(self.habla("Voy.", Hablador.paso, lambda h: h.breve(0), "Hecho. ", "Mide sesenta por cuarenta."), [])
        self.assertEqual(self.habla(lambda h: h.breve(0), "Hecho del todo. ", "¿Borro las otras dos?"), ["¿Borro las otras dos?"])
        self.assertEqual(self.habla(lambda h: h.breve(0), "- una\n- dos\n"), [])


class ConsumoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)

    def test_it_says_where_voice_and_ear_go_and_what_is_left(self):
        cuenta = {"usados": 21000, "tope": 30000, "vuelve": 0, "plan": "starter", "de_mas": 0.0, "moneda": "usd"}
        with mock.patch.object(consumo.vozpro, "hay_clave", return_value=True), \
                mock.patch.object(consumo.vozpro, "activa", return_value=True), \
                mock.patch.object(consumo.vozpro, "consumo", return_value=cuenta), \
                mock.patch.object(consumo.lugar, "modo", return_value="local"):
            dice = herramientas.por_nombre()["consumo"].hace({})
        for parte in ("Oído: en este PC, sin coste", "Voz: ElevenLabs", "21.000 créditos usados de 30.000", "70 %", "quedan 9.000", "Claude"):
            self.assertIn(parte, dice)

    def test_without_the_figure_it_says_why_instead_of_guessing(self):
        with mock.patch.object(consumo.vozpro, "hay_clave", return_value=True), \
                mock.patch.object(consumo.vozpro, "consumo", side_effect=Fallo("La clave no tiene permiso.", "SIN_PERMISO", 403)):
            self.assertIn("no se ha podido mirar. La clave no tiene permiso.", consumo.dice())
        lugar.CLAVE_VOZ.unlink(missing_ok=True)
        self.assertIn("no hay clave puesta", consumo.dice())

    def test_it_knows_what_each_program_cost_each_day(self):
        nube.apunta(0.03, "autocad")
        nube.apunta(0.02, "autocad")
        nube.apunta(0.4, "sketchup")
        nube.apunta(0.1)
        self.assertIn("hoy: 0.55 (trabajando en SketchUp 0.40, AutoCAD 0.05)", consumo.dice())
        self.assertAlmostEqual(nube.gasto()["usd"], 0.55)


class EncargoTests(unittest.TestCase):
    def test_only_the_first_sentence_is_spoken(self):
        self.assertEqual(encargos.corto("El resumen está en Documentos. Lleva 14 páginas y tres tablas."), "El resumen está en Documentos.")
        larga = encargos.corto("ID-0131, " * 60)
        self.assertLessEqual(len(larga), encargos.al_terminar.CORTO + 1)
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
