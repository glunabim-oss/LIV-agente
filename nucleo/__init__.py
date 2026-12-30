"""LIV: un agente que escucha, decide y actua en tu PC.

El centro es `agente.py`: un modelo grande por API que elige que hacer y lo
hace con herramientas. Todo lo demas son sus manos (`pc`, `archivos`), su
memoria (`memoria`, `avisos`) y la puerta por la que habla con la pantalla
(`servidor`). El oido y la voz viven aparte, en `sentidos`, y no salen del PC.
"""
VERSION = "1.8.0"
# Que trae, en una o dos frases para la persona: se le dicen una vez al ponerse esta version. Se cambia con ella.
NUEVO = ("1.8.0", "En la tablet, los recordatorios llevan dos botones: «Hecha» y «En 10 minutos». Contestas desde el propio aviso, sin abrirme.")
TRAE = NUEVO[1] if NUEVO[0] == VERSION else ""
BETA = True                     # se ensena junto a la version, no va dentro: las versiones se comparan por sus numeros
