"""LIV: un agente que escucha, decide y actua en tu PC.

El centro es `agente.py`: un modelo grande por API que elige que hacer y lo
hace con herramientas. Todo lo demas son sus manos (`pc`, `archivos`), su
memoria (`memoria`, `avisos`) y la puerta por la que habla con la pantalla
(`servidor`). El oido y la voz viven aparte, en `sentidos`, y no salen del PC.
"""
VERSION = "1.14.0"
# Que trae, en una o dos frases para la persona: se le dicen una vez al ponerse esta version. Se cambia con ella.
# NUEVO es lo que se nota en el PC. Lo que solo es de la tablet, el celular o su app va en MOVIL, y en el PC no se dice; lo que no haya, "".
NUEVO = ("1.14.0", "Tu agenda se contesta: cuando te aviso eliges Completada o Postergar, y al acabar el día te cuento qué cumpliste. Y las imágenes que me mandas ya van adjuntas en tus correos.")
MOVIL = "Toca un aviso de tu agenda y se abre su ficha: ahí lo completas o lo postergas. En la Agenda, «Cómo va» te enseña lo cumplido, lo postergado y lo que falta."
TRAE = NUEVO[1] if NUEVO[0] == VERSION else ""
BETA = True                     # se ensena junto a la version, no va dentro: las versiones se comparan por sus numeros
