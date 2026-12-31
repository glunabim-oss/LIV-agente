"""El plano como estaba cuando lo observaron: se guarda al apuntar, y con el se dice que cambio aunque se guarde encima (nucleo/observado.py)."""
import os
import shutil
import time
from pathlib import Path
from unittest import mock

from nucleo import archivos, cierre, copia_plano, correo, coteja_plano, despacho, lugar, observado, pedidos, proyectos, rellena, respuestas, tareas
from nucleo.errores import Fallo
from tests.planos import Planos, bloque, planta, texto as letra
from tests.test_pedidos import leido
from tests.test_respuestas import Con as _Con

DIA = 86400


class Con(_Con):
    def setUp(self):
        super().setUp()
        self.obra = (self.disco / "Documents" / "Obras" / "Hospital").resolve()
        (self.obra / "Planos").mkdir(parents=True)
        proyectos.pon("Hospital de Talca", codigo="ID-0204", carpeta=str(self.obra))
        observado._PROBADO.clear()
        observado.despacho._VISTO.clear()
        pedidos._MIRADO_PLANOS[0] = -1000.0

    def plano(self, nombre, dias=5.0, dentro=b"AC1032 B"):
        ruta = self.obra / "Planos" / nombre
        ruta.write_bytes(dentro)
        os.utime(ruta, (time.time() - dias * DIA,) * 2)
        observado.despacho._VISTO.clear()
        return ruta

    def apuntado(self, **mas):
        """Con el clic de la ventana, que es el que guarda los planos."""
        return self.clic(self.con_uno(leido(**mas)))

    def clic(self, p):
        return pedidos.desde_ventana({"que": "apunta", "id": p["id"], "cuales": [0, 1], "proyecto": "", "para": ""})

    def ficha(self, p):
        return pedidos._uno(pedidos._todo(), p["id"])

    def copias(self):
        return sorted(r.name for r in copia_plano.carpeta().iterdir()) if copia_plano.carpeta().is_dir() else []


class GuardarTests(Con):
    def test_noting_them_keeps_the_plans_as_they_are(self):
        ruta = self.plano("CL-03_RevB.dwg", 9)
        self.plano("CL-03_RevA.dwg", 20, b"AC1032 A")
        self.plano("PLANTA.pdf", 9)
        antes = (ruta.read_bytes(), ruta.stat().st_mtime_ns)
        p = self.apuntado()
        self.assertEqual(p["copias"][0], "CL-03_RevB", "la revisión más alta, no la de antes")
        self.assertRegex(self.copias()[0], r"^CL-03_RevB · observado \d{4}-\d\d-\d\d \d{6}\.dwg$")
        self.assertEqual((ruta.read_bytes(), ruta.stat().st_mtime_ns), antes, "el suyo no se toca")
        self.assertEqual((copia_plano.carpeta() / self.copias()[0]).read_bytes(), b"AC1032 B")
        self.assertTrue(observado._todo()[p["id"]]["lista"])

    def test_only_those_they_name_and_never_what_they_sent(self):
        self.plano("CL-03_RevB.dwg", 9)
        self.plano("CL-09_RevB.dwg", 9, b"AC1032 otro")
        recibido = self.obra / observado.despacho.RECIBIDOS / "CL-03_RevZ.dwg"
        recibido.parent.mkdir(parents=True, exist_ok=True)
        recibido.write_bytes(b"AC1032 suyo")
        nombran = [{"texto": "Acotar", "donde": "CL-03", "urge": False}, {"texto": "Corregir", "donde": "CL-03", "urge": False}]
        p = {"id": "x", "proyecto": proyectos.nombres()[0], "cuando": "lun 28/12/2099 10:00", "puntos": nombran}
        observado.despacho._VISTO.clear()
        self.assertEqual([r.name for r in observado._cuales(p)], ["CL-03_RevB.dwg"])
        p["puntos"] = [*nombran, {"texto": "En general, revisar", "donde": ""}]
        self.assertEqual([r.name for r in observado._cuales(p)], ["CL-03_RevB.dwg", "CL-09_RevB.dwg"], "si una no dice cuál, todos; los nombrados, primero")
        self.assertEqual(observado._cuales({**p, "proyecto": ""}), [])

    def test_what_fails_is_tried_again_and_not_told_as_kept(self):
        self.plano("CL-03_RevB.dwg", 9)
        leida = self.con_uno(leido())
        with mock.patch.object(copia_plano, "haz", side_effect=Fallo("abierto", "PLANO_SIN_COPIA", 507)):
            p = self.clic(leida)
        self.assertEqual((p["copias"], self.copias(), p["como"]), ([], [], "hecho"), "las tareas se apuntan igual")
        self.vuelve()
        self.assertEqual(self.copias(), [], "no se insiste a cada momento")
        observado._PROBADO.clear()
        self.vuelve()
        self.assertEqual(pedidos.vista_de(self.ficha(p))["copias"], ["CL-03_RevB"])

    def vuelve(self):
        pedidos._MIRADO_PLANOS[0] = -1000.0
        self.assertEqual(pedidos.guarda_planos(), [])
        tope = time.monotonic() + 10
        while observado._TURNO.locked() and time.monotonic() < tope:
            time.sleep(.01)

    def test_noted_from_the_tablet_the_pc_keeps_them_later(self):
        self.plano("CL-03_RevB.dwg", 9)
        p = self.con()
        self.assertEqual(self.copias(), [])
        self.vuelve()
        self.assertEqual(len(self.copias()), 1)
        self.assertEqual(pedidos.vista_de(self.ficha(p))["copias"], ["CL-03_RevB"])
        with mock.patch.object(lugar, "nube", return_value=True):
            self.assertNotIn("copias", pedidos.vista_de(self.ficha(p)), "en el servidor no hay planos")

    def test_no_room_or_too_big_is_not_copied(self):
        self.plano("CL-03_RevB.dwg", 9)
        with mock.patch.object(observado, "PESA", 3):
            self.assertEqual(self.apuntado()["copias"], [])
        lleno = shutil._ntuple_diskusage(10, 9, 1)
        observado._PROBADO.clear()
        with mock.patch.object(observado.shutil, "disk_usage", return_value=lleno):
            self.vuelve()
        self.assertEqual(self.copias(), [])

    def test_restarting_it_waits_and_answered_ones_need_none(self):
        self.plano("CL-03_RevB.dwg", 9)
        leida = self.con_uno(leido())
        with mock.patch.object(cierre, "aparte", side_effect=cierre.Cerrando):
            p = self.clic(leida)
        self.assertEqual(p["como"], "hecho")
        pedidos._cambia(p["id"], respuesta_en="x.docx")
        self.vuelve()
        self.assertEqual(self.copias(), [])

    def test_the_same_plan_is_kept_once_and_goes_with_the_last_mail(self):
        self.plano("CL-03_RevB.dwg", 9)
        uno = self.apuntado()
        pedido = self.ficha(uno)
        observado.guarda([{**pedido, "id": "otro"}], 10)
        self.assertEqual(len(self.copias()), 1)
        todo = observado._todo()
        for v in todo.values():
            v["vez"] -= 90 * DIA
        lugar.guarda(lugar.OBSERVADO, todo)
        observado.limpia([pedido])
        self.assertEqual((list(observado._todo()), len(self.copias())), ([uno["id"]], 1), "la usa el otro")
        observado.limpia([{"id": "nuevo"}])
        self.assertEqual((observado._todo(), self.copias()), ({}, []))

    def test_the_ones_from_before_a_change_are_never_thrown_here(self):
        nombre = copia_plano.haz(self.plano("CL-03_RevB.dwg", 9))
        copia_plano.quita(nombre)
        copia_plano.quita("../../otro.dwg")
        self.assertEqual(self.copias(), [nombre])

    def test_the_project_chosen_when_noting_is_remembered(self):
        proyectos.pon("Torre Norte", codigo="ID-0202")
        p = self.con_uno(leido())
        pedidos.desde_ventana({"que": "apunta", "id": p["id"], "cuales": [0], "proyecto": "Torre Norte", "para": ""})
        self.assertEqual(self.ficha(p)["proyecto"], "Torre Norte")


class ConDibujo(Con):
    def setUp(self):
        super().setUp()
        coteja_plano._YA.clear()
        self.P = Planos()
        self.ANTES = [*planta(), letra("C1", 4, 6, "SALA DE ESPERA"), bloque("D2", 5, 5.5, "VEX", TAG="VEX-2", CAUDAL="900")]
        self.AHORA = [*self.ANTES[:-1], bloque("D2", 5, 5.5, "VEX", TAG="VEX-2", CAUDAL="1200")]

    def encima(self, nombre, dias=0.0):
        """La persona guarda encima del mismo archivo."""
        ruta = self.plano(nombre, dias, b"AC1032 mas largo que antes")
        self.P[ruta] = self.AHORA
        os.utime(ruta, (time.time() - dias * DIA,) * 2)
        observado.despacho._VISTO.clear()
        return ruta

    def lee_copia(self):
        self.P[(copia_plano.carpeta() / self.copias()[0]).resolve()] = self.ANTES


class CompararTests(ConDibujo):
    def test_saved_over_it_still_says_what_changed(self):
        self.plano("CL-03.dwg", 9)
        p = self.apuntado()
        self.assertEqual(rellena.revisiones(self.ficha(p)), ([], []), "sin cambios, nada que comparar")
        ahora = self.encima("CL-03.dwg", -.01)
        (antes, despues), = rellena.revisiones(self.ficha(p))[0]
        self.assertEqual((antes.parent, despues), (copia_plano.carpeta().resolve(), ahora))
        self.lee_copia()
        dia = time.strftime("%d-%m")
        with self.P.puesto():
            van, dice = rellena.comparados({**self.ficha(p), "propone": None}, [(antes, despues)], True)
        self.assertEqual((van[0]["antes"], van[0]["ahora"], van[0]["zonas"], dice), (f"CL-03 (como estaba el {dia})", "CL-03", 1, ""))
        uno, = rellena.de_planos(van)
        self.assertIn("«900» → «1200»", uno["que"])
        self.assertIn(f"«CL-03 (como estaba el {dia})» a «CL-03», zona 1", rellena._de_donde(uno))

    def test_what_they_saw_wins_over_the_revision_before(self):
        self.plano("CL-03_RevB.dwg", 20, b"AC1032 vieja")
        self.plano("CL-03_RevC.dwg", 9)
        p = self.apuntado()
        self.encima("CL-03_RevC.dwg", -.01)
        (antes, _d), = rellena.revisiones(self.ficha(p))[0]
        self.assertTrue(copia_plano.es(antes.name), "observaron la C: con la B saldría también lo que ya traía")

    def test_untouched_the_original_is_used_and_not_the_copy(self):
        b = self.plano("CL-03_RevB.dwg", 9)
        p = self.apuntado()
        c = self.encima("CL-03_RevC.dwg", -.01)
        self.assertEqual(rellena.revisiones(self.ficha(p))[0], [(b, c)])

    def test_kept_too_late_it_is_used_only_if_there_is_nothing_better(self):
        p = self.con_uno(leido())
        desde = observado.llego(self.ficha(p)).timestamp()
        ruta = self.plano("CL-03.dwg", 0)
        os.utime(ruta, (desde + 3600,) * 2)
        observado.despacho._VISTO.clear()
        self.clic(p)
        self.assertEqual(observado.base(p["id"], "cl 03", observado.llego(self.ficha(p))), (None, ruta))
        self.assertEqual(rellena.revisiones(self.ficha(p)), ([], ["CL-03.dwg"]))
        self.encima("CL-03.dwg", -.01)
        (antes, _d), = rellena.revisiones(self.ficha(p))[0]
        self.assertTrue(copia_plano.es(antes.name))

    def test_asked_by_voice_it_finds_the_copy(self):
        self.plano("CL-03.dwg", 9)
        p = self.apuntado()
        with self.P.puesto(), self.assertRaises(Fallo) as mal:
            coteja_plano.compara(str(self.obra / "Planos" / "CL-03.dwg"))
        self.assertEqual(mal.exception.code, "COTEJA_CON", "si no ha cambiado, no hay con qué")
        ahora = self.encima("CL-03.dwg", -.01)
        self.lee_copia()
        with self.P.puesto():
            dicho = coteja_plano.compara(str(ahora))
        self.assertIn("«CL-03.dwg» frente a «CL-03 (como estaba el", dicho)
        self.assertIn("«900» → «1200»", dicho)
        self.assertIn("en `anterior`, «" + str(copia_plano.carpeta().resolve()), respuestas.usa({"hacer": False, "correo": self.ficha(p)["n"]}))

    def test_with_a_revision_before_it_also_tells_of_the_copy(self):
        vieja = self.plano("CL-03_RevB.dwg", 20, b"AC1032 vieja")
        self.plano("CL-03_RevC.dwg", 9)
        self.apuntado()
        ahora = self.encima("CL-03_RevC.dwg", -.01)
        self.P[vieja] = self.ANTES
        self.lee_copia()
        copia = (copia_plano.carpeta() / self.copias()[0]).resolve()
        with self.P.puesto(), mock.patch.object(archivos, "casa", return_value=Path(lugar.AGENTE).resolve()):
            dicho = coteja_plano.compara(str(ahora))
            otro = coteja_plano.compara(str(ahora), str(copia))
        self.assertIn("frente a «CL-03_RevB.dwg»", dicho)
        self.assertIn(f"`anterior`=«{copia}»", dicho)
        self.assertIn("frente a «CL-03_RevC (como estaba el", otro)
        self.assertNotIn("`anterior`", otro)

    def test_without_the_copy_it_says_so(self):
        self.plano("CL-03.dwg", 9)
        p = self.apuntado()
        self.encima("CL-03.dwg", -.01)
        (copia_plano.carpeta() / self.copias()[0]).unlink()
        self.assertEqual(rellena.revisiones(self.ficha(p)), ([], ["CL-03.dwg"]))

    def test_the_name_of_a_copy_says_its_day(self):
        dice = lambda n: copia_plano.dice(Path(n))      # noqa: E731
        self.assertEqual(dice("CL-03 · observado 2026-12-31 071400.dwg"), "CL-03 (como estaba el 31-12).dwg")
        self.assertEqual(dice("CL-03 · antes de LIV 2026-12-31 071400 2.dwg"), "CL-03 (antes de LIV, 31-12).dwg")
        self.assertEqual(dice("CL-03_RevB.dwg"), "CL-03_RevB.dwg")


class ConHechas(ConDibujo):
    """Lo que va como resuelto y en su lamina no cambio nada: se avisa antes de responder, y no se impide."""

    def hecha(self, p, cual="Acotar"):
        for t in tareas._todo()["tareas"]:
            if cual in t["texto"]:
                tareas.cambia(numero=t["id"], hecha=True)

    def mira(self, p, que="respuesta_rellena"):
        with self.P.puesto():
            return self.ventana(p, que)


class SigueIgualTests(ConHechas):
    """Se dice solo lo que consta."""

    def test_nothing_saved_since_the_mail(self):
        self.plano("CL-03_RevB.dwg", 9)
        p = self.apuntado()
        self.assertEqual(self.mira(p)["iguales"], {"0": "En la carpeta del proyecto no veo CL-03 más nueva que el correo."}, "la que no nombra lámina no se juzga")
        self.assertEqual(respuestas._sin_cambio(self.ficha(p)), [], "en curso no se avisa")
        self.hecha(p)
        self.assertEqual([n for n, _d in respuestas._sin_cambio(self.ficha(p))], [1])
        dicho = respuestas.usa({"hacer": False})
        self.assertIn("OJO: van como resueltas y su lámina sigue igual: n.º 1, en la carpeta del proyecto no veo CL-03", dicho)
        self.assertEqual(self.mira(p, "respuesta_hace")["sin_cambio"], [1], "el documento se hace igual")

    def test_saved_just_now_it_is_seen(self):
        self.plano("CL-03.dwg", 9)
        p = self.apuntado()
        self.hecha(p)
        self.mira(p)
        ruta = self.obra / "Planos" / "CL-03.dwg"
        ruta.write_bytes(b"AC1032 corregido")
        os.utime(ruta, (time.time() + 60,) * 2)
        self.assertEqual(self.mira(p)["iguales"], {}, "la carpeta se mira otra vez")

    def test_the_same_file_with_a_new_name_is_the_same(self):
        self.plano("CL-03_RevB.dwg", 9)
        p = self.apuntado()
        self.plano("CL-03_RevC.dwg", -.01)
        self.assertEqual(self.mira(p)["iguales"], {"0": "«CL-03_RevC.dwg» es el mismo archivo que observaron."})

    def test_compared_and_with_nothing_different(self):
        self.plano("CL-03.dwg", 9)
        p = self.apuntado()
        self.AHORA = self.ANTES
        self.encima("CL-03.dwg", -.01)
        self.lee_copia()
        self.assertEqual(self.mira(p)["iguales"], {}, "sin comparar no se sabe")
        self.assertEqual(self.mira(p, "respuesta_compara")["iguales"], {"0": "Comparé «CL-03.dwg» con el que observaron y no cambió nada en el dibujo."})
        self.assertIn("comparé «CL-03.dwg» con el que observaron", (self.hecha(p), respuestas.usa({"hacer": False}))[1])

    def test_changed_or_not_known_nothing_is_said(self):
        self.plano("CL-03.dwg", 9)
        p = self.apuntado()
        self.encima("CL-03.dwg", -.01)
        self.lee_copia()
        self.assertEqual(self.mira(p, "respuesta_compara")["iguales"], {})
        self.plano("CL-03 cortes.dwg", 9, b"AC1032 otro")
        self.assertEqual(self.mira(p)["iguales"], {}, "otro plano de esa lámina sí cambió")

    def test_what_was_kept_too_late_proves_nothing(self):
        p = self.con_uno(leido())
        desde = observado.llego(self.ficha(p)).timestamp()
        ruta = self.plano("CL-03_RevB.dwg", 0)
        os.utime(ruta, (desde + 3600,) * 2)
        self.clic(p)
        self.plano("CL-03_RevC.dwg", -.01)
        self.assertEqual(self.mira(p)["iguales"], {}, "ya se había guardado después del correo: no es lo que observaron")

    def test_if_they_say_it_is_fine_it_is_not_said_again(self):
        self.plano("CL-03_RevB.dwg", 9)
        p = self.apuntado()
        self.hecha(p)
        self.ventana(p, "respuesta_guarda", puntos={"0": {"hecho": "Se justificó en la memoria.", "lamina": "", "estado": "resuelta", "quita": ["igual", "otra"]}})
        self.assertEqual((self.mira(p)["iguales"], respuestas._sin_cambio(self.ficha(p))), ({}, []))
        self.assertNotIn("OJO", respuestas.usa({"hacer": False}))


class AdjuntarTests(ConHechas):
    """Al contestar van tambien las laminas corregidas, a la vista y sin enviar nada."""

    def contesta(self, p):
        correo.desadjunta()
        self.ventana(p, "respuesta_hace")
        carta = self.ventana(p, "respuesta_correo")
        return carta, [a["nombre"] for a in correo.bandeja()["archivos"]][1:]

    def lista(self, *archivos):
        """Con la primera hecha y sus archivos de despues del correo: (nombre, segundos que hace)."""
        self.plano("CL-03_RevB.dwg", 9)
        p = self.apuntado()
        self.hecha(p)
        for n, (nombre, hace) in enumerate(archivos):
            self.plano(nombre, (hace - 3600) / DIA, b"AC1032 nuevo %d" % n)
        return p

    def test_the_pdf_of_the_last_revision(self):
        carta, van = self.contesta(self.lista(("CL-03_RevC.dwg", 300), ("CL-03_RevC.pdf", 200), ("CL-03_RevB.pdf", 100)))
        self.assertEqual(van, ["CL-03_RevC.pdf"], "ni el plano, ni la revisión de antes, ni la que no está resuelta")
        self.assertIn("Va también la lámina corregida.", carta["texto"])
        self.assertEqual(carta["dice"], "También adjunté «CL-03_RevC.pdf». Quita lo que no quieras mandar.")
        self.assertEqual(self.salida.enviados, [])
        avisa = lambda: [a["que"] for a in despacho.antes({"asunto": carta["asunto"], "texto": carta["texto"], "para": carta["para"]})["avisos"]]      # noqa: E731
        self.assertNotIn("La revisión no coincide", avisa(), "contesta a la B con la C: es lo que toca")
        for a in correo.bandeja()["archivos"][:1]:
            correo.desadjunta(a["n"])
        self.assertIn("La revisión no coincide", avisa(), "sin ser una respuesta, sí se avisa")

    def test_an_old_pdf_does_not_go_for_the_plan(self):
        p = self.lista(("CL-03_RevC.pdf", 900), ("CL-03_RevC.dwg", 60))
        carta, van = self.contesta(p)
        self.assertEqual(van, ["CL-03_RevC.dwg"])
        self.assertIn("No veo un PDF al día de «CL-03_RevC.dwg»: va el plano.", carta["dice"])
        self.plano("CL-03_RevC.pdf", (130 - 3600) / DIA)
        self.assertEqual(self.contesta(p)[1], ["CL-03_RevC.pdf"], "sacado justo antes de guardar, vale")

    def test_what_did_not_change_or_is_not_solved_does_not_go(self):
        p = self.lista()
        self.assertEqual(self.contesta(p), (self.contesta(p)[0], []))
        self.plano("CL-03_RevC.dwg", -.01)
        self.assertEqual(self.contesta(p)[1], [], "es el mismo archivo con otro nombre")
        self.plano("CL-03_RevC.dwg", -.01, b"AC1032 distinto")
        self.assertEqual(self.contesta(p)[1], ["CL-03_RevC.dwg"])
        self.ventana(p, "respuesta_guarda", puntos={"0": {"estado": "en_curso"}})
        self.assertEqual(self.contesta(p)[1], [])

    def test_the_sheet_they_write_is_the_one_that_goes(self):
        p = self.lista(("CL-03_RevC.pdf", 60), ("CL-05_RevA.pdf", 60), ("CL-06_RevA.rvt", 60))
        self.ventana(p, "respuesta_guarda", puntos={"0": {"hecho": "Se movió.", "lamina": "CL-05 rev A y CL-06", "estado": "resuelta"}})
        self.assertEqual(self.contesta(p)[1], ["CL-05_RevA.pdf"], "un modelo no se manda solo")

    def test_what_does_not_fit_is_told_and_the_rest_goes(self):
        p = self.lista(("CL-03 planta_RevC.pdf", 60), ("CL-03 cortes_RevC.pdf", 60))
        with mock.patch.object(correo, "ADJUNTOS", 2):
            carta, van = self.contesta(p)
        self.assertEqual(van, ["CL-03 cortes_RevC.pdf"])
        self.assertIn("Sin adjuntar: Ya hay 2 archivos para adjuntar", carta["dice"])

    def test_spoken_it_is_told_which_ones(self):
        p = self.lista(("CL-03_RevC.pdf", 60))
        self.assertRegex(respuestas.usa({"correo": self.ficha(p)["n"]}), r"láminas corregidas, salvo que diga que no: «.*CL-03_RevC\.pdf»\.")
