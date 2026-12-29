"""Modelar aparte (nucleo/modela.py) y los topes de gasto (nucleo/nube.py).

Lo que se vigila: que uno dibuja y otro revisa sin haberle visto trabajar; que un dibujo pobre se devuelve con lo que hay
que arreglar; que nadie toca SketchUp hasta el clic de la persona; que se para con el dinero sin tirar lo hecho; y que con el
tope del mes alcanzado no se llama a Claude.
"""
import contextlib
import json
import time
import unittest
from unittest import mock

from nucleo import abre_sketchup, agente, encargos, herramientas, llaves, lugar, maquetas, nube, paginas, programas, taller
from nucleo.errores import Fallo
from nucleo import mesa
from tests.apoyo import Red, casa_de_prueba, respuesta

U = lambda n, nombre, datos: {"type": "tool_use", "id": f"toolu_{n}", "name": nombre, "input": datos}   # noqa: E731
T = lambda texto: {"type": "text", "text": texto}                                                         # noqa: E731
PNG = mesa.png(2, 2, bytes(16))
CAJA = {"nombre": "carcasa", "forma": "caja", "medidas": [450, 345, 763], "en": [0, 0, 0]}
MANDO = {"nombre": "mando", "forma": "cilindro", "diametro": 40, "largo": 20, "eje": "y", "en": [225, -20, 100]}


class Caso(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        encargos.TODOS.clear()
        programas._VISTA.clear()
        taller._ULTIMAS.clear()
        self.addCleanup(encargos.TODOS.clear)
        self.addCleanup(taller._ULTIMAS.clear)
        self.addCleanup(programas._VISTA.clear)

    def monta(self, *respuestas, **kw):
        self.red = Red(*respuestas)
        self.principal = agente.Agente(cliente=self.red.cliente(), **kw)
        encargos.conecta(lambda: self.principal)
        return herramientas.por_nombre()["modelar_aparte"]

    @contextlib.contextmanager
    def sketchup(self, nuevo):
        """SketchUp conectado y con un modelo listo."""
        with mock.patch.object(llaves, "lee", return_value={"puesta": True}), \
                mock.patch.object(abre_sketchup, "prepara", return_value={"proceso": 7, "modelo": "Casa", "nuevo": nuevo}) as prepara:
            yield prepara

    def acaba(self, plazo=20.0):
        tope = time.monotonic() + plazo
        while time.monotonic() < tope:
            visto = encargos.vistos()
            if visto and visto[0]["como"] != "marcha":
                e = encargos.TODOS[-1]
                return {**visto[0], **({"maqueta": maquetas.lee(e.maqueta)} if e.maqueta else {})}
            time.sleep(0.01)
        self.fail(f"no ha acabado: {encargos.vistos()}")

    def dicho(self, pedido, n=-1):
        """Lo ultimo que se le ha dicho a Claude en ese pedido: su texto, y cuantas imagenes lleva."""
        bloques = pedido["messages"][n]["content"]
        return "\n".join(b["text"] for b in bloques if b["type"] == "text"), sum(b["type"] == "image" for b in bloques)

    def boceta(self, n, **a):
        return respuesta([U(n, "boceto", a)], "tool_use")

    def dicta(self, n, vale, *arreglos):
        return respuesta([U(n, "veredicto", {"vale": vale, "arreglos": list(arreglos), "resumen": "Se parece."})], "tool_use")


class PedirTests(Caso):
    def test_a_poor_drawing_goes_back_with_what_to_fix_and_only_then_reaches_the_person(self):
        mano = self.monta(self.boceta(1, nombre="Caldera", piezas=[CAJA]), respuesta([T("Caldera de 450 por 763.")]),
                          self.dicta(2, False, "Le falta el mando del frontal"), respuesta([T("Listo.")]),
                          self.boceta(3, base="PONER", piezas=[MANDO]), respuesta([T("Caldera de 450 por 763, con su mando.")]),
                          self.dicta(4, True), respuesta([T("Listo.")]))
        de_verdad = encargos.modela.Pareja._boceta      # el numero del boceto se sabe al hacerlo
        with mock.patch.object(encargos.modela.Pareja, "_boceta", lambda yo, a: de_verdad(
                yo, {**a, "base": yo.ultimo["boceto"]} if a.get("base") else a)):
            self.assertIn("no lo pongas tú", mano.hace({"que": "La caldera mural del plano, con detalle", "titulo": "Caldera"}))
            hecho = self.acaba()
        self.assertEqual((hecho["como"], hecho["maqueta"]["vale"], hecho["maqueta"]["revisado"], hecho["maqueta"]["pegas"]), ("hecho", True, True, []))
        self.assertIn("con su mando", hecho["dice"])
        self.assertEqual(hecho["maqueta"]["medidas"], "450 × 365 × 763")
        p = self.red.pedidos
        self.assertEqual(len(p), 8)
        # Quien revisa no sabe lo que dijo quien dibuja: le llega lo que se pidio y el dibujo.
        texto, fotos = self.dicho(p[2])
        self.assertIn("La caldera mural del plano, con detalle", texto)
        self.assertNotIn("Caldera de 450 por 763.", json.dumps(p[2]["messages"], ensure_ascii=False))
        self.assertEqual(fotos, 1)
        self.assertEqual({t.get("name") for t in p[2]["tools"]} - {"web_search"}, {"mirar_web", "ver_boceto", "veredicto"})
        self.assertIn("Le falta el mando del frontal", self.dicho(p[4])[0])
        self.assertEqual(self.dicho(p[6])[1], 1, "lo vuelve a mirar corregido")
        self.assertAlmostEqual(nube.gasto()["usd"], hecho["usd"], places=3)

    def test_a_dimension_that_does_not_match_goes_back_even_if_it_looks_fine(self):
        cota = {"que": "Ancho", "mm": 460, "eje": "x", "de": "manual, p. 12"}
        mano = self.monta(self.boceta(1, nombre="Caldera", piezas=[CAJA], cotas=[cota]), respuesta([T("Hecha.")]), self.dicta(2, True), respuesta([T("Listo.")]),
                          self.boceta(3, base="PONER", piezas=[{"nombre": CAJA["nombre"], "medidas": [460, *CAJA["medidas"][1:]]}]), respuesta([T("Corregida.")]),
                          self.dicta(4, True), respuesta([T("Listo.")]))
        de_verdad = encargos.modela.Pareja._boceta
        with mock.patch.object(encargos.modela.Pareja, "_boceta", lambda yo, a: de_verdad(yo, {**a, "base": yo.ultimo["boceto"]} if a.get("base") else a)):
            mano.hace({"que": "Una caldera mural", "titulo": "Caldera"})
            hecho = self.acaba()
        dice = "Ancho: la ficha dice 460 mm y el modelo mide 450 mm"
        p = self.red.pedidos
        self.assertIn(dice, json.dumps(p[1]["messages"], ensure_ascii=False), "a quien dibuja, con el propio boceto")
        self.assertIn("NO CUADRA. " + dice, self.dicho(p[2])[0], "a quien revisa, sin tener que medirlo a ojo")
        self.assertIn(dice, self.dicho(p[4])[0], "y se devuelve aunque lo haya dado por bueno")
        self.assertIn("cuadran: Ancho: 460 mm", self.dicho(p[6])[0])
        self.assertEqual((hecho["como"], hecho["maqueta"]["vale"], hecho["maqueta"]["cotas"]),
                         ("hecho", True, [{"que": "Ancho", "mm": 460, "hay": 460, "bien": True, "de": "manual, p. 12"}]))

    def test_neither_of_them_can_touch_the_model_or_ask_for_permission(self):
        mano = self.monta(self.boceta(1, nombre="Caja", piezas=[CAJA]), respuesta([T("Hecha.")]), self.dicta(2, True), respuesta([T("Listo.")]))
        with mock.patch.object(programas, "usa") as usa:
            mano.hace({"que": "Una caja de registro sencilla", "titulo": "Caja"})
            self.acaba()
        usa.assert_not_called()
        suyas = {t.get("name") for t in self.red.pedidos[0]["tools"]} - {"web_search"}
        self.assertEqual(suyas, {"boceto", "leer_pagina", "mirar_web", "guardar_catalogo", "buscar_archivos", "leer_archivo", "mirar_archivo"})
        catalogo = herramientas.por_nombre()
        self.assertFalse([n for n in suyas - {"boceto"} if catalogo[n].permiso])
        texto = self.dicho(self.red.pedidos[0], 0)[0]
        self.assertIn("Dibuja, mira y corrige", texto, "lleva las instrucciones de modelar")

    def test_the_photos_the_person_sent_and_those_found_reach_the_one_who_reviews(self):
        taller._ULTIMAS.update(cuando=time.monotonic(), van=[{"n": 1, "nombre": "caldera.png", "tipo": "image/png", "datos": PNG}])
        paginas.conoce("https://fabricante.example/ficha.pdf")
        foto = [T("Página 4"), {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": encargos.modela.base64.b64encode(PNG).decode()}}]
        mano = self.monta(respuesta([U(1, "mirar_web", {"direccion": "https://fabricante.example/ficha.pdf"}),
                                     U(2, "mirar_web", {"direccion": "https://nadie-la-ha-dicho.example/x"})], "tool_use"),
                          self.boceta(3, nombre="Caldera", piezas=[CAJA]), respuesta([T("Hecha.")]), self.dicta(4, True), respuesta([T("Listo.")]))
        with mock.patch.object(paginas, "mira", return_value=foto) as mira:
            mano.hace({"que": "Esta caldera de la foto", "titulo": "Caldera"})
            self.acaba()
        self.assertEqual(mira.call_count, 1, "una dirección que no ha salido en ninguna búsqueda no se abre")
        self.assertEqual(self.dicho(self.red.pedidos[0], 0)[1], 1)
        texto, fotos = self.dicho(self.red.pedidos[3])
        self.assertEqual(fotos, 3, "la de la persona, la de la ficha y el dibujo")

    def test_it_can_start_from_an_earlier_sketch(self):
        mano = self.monta(self.boceta(1, nombre="Caldera", piezas=[CAJA]), respuesta([T("Hecha.")]), self.dicta(2, True), respuesta([T("Listo.")]),
                          respuesta([T("Ya estaba bien.")]), self.dicta(3, True), respuesta([T("Listo.")]))
        mano.hace({"que": "Una caldera mural", "titulo": "Caldera"})
        cual = self.acaba()["maqueta"]["boceto"]
        mano.hace({"que": "Lo mismo, más ancho", "titulo": "Caldera ancha", "boceto": cual})
        self.assertEqual(self.acaba()["maqueta"]["boceto"], cual)
        self.assertIn(f"el {cual}: parte de él", self.dicho(self.red.pedidos[4], 0)[0])

    def test_it_can_take_the_place_of_one_already_in_the_model(self):
        mano = self.monta(self.boceta(1, nombre="Caja", piezas=[CAJA]), respuesta([T("Hecha.")]), self.dicta(2, True), respuesta([T("Listo.")]))
        with self.assertRaises(Fallo):
            mano.hace({"que": "Una caja de registro sencilla", "titulo": "Caja", "sustituye": "el de antes"})
        mano.hace({"que": "Una caja de registro sencilla", "titulo": "Caja", "sustituye": 412})
        cual = self.acaba()["maqueta"]["id"]
        with self.sketchup(nuevo=False) as prepara, mock.patch.object(programas, "usa", return_value="{}") as usa:
            maquetas.pon(cual)
        prepara.assert_called_once_with("Caja", True)
        self.assertEqual(usa.call_args.args[0]["datos"]["sustituye"], 412)

    def test_the_fast_model_never_draws(self):
        mano = self.monta(self.boceta(1, nombre="Caja", piezas=[CAJA]), respuesta([T("Hecha.")]), self.dicta(2, True), respuesta([T("Listo.")]),
                          modelo=nube.RAPIDO)
        mano.hace({"que": "Una caja de registro sencilla", "titulo": "Caja"})
        self.acaba()
        self.assertEqual({p["model"] for p in self.red.pedidos}, {nube.CAPAZ})


class AcabarTests(Caso):
    def test_running_out_of_money_still_hands_over_what_there_is_and_says_so(self):
        lugar.ajusta(tope_modelo=0.25)
        caro = respuesta([U(1, "boceto", {"nombre": "Caldera", "piezas": [CAJA]})], "tool_use", {"output_tokens": 20_000})
        mano = self.monta(caro, respuesta([T("No debería llegar.")]))
        mano.hace({"que": "Una caldera mural", "titulo": "Caldera"})
        hecho = self.acaba()
        self.assertEqual((hecho["como"], hecho["maqueta"]["vale"], hecho["maqueta"]["revisado"]), ("medias", False, False))
        self.assertIn("tope de gasto", hecho["dice"])
        self.assertEqual(len(self.red.pedidos), 1)

    def test_if_claude_fails_halfway_the_drawing_is_not_lost(self):
        mano = self.monta(respuesta([U(1, "boceto", {"nombre": "Caldera", "piezas": [CAJA]})], "tool_use"), 400)
        mano.hace({"que": "Una caldera mural", "titulo": "Caldera"})
        hecho = self.acaba()
        self.assertEqual((hecho["como"], hecho["maqueta"]["vale"], hecho["maqueta"]["revisado"]), ("medias", False, False))
        self.assertIn("Se ha cortado a medias", hecho["dice"])

    def test_without_a_drawing_it_says_it_could_not(self):
        mano = self.monta(respuesta([T("No encuentro ese modelo.")]))
        mano.hace({"que": "El equipo XYZ que no existe", "titulo": "XYZ"})
        hecho = self.acaba()
        self.assertEqual((hecho["como"], "maqueta" in hecho), ("fallo", False))
        self.assertIn("No encuentro ese modelo", hecho["dice"])

    def test_what_still_looks_wrong_is_told(self):
        mano = self.monta(self.boceta(1, nombre="Caldera", piezas=[CAJA]), respuesta([T("Hecha.")]),
                          *[r for n in (2, 4, 6) for r in (self.dicta(n, False, "El frontal es plano"), respuesta([T("Listo.")]), respuesta([T("Corregida.")]))][:-1])
        mano.hace({"que": "Una caldera mural", "titulo": "Caldera"})
        hecho = self.acaba()
        self.assertEqual((hecho["como"], hecho["maqueta"]["pegas"], hecho["maqueta"]["vale"]), ("medias", ["El frontal es plano"], False))
        self.assertIn("aún le ve pegas", hecho["dice"])

    def test_the_click_puts_exactly_that_sketch(self):
        mano = self.monta(self.boceta(1, nombre="Caja", piezas=[CAJA]), respuesta([T("Hecha.")]), self.dicta(2, True), respuesta([T("Listo.")]))
        mano.hace({"que": "Una caja de registro sencilla", "titulo": "Caja"})
        m = self.acaba()["maqueta"]
        self.assertTrue(maquetas.imagen(m["id"]).startswith(b"\x89PNG"))
        with self.assertRaises(Fallo) as fallo:               # sin conectar no se abre nada: se dice donde se conecta
            maquetas.pon(m["id"])
        self.assertIn("«Conexiones»", str(fallo.exception))
        with self.sketchup(nuevo=False), mock.patch.object(programas, "usa", return_value="{}") as usa:
            puesta = maquetas.pon(m["id"])
        self.assertEqual((puesta["como"], puesta["modelo"], puesta["nuevo"], puesta["abiertas"]), ("puesta", "Casa", False, ""))
        usa.assert_called_once_with({"programa": "sketchup", "herramienta": "crear_equipo", "datos": {"boceto": m["boceto"], "ventana": 7}})
        aviso = encargos.acabados()[0]
        self.assertNotIn("piezas", aviso["maqueta"], "la geometría va por su ruta")
        json.dumps(aviso)
        self.assertEqual(programas._VISTA["accion"], "boceto", "se ha visto cómo iba quedando")


class TopeTests(Caso):
    def test_with_the_month_spent_claude_is_not_called(self):
        self.monta(respuesta([T("Hola.")]))
        lugar.ajusta(tope_mes=10)
        nube.apunta(9.99)
        self.principal.turno("Hola", lambda _e: None)
        nube.apunta(0.02)
        with self.assertRaises(Fallo) as mal:
            self.principal.turno("¿Sigues?", lambda _e: None)
        self.assertEqual(mal.exception.code, "TOPE_MES")
        self.assertIn("10 dólares", str(mal.exception))
        self.assertEqual(len(self.red.pedidos), 1)
        nube.pon_topes({"tope_mes": "20"})
        nube.deja()

    def test_it_warns_once_before_and_once_when_reached(self):
        self.assertEqual(nube.aviso_tope(), "", "sin tope no hay nada que decir")
        lugar.ajusta(tope_mes=10)
        nube.apunta(7.9)
        self.assertEqual(nube.aviso_tope(), "")
        nube.apunta(0.2)
        self.assertIn("8,10 dólares", nube.aviso_tope())
        self.assertEqual(nube.aviso_tope(), "")
        nube.apunta(2)
        self.assertIn("He llegado al tope", nube.aviso_tope())
        self.assertEqual(nube.aviso_tope(), "")
        lugar.ajusta(tope_mes=12)
        self.assertIn("de los 12 dólares", nube.aviso_tope(), "con otro tope se vuelve a avisar")

    def test_the_limits_are_checked_and_the_monthly_one_can_be_removed(self):
        self.assertEqual(nube.topes(), {"mes": None, "modelo": 3.0, "encargo": 1.0, "gastado": 0.0})
        self.assertEqual(nube.pon_topes({"tope_mes": "49,5 $", "tope_modelo": 5})["mes"], 49.5)
        self.assertEqual(nube.topes()["modelo"], 5.0)
        self.assertIsNone(nube.pon_topes({"tope_mes": ""})["mes"])
        for mal in ("mucho", "-3", "nan", "0.2", 1e9):
            with self.assertRaises(Fallo):
                nube.pon_topes({"tope_mes": mal})


if __name__ == "__main__":
    unittest.main()
