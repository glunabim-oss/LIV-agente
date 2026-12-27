"""Que la ventana enseñe lo que se le pide a LIV, y lo que LIV acaba de tocar.

Pasó de verdad: apuntó una cita para el lunes 4 de enero, el calendario se quedó en diciembre y, al pedirle que la
enseñara, contestó que no podía cambiar lo que sale en pantalla.
"""
import datetime as dt
import json
import re
import unittest
from pathlib import Path
from unittest import mock

from nucleo import agenda, agente, contactos, correo, escenas, fluida, herramientas, proyectos, vista
from tests.apoyo import Red, casa_de_prueba, respuesta

UI = Path(__file__).resolve().parent.parent / "ui"
LUNES = "2027-01-04"


def U(nombre, datos, n=1):
    return {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        vista.limpia()

    def usa(self, nombre, **datos):
        """Como en una conversación: la herramienta y el suceso que le llega a la ventana."""
        red = Red(respuesta([U(nombre, datos)], "tool_use"), respuesta([{"type": "text", "text": "Hecho."}]))
        sale = []
        agente.Agente(cliente=red.cliente()).turno("x", sale.append)
        dicho = json.dumps(red.pedidos[1]["messages"][-1], ensure_ascii=False)
        return next(e for e in sale if e["t"] in ("accion", "permiso")), dicho


class DiaTests(Caso):
    def test_the_calendar_goes_to_the_day_of_what_was_just_written(self):
        ev, _ = self.usa("apuntar_cita", titulo="Llegada del mueble", dia=LUNES, hora="09:00")
        self.assertEqual((ev["tema"], ev["dia"]), ("agenda", LUNES))
        ev, _ = self.usa("cambiar_cita", numero=1, dia="2027-02-03")
        self.assertEqual(ev["dia"], "2027-02-03")
        ev, _ = self.usa("borrar_cita", numero=1)
        self.assertEqual(ev["dia"], "2027-02-03")
        ev, _ = self.usa("apuntar_tarea", texto="Llamar al proveedor", para=LUNES)
        self.assertEqual((ev["tema"], ev["dia"], ev["tarea"]), ("agenda", LUNES, True))
        self.assertNotIn("dia", self.usa("apuntar_tarea", texto="Sin fecha")[0])

    def test_looking_at_some_days_goes_to_the_first_that_has_something(self):
        agenda.pon("Visita", "2027-01-06", "10:00")
        self.assertEqual(self.usa("agenda", desde=LUNES, hasta="2027-01-10")[0]["dia"], "2027-01-06")
        self.assertEqual(self.usa("agenda", desde=LUNES)[0]["dia"], LUNES)
        self.assertEqual(self.usa("agenda", busca="visita")[0]["dia"], "2027-01-06")

    def test_what_failed_or_was_done_elsewhere_does_not_move_the_window(self):
        agenda.pon("Desde otro sitio", LUNES)                     # deja apuntado su día en este hilo
        self.assertNotIn("dia", self.usa("tiempo_que_hace")[0])
        ev, _ = self.usa("apuntar_cita", titulo="Mal", dia="el día que sea")
        self.assertFalse(ev["ok"])
        self.assertNotIn("dia", ev)

    def test_one_that_repeats_is_shown_the_next_time_it_comes(self):
        ahora = dt.datetime(2026, 12, 27, 1, 39)
        agenda.pon("Obra", "2026-11-02", "09:00", repite="semana", ahora=dt.datetime(2026, 11, 1))
        agenda.cambia(1, titulo="Visita de obra", ahora=ahora)
        self.assertEqual(vista.toma(), {"dia": "2026-12-28"})


class MostrarTests(Caso):
    def test_show_me_that_appointment(self):
        agenda.pon("Llegada del mueble", LUNES, "09:00")
        for datos in ({"cual": "1"}, {"cual": "mueble"}, {"dia": LUNES}, {"cual": "n.º 1"}):
            ev, dicho = self.usa("mostrar", panel="agenda", **datos)
            self.assertEqual((ev["ok"], ev["tema"], ev["dia"]), (True, "agenda", LUNES), datos)
            self.assertIn("Llegada del mueble", dicho)
        ev, dicho = self.usa("mostrar", panel="agenda", cual="dentista")
        self.assertFalse(ev["ok"])
        self.assertIn("No hay ninguna cita con «dentista»", dicho)

    def test_a_project_a_contact_and_a_program_are_the_ones_chosen(self):
        for nombre in ("Hospital de Talca", "Nave Hidrotec"):
            proyectos.pon(nombre)
        contactos.pon("Luis Ortega")
        contactos.pon("Ana Ruiz")
        self.assertEqual(self.usa("mostrar", panel="proyectos", cual="hospital")[0]["tema"], "proyectos")
        self.assertEqual(proyectos.panel(None, None)["ficha"]["nombre"], "Hospital de Talca")
        self.usa("mostrar", panel="contactos", cual="Luis")
        self.assertEqual(contactos.panel()["ultimo"], 1)
        self.assertEqual(self.usa("mostrar", panel="conexiones", cual="cype")[0]["programa"], "CYPE")

    def test_a_mail_is_opened_by_its_number_and_never_guessed(self):
        self.assertIn("El correo no está puesto", self.usa("mostrar", panel="correo")[1])
        with mock.patch.object(correo, "estado", return_value={"puesta": True}):
            ev, dicho = self.usa("mostrar", panel="correo", cual="n.º 12")
            self.assertEqual(ev["correo"], {"abre": 12, "carpeta": ""})
            self.assertEqual(self.usa("mostrar", panel="correo", cual="Enviados")[0]["correo"], {"sitio": "enviados"})
            self.assertFalse(self.usa("mostrar", panel="correo", cual="el de Luis")[0]["ok"])

    def test_opening_one_without_the_list_brings_the_list_too(self):
        visto = {"lista": None, "abierto": {"n": 12, "carpeta": "INBOX"}}
        with mock.patch.multiple(correo, estado=lambda: {"puesta": True}, lee=mock.DEFAULT, mira=mock.DEFAULT, visto=lambda: visto) as hace:
            escenas.datos({"cual": "correo", "abre": 12})
        hace["lee"].assert_called_once_with(12, "")
        hace["mira"].assert_called_once()

    def test_every_panel_of_the_window_can_be_shown(self):
        suyas = re.search(r"const ESCENAS = \[([^\]]+)\]", (UI / "escenas.js").read_text(encoding="utf-8"))[1]
        self.assertEqual(set(re.findall(r"'(\w+)'", suyas)), set(herramientas.PANELES))
        for panel in set(herramientas.PANELES) - {"correo"}:
            self.assertEqual(self.usa("mostrar", panel=panel)[0]["tema"], panel)
        self.assertFalse(self.usa("mostrar", panel="cocina")[0]["ok"])

    def test_it_also_works_while_talking(self):
        agenda.pon("Llegada del mueble", LUNES, "09:00")
        self.assertIn("mostrar", fluida.manos(agente.Agente()))
        hecho = fluida.usa(agente.Agente(), "mostrar", {"panel": "agenda", "cual": "mueble"})
        self.assertEqual((hecho["ok"], hecho["tema"], hecho["dia"]), (True, "agenda", LUNES))
        self.assertEqual(fluida.usa(agente.Agente(), "apuntar_cita", {"titulo": "Otra", "dia": "2027-03-01"})["dia"], "2027-03-01")

    def test_she_knows_the_window_is_hers(self):
        for dicho in (agente.Agente().sistema, fluida.instrucciones()):
            self.assertIn("nunca digas que no puedes cambiar lo que sale en la pantalla", dicho)


if __name__ == "__main__":
    unittest.main()
