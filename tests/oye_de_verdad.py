"""Encender «Oye LIV» como lo enciende la persona: baja lo que falta, lo pone en su carpeta y lo usa. Pide internet."""
from pathlib import Path

from nucleo import lugar, oye


def main():
    assert not oye.listo(), "ya estaba puesto"
    print(oye.desde_ventana({"puesto": True}))
    import numpy as np
    import onnxruntime
    assert str(lugar.PROGRAMAS) in onnxruntime.__file__, onnxruntime.__file__
    z = np.load(Path(__file__).with_name("oye_voces.npz"))
    frases = list(zip(z["dice"], np.split(z["a"], np.cumsum(z["n"])[:-1])))
    si = no = 0
    for dice, audio in frases:
        oye._oreja().hasta = 0.0
        pcm = np.concatenate([audio, np.zeros(8000, np.int16)]).astype("<i2").tobytes()
        llama = any([oye.escucha(pcm[i:i + 3200], i == 0)["llama"] for i in range(0, len(pcm), 3200)])
        si, no = si + (llama and dice.startswith("1")), no + (llama and dice.startswith("0"))
    print("su nombre:", si, "de", sum(d.startswith("1") for d, _ in frases), "· otra cosa:", no)
    assert si >= .85 * sum(d.startswith("1") for d, _ in frases) and no <= 2


if __name__ == "__main__":
    main()
