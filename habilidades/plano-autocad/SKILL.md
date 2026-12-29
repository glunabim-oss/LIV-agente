---
name: plano-autocad
donde: pc
description: Lo de siempre con un plano en AutoCAD: dejar solo la arquitectura, quitar especialidades, ordenar o juntar capas, escalarlo a otra unidad y centrarlo en 0,0. Úsala cuando pidan limpiar, escalar, centrar u ordenar las capas de un plano.
---

# Preparar un plano en AutoCAD

Son tareas mecánicas: hazlas en dos llamadas a `plano_autocad`, sin leer objetos uno a uno ni escribir código.

1. **Mira**: `plano_autocad` sin `pasos`. Da las capas con cuántos objetos lleva cada una, la unidad y lo que mide.
2. **Hazlo todo de una vez**: `plano_autocad` con todos los `pasos` que pide y `para_que`. Así la persona aprueba una sola vez.
3. Si ha pedido guardarlo aparte, después: `usar_programa` con `dwg_save_drawing` y `output_path` con otro nombre. Nunca encima del original
   si no lo ha dicho.

## Limpiar la arquitectura

- Decide por el nombre de la capa y usa `dejar` o `quitar`, la lista más corta de las dos.
- Es arquitectura: muros, tabiques, puertas, ventanas, mamparas, escaleras, losas, cubierta, pilares, ejes y su numeración, mobiliario y
  artefactos fijos, nombres y niveles de recintos, cotas de arquitectura, viñeta.
- No lo es: clima, ventilación, ductos, calefacción, radiadores, gas, agua, alcantarillado, electricidad, iluminación, corrientes débiles,
  incendio, y sus textos, cotas y cálculos.
- Si una capa con muchos objetos no se sabe de qué es («0», «Capa1», «Defpoints»), déjala y dilo. Ante la duda se deja: quitar después es
  fácil. Pregunta solo si de eso depende casi todo el plano.

## Escalar

Compara la unidad que dice el dibujo con lo que mide. Una planta de vivienda mide unos 10 a 40 m: si ocupa 25 × 18 está en metros, si 2500 ×
1800 en centímetros, si 25000 × 18000 en milímetros. Usa `de` y `a`. Si no te ha dicho a qué unidad, pregúntaselo una vez y guárdalo con
`recordar`: será la misma siempre.

## Ordenar capas

Usa los nombres que la persona usa. Si no los sabes, pregúntaselos una vez y guárdalos con `recordar`. Un cambio puede juntar varias capas en una.

## Capas bloqueadas

No le pidas que las desbloquee, ni las dejes fuera por eso: pide el cambio igual. La tarjeta le dice cuáles son y, con su clic, LIV las abre
solo para ese cambio y las vuelve a bloquear. No las abras tú con `usar_programa`. Si LIV contesta que no puede, no ha tocado nada: díselo tal cual.

## El dibujo del antes y el después

La tarjeta ya enseña el plano con lo que se borra y lo que cambia de capa, y al acabar sale otra vez con lo que hay de verdad y lo que no cuadra
rodeado. No hagas tú capturas para eso ni se lo describas: dile que lo mire.

## Al acabar

Una frase corta con lo que conste: «hecho y comprobado» solo si lo dice la herramienta. LIV ya deja una copia del archivo antes de cada cambio.
Se vuelve atrás cerrando el dibujo sin guardar o abriendo esa copia; no digas que con Ctrl+Z: puede no deshacerlo.

- Si dice que el dibujo ha cambiado, no ha tocado nada: díselo tal cual.
- Si dice que algún objeto no ha quedado como se esperaba, di cuál es (qué es, su capa y su código), qué le pasa con las medidas que da la
  herramienta, y que el resto está comprobado. No supongas la causa. LIV ya lo ha dejado centrado en AutoCAD; para ver otro, `usar_programa` con
  `dwg_zoom_to_entity` y su código, y para saber más de él, `dwg_get_entity_properties`. No repitas el cambio.
- Si dice que NO SABE si se hizo, no lo repitas, ni lo des por hecho, ni lo intentes con `usar_programa`: en ese dibujo no se cambia nada más
  hasta aclararlo. Pide a la persona que mire el plano y, con lo que ella diga, usa `cambios_en_planos` con `resuelve`.

## Qué le hiciste al plano

`cambios_en_planos`: cada cambio con su fecha, lo que se aprobó y cómo quedó. Cuéntalo como lo dice, sin dar por comprobado lo que no lo está.
