"""LIV: un agente que escucha, decide y actua en tu PC.

El centro es `agente.py`: un modelo grande por API que elige que hacer y lo
hace con herramientas. Todo lo demas son sus manos (`pc`, `archivos`), su
memoria (`memoria`, `avisos`) y la puerta por la que habla con la pantalla
(`servidor`). El oido y la voz viven aparte, en `sentidos`, y no salen del PC.
"""
VERSION = "1.13.0"
# Que trae, en una o dos frases para la persona: se le dicen una vez al ponerse esta version. Se cambia con ella.
# NUEVO es lo que se nota en el PC. Lo que solo es de la tablet, el celular o su app va en MOVIL, y en el PC no se dice; lo que no haya, "".
NUEVO = ("1.13.0", "Me abro ya a pantalla completa, y llamarme con la tecla no me encoge. Tu firma con imagen es la misma en todos tus aparatos: la cambias en uno y cambia en los demás.")
MOVIL = "El menú de abajo del celular está ordenado: tus seis de siempre en su fila y lo demás en fichas al tocar «Más». Los correos que envías desde aquí llevan ya la firma de tu PC."
TRAE = NUEVO[1] if NUEVO[0] == VERSION else ""
BETA = True                     # se ensena junto a la version, no va dentro: las versiones se comparan por sus numeros
