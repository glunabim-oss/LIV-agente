"""LIV: un agente que escucha, decide y actua en tu PC.

El centro es `agente.py`: un modelo grande por API que elige que hacer y lo
hace con herramientas. Todo lo demas son sus manos (`pc`, `archivos`), su
memoria (`memoria`, `avisos`) y la puerta por la que habla con la pantalla
(`servidor`). El oido y la voz viven aparte, en `sentidos`, y no salen del PC.
"""
VERSION = "1.16.0"
# Que trae, en una o dos frases para la persona: se le dicen una vez al ponerse esta version. Se cambia con ella.
# NUEVO es lo que se nota en el PC. Lo que solo es de la tablet, el celular o su app va en MOVIL, y en el PC no se dice; lo que no haya, "".
NUEVO = ("1.16.0", "Antes de aprobar un correo puedes corregirlo tú: pulsa Corregir y cambia el texto, a quién va o el sitio de cada imagen. No gasta Claude y no sale hasta que lo apruebes.")
MOVIL = ""
TRAE = NUEVO[1] if NUEVO[0] == VERSION else ""
BETA = True                     # se ensena junto a la version, no va dentro: las versiones se comparan por sus numeros
