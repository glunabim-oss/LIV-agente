"""BIMcollab, contra un BIMcollab de mentira: su puerta de entrada (OAuth) y sus incidencias.

Las formas salen de su centro de ayuda y del estándar BCF-API 2.1. Como sus propias páginas escriben los campos de
dos maneras (`guid` y `globalId`, `project_id` y `projectId`), el de mentira también. Lo que se vigila: que las llaves
no salgan de bimcollab.com ni a la ventana, que nunca se dé media lista, y que en BIMcollab no se escriba nada.
"""
import base64
import contextlib
import datetime as dt
import io
import json
import os
import socket
import threading
import time
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from unittest import mock

from nucleo import bcf, bimcollab, bimcollab_mcp, llaves, lugar, pc, programas, vuelta
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba, jpeg, llama_a, png

ABRE = bimcollab._abre               # la de verdad: la casa de pruebas la tapa
CASA, IDENT, SECRETO = "https://estudio.bimcollab.com", "cliente-liv", "secreto+de/prueba%"
HOY = dt.date.today()
P1, P2 = str(uuid.uuid4()), str(uuid.uuid4())
T = [str(uuid.UUID(int=n + 1)) for n in range(8)]
V1, V2, C1, C2 = (str(uuid.UUID(int=100 + n)) for n in range(4))
DUCTO, VIGA = "0aBcDeFgHiJkLmNoPqRs1$", "3_zYxWvUtSrQpOnMlKjIh2"


def hora(n: int, h: int = 15) -> str:
    return f"{(HOY + dt.timedelta(days=n)).isoformat()}T{h:02d}:00:00+00:00"


@contextlib.contextmanager
def en_zona(zona):
    """Con la hora de otro país. Windows no deja cambiarla a un proceso: allí se prueba con la suya."""
    if not hasattr(time, "tzset"):
        yield
        return
    with mock.patch.dict(os.environ, {"TZ": zona}):
        time.tzset()
        try:
            yield
        finally:
            pass
    time.tzset()


def espera(que, segundos=10):
    limite = time.monotonic() + segundos
    while not que():
        if time.monotonic() > limite:
            raise AssertionError("no llega")
        time.sleep(0.01)


class Papel(io.BytesIO):
    def __init__(self, dato: bytes, cabeceras=None):
        super().__init__(dato)
        self.headers = cabeceras or {}


class BIMcollab:
    """Su puerta (da llaves de una hora y gira la que renueva) y sus incidencias."""

    def __init__(self):
        self.pedidos, self.codigos, self.renueva, self.corta = [], {"codigo-bueno"}, "renueva-1", ""
        self.n = 0
        self.fallos: list = []                  # errores que da antes de contestar bien
        self.por_hoja, self.de_menos = 3, 0
        self.solo_cuerpo = False                # como si no entendiera el secreto en la cabecera
        self.datos = self.obra()

    def obra(self):
        camara = {"camera_view_point": {"x": 1.5, "y": 2, "z": 3}, "camera_direction": {"x": 0, "y": 1, "z": 0}, "camera_up_vector": {"x": 0, "y": 0, "z": 1}}
        temas = [
            {"guid": T[0], "index": 1, "title": "Ducto con viga", "topic_type": "Clash", "topic_status": "Active", "priority": "High", "labels": ["Clima"],
             "stage": "Fase 1", "assigned_to": "luis@ejemplo.test", "due_date": hora(-3), "creation_date": hora(-30), "creation_author": "ana@ejemplo.test",
             "modified_date": hora(-20), "comments_modified_date": hora(-2), "description": "Se cruzan", "custom_fields": {"Costo_Total": 12, "Área afectada": "Sala 2"}},
            {"guid": T[1], "index": 2, "title": "Falta apoyo", "topic_type": "Issue", "topic_status": "Resolved", "assigned_to": "ana@ejemplo.test",
             "due_date": hora(-1), "creation_date": hora(-25), "modified_date": hora(-1)},
            {"guid": T[2], "index": 3, "title": "Cerrada hace mucho", "topic_status": "Closed", "due_date": hora(-50), "creation_date": hora(-80), "modified_date": hora(-40)},
            {"guid": T[3], "index": 10, "title": "Nueva", "topic_status": "Active", "assigned_to": "fuera@ejemplo.test", "creation_date": hora(-1), "modified_date": hora(-1)},
            {"guid": T[4], "index": 5, "title": "Parada", "topic_status": "Active", "area": "Nivel 2", "creation_date": hora(-60), "modified_date": hora(-40)},
        ]
        return {
            "/projects": [{"projectId": P1, "name": "Hospital de Talca", "role": "Editor", "authorization": {"actions": [0]}},
                          {"project_id": P2, "name": "Hospital de Curicó"}],
            f"/projects/{P1}/extensions": {"topic_type": ["Clash", "Issue"], "topic_status": ["Active", "Resolved", "Closed"], "priority": ["High"], "stage": ["Fase 1"],
                                           "topic_label": ["Clima"], "team_members": [{"name": "Luis Ortega", "email": "luis@ejemplo.test", "role": "Editor", "company": {"name": "Hidrotec"}},
                                                                                     {"name": "Ana Ruiz", "email": "Ana@ejemplo.test"}, {"name": "Se fue", "email": "x@ejemplo.test", "is_deleted": True}]},
            f"/projects/{P1}/topics": temas,
            f"/projects/{P2}/extensions": {}, f"/projects/{P2}/topics": [],
            f"/projects/{P1}/topics/{T[0]}": temas[0],
            f"/projects/{P1}/topics/{T[0]}/comments": [
                {"globalId": C2, "date": hora(-2), "author": "luis@ejemplo.test", "comment": "Lo bajo", "viewpoint_guid": V2},
                {"guid": C1, "date": hora(-10), "author": "ana@ejemplo.test", "comment": "Míralo"}],
            # La principal no viene la primera.
            f"/projects/{P1}/topics/{T[0]}/viewpoints": [{"globalId": V2, "index": 0, "orthogonal_camera": {**camara, "view_to_world_scale": 9}},
                                                         {"guid": V1, "index": 1, "is_default": True, "perspective_camera": {**camara, "field_of_view": 50}}],
            f"/projects/{P1}/topics/{T[0]}/viewpoints/{V1}/selection": {"selection": [{"ifc_guid": DUCTO}, {"ifc_guid": "malo"}, {"ifc_guid": VIGA}]},
            f"/projects/{P1}/topics/{T[0]}/viewpoints/{V2}/selection": {"selection": [{"ifc_guid": VIGA}]},
            f"/projects/{P1}/topics/{T[0]}/viewpoints/{V1}/snapshot": png(), f"/projects/{P1}/topics/{T[0]}/viewpoints/{V2}/snapshot": jpeg(),
        }

    def falla(self, pedido, codigo, dato=b"{}"):
        raise urllib.error.HTTPError(pedido.full_url, codigo, "x", {}, io.BytesIO(dato))

    def open(self, pedido, timeout=None):
        self.pedidos.append(pedido)
        trozos = urllib.parse.urlsplit(pedido.full_url)
        if trozos.netloc != "estudio.bimcollab.com":
            raise AssertionError("ha salido a " + trozos.netloc)
        if trozos.path == "/bcf/bc_2.1/auth":
            return Papel(json.dumps({"oauth2_auth_url": CASA + "/identity/connect/authorize", "oauth2_token_url": CASA + "/identity/connect/token",
                                     "http_basic_supported": False}).encode())
        if trozos.path.startswith("/identity/connect/"):
            return self.puerta(pedido, trozos.path.rsplit("/", 1)[1])
        if pedido.get_method() != "GET":
            raise AssertionError("ha querido escribir en BIMcollab")
        if self.fallos:
            self.falla(pedido, self.fallos.pop(0), b'{"message": "no puedes"}')
        if pedido.get_header("Authorization") != "Bearer " + self.corta or not self.corta:
            self.falla(pedido, 401)
        dato = self.datos.get(urllib.parse.unquote(trozos.path).removeprefix("/bcf/bc_2.1"))
        if dato is None:
            self.falla(pedido, 404)
        if isinstance(dato, bytes):
            return Papel(dato)
        cabeceras = {}
        if trozos.path.endswith("/topics"):
            pide = dict(urllib.parse.parse_qsl(trozos.query))
            cabeceras["API-Result-TotalCount"] = str(len(dato))
            dato = dato[:len(dato) - self.de_menos][int(pide["$skip"]):][:min(int(pide["$top"]), self.por_hoja)]
        return Papel(json.dumps(dato).encode(), cabeceras)

    def puerta(self, pedido, que):
        campos = dict(urllib.parse.parse_qsl(pedido.data.decode()))
        en_cabecera = (pedido.get_header("Authorization") or "").removeprefix("Basic ")
        quien = base64.b64decode(en_cabecera).decode() if en_cabecera else f"{campos.get('client_id')}:{campos.get('client_secret')}"
        if quien != f"{IDENT}:{SECRETO}" or (self.solo_cuerpo and en_cabecera):
            self.falla(pedido, 401, b'{"error": "invalid_client"}')
        if que == "revocation":
            self.renueva = ""
            return Papel(b"")
        if campos["grant_type"] == "authorization_code":
            if campos["code"] not in self.codigos or len(campos["code_verifier"]) < 43 or campos["redirect_uri"] != "http://localhost:%d/Callback" % bimcollab.PUERTO:
                self.falla(pedido, 400, b'{"error": "invalid_grant"}')
            self.codigos.clear()
        elif not self.renueva or campos["refresh_token"] != self.renueva:
            self.falla(pedido, 400, b'{"error": "invalid_grant"}')
        self.n += 1
        self.corta, self.renueva = f"corta-{self.n}", f"renueva-{self.n + 1}"
        return Papel(json.dumps({"access_token": self.corta, "refresh_token": self.renueva, "expires_in": 3600, "token_type": "Bearer"}).encode())


class Caso(unittest.TestCase):
    def setUp(self):
        self.raiz = casa_de_prueba(self)
        self.suyo = BIMcollab()
        with socket.socket() as hueco:          # un puerto libre: en el equipo de pruebas el 5000 puede estar cogido
            hueco.bind(("127.0.0.1", 0))
            puerto = hueco.getsockname()[1]
        for parche in (mock.patch.object(bimcollab, "_abre", ABRE), mock.patch.object(urllib.request, "build_opener", lambda *a: self.suyo),
                       mock.patch.object(bimcollab, "PUERTO", puerto), mock.patch.object(pc, "carpeta", lambda n: self.raiz / "Documentos"),
                       mock.patch.object(bimcollab_mcp, "time", types.SimpleNamespace(sleep=lambda s: None, monotonic=time.monotonic))):
            parche.start()
            self.addCleanup(parche.stop)
        bimcollab.pon_cliente("estudio", IDENT, SECRETO)

    def con_permiso(self):
        bimcollab._guarda_permiso(self.suyo.renueva)

    def falla(self, codigo, hace, *args, **kw):
        with self.assertRaises(Fallo) as fallo:
            hace(*args, **kw)
        self.assertEqual(fallo.exception.code, codigo, str(fallo.exception))
        for secreto in (SECRETO, "corta-", "renueva-"):
            self.assertNotIn(secreto, str(fallo.exception))
        return str(fallo.exception)

    def vuelve(self, url, **cambia):
        """El navegador de la persona, cuando acepta. Va por un camino suyo: `build_opener` está tapado."""
        pide = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        trae = urllib.parse.urlencode({"state": pide["state"], "code": "codigo-bueno", **cambia})
        with socket.create_connection(("127.0.0.1", bimcollab.PUERTO), timeout=10) as hilo:
            hilo.sendall(f"GET /Callback?{trae} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
            dicho = b""
            while trozo := hilo.recv(65536):
                dicho += trozo
        return int(dicho.split()[1]), dicho.decode("utf-8"), pide


class PermisoTests(Caso):
    def test_the_person_accepts_in_her_browser_and_only_the_encrypted_key_is_kept(self):
        abiertas, hechas = [], []
        url = bimcollab.empieza(al_acabar=lambda: hechas.append(1), abre=abiertas.append)
        self.assertEqual(self.vuelve(url, state="otra")[0], 404, "una vuelta que LIV no ha pedido no vale")
        codigo, pagina, pide = self.vuelve(url)
        espera(lambda: hechas)
        self.assertEqual((codigo, abiertas, bimcollab.como_va()["estado"]), (200, [url], "hecho"))
        self.assertIn("ya tiene permiso", pagina)
        self.assertTrue(url.startswith(CASA + "/identity/connect/authorize?"))
        self.assertEqual((pide["scope"], pide["code_challenge_method"], pide["client_id"]), ("openid offline_access bcf", "S256", IDENT))
        self.assertTrue(pide["redirect_uri"].startswith("http://localhost:") and pide["redirect_uri"].endswith("/Callback"))
        self.assertNotIn(SECRETO, urllib.parse.unquote(url))
        guardado = lugar.CONEXIONES.read_text(encoding="utf-8") + lugar.BIMCOLLAB.read_text(encoding="utf-8")
        for secreto in (SECRETO, self.suyo.renueva, self.suyo.corta):
            self.assertNotIn(secreto, guardado)
        self.assertEqual(bimcollab._permiso(), self.suyo.renueva)

    def test_the_return_address_is_the_one_to_give_them(self):
        self.assertEqual(bimcollab.VUELTA, "http://localhost:5000/Callback")
        guia = (Path(__file__).parent.parent / "ui" / "conexiones.js").read_text(encoding="utf-8")
        self.assertIn(bimcollab.VUELTA, guia, "la guía dice la misma, letra por letra")

    def test_saying_no_is_said_and_a_second_try_replaces_the_first(self):
        primera = bimcollab.empieza(abre=lambda u: None)
        segunda = bimcollab.empieza(abre=lambda u: None)
        self.assertEqual(self.vuelve(primera)[0], 404, "la de antes ya no vale")
        self.vuelve(segunda, error="access_denied")
        espera(lambda: bimcollab.como_va()["estado"] == "fallo")
        self.assertIn("No le has dado permiso", bimcollab.como_va()["dice"])
        self.assertFalse(bimcollab.dado())

    def test_a_port_taken_by_another_program_is_explained(self):
        sin_esperar = types.SimpleNamespace(sleep=lambda s: None, time=time.time)
        with vuelta.Oido(("127.0.0.1", bimcollab.PUERTO), None), mock.patch.object(bimcollab, "time", sin_esperar):
            self.assertIn("Ciérralo", self.falla("BIMCOLLAB_PUERTO", bimcollab.empieza, abre=lambda u: None))
        self.assertEqual(bimcollab.como_va()["estado"], "fallo")

    def test_the_hour_key_is_renewed_and_the_renewing_one_changes_every_time(self):
        self.con_permiso()
        self.assertEqual([bimcollab.acceso(), bimcollab.acceso()], ["corta-1", "corta-1"], "mientras vale, no se pide otra")
        self.assertEqual(bimcollab._permiso(), "renueva-2")
        self.assertEqual(bimcollab.acceso(True), "corta-2")
        bimcollab._ACCESO[1] = 0
        self.assertEqual((bimcollab.acceso(), bimcollab._permiso()), ("corta-3", "renueva-4"))

    def test_a_secret_that_does_not_fit_in_the_header_goes_in_the_body(self):
        self.con_permiso()
        self.suyo.solo_cuerpo = True
        self.assertEqual(bimcollab.acceso(), "corta-1")
        self.assertIsNone(self.suyo.pedidos[-1].get_header("Authorization"))

    def test_a_permission_that_ran_out_is_forgotten_and_a_wrong_client_is_not(self):
        self.con_permiso()
        self.suyo.renueva = "otra"
        self.assertIn("30 días", self.falla("BIMCOLLAB_CADUCA", bimcollab.acceso))
        self.assertFalse(bimcollab.dado())
        self.con_permiso()
        llaves.pon("bimcollab", "secreto", "el-que-no-es")
        self.falla("BIMCOLLAB_CLIENTE", bimcollab.acceso)
        self.assertTrue(bimcollab.dado(), "el permiso puede seguir siendo bueno")

    def test_taking_it_away_asks_them_to_cancel_it_and_says_if_it_could_not(self):
        self.con_permiso()
        self.assertTrue(bimcollab.quita())
        self.assertEqual((self.suyo.renueva, bimcollab.dado(), bimcollab.hay_cliente()), ("", False, True))
        self.assertTrue(self.suyo.pedidos[-1].full_url.endswith("/connect/revocation"))
        self.suyo.renueva = "renueva-9"
        self.con_permiso()
        with mock.patch.object(self.suyo, "open", side_effect=urllib.error.URLError("sin red")):
            self.assertFalse(bimcollab.quita())
        self.assertFalse(bimcollab.dado(), "aquí ya no queda")

    def test_only_a_space_of_bimcollab_is_taken_and_no_jump_is_followed(self):
        for dicho in ("estudio", "https://Estudio.bimcollab.com/webapp/Issues?x=1", "estudio.bimcollab.com"):
            self.assertEqual(bimcollab.espacio(dicho), CASA)
        for malo in ("", "estudio.bimcollab.com.malo.test", "malo.test", "-x", "a b", "yo:clave@estudio.bimcollab.com"):
            self.falla("BIMCOLLAB_ESPACIO", bimcollab.espacio, malo)
        self.assertFalse(bimcollab.es_suya("http://estudio.bimcollab.com/x"))
        self.assertFalse(bimcollab.es_suya("https://estudio.bimcollab.com:8443/x"))
        self.assertIsNone(bimcollab._Quieto().redirect_request(None, None, 302, "", {}, CASA))
        with mock.patch.object(self.suyo, "open", return_value=Papel(b'{"oauth2_auth_url": "https://malo.test/a", "oauth2_token_url": "https://malo.test/t"}')):
            self.falla("BIMCOLLAB_RARO", bimcollab.empieza, abre=lambda u: self.fail("ha abierto otra dirección"))


class IncidenciasTests(Caso):
    def setUp(self):
        super().setUp()
        self.con_permiso()

    def test_the_summary_adds_up_page_by_page(self):
        dado = bimcollab_mcp.resumen("talca")
        self.assertEqual((dado["incidencias"], dado["sin_cerrar"], dado["cerradas"], dado["vencidas"]), (5, 4, 1, 1), "la resuelta espera el visto bueno: no está vencida")
        self.assertEqual(dado["resueltas_fuera_de_plazo"], 1)
        self.assertEqual(dado["por_estado"], {"Active": 3, "Resolved": 1, "Closed": 1})
        self.assertEqual((dado["sin_fecha_limite"], dado["sin_mover_en_14_dias"], dado["creadas_en_7_dias"]), (2, 1, 1), "un comentario reciente también la mueve")
        self.assertEqual(dado["sin_cerrar_por_asignada"], {"Luis Ortega": 1, "Ana Ruiz": 1, "fuera@ejemplo.test": 1, "(sin dato)": 1})
        self.assertGreater(sum(p.full_url.split("?")[0].endswith("/topics") for p in self.suyo.pedidos), 1, "eran varias hojas")

    def test_half_a_list_is_never_given(self):
        self.suyo.de_menos = 2
        self.assertIn("5 incidencias y solo ha dado 3", self.falla("BIMCOLLAB_MEDIAS", bimcollab_mcp.resumen, "talca"))
        self.suyo.de_menos = 0
        with mock.patch.object(bimcollab_mcp, "PLAZO", -1):
            self.falla("BIMCOLLAB_LENTO", bimcollab_mcp.incidencias, "talca")
        self.assertEqual(bimcollab_mcp.resumen("Curicó")["incidencias"], 0, "un proyecto vacío son cero, no un error")

    def test_filters(self):
        cuales = lambda **f: [i["numero"] for i in bimcollab_mcp.incidencias("talca", **f)["incidencias"]]      # noqa: E731
        self.assertEqual(cuales(), ["1", "3", "2", "5", "10"], "las vencidas primero, y después por fecha y por número")
        self.assertEqual(cuales(estado="cerradas"), ["3"])
        self.assertEqual(cuales(estado="abiertas"), ["1", "2", "5", "10"])
        self.assertEqual(cuales(estado="resolved"), ["2"])
        self.assertEqual((cuales(asignada="ortega"), cuales(asignada="luis@ejemplo.test"), cuales(asignada="fuera@")), (["1"], ["1"], ["10"]))
        self.assertEqual((cuales(tipo="clash"), cuales(hito="nivel 2"), cuales(texto="apoyo")), (["1"], ["5"], ["2"]))
        self.assertEqual(cuales(desde=(HOY - dt.timedelta(days=3)).isoformat()), ["1", "2", "10"])
        self.falla("BIMCOLLAB_FECHA", bimcollab_mcp.incidencias, "talca", desde="ayer")

    def test_one_issue_comes_with_its_talk_its_objects_and_its_own_fields(self):
        una = bimcollab_mcp.incidencia("talca", "#1")
        self.assertEqual([c["dice"] for c in una["comentarios"]], ["Míralo", "Lo bajo"], "en orden de fecha")
        self.assertEqual((una["objetos"], una["capturas"], una["campos"]), ([DUCTO, VIGA], 2, {"Costo_Total": "12", "Área afectada": "Sala 2"}))
        self.assertEqual(bimcollab_mcp.foto("talca", "1"), (png(), "png"), "la principal es la 1")
        self.assertEqual(bimcollab_mcp.foto("talca", "1", 2)[1], "jpeg")
        self.falla("BIMCOLLAB_FOTO", bimcollab_mcp.foto, "talca", "1", 3)
        self.falla("BIMCOLLAB_INCIDENCIA", bimcollab_mcp.incidencia, "talca", "77")
        self.falla("BIMCOLLAB_PROYECTO", bimcollab_mcp.incidencia, "hospital", "1")

    def test_the_options_of_a_project_and_only_the_people_who_are_still_there(self):
        dado = bimcollab_mcp.opciones("talca")
        self.assertEqual((dado["estados"], dado["tipos"]), (["Active", "Resolved", "Closed"], ["Clash", "Issue"]))
        self.assertEqual([m["nombre"] for m in dado["equipo"]], ["Luis Ortega", "Ana Ruiz"])
        self.assertEqual(dado["equipo"][0]["empresa"], "Hidrotec")

    def test_issues_go_into_a_file_that_keeps_who_they_are(self):
        dado = bimcollab_mcp.bajar_bcf("talca", ["1"])
        ruta = Path(dado["guardado_en"])
        self.assertEqual((ruta.parent, ruta.suffix), (self.raiz / "Documentos" / "LIV" / "BIMcollab", ".bcf"))
        crudo = ruta.read_bytes()
        leido = bcf.lee(crudo)
        una, = leido["incidencias"]
        self.assertEqual((leido["proyecto"], una["guid"], una["numero"], una["clase"], una["estado"], una["etapa"], una["la_creo"], una["asignada"]),
                         ("Hospital de Talca", T[0], "1", "Clash", "Active", "Fase 1", "ana@ejemplo.test", "luis@ejemplo.test"))
        self.assertEqual((una["objetos"], una["vistas"][0]["guid"], [c["dice"] for c in una["comentarios"]]), ([DUCTO, VIGA], V1, ["Míralo", "Lo bajo"]))
        self.assertEqual(una["vistas"][0]["camara"]["ojo"], [1.5, 2, 3])
        self.assertEqual(bcf.imagen(crudo, una)[0], png())
        self.assertEqual(una["creada"], hora(-30))
        self.falla("BIMCOLLAB_NADA", bimcollab_mcp.bajar_bcf, "talca", None, "no hay ese estado")
        with mock.patch.object(bimcollab_mcp, "BCF_CABEN", 1):
            self.falla("BIMCOLLAB_MUCHAS", bimcollab_mcp.bajar_bcf, "talca", ["1", "2"])

    def test_an_issue_without_views_is_kept_too(self):
        for n in (1, 3, 4):
            self.suyo.datos.update({f"/projects/{P1}/topics/{T[n]}/viewpoints": [], f"/projects/{P1}/topics/{T[n]}/comments": []})
        dado = bimcollab_mcp.bajar_bcf("talca")
        self.assertEqual(dado["incidencias"], 4, "de fábrica, las que están sin cerrar")

    def test_every_request_is_a_get_with_the_key_in_its_header(self):
        bimcollab_mcp.incidencia("talca", "1")
        for pedido in self.suyo.pedidos:
            if "/identity/" in pedido.full_url or pedido.full_url.endswith("/auth"):
                continue
            self.assertEqual((pedido.get_method(), pedido.get_header("Authorization")), ("GET", "Bearer corta-1"))
            self.assertNotIn("corta-1", pedido.full_url)

    def test_an_expired_key_is_renewed_once_and_the_rest_is_put_in_words(self):
        bimcollab.acceso()
        self.suyo.corta = "otra"                                 # la que tiene LIV deja de valer antes de tiempo
        self.assertEqual(len(bimcollab_mcp.proyectos()["proyectos"]), 2)
        self.suyo.fallos = [429, 429, 500]
        bimcollab_mcp._GUARDADO.clear()
        self.assertIn("no puedes", self.falla("BIMCOLLAB_ERROR", bimcollab_mcp.proyectos))
        for codigos, nuestro in (([429] * 4, "BIMCOLLAB_DESPACIO"), ([403], "BIMCOLLAB_PERMISO"), ([401, 401], "BIMCOLLAB_CADUCA")):
            self.suyo.fallos = list(codigos)
            self.falla(nuestro, bimcollab_mcp.proyectos)
        self.assertFalse(bimcollab.dado(), "«Conectar» tiene que volver a abrir el navegador, no a probar el que no vale")
        self.con_permiso()
        bimcollab.acceso()
        with mock.patch.object(self.suyo, "open", return_value=Papel(b"<html>")):
            self.falla("BIMCOLLAB_RARO", bimcollab_mcp.proyectos)

    def test_a_deadline_is_the_same_day_wherever_the_person_is(self):
        """Lo mandan como medianoche en Londres. En Chile esa hora es del día de antes."""
        for texto in ("2026-12-26T00:00:00+00:00", "2026-12-26T00:00:00Z", "2026-12-26T00:00:00", "2026-12-26T00:00:00.000+00:00", "2026-12-26"):
            for zona in ("America/Santiago", "Europe/Madrid", "UTC"):
                with self.subTest(texto=texto, zona=zona), en_zona(zona):
                    self.assertEqual(bimcollab_mcp._fecha(texto), "2026-12-26")
        self.assertEqual(bimcollab_mcp._fecha("cuando sea"), "")
        with en_zona("America/Santiago"):
            self.assertEqual(bimcollab_mcp._fecha("2026-12-26T03:00:00Z"), "2026-12-26", "la medianoche de Chile, escrita en hora de Londres")
            hoy = dt.date.today().isoformat()
            self.suyo.datos[f"/projects/{P1}/topics"][0]["due_date"] = hoy + "T00:00:00+00:00"
            una = next(i for i in bimcollab_mcp.incidencias("talca")["incidencias"] if i["numero"] == "1")
            self.assertEqual((una["vence"], "vencida" in una), (hoy, False), "la que vence hoy no está vencida")

    def test_a_long_talk_keeps_the_newest_and_its_objects(self):
        hilo = f"/projects/{P1}/topics/{T[0]}/comments"
        self.suyo.datos[hilo] = [{"guid": str(uuid.UUID(int=500 + n)), "date": hora(-20 + n // 2, 1 + n % 2), "author": "ana@ejemplo.test", "comment": f"{n} " + "x" * 1500}
                                 for n in range(25)]
        una = bimcollab_mcp.incidencia("talca", "1")
        self.assertLessEqual(len(json.dumps(una, ensure_ascii=False)), programas.CABE)
        self.assertTrue(una["comentarios"][-1]["dice"].startswith("24 "))
        self.assertEqual((una["comentarios_anteriores"] + len(una["comentarios"]), una["objetos"]), (25, [DUCTO, VIGA]))

    def test_the_fields_of_the_company_come_with_their_name(self):
        self.suyo.datos[f"/projects/{P1}/topics/{T[0]}"]["custom_fields"] = {"11": "1", "12": "350", "13": "x"}
        self.suyo.datos[f"/projects/{P1}/extensions"]["fields"] = [{"index": 11, "label": "Disciplina", "values": [{"value": "1", "label": "Clima"}]},
                                                                   {"fieldIndex": 12, "customLabel": "Costo en UF"}]
        self.assertEqual(bimcollab_mcp.incidencia("talca", "1")["campos"], {"Disciplina": "Clima", "Costo en UF": "350", "campo 13 (sin nombre)": "x"})
        self.assertEqual(bimcollab_mcp.opciones("talca")["campos_propios"], ["Disciplina", "Costo en UF"])

    def test_a_picture_cut_halfway_is_not_put_in_the_file(self):
        class Cortado(Papel):
            length = 900
        abre = self.suyo.open
        with mock.patch.object(self.suyo, "open", lambda p, timeout=None: Cortado(png()) if p.full_url.endswith("snapshot") else abre(p, timeout)):
            self.falla("BIMCOLLAB_MEDIAS", bimcollab_mcp.foto, "talca", "1")
            self.falla("BIMCOLLAB_MEDIAS", bimcollab_mcp.bajar_bcf, "talca", ["1"])
        self.assertEqual(list((self.raiz / "Documentos").rglob("*.bcf")), [])

    def test_a_slow_file_is_left_and_said_and_nothing_is_kept(self):
        bimcollab_mcp.incidencias("talca")                       # la lista ya está; lo lento es lo demás
        with mock.patch.object(bimcollab_mcp, "PLAZO", -1):
            self.assertIn("No he guardado nada", self.falla("BIMCOLLAB_LENTO", bimcollab_mcp.bajar_bcf, "talca", ["1"]))
        self.assertEqual(list((self.raiz / "Documentos").rglob("*.bcf")), [])

    def test_what_does_not_go_in_the_file_is_counted(self):
        dado = bimcollab_mcp.bajar_bcf("talca", ["1"])
        self.assertEqual(dado["vistas_que_no_van"], 1)
        self.assertIn("planos de corte", dado["ojo"])

    def test_checking_the_connection_really_asks(self):
        bimcollab_mcp.proyectos()
        self.suyo.fallos = [500]
        self.falla("BIMCOLLAB_ERROR", bimcollab_mcp.proyectos)

    def test_another_assistant_that_renews_at_the_same_time_does_not_cost_the_permission(self):
        """Dos procesos con la misma llave: el que llega tarde vale con la que ha dejado el otro."""
        pide = bimcollab._pide

        def tarde(url, campos, *mas):
            if campos.get("refresh_token") == "renueva-1" and self.suyo.renueva == "renueva-1":
                self.suyo.renueva = "la-del-otro"
                bimcollab._guarda_permiso("la-del-otro")
            return pide(url, campos, *mas)
        with mock.patch.object(bimcollab, "_pide", tarde):
            self.assertTrue(bimcollab.acceso().startswith("corta-"))
        self.assertTrue(bimcollab.dado())

    def test_two_questions_at_once_renew_the_key_only_once(self):
        """Su llave de renovar cambia al usarla: pedirla dos veces a la vez dejaría una que ya no vale."""
        hilos = [threading.Thread(target=bimcollab_mcp.proyectos) for _ in range(6)]
        [h.start() for h in hilos]
        [h.join(10) for h in hilos]
        self.assertEqual(self.suyo.n, 1)


class HerramientasTests(Caso):
    def test_every_tool_passes_each_field_to_its_place(self):
        try:
            su = bimcollab_mcp.servidor()
        except ImportError:
            self.skipTest("falta el paquete mcp")
        self.con_permiso()
        usa = lambda que, **datos: llama_a(su, que, **datos)      # noqa: E731
        numeros = lambda **f: [i["numero"] for i in usa("incidencias", proyecto="talca", **f)["incidencias"]]      # noqa: E731
        self.assertEqual(usa("proyectos")["espacio"], "estudio.bimcollab.com")
        self.assertEqual(usa("opciones", proyecto="talca")["prioridades"], ["High"])
        self.assertEqual(usa("resumen", proyecto="talca")["incidencias"], 5)
        self.assertEqual((numeros(estado="cerradas"), numeros(asignada="ortega"), numeros(tipo="clash"), numeros(hito="nivel 2"), numeros(texto="apoyo"),
                          numeros(vencidas=True)), (["3"], ["1"], ["1"], ["5"], ["2"], ["1"]))
        self.assertEqual((numeros(desde=(HOY - dt.timedelta(days=3)).isoformat()), numeros(tope=1), numeros(salta=4)), (["1", "2", "10"], ["1"], ["10"]))
        self.assertEqual(len(usa("incidencia", proyecto="talca", numero="1")["comentarios"]), 2)
        self.assertEqual(usa("foto", proyecto="talca", numero="1", cual=2), (jpeg(), "image/jpeg"))
        hecho = usa("bajar_bcf", proyecto="talca", numeros=["1"], nombre="Para obra")
        self.assertTrue(hecho["guardado_en"].endswith("Para obra.bcf"))


class PanelTests(Caso):
    def test_first_the_client_then_the_permission_and_nothing_secret_reaches_the_window(self):
        llaves.olvida("bimcollab")
        p = programas.POR_ID["bimcollab"]
        self.assertEqual(programas.falta(p), "cliente")
        for malo in ({"espacio": "", "cliente": IDENT, "secreto": SECRETO}, {"espacio": "estudio", "cliente": "", "secreto": SECRETO},
                     {"espacio": "estudio", "cliente": IDENT, "secreto": "con espacios"}):
            with self.assertRaises(Fallo):
                programas.desde_ventana({"programa": "bimcollab", "hace": "cliente", **malo})
        abiertas = []
        with mock.patch.object(bimcollab.webbrowser, "open", abiertas.append), mock.patch.object(programas, "_prueba"):
            programas.desde_ventana({"programa": "bimcollab", "hace": "cliente", "espacio": "estudio", "cliente": IDENT, "secreto": SECRETO})
            self.assertEqual(programas.falta(p), "permiso")
            espera(lambda: abiertas)
            self.vuelve(abiertas[0])
            espera(lambda: bimcollab.como_va().get("estado") == "hecho")
        self.assertEqual(programas.falta(p), "")
        todo = json.dumps(programas.panel(), ensure_ascii=False)
        for secreto in (SECRETO, IDENT, self.suyo.corta, self.suyo.renueva):
            self.assertNotIn(secreto, todo)
        self.assertEqual(programas._fila(p)["carpeta"], "estudio.bimcollab.com")
        self.assertEqual(programas.desconecta(p), "")
        self.assertEqual((programas.falta(p), self.suyo.renueva), ("cliente", ""), "aquí no queda nada suyo, y el permiso se anula allí")

    def test_changing_the_client_drops_the_permission_of_the_old_one(self):
        self.con_permiso()
        bimcollab.pon_cliente("otra-empresa", IDENT, SECRETO)
        self.assertFalse(bimcollab.dado())
        self.falla("BIMCOLLAB_SIN_PERMISO", bimcollab.acceso)

    def test_there_is_nothing_that_writes_in_bimcollab(self):
        try:
            import asyncio
            from mcp.server.mcpserver import MCPServer
        except ImportError:
            self.skipTest("falta el paquete mcp")
        su = bimcollab_mcp.servidor()
        self.assertIsInstance(su, MCPServer)
        todas = asyncio.run(su.list_tools())
        self.assertEqual({t.name for t in todas if not t.annotations.read_only_hint}, {"bajar_bcf"})
        self.assertEqual({t.name for t in todas} - {"bajar_bcf"}, set(programas.POR_ID["bimcollab"].lee))


if __name__ == "__main__":
    unittest.main()
