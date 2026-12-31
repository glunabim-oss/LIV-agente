"""LIV: un agente que escucha, decide y actua en tu PC.

El centro es `agente.py`: un modelo grande por API que elige que hacer y lo
hace con herramientas. Todo lo demas son sus manos (`pc`, `archivos`), su
memoria (`memoria`, `avisos`) y la puerta por la que habla con la pantalla
(`servidor`). El oido y la voz viven aparte, en `sentidos`, y no salen del PC.
"""
VERSION = "1.22.0"
# Que trae, en una o dos frases para la persona: se le dicen una vez al ponerse esta version. Se cambia con ella.
# NUEVO es lo que se nota en el PC. Lo que solo es de la tablet, el celular o su app va en MOVIL, y en el PC no se dice; lo que no haya, "".
NUEVO = ("1.22.0", "Ya pongo logos e imágenes en tus Word, y los Word, Excel y PDF que hago se ven en la conversación, con un botón para guardarlos en PDF y otro para editarlos.")
MOVIL = "La bandeja del correo se pone al día sola mientras la miras."
TRAE = NUEVO[1] if NUEVO[0] == VERSION else ""
BETA = True                     # se ensena junto a la version, no va dentro: las versiones se comparan por sus numeros
