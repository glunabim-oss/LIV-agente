"""Las manos de LIV en cualquier programa: lo que toca, lo que no toca nunca, y cuando suelta los mandos."""
import struct
import subprocess
import sys
import threading
import time
import unittest
import zlib
from types import SimpleNamespace as N

from nucleo import encargos, herramientas, manejo, mesa, pc
from nucleo.agente import Agente
from nucleo.errores import Fallo
from tests.apoyo import casa_de_prueba


def paso(nombre, n=1, **datos):
    """Un paso como los manda Claude: el nombre del mando y el conjunto al que pertenece."""
    return N(type="tool_use", id=f"toolu_{nombre}_{n}", name=nombre, toolset_name="computer", input=datos)


def suyo(nombre, **datos):
    return N(type="tool_use", id=f"toolu_{nombre}", name=nombre, input=datos)


def texto(t):
    return N(type="text", text=t)


def respuesta(bloques, razon="end_turn"):
    return N(content=bloques, stop_reason=razon,
             usage=N(input_tokens=900, output_tokens=80, cache_read_input_tokens=0, cache_creation_input_tokens=0, server_tool_use=None))


class MesaFalsa:
    """Una pantalla de mentira que apunta lo que le hacen."""

    def __init__(self, **que):
        self.hizo, self.tocan, self.cerrada, self.trajo = [], [], False, []
        self.ventana = {"programa": "acad.exe", "titulo": "Plano.dwg - AutoCAD", "clase": "", "admin": False, "asa": 7, **que}

    def foto(self, region=None):
        self.hizo.append(("foto", tuple(region) if region else None))
        return b"\x89PNG\r\n\x1a\nfoto"

    def tocada(self):
        return self.tocan.pop(0) if self.tocan else ""

    def delante(self):
        return self.ventana

    def debajo(self, *_):
        return self.ventana

    def ventanas(self):
        return [self.ventana, {**self.ventana, "programa": "keepass.exe", "titulo": "Claves - KeePass", "asa": 8}]

    def trae(self, asa):
        self.trajo.append(asa)
        return True

    def cierra(self):
        self.cerrada = True

    def mira(self):
        pass

    def aparta(self, asa):
        self.hizo.append(("aparta", asa))

    def __getattr__(self, nombre):
        return lambda *a, **k: self.hizo.append((nombre, *a))


class Cliente:
    """Contesta lo que se le da, por orden, y guarda lo que le piden."""

    def __init__(self, *respuestas, tarda=0.0):
        self.quedan, self.pedido, self.tarda = list(respuestas), [], tarda
        self.beta = N(messages=self)

    def stream(self, **cuerpo):
        self.pedido.append({**cuerpo, "messages": list(cuerpo["messages"])})
        time.sleep(self.tarda)
        fin = self.quedan.pop(0)

        class Flujo:
            current_message_snapshot = fin

            def __enter__(s):
                return s

            def __exit__(s, *_):
                return False

            def __iter__(s):
                return iter(())

            def get_final_message(s):
                return fin
        return Flujo()


TAREA = {"tarea": "En AutoCAD, pon el cajetín con la revisión B y guarda."}


class ManejoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.mesa = MesaFalsa()
        self.carteles = []

    def cartel(self, dice):
        self.carteles.append(dice)
        return N(quita=lambda: self.carteles.append("fuera"))

    def usa(self, *respuestas, **mas):
        self.cliente = Cliente(*respuestas)
        return manejo.usa(TAREA, self.cliente, "claude-opus-5-6", mesa=self.mesa, cartel=self.cartel, **mas)

    def resultados(self, n=1):
        """Lo que se le contesta a Claude tras su vuelta n."""
        return [b for b in self.cliente.pedido[n]["messages"][-1]["content"]]

    def test_it_does_the_steps_in_order_and_tells_how_it_ended(self):
        pasos = []
        dijo, usd = self.usa(respuesta([paso("left_click", coordinate=[100, 50]), paso("type", text="Revisión B"),
                                        paso("key", text="ctrl+s"), paso("screenshot")], "tool_use"),
                             respuesta([texto("Cajetín en revisión B, guardado.")]), avisa=lambda n, que: pasos.append(que))
        self.assertEqual(dijo, "Cajetín en revisión B, guardado.")
        self.assertGreater(usd, 0)
        self.assertEqual([h[0] for h in self.mesa.hizo], ["foto", "clic", "escribe", "teclas", "foto"])
        self.assertEqual(pasos, ["clic en 100, 50", "escribo «Revisión B»", "tecla ctrl+s", "miro la pantalla"])
        self.assertTrue(self.mesa.cerrada)
        self.assertIn("Esc", self.carteles[0])
        self.assertEqual(self.carteles[-1], "fuera", "el cartel se quedó puesto")

    def test_the_answers_are_the_ones_the_api_asks_for(self):
        self.usa(respuesta([paso("left_click", coordinate=[1, 1]), paso("screenshot")], "tool_use"), respuesta([texto("Ya.")]))
        pedido = self.cliente.pedido[0]
        self.assertEqual(pedido["tools"][0], {"type": "computer_toolset_20260801"})
        self.assertEqual([b["type"] for b in pedido["messages"][0]["content"]], ["text", "image"], "la tarea va antes que la foto")
        sale = self.resultados()
        self.assertEqual([r["type"] for r in sale], ["tool_result", "tool_result"])
        self.assertEqual({r["toolset_name"] for r in sale}, {"computer"})
        self.assertEqual(sale[1]["content"][0]["type"], "image")

    def test_after_a_failure_the_rest_is_not_done(self):
        self.mesa.clic = lambda *a, **k: (_ for _ in ()).throw(Fallo("Ese punto se sale.", "MESA_FUERA", 400))
        self.usa(respuesta([paso("left_click", coordinate=[9999, 1]), paso("type", text="borra todo")], "tool_use"), respuesta([texto("No.")]))
        primero, segundo, foto = self.resultados()
        self.assertTrue(primero["is_error"] and segundo["is_error"])
        self.assertEqual(segundo["content"], "Not executed: an earlier computer action in this turn failed.")
        self.assertEqual(foto["type"], "image", "no ve cómo ha quedado")
        self.assertNotIn("escribe", [h[0] for h in self.mesa.hizo])

    def test_it_always_sees_how_things_ended(self):
        self.usa(respuesta([paso("key", text="Return")], "tool_use"), respuesta([texto("Ya.")]))
        self.assertEqual([b["type"] for b in self.resultados()[0]["content"]], ["text", "image"])

    def test_her_own_window_consoles_passwords_and_banks_are_never_touched(self):
        for ventana in ({"programa": "msedge.exe", "titulo": "LIV"}, {"programa": "powershell.exe", "titulo": "Windows PowerShell"},
                        {"programa": "windowsterminal.exe", "titulo": "x"}, {"programa": "regedit.exe", "titulo": "Editor del Registro"},
                        {"programa": "keepass.exe", "titulo": "x"}, {"programa": "chrome.exe", "titulo": "Banco de Chile - Google Chrome"},
                        {"programa": "revit.exe", "titulo": "Casa.rvt", "admin": True}):
            for orden in (paso("left_click", coordinate=[5, 5]), paso("type", text="hola"), paso("key", text="Return"),
                          paso("scroll", coordinate=[5, 5], scroll_direction="down", scroll_amount=2),
                          paso("left_click_drag", start_coordinate=[1, 1], coordinate=[5, 5])):
                with self.subTest(ventana=ventana["programa"], orden=orden.name):
                    self.mesa = MesaFalsa(**ventana)
                    self.usa(respuesta([orden], "tool_use"), respuesta([texto("No puedo.")]))
                    self.assertTrue(self.resultados()[0]["is_error"])
                    self.assertEqual({h[0] for h in self.mesa.hizo} - {"foto", "aparta"}, set(), "ha tocado")

    def test_a_document_about_a_bench_is_not_a_bank(self):
        self.assertEqual(manejo.veda({"programa": "winword.exe", "titulo": "Banco de pruebas.docx - Word"}), "")
        self.assertEqual(manejo.veda({"programa": "chrome.exe", "titulo": "Bancoestado.pdf"}), "")

    def test_the_key_combinations_that_open_a_console_are_refused(self):
        for mala in ("super+r", "win+x", "Super_L+l", "ctrl+alt+Delete"):
            with self.subTest(mala):
                self.mesa = MesaFalsa()
                self.usa(respuesta([paso("key", text=mala)], "tool_use"), respuesta([texto("No.")]))
                self.assertTrue(self.resultados()[0]["is_error"])
                self.assertNotIn("teclas", [h[0] for h in self.mesa.hizo])

    def test_moving_the_mouse_takes_the_controls_back(self):
        self.mesa.tocan = ["", "", "", "has movido el ratón"]
        dijo, _ = self.usa(*[respuesta([paso("left_click", coordinate=[1, 1])], "tool_use")] * 6)
        self.assertTrue(dijo.startswith("PARADA: has movido el ratón"), dijo)
        self.assertLess(len(self.cliente.pedido), 6)
        self.assertEqual(self.carteles[-1], "fuera")
        self.assertTrue(self.mesa.cerrada)

    def test_stopping_cuts_even_while_claude_thinks(self):
        para = threading.Event()
        threading.Timer(0.15, para.set).start()
        self.cliente = Cliente(respuesta([texto("tarde")]), tarda=2.0)
        empezo = time.monotonic()
        dijo, _ = manejo.usa(TAREA, self.cliente, "claude-opus-5-6", para.is_set, mesa=self.mesa, cartel=self.cartel)
        self.assertIn("PARADA", dijo)
        self.assertIn("No había tocado nada", dijo)
        self.assertLess(time.monotonic() - empezo, 1.2)

    def test_what_the_person_says_meanwhile_reaches_her(self):
        dichos = [["mejor la revisión C"], [], []]
        self.usa(respuesta([paso("screenshot")], "tool_use"), respuesta([texto("Ya.")]), dicen=lambda: dichos.pop(0))
        self.assertIn("mejor la revisión C", self.resultados()[-1]["text"])

    def test_there_is_a_limit_of_money_and_of_steps(self):
        faena = manejo.Manejo(Cliente(*[respuesta([paso("screenshot")], "tool_use")] * 9), "claude-opus-5-6", self.mesa, tope=1e-9)
        self.assertIn("He parado al llegar", faena.haz("x"))
        faena = manejo.Manejo(Cliente(*[respuesta([paso("screenshot")], "tool_use")] * 9), "claude-opus-5-6", self.mesa, pasos=3)
        self.assertIn("He dado 3 pasos sin acabar", faena.haz("x"))

    def test_a_long_task_goes_on_from_a_summary(self):
        self.addCleanup(setattr, manejo, "CARGADA", manejo.CARGADA)
        manejo.CARGADA = 10
        self.usa(respuesta([paso("screenshot")], "tool_use"), respuesta([texto("Llevo el cajetín; falta guardar.")]), respuesta([texto("Guardado.")]))
        self.assertEqual(self.cliente.pedido[1]["tool_choice"], {"type": "none"})
        ultima = self.cliente.pedido[2]["messages"]
        self.assertEqual(len(ultima), 1, "sigue arrastrando todas las fotos")
        self.assertIn("falta guardar", ultima[0]["content"][0]["text"])

    def test_going_to_an_open_window(self):
        self.usa(respuesta([suyo("traer", titulo="autocad")], "tool_use"), respuesta([texto("Ya.")]))
        self.assertEqual(self.mesa.trajo, [7])
        self.assertNotIn("toolset_name", self.resultados()[0])
        self.mesa = MesaFalsa()
        self.usa(respuesta([suyo("traer", titulo="keepass")], "tool_use"), respuesta([texto("No.")]))
        self.assertEqual(self.mesa.trajo, [])
        self.assertNotIn("KeePass", self.cliente.pedido[0]["messages"][0]["content"][0]["text"], "le ha contado que hay un gestor de claves")

    def test_what_she_does_not_open(self):
        for que in (("programa", "Windows PowerShell", "x.lnk"), ("programa", "Símbolo del sistema", "x.lnk"), ("ruta", "a.exe", r"C:\a.exe"),
                    ("ruta", "a.bat", r"C:\Users\a.BAT"), ("pagina", "x", "https://www.bancochile.cl/banco"), ("pagina", "x", "https://paypal.com/x")):
            self.assertTrue(manejo._abrible(*que), que)
        for que in (("programa", "AutoCAD 2026", "x.lnk"), ("ruta", "plano.dwg", r"C:\plano.dwg"), ("pagina", "x", "https://monday.com")):
            self.assertEqual(manejo._abrible(*que), "", que)

    def test_her_window_steps_aside_and_comes_back(self):
        self.mesa = MesaFalsa(programa="msedge.exe", titulo="LIV", asa=3)
        self.usa(respuesta([texto("Ya.")]))
        self.assertIn(("aparta", 3), self.mesa.hizo)
        self.assertEqual(self.mesa.trajo, [3])

    def test_only_one_task_at_a_time(self):
        with manejo._USANDO, self.assertRaises(Fallo) as mal:
            self.usa()
        self.assertEqual(mal.exception.code, "MANEJO_OCUPADA")


class PermisoTests(unittest.TestCase):
    def setUp(self):
        casa_de_prueba(self)
        self.addCleanup(setattr, pc, "WINDOWS", pc.WINDOWS)
        pc.WINDOWS = True
        self.addCleanup(setattr, manejo, "usa", manejo.usa)

    def prepara(self, *respuestas):
        self.a = Agente(cliente=Cliente(*respuestas), modelo="claude-opus-5-6", internet=False, diario=True)
        self.pasa = []
        self.a.turno("cambia el cajetín en AutoCAD", self.pasa.append)

    def test_nothing_moves_without_a_click_and_the_card_says_what_it_implies(self):
        manejo.usa = lambda *a, **k: self.fail("ha tocado el PC sin permiso")
        self.prepara(respuesta([suyo("usar_el_pc", **TAREA)], "tool_use"), respuesta([texto("Lo tienes para aprobar.")]))
        tarjeta = next(ev for ev in self.pasa if ev["t"] == "permiso")
        for dice in ("revisión B", "Claude verá tu pantalla", "Esc", "1.50 $"):
            self.assertIn(dice, tarjeta["detalle"])

    def test_approved_it_shows_each_step_and_adds_up_what_it_cost(self):
        def usa(args, cliente, modelo, para, avisa, dicen):
            avisa(1, "clic en 5, 5")
            return "Cajetín cambiado.", 0.25
        manejo.usa = usa
        self.prepara(respuesta([suyo("usar_el_pc", **TAREA)], "tool_use"), respuesta([texto("Para aprobar.")]), respuesta([texto("Cambiado.")]))
        fin = self.a.decide(1, True, self.pasa.append)
        self.assertIn({"t": "mano", "paso": 1, "d": "clic en 5, 5"}, self.pasa)
        self.assertGreaterEqual(fin["usd"], 0.25)
        self.assertGreaterEqual(fin["tarea"], 0.25)
        self.assertTrue(self.a.ajeno, "lo que ha leído en la pantalla puede ser de otra persona")
        self.assertFalse(self.a.cerrojo.locked())

    def test_the_stop_button_works_while_her_hands_are_busy(self):
        def usa(args, cliente, modelo, para, avisa, dicen):
            self.assertTrue(self.a.dice_mientras("mejor en otra capa"))
            self.assertEqual(dicen(), ["mejor en otra capa"])
            self.assertTrue(self.a.para())
            self.assertTrue(para())
            return "PARADA: me has dicho que pare.", 0.1
        manejo.usa = usa
        self.prepara(respuesta([suyo("usar_el_pc", **TAREA)], "tool_use"), respuesta([texto("Para aprobar.")]))
        fin = self.a.decide(1, True, self.pasa.append)
        self.assertEqual(fin["dijo"], "")
        self.assertEqual(self.pasa[-1]["t"], "parado")
        self.assertIn("PARÓ", self.a.notas[-1])

    def test_tasks_routines_and_monday_cannot_use_the_screen(self):
        self.assertNotIn("usar_el_pc", encargos.PUEDE)
        self.assertTrue(herramientas.por_nombre()["usar_el_pc"].espera(TAREA))


class MesaTests(unittest.TestCase):
    def test_a_png_that_any_program_opens(self):
        crudo = bytes([10, 20, 30, 0] * 6)                      # azul, verde, rojo
        dato = mesa.png(3, 2, crudo)
        self.assertEqual(struct.unpack(">II", dato[16:24]), (3, 2))
        largo = struct.unpack(">I", dato[33:37])[0]
        self.assertEqual(zlib.decompress(dato[41:41 + largo]), (b"\0" + bytes([30, 20, 10]) * 3) * 2)

    def test_the_picture_fits_without_being_deformed(self):
        self.assertEqual(mesa.cabe(1920, 1080), (1920, 1080))
        self.assertEqual(mesa.cabe(3840, 2160), (1920, 1080))
        self.assertEqual(mesa.cabe(3440, 1440), (1920, 804))
        self.assertEqual(mesa.cabe(1080, 1920), (608, 1080))

    def test_the_keys_by_the_names_claude_uses(self):
        self.assertEqual(mesa.combinacion("ctrl+shift+s"), [0x11, 0x10, 0x53])
        self.assertEqual(mesa.combinacion("Page_Down"), [0x22])
        self.assertEqual(mesa.combinacion("F5"), [0x74])
        self.assertEqual(mesa.combinacion("alt+Tab"), [0x12, 0x09])
        self.assertEqual(mesa.combinacion("ctrl++"), [0x11, 0xBB])
        with self.assertRaises(Fallo):
            mesa.combinacion("hiperespacio")


VENTANA = r"""
Add-Type -AssemblyName System.Windows.Forms
$f=New-Object System.Windows.Forms.Form
$f.Text='LIV prueba de manos';$f.StartPosition='Manual';$f.Left=60;$f.Top=90;$f.Width=640;$f.Height=360;$f.TopMost=$true
$t=New-Object System.Windows.Forms.TextBox;$t.Multiline=$true;$t.Left=20;$t.Top=20;$t.Width=560;$t.Height=120
$b=New-Object System.Windows.Forms.Button;$b.Left=20;$b.Top=180;$b.Width=560;$b.Height=90;$b.Text='Listo'
$b.Add_Click({[IO.File]::WriteAllText($env:LIV_SALE,$t.Text,[Text.Encoding]::UTF8);$f.Close()})
$f.Controls.AddRange(@($t,$b));$f.Add_Shown({$f.Activate();$t.Focus()})
[void]$f.ShowDialog()
"""


@unittest.skipUnless(pc.WINDOWS, "la pantalla de verdad es la de Windows")
class PantallaDeVerdadTests(unittest.TestCase):
    """Con una ventana de verdad: la encuentra, escribe con tildes, pulsa el boton y se lee lo que quedo."""

    def test_she_types_and_clicks_in_a_real_window(self):
        import os
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as sitio:
            sale = Path(sitio) / "sale.txt"
            proceso = subprocess.Popen(["powershell", "-NoProfile", "-STA", "-Command", VENTANA], env={**os.environ, "LIV_SALE": str(sale)},
                                       creationflags=pc.SIN_VENTANA)
            m = mesa.Mesa()
            cartel = mesa.Cartel("LIV está usando tu PC")
            try:
                for _ in range(100):
                    suya = [q for q in m.ventanas() if q["titulo"] == "LIV prueba de manos"]
                    if suya:
                        break
                    time.sleep(0.2)
                self.assertTrue(suya, "no ha encontrado la ventana")
                self.assertEqual(suya[0]["programa"], "powershell.exe")
                self.assertTrue(cartel._asa, "el cartel no se ha abierto")
                m.trae(suya[0]["asa"])
                foto = m.foto()
                self.assertEqual(struct.unpack(">II", foto[16:24]), (m.ancho, m.alto))
                self.assertGreater(len(foto), 2000, "la foto está en blanco")
                k = m.ancho / m.w
                r = mesa.w.RECT()
                mesa.ctypes.windll.user32.GetWindowRect(mesa.w.HWND(suya[0]["asa"]), mesa.ctypes.byref(r))
                ancho, alto = r.right - r.left, r.bottom - r.top

                def en(fx, fy):
                    return (r.left + ancho * fx - m.x) * k, (r.top + alto * fy - m.y) * k
                self.assertEqual(m.debajo(*en(0.5, 0.3))["asa"], suya[0]["asa"])
                m.clic(*en(0.5, 0.3))
                m.escribe("Climatización Ñuñoa: 24 °C, 1.250 m³/h — «sí»")
                m.teclas("ctrl+a")
                m.teclas("End")
                m.escribe("!")
                self.assertEqual(m.tocada(), "", "cree que la persona ha tocado algo")
                trozo = m.foto((*en(0.05, 0.1), *en(0.95, 0.5)))
                self.assertTrue(trozo.startswith(b"\x89PNG"))
                m.clic(*en(0.5, 0.75))
                proceso.wait(15)
                self.assertEqual(sale.read_text(encoding="utf-8-sig"), "Climatización Ñuñoa: 24 °C, 1.250 m³/h — «sí»!")
                mesa.ctypes.windll.user32.SetCursorPos(5, 5)
                self.assertEqual(m.tocada(), "has movido el ratón")
            finally:
                cartel.quita()
                m.cierra()
                if proceso.poll() is None:
                    proceso.kill()


if __name__ == "__main__":
    sys.exit(unittest.main())
