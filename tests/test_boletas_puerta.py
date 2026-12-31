"""Las boletas por la puerta de la ventana y con el permiso del agente: el camino entero, como lo recorre la persona."""
import json
import threading
import urllib.parse

from nucleo import agente, almacen, boletas, en_nube, historial, sii_simulado
from tests.apoyo import Red, respuesta
from tests.test_agente import usa
from tests import test_boletas, test_servidor


class PuertaTests(test_servidor.Caso):
    def setUp(self):
        super().setUp()
        test_boletas.Caso.el_dia(self, test_boletas.HOY)
        self.abre()

    def hoja(self):
        c, sale = self.dice("boletas", {"que": "prepara", "rut": "11.111.111-1", "nombre": "Acme", "glosa": "Planos", "bruto": "1.000.000", "modalidad": "receptor", "fecha": "2026-12-18"})
        self.assertEqual(c, 200, sale)
        c, sale = self.dice("boletas", {"que": "revisa", "accion": "emitir", "boleta": sale["preparada"]})
        self.assertEqual(c, 200, sale)
        return sale["hoja"]["huella"]

    def test_the_whole_walk_through_the_door(self):
        archivo = test_boletas.hoja(test_boletas.fila(41))
        cabeceras = {"X-Nombre": urllib.parse.quote("Informe año.txt"), "X-Para": "informe", "X-Cual": ""}
        self.assertEqual(self.pide("/api/boletas", archivo=archivo, mas=cabeceras, llave=False)[0], 403)
        c, _, crudo = self.pide("/api/boletas", archivo=archivo, mas=cabeceras)
        informe = json.loads(crudo)["informe"]
        self.assertEqual((c, informe["nombre"], informe["mes"]), (200, "Informe año.txt", "2026-12"))
        self.dice("boletas", {"que": "rut", "rut": "12.345.678-5"})
        self.assertEqual(self.dice("boletas", {"que": "importa", "clave": informe["clave"], "mes": "2026-12"})[1]["dice"], "Guardado: 1 nueva.")
        self.assertEqual(self.dice("escena", {"cual": "boletas", "mes": "2026-12"})[1]["boletas"][0]["folio"], 41)
        self.dice("boletas", {"que": "practica", "si": True})
        huella = self.hoja()
        c, sale = self.dice("boletas", {"que": "aprueba", "huella": huella})
        self.assertIn("900001", sale["dice"])
        self.assertEqual(self.dice("boletas", {"que": "aprueba", "huella": huella})[0], 409)
        self.assertEqual(self.dice("boletas", {"que": "nada_de_esto"})[0], 400)

    def test_a_double_click_from_two_windows(self):
        self.dice("boletas", {"que": "rut", "rut": "12.345.678-5"})
        self.dice("boletas", {"que": "practica", "si": True})
        huella, salen = self.hoja(), []
        hilos = [threading.Thread(target=lambda: salen.append(self.dice("boletas", {"que": "aprueba", "huella": huella})[0])) for _ in range(4)]
        [t.start() for t in hilos]
        [t.join(60) for t in hilos]
        self.assertEqual(sorted(salen), [200, 409, 409, 409])
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)

    def test_the_general_card_for_the_unknown_also_works_for_these(self):
        self.dice("boletas", {"que": "rut", "rut": "12.345.678-5"})
        self.dice("boletas", {"que": "practica", "si": True})
        sii_simulado.falla("corte_antes")
        c, sale = self.dice("boletas", {"que": "aprueba", "huella": self.hoja()})
        self.assertEqual(c, 502)
        self.assertEqual((historial.por_aclarar()[0]["lugar"], historial.por_aclarar()[0]["programa"]), ("boleta", "El SII de práctica"))
        c, sale = self.dice("aclara", {"id": historial.por_aclarar()[0]["id"], "como": "no_se_hizo"})
        self.assertEqual(c, 200, sale)
        self.assertNotIn("en_curso", boletas._todo()["borradores"][0])

    def test_the_server_in_the_cloud_does_not_have_them(self):
        self.assertNotIn("boletas", en_nube.RUTAS)


class PermisoTests(test_boletas.Caso):
    def test_the_agent_asks_and_the_click_is_what_issues(self):
        self.practica()
        b, visto = self.prepara(), []
        red = Red(respuesta([usa("emitir_boleta", {"boleta": b["id"]}, "u1")], "tool_use"), *[respuesta([{"type": "text", "text": "Hecho."}])] * 2)
        a = agente.Agente(cliente=red.cliente(), diario=False)
        a.turno("emite la de Acme", visto.append)
        tarjeta = next(e for e in visto if e["t"] == "permiso")
        self.assertEqual(sii_simulado._todo()["boletas"], [])
        self.assertIn("Su RUT: 11.111.111-1", json.dumps(tarjeta, ensure_ascii=False), "la persona lo ve entero")
        # Mientras la tarjeta espera, la boleta cambia: ese clic ya no vale.
        boletas.prepara({"bruto": 5000}, b["id"])
        a.decide(tarjeta["n"], True, visto.append)
        self.assertEqual(sii_simulado._todo()["boletas"], [])
        self.assertIn("ha cambiado desde que la aprobaste", json.dumps(red.pedidos[-1]["messages"], ensure_ascii=False))

    def test_a_yes_issues_once_and_claude_never_gets_the_ids(self):
        self.practica()
        b, visto = self.prepara(), []
        red = Red(respuesta([usa("boletas", {"que": "preparadas"}, "u0"), usa("emitir_boleta", {"boleta": b["id"]}, "u1")], "tool_use"), respuesta([{"type": "text", "text": "Hecho."}]), respuesta([{"type": "text", "text": "Hecho."}]))
        a = agente.Agente(cliente=red.cliente(), diario=False)
        a.turno("emite la de Acme", visto.append)
        a.decide(next(e for e in visto if e["t"] == "permiso")["n"], True, visto.append)
        self.assertEqual(len(sii_simulado._todo()["boletas"]), 1)
        self.assertEqual(almacen.lista(1)[0].op.estado, "completada")
        dicho = json.dumps([p["messages"] for p in red.pedidos], ensure_ascii=False)
        self.assertIn("900001", dicho)
        for privado in ("11.111.111", "11111111", "12345678", "12.345.678"):
            self.assertNotIn(privado, dicho)


if __name__ == "__main__":
    test_boletas.unittest.main()
