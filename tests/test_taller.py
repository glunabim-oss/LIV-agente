"""El sitio de trabajo: las imágenes que se le mandan a LIV, el programa con el que se está, y que lo
que va con formato se lee en la pantalla y no se recita."""
import base64
import json
import unittest
from unittest import mock

from nucleo import agente, habla, herramientas, programas, taller, trabajos
from nucleo.errores import Fallo
from tests.apoyo import Red, casa_de_prueba, png, respuesta
from tests.test_agente import usa
from tests.test_servidor import Caso as CasoServidor

T = lambda t: respuesta([{"type": "text", "text": t}])                # noqa: E731


class Limpio(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        taller.quita()
        self.addCleanup(taller.quita)

    def falla(self, codigo, hace, *a):
        with self.assertRaises(Fallo) as visto:
            hace(*a)
        self.assertEqual(visto.exception.code, codigo)


class ImagenesTests(Limpio):
    def test_only_real_pictures_and_only_a_few(self):
        for malo in (b"", b"hola", b"%PDF-1.7", b"<svg xmlns='x'/>"):
            self.falla("IMAGEN_TIPO", taller.pon, malo)
        self.falla("IMAGEN_GRANDE", taller.pon, png(9000, 10))
        for _ in range(taller.CUANTAS):
            taller.pon(png(), "a\nb.png")
        self.assertEqual(taller.puestas()[0]["nombre"], "a b.png")
        self.falla("IMAGEN_MUCHAS", taller.pon, png())
        taller.quita(taller.puestas()[0]["n"])
        self.assertEqual(len(taller.puestas()), taller.CUANTAS - 1)

    def test_they_reach_claude_before_the_words_and_only_once(self):
        red = Red(T("Es un plano."), T("De nada."))
        a = agente.Agente(cliente=red.cliente())
        taller.pon(png(), "planta 2.png")
        a.turno("¿qué es esto?", lambda e: None, imagenes=taller.toma())
        a.turno("gracias", lambda e: None, imagenes=taller.toma())
        foto, texto = red.pedidos[0]["messages"][0]["content"]
        self.assertEqual((foto["type"], foto["source"]["media_type"], base64.b64decode(foto["source"]["data"])), ("image", "image/png", png()))
        self.assertIn("[Te manda esta imagen: planta 2.png]", texto["text"])
        self.assertTrue(texto["text"].endswith("¿qué es esto?"))
        self.assertEqual([b["type"] for b in red.pedidos[1]["messages"][-1]["content"]], ["text"])


class PuertaTests(CasoServidor):
    def setUp(self):
        super().setUp()
        taller.quita()
        self.addCleanup(taller.quita)

    def test_a_picture_put_in_the_window_goes_with_the_next_thing_said(self):
        self.abre(T("Un ducto."))
        self.assertEqual(self.pide("/api/taller_imagen", archivo=png(), llave=False)[0], 403)
        codigo, _, crudo = self.pide("/api/taller_imagen", archivo=png(), mas={"X-Nombre": "secci%C3%B3n.png"})
        self.assertEqual((codigo, json.loads(crudo)["imagenes"][0]["nombre"]), (200, "sección.png"))
        self.turno(dato={"texto": "¿qué ves?"})
        self.assertEqual(self.red.pedidos[0]["messages"][0]["content"][0]["type"], "image")
        self.assertEqual(self.dice("taller")[1]["imagenes"], [])

    def test_if_the_turn_fails_the_picture_is_still_there(self):
        self.abre()
        taller.pon(png(), "a.png")
        with mock.patch.object(agente.Agente, "turno", side_effect=Fallo("sin red", "SIN_RED", 503)):
            eventos = self.turno(dato={"texto": "mira"})
        self.assertIn("fallo", [e["t"] for e in eventos])
        self.assertEqual([f["nombre"] for f in taller.puestas()], ["a.png"])

    def test_choosing_a_program(self):
        self.abre()
        visto = self.dice("taller")[1]
        self.assertEqual((visto["elegido"], [p["id"] for p in visto["programas"]][:2]), ("", ["revit", "autocad"]))
        self.assertEqual(self.dice("taller", {"programa": "revit"})[1]["elegido"], "revit")
        self.assertEqual(self.dice("taller")[1]["elegido"], "revit", "se recuerda")
        self.assertEqual(self.dice("taller", {"programa": "word"})[0], 400)
        self.assertEqual(self.dice("taller", {"programa": ""})[1]["elegido"], "")


class ProgramaTests(Limpio):
    def test_every_program_offered_can_really_be_connected(self):
        self.assertLessEqual(set(taller.OFICIO), {p.id for p in programas.CONECTA})

    def test_claude_is_told_where_the_person_is_working_and_only_when_it_changes(self):
        red = Red(T("Sí."), T("Sí."), T("Sí."))
        chat = trabajos.nuevo("mira la vista", programa="revit")["id"]
        a = agente.Agente(cliente=red.cliente(), diario=True, chat=chat)
        for _ in range(2):
            a.turno("hola", lambda e: None)
        trabajos.pon_programa(chat, "")
        a.turno("hola", lambda e: None)
        dichos = [p["messages"][-1]["content"][-1]["text"] for p in red.pedidos]
        self.assertIn("Está trabajando con Revit, que aún no está conectado", dichos[0])
        self.assertNotIn("Revit", dichos[1])
        self.assertIn("Ya no está trabajando con un programa", dichos[2])

    def test_the_note_tells_the_truth_about_the_program(self):
        taller.elige("autocad")
        fila = {"nombre": "AutoCAD", "estado": "puesta"}
        with mock.patch.object(programas, "_fila", return_value=fila):
            self.assertIn("que está conectado", taller.nota())
            fila["cerrado"] = True
            self.assertIn("ahora no contesta", taller.nota())
            self.assertNotIn("modelar_aparte", taller.nota())
            taller.elige("sketchup")
            self.assertIn("`modelar_aparte`", taller.nota())

    def test_by_voice_she_opens_it_on_that_program(self):
        red = Red(respuesta([usa("mostrar", {"panel": "charla", "cual": "Revit"})], "tool_use"), T("Listo."))
        visto = []
        agente.Agente(cliente=red.cliente()).turno("vamos a trabajar en Revit", visto.append)
        paso = next(e for e in visto if e["t"] == "accion")
        self.assertEqual((paso["ok"], paso["tema"], paso["pedido"], taller.elegido()), (True, "charla", True, "revit"))
        self.assertIn("charla", herramientas.PANELES)


class SeLeeTests(unittest.TestCase):
    def oye(self, texto, largo=3):
        dichas = []
        h = habla.Hablador(lambda e: None, lambda f: dichas.append(f) or b"x", lambda a: 1)
        for i in range(0, len(texto), largo):
            h.alimenta(texto[i:i + largo])
        h.cierra()
        h.hilo.join(5)
        return dichas

    def test_the_summary_is_said_and_the_structure_is_only_read(self):
        texto = ("Hay tres choques en la planta dos.\n\n## Ductos\n- **D-1** con la viga\n- D-2 con el pilar\n\n"
                 "| Tramo | Se mete |\n|---|---|\n| A | 3 cm |\n\n1. Mover\n2. Medir\n\n```\nLINE 0,0\n```\n¿Los exporto a un BCF?")
        for largo in (1, 2, 7, 1000):
            self.assertEqual(self.oye(texto, largo), ["Hay tres choques en la planta dos.", "¿Los exporto a un BCF?"], largo)

    def test_what_only_looks_like_structure_is_said(self):
        texto = "-5 grados esta noche en la obra.\n10 ductos quedan por medir.\n**Ojo** con la viga de la planta."
        self.assertEqual(self.oye(texto, 1), ["-5 grados esta noche en la obra.", "10 ductos quedan por medir.", "Ojo con la viga de la planta."])

    def test_if_everything_was_to_be_read_she_is_not_mute(self):
        self.assertEqual(self.oye("- uno\n- dos"), [habla.ESCRITO])
        self.assertEqual(self.oye(""), [])

    def test_claude_is_told_to_write_with_structure(self):
        casa_de_prueba(self)
        dicho = agente.Agente().sistema
        self.assertIn("Lo que es para leer va con estructura", dicho)
        self.assertNotIn("Sin listas", dicho)


if __name__ == "__main__":
    unittest.main()
