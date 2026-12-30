"""«Oye LIV» en la app de Android (android/, Oreja y Atenta): que oiga exactamente lo mismo que el PC.

La app ejecuta el modelo con codigo propio, sin librerias. Aqui se compila ese mismo codigo y se compara, paso a paso, con el motor del
PC y con voces que no estuvieron en su entrenamiento.
"""
import importlib.util
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from nucleo import app_android, oye
from tests.apoyo import casa_de_prueba

JAVA = Path(__file__).resolve().parent.parent / "android" / "java" / "lab" / "gela" / "liv"
HAY = bool(importlib.util.find_spec("onnxruntime")) and oye.MODELO.is_file()
MIRA = """package lab.gela.liv;
import java.nio.file.*;
import java.util.Arrays;
public final class MiraOreja {
    public static void main(String[] a) throws Exception {
        Oreja o = new Oreja(Files.readAllBytes(Paths.get(a[0])));
        StringBuilder s = new StringBuilder();
        for (int n = 2; n < a.length; n++) {
            byte[] p = Files.readAllBytes(Paths.get(a[n]));
            o.olvida();
            for (int i = 0; i < p.length; i += 3200) s.append(o.oye(Arrays.copyOfRange(p, i, Math.min(p.length, i + 3200)))).append(' ');
            s.append('\\n');
        }
        Files.write(Paths.get(a[1]), s.toString().getBytes("US-ASCII"));
    }
}
"""


class IgualTests(unittest.TestCase):
    @unittest.skipUnless(HAY and shutil.which("javac") and shutil.which("java"), "sin Java o sin el motor del PC")
    def test_it_hears_what_the_pc_hears(self):
        import numpy as np
        z = np.load(Path(__file__).with_name("oye_voces.npz"))
        frases = [np.concatenate([a, np.zeros(8000, np.int16)]).astype("<i2").tobytes() for a in np.split(z["a"], np.cumsum(z["n"])[:-1])]
        pc = oye.Oreja()
        suyo = []
        for f in frases:
            pc.olvida()
            suyo.append([pc.oye(f[i:i + 3200]) for i in range(0, len(f), 3200)])
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "MiraOreja.java").write_text(MIRA, encoding="utf-8")
            subprocess.run([shutil.which("javac"), "-encoding", "UTF-8", "-d", str(d), str(JAVA / "Oreja.java"), str(d / "MiraOreja.java")], check=True, capture_output=True, timeout=120)
            for n, f in enumerate(frases):
                (d / f"{n:02}.pcm").write_bytes(f)
            subprocess.run([shutil.which("java"), "-cp", str(d), "lab.gela.liv.MiraOreja", str(oye.MODELO), str(d / "sale"), *(str(d / f"{n:02}.pcm") for n in range(len(frases)))],
                           check=True, capture_output=True, timeout=120)
            app = [[float(x) for x in fila.split()] for fila in (d / "sale").read_text(encoding="ascii").splitlines()]
        self.assertEqual([len(x) for x in app], [len(x) for x in suyo])
        for dice, a, b in zip(z["dice"], app, suyo):
            self.assertLess(max(abs(x - y) for x, y in zip(a, b)), 1e-3, dice)

    def test_the_same_numbers_to_decide(self):
        java = (JAVA / "Atenta.java").read_text(encoding="utf-8")
        prudente, atenta, normal = re.search(r'"prudente"\.equals\(como\) \? ([.\d]+) : "atenta"\.equals\(como\) \? ([.\d]+) : ([.\d]+);', java).groups()
        self.assertEqual({"prudente": float(prudente), "normal": float(normal), "atenta": float(atenta)}, oye.SENSIBLE)
        self.assertEqual(int(re.search(r"CALLADA = (\d+);", java)[1]), oye.CALLADA * 1000)
        self.assertIn('getBoolean("oye", false)', java, "viene apagada")

    def test_the_server_puts_the_same_model_inside(self):
        casa_de_prueba(self)
        with zipfile.ZipFile(BytesIO(app_android.entrega("https://liv.prueba.test"))) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(z.read("assets/oye_liv.onnx"), oye.MODELO.read_bytes())


if __name__ == "__main__":
    unittest.main()
