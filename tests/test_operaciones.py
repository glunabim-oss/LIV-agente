"""Las reglas de un cambio: todas las combinaciones, y que ninguna deje repetir lo que no se sabe como acabo."""
import itertools
import json
import random
import unittest
from dataclasses import FrozenInstanceError

from nucleo import operaciones as op
from nucleo.errores import Fallo


def nueva(**mas):
    return op.crea("autocad:7:d1", "limpiar", **{"parametros": {"quitar": ["GAS"]}, "unidades": "m", **mas})


def enviada():
    una = op.ensena(nueva())
    return op.envia(op.reclama(op.decide(una, True, una.huella)))


class TablasTests(unittest.TestCase):
    def test_every_combination_has_one_answer(self):
        for sabido, visto, sigue in itertools.product(op.SABIDO, op.OBSERVADO, (False, True)):
            v = op.dictamina(sabido, visto, sigue)
            self.assertIn(v.estado, op.CERRADOS | {"incierta"}, (sabido, visto))
            self.assertTrue(v.dice)

    def test_the_table_of_the_plan_word_by_word(self):
        for sabido, visto, estado, como, repetir in [
                (op.RESPONDIDO, op.COMO_EL_RESULTADO, "completada", "comprobada", op.NO_HACE_FALTA),
                (op.RESPONDIDO, op.ILEGIBLE, "completada", "segun_el_programa", op.NO_HACE_FALTA),
                (op.RESPONDIDO, op.OTRA_COSA, "parcial", "", op.SI_LO_PIDES),
                (op.RESPONDIDO, op.SIN_CAMBIOS, "incierta", "", op.SI_LO_RESUELVES),
                (op.RESPONDIDO, op.COMO_ANTES, "incierta", "", op.SI_LO_RESUELVES),
                (op.SIN_RESPUESTA, op.ILEGIBLE, "incierta", "", op.NO),
                (op.SIN_RESPUESTA, op.SIN_CAMBIOS, "no_consta", "", op.SI_LO_PIDES),
                (op.SIN_RESPUESTA, op.COMO_EL_RESULTADO, "completada", "observada", op.NO_HACE_FALTA),
                (op.SIN_RESPUESTA, op.COMO_ANTES, "incierta", "", op.SI_LO_RESUELVES),
                (op.SIN_RESPUESTA, op.OTRA_COSA, "incierta", "", op.SI_LO_RESUELVES),
                (op.REVERTIDO, op.SIN_CAMBIOS, "fallida", "", op.SI), (op.REVERTIDO, op.COMO_ANTES, "fallida", "", op.SI)]:
            v = op.dictamina(sabido, visto)
            self.assertEqual((v.estado, v.como, v.repetir), (estado, como, repetir), (sabido, visto))

    def test_the_same_content_as_before_is_not_the_same_as_nothing_happened(self):
        self.assertEqual(op.dictamina(op.SIN_RESPUESTA, op.COMO_ANTES).estado, "incierta")
        self.assertEqual(op.dictamina(op.SIN_RESPUESTA, op.SIN_CAMBIOS).estado, "no_consta")

    def test_while_it_may_still_be_running_nothing_seen_proves_anything(self):
        for visto in op.OBSERVADO:
            v = op.dictamina(op.SIN_RESPUESTA, visto, puede_seguir=True)
            self.assertEqual((v.estado, v.repetir), ("incierta", op.NO))

    def test_what_is_uncertain_is_never_offered_again_without_the_person(self):
        for sabido, visto, sigue in itertools.product(op.SABIDO, op.OBSERVADO, (False, True)):
            v = op.dictamina(sabido, visto, sigue)
            if v.estado == "incierta":
                self.assertIn(v.repetir, (op.NO, op.SI_LO_RESUELVES))
            if v.repetir == op.SI:                # se ofrece otra vez solo si consta que no se hizo
                self.assertEqual(v.estado, "fallida")

    def test_failed_is_only_what_is_known_to_have_failed(self):
        """Lo que encontro la cuarta auditoria: «no contesto y no se ve nada» se cerraba igual que un rechazo confirmado."""
        for sabido, visto in itertools.product(op.SABIDO, op.OBSERVADO):
            v = op.dictamina(sabido, visto)
            if v.estado == "fallida":
                self.assertIn(sabido, (op.NO_ENVIADO, op.RECHAZADO, op.REVERTIDO))
            self.assertEqual(v.estado == "no_consta", (sabido, visto) == (op.SIN_RESPUESTA, op.SIN_CAMBIOS))

    def test_words_it_does_not_know_are_a_mistake_and_not_a_guess(self):
        for mal in (("hecho", op.SIN_CAMBIOS), (op.RESPONDIDO, "bien")):
            with self.assertRaises(ValueError):
                op.dictamina(*mal)

    def test_only_reads_are_repeated_alone(self):
        self.assertTrue(op.repite_sola(escribe=False))
        self.assertFalse(op.repite_sola(escribe=True))

    def test_one_yes_for_several_only_where_the_state_is_checked_when_writing(self):
        for que, vale in (("nada", False), ("destino", False), ("estado", True)):
            cap = op.Capacidades(al_escribir=que, atomico=True)
            self.assertEqual(op.acotada(cap), vale)
            self.assertEqual(op.limite(cap) == "", vale)


class HuellaTests(unittest.TestCase):
    def test_the_same_change_has_the_same_print_and_any_difference_another(self):
        una = op.crea("d", "a", parametros={"x": 1, "y": [1, 2]}, unidades="m")
        self.assertEqual(una.huella, op.crea("d", "a", unidades="m", parametros={"y": [1, 2], "x": 1}).huella)
        for otra in (op.crea("e", "a", parametros={"x": 1, "y": [1, 2]}, unidades="m"), op.crea("d", "b", parametros={"x": 1, "y": [1, 2]}, unidades="m"),
                     op.crea("d", "a", parametros={"x": 1, "y": [2, 1]}, unidades="m"), op.crea("d", "a", parametros={"x": 1, "y": [1, 2]}, unidades="mm"),
                     op.crea("d", "a", parametros={"x": 1, "y": [1, 2]}, unidades="m", antes={"n": 3})):
            self.assertNotEqual(una.huella, otra.huella)

    def test_nobody_can_change_what_was_approved(self):
        una = nueva()
        una.contenido["parametros"]["quitar"].append("MURO")
        self.assertEqual(una.contenido["parametros"]["quitar"], ["GAS"])
        with self.assertRaises(FrozenInstanceError):
            una.estado = "lista"

    def test_a_change_needs_a_place_an_action_and_real_numbers(self):
        for mal in (lambda: op.crea("", "a", parametros={}), lambda: op.crea("d", "a"), lambda: op.crea("d", "a", parametros={}, titulo="x"),
                    lambda: op.crea("d", "a", parametros={"f": float("nan")})):
            with self.assertRaises(ValueError):
                mal()


class CaminoTests(unittest.TestCase):
    def test_the_good_road(self):
        una = op.ensena(nueva())
        lista = op.decide(una, True, una.huella)
        self.assertEqual(lista.estado, "lista")
        fin = op.observa(op.responde(op.envia(op.reclama(lista)), op.RESPONDIDO), op.COMO_EL_RESULTADO, datos={"por_caja": 4})
        self.assertEqual((fin.estado, fin.veredicto.como), ("completada", "comprobada"))
        self.assertEqual(json.loads(fin.ultimo.observado[0].datos), {"por_caja": 4})
        self.assertFalse(fin.ocupa or fin.abierta)
        self.assertEqual(fin.huella, una.huella)

    def test_a_click_is_for_what_was_on_screen(self):
        una = op.ensena(nueva())
        with self.assertRaises(Fallo) as mal:
            op.decide(una, True, nueva(unidades="mm").huella)
        self.assertEqual(mal.exception.code, "OPERACION_OTRA")
        self.assertEqual(op.decide(una, False, una.huella).estado, "cancelada")

    def test_an_approval_is_used_once(self):
        una = op.ensena(nueva())
        gastada = op.reclama(op.decide(una, True, una.huella))
        self.assertEqual(gastada.aprobada, "")
        vuelve = op.al_abrir(gastada)             # se cerro antes de enviar
        self.assertEqual(vuelve.estado, "esperando")
        with self.assertRaises(Fallo) as mal:
            op.reclama(vuelve)
        self.assertEqual(mal.exception.code, "OPERACION_SIN_PERMISO")
        self.assertEqual(len(op.reclama(op.decide(vuelve, True, vuelve.huella)).intentos), 2)

    def test_closing_liv_after_saying_it_would_send_leaves_it_uncertain(self):
        vuelve = op.al_abrir(enviada())
        self.assertEqual((vuelve.estado, vuelve.ultimo.sabido, vuelve.ultimo.codigo), ("incierta", op.SIN_RESPUESTA, "LIV_CERRADA"))
        self.assertTrue(vuelve.ocupa)
        self.assertEqual(op.se_puede_proponer(vuelve), op.NO)
        respondida = op.responde(enviada(), op.RESPONDIDO)
        self.assertEqual(op.al_abrir(respondida), respondida)      # solo falta mirar: se mira

    def test_what_the_program_said_is_written_once(self):
        una = op.responde(enviada(), op.SIN_RESPUESTA, "READ_TIMEOUT")
        for otra in op.SABIDO:
            with self.assertRaises(Fallo):
                op.responde(una, otra)
        self.assertEqual(op.observa(una, op.COMO_EL_RESULTADO).ultimo.sabido, op.SIN_RESPUESTA)

    def test_a_contradiction_is_not_settled_by_not_being_able_to_read(self):
        una = op.observa(op.responde(enviada(), op.RESPONDIDO), op.SIN_CAMBIOS)
        for visto in (op.ILEGIBLE, op.OTRA_COSA, op.COMO_ANTES, op.SIN_CAMBIOS):
            una = op.observa(una, visto)
            self.assertEqual((una.estado, op.se_puede_proponer(una)), ("incierta", op.SI_LO_RESUELVES))
        self.assertEqual(len(una.ultimo.observado), 5)
        self.assertEqual(op.observa(una, op.COMO_EL_RESULTADO).estado, "completada")
        otra = op.observa(op.responde(enviada(), op.REVERTIDO), op.OTRA_COSA)
        self.assertEqual(op.observa(otra, op.COMO_ANTES).estado, "incierta")

    def test_what_the_person_declares_keeps_the_doubt(self):
        una = op.observa(op.responde(enviada(), op.SIN_RESPUESTA), op.OTRA_COSA)
        with self.assertRaises(Fallo):
            op.resuelve(una, "completada")
        fin = op.resuelve(una, "se_hizo")
        self.assertEqual((fin.estado, fin.declarado, fin.ocupa), ("declarada", "se_hizo", True), "que lo diga no prueba que el programa haya acabado")
        fin = op.suelta(fin)
        self.assertEqual((fin.estado, fin.declarado), ("resuelta_por_ti", "se_hizo"))
        self.assertEqual((fin.ultimo.sabido, fin.ultimo.observado[0].que), (op.SIN_RESPUESTA, op.OTRA_COSA))
        self.assertFalse(fin.ocupa)
        with self.assertRaises(Fallo):
            op.resuelve(op.responde(enviada(), op.RECHAZADO), "se_hizo")

    def test_every_state_can_be_reached_and_the_closed_ones_have_no_way_out(self):
        vistos, cola = {"propuesta"}, ["propuesta"]
        while cola:
            for a in op.PASOS[cola.pop()]:
                self.assertIn(a, op.PASOS)
                if a not in vistos:
                    vistos.add(a)
                    cola.append(a)
        self.assertEqual(vistos, set(op.ESTADOS))
        self.assertEqual(op.CERRADOS, {"completada", "parcial", "fallida", "no_consta", "cancelada", "resuelta_por_ti"})

    def test_it_may_still_be_at_it_until_it_answers_again(self):
        una = op.responde(enviada(), op.SIN_RESPUESTA, "READ_TIMEOUT")
        self.assertTrue(op.puede_seguir(una))
        self.assertTrue(op.puede_seguir(op.observa(una, op.ILEGIBLE, True)))
        self.assertFalse(op.puede_seguir(op.observa(una, op.OTRA_COSA)))
        self.assertFalse(op.puede_seguir(op.observa(una, op.ILEGIBLE)), "contesta, aunque ese dibujo ya no se pueda leer")
        self.assertFalse(op.puede_seguir(op.observa(op.responde(enviada(), op.RESPONDIDO), op.SIN_CAMBIOS)), "contesto")
        for estado in ("reclamada", "incierta"):
            with self.assertRaises(Fallo):
                op.suelta(op.replace(una, estado=estado))

    def test_whatever_order_things_happen_in_the_promise_holds(self):
        """Miles de historias al azar, con LIV cerrandose cuando quiere: nunca hay un envio sin su propio clic."""
        azar = random.Random(7)
        for _ in range(4000):
            una, clics, envios = nueva(), 0, 0
            for _paso in range(14):
                acto = azar.choice((op.ensena, op.cancela, op.reclama, op.envia, op.al_abrir, op.suelta, "si", "responde", "observa", "resuelve"))
                antes = una
                try:
                    if acto == "si":
                        una = op.decide(una, True, una.huella)
                        clics += 1
                    elif acto == "responde":
                        una = op.responde(una, azar.choice(op.SABIDO))
                    elif acto == "observa":
                        una = op.observa(una, azar.choice(op.OBSERVADO), azar.random() < .3)
                    elif acto == "resuelve":
                        una = op.resuelve(una, "se_hizo")
                    else:
                        una = acto(una)
                        envios += acto is op.envia
                except Fallo:
                    self.assertIs(una, antes)
                self.assertLessEqual(envios, clics)
                self.assertIn(una.estado, {antes.estado, *op.PASOS[antes.estado]})
                self.assertLessEqual(sum(bool(i.enviado) for i in una.intentos), 1)      # enviada una vez, no se vuelve a enviar
                for viejo, nuevo in zip(antes.intentos, una.intentos):
                    self.assertTrue(viejo.sabido in ("", nuevo.sabido))
                if una.estado == "incierta":
                    self.assertTrue(una.ocupa)
                    self.assertNotEqual(op.se_puede_proponer(una), op.SI)


class SueltoTests(unittest.TestCase):
    def test_only_the_plan_changes_go_through_the_rules(self):
        """Solo los modulos de AutoCAD, Revit y Monday y el ensayo: nadie mas usa el guion ni estas reglas."""
        import re
        from pathlib import Path
        raiz = Path(op.__file__).parent
        usan = {p.name for p in raiz.glob("*.py")
                if re.search(r"^from \. import .*\b(operaciones|evidencia_cad|guion_cad)\b", p.read_text(encoding="utf-8"), re.M)}
        self.assertEqual(usan - {"evidencia_cad.py", "ensayo_cad.py", "guion_cad.py"}, {"almacen.py", "autocad.py", "camino.py", "control.py", "coteja_plano.py", "declara.py", "en_palabras.py", "ejecuta_boleta.py", "ejecuta_cad.py", "ejecuta_correo.py", "ejecuta_monday.py", "ejecuta_revit.py", "evidencia_monday.py", "evidencia_revit.py",
                                                                                "historial.py", "plano.py"})
        self.assertEqual(sorted(p.name for p in raiz.glob("*.py") if "guion_cad" in p.read_text(encoding="utf-8") and p.name != "guion_cad.py"), ["coteja_plano.py", "ensayo_cad.py", "plano.py"])
        self.assertFalse([p.name for p in raiz.glob("*.py") if p.name != "ensayo_cad.py" and "ensayo_cad" in p.read_text(encoding="utf-8")])


if __name__ == "__main__":
    unittest.main()
