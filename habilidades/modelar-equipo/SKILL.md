---
name: modelar-equipo
donde: pc
description: Modelar en 3D cualquier elemento con detalle (un equipo, una válvula, un difusor, una pieza, un mueble, una luminaria) en SketchUp, Blender, Revit o AutoCAD, a partir de su catálogo, su plano y sus fotos. Úsala siempre que pidan modelar o dibujar algo, o dejarlo más detallado.
---

# Modelar cualquier elemento, de verdad

Vale para lo que pidan: una bomba, un cassette, una rejilla, una válvula, una silla, una farola. Lo que se espera es que quien lo conozca
lo reconozca al verlo. Una caja con las medidas correctas no vale.
**Si hablas con la persona y es para SketchUp, no lo hagas aquí: `modelar_aparte`.** Lo hacen entre dos, uno dibuja y otro revisa, y tú sigues libre.
Lo que viene es para quien modela, y para Blender, Revit o AutoCAD.
Trabaja sin ir contándolo: al principio una frase corta («Busco la ficha y lo modelo») y nada más hasta el permiso.

**No empieces mirando si el programa está abierto, ni te pares si no contesta.** En SketchUp, los pasos 1, 2 y 3 (la ficha, las fotos y el
boceto) se hacen igual con él cerrado; solo el 4 lo necesita.

## 1. Mira cómo es antes de dibujar nada

1. Si la persona ha mandado fotos o una ficha, empieza por ahí.
2. Busca en internet la marca y el modelo exactos con «ficha técnica», «manual de instalación» o «dimensiones» (y en el
   idioma del fabricante: «scheda tecnica», «installation manual», «datasheet»). Prefiere la web del fabricante.
3. Con `leer_pagina` y `busca` («dimensiones», el modelo) encuentra en qué página del PDF está el plano acotado.
4. Con `mirar_web` **mira** esa página y la portada, o la página del producto: el plano da las medidas y las fotos dan la forma.
   Si las cotas salen pequeñas, vuelve a pedir la página con `acerca` y el trozo del plano.
   Las medidas de texto solas engañan; no modeles sin haber visto el equipo si hay alguna imagen a mano.
5. Si no es de una marca concreta («una válvula de mariposa DN100»), elige uno corriente de un fabricante que publique su ficha y di cuál. Si
   solo hace falta saber cómo es, `mirar_web` con `fotos_de` busca en una biblioteca abierta. Si hay varios modelos que encajan con lo pedido y
   son distintos por fuera, toma el más probable y dilo; no te pares a preguntar.
6. Si un sitio no deja leerlo, no te rindas: ve al siguiente resultado o busca con otras palabras, al menos cuatro o cinco sitios.
   Los recopiladores (manualslib, archiexpo, e-catalog) suelen cerrar la puerta: mejor el PDF en la web del fabricante, también la de otro país, o
   la de un distribuidor. Si no hay imágenes de ese modelo, usa las de la misma serie y dilo.

Guarda con `guardar_catalogo` la ficha en la que te bases: la persona la tendrá en Documentos\LIV\Catálogos.

## 2. Haz la lista de lo que se ve

Antes de la primera pieza ten claro, con medida y sitio: el volumen principal y qué forma tiene de verdad (¿redondo, abombado, se estrecha?);
las partes que lo distinguen de otros de su clase; relieves, mandos, pantalla, botones y marca; rejillas, uniones y tornillería grande; patas o
soportes; y cada conexión (agua, gas, aire, humos, desagüe, electricidad) con su diámetro y su cota. Lo que el plano no acota, sácalo por
proporción sobre una medida conocida del mismo dibujo. No te inventes conexiones.

## 3. Dibuja, mira y corrige

En SketchUp, con `usar_programa` y la herramienta `boceto`: no toca el modelo y te devuelve la imagen.

- Una pieza por cada cosa que se distingue. Entre 20 y 60 suele ser lo justo; algo sencillo pide menos.
- Nada de aristas vivas donde el equipo no las tiene: `redondeo` y `canto` en carcasas y frontales; `prisma` con radios para
  los contornos y relieves, con `huecos` si está agujereado (bridas, placas, bocas); `torno` para todo lo redondo que cambia de grosor (cuerpos de
  bomba, motores, mandos, cúpulas); `transicion` para reducciones y campanas; `secciones` para todo lo abombado o que cambia de forma por el camino
  (asientos, carcasas, volutas): una sola pieza, nunca trozos apilados; `esfera`; `tuberia` para tubos, y con `medidas` para asas, marcos y patas planas; `texto` para la marca. Lo que va en círculo (pernos, aspas, radios), con `repite` y `alrededor`; lo que hay a
  los dos lados, con `espejo`.
- **Pon en `cotas` lo que da la ficha**: ancho, fondo y alto del cuerpo, y dónde cae cada conexión, con su página en `de`. LIV las comprueba con cuentas en
  cada boceto y la persona ve la tabla. No las cambies para que cuadren: si una no cuadra, está mal el modelo, o la has leído mal del plano.
- Cada boceto vuelve con su `revision`. Déjala limpia antes de afinar la forma: una pieza en el aire, una enterrada que no se ve, dos iguales
  en el mismo sitio, o dos caras en el mismo plano, que en SketchUp parpadean. Lo que se apoya en otra pieza entra 1 mm en ella; lo que asoma, sale 1 mm.
- Colores como los de la foto.
- Compara la imagen con la foto punto por punto: proporciones, contornos, dónde está cada cosa, qué falta. Corrige con
  `base` y solo las piezas que cambian. Haz al menos dos vueltas, y mira también las vistas donde están las conexiones.
- Si una zona pequeña no se aprecia, `solo` con sus piezas la enseña de cerca.

En otro programa, usa lo que tenga para ver lo que llevas y sigue el mismo orden.

## 4. Ponlo

El último boceto le sale a la persona en 3D al acabar tu turno, con un botón para ponerlo. Si te ha pedido verlo antes, termina ahí: una
frase y nada más. Si no, `estado`. Si SketchUp no contesta, termina también («Lo tienes para verlo: al pulsar «Ponerlo en SketchUp» se abre»);
el boceto queda guardado. Si más tarde te pide ponerlo, sigue desde aquí con ese mismo `boceto`.

`crear_equipo` con el `boceto`. Si ya había una versión peor del mismo equipo en el modelo, `sustituye` con su id: no dejes
varias al lado. Si hay varias tuyas de antes, cambia una y ofrece borrar las otras. Espera su permiso; es uno solo.

## 5. Cuéntalo corto

Una frase con lo que hay puesto. En pantalla, sin leerlo en voz alta: de qué documento salen las medidas, qué partes son por proporción y
qué no has podido encontrar.

## Un ejemplo de cómo se dicen las piezas (frontal de un equipo mural de 450 × 760)

```json
[{"nombre": "carcasa", "forma": "caja", "medidas": [450, 350, 760], "en": [0, 25, 0], "redondeo": 3, "color": "#d5d8da"},
 {"nombre": "frontal", "forma": "caja", "medidas": [450, 24, 758], "en": [0, 1, 1], "eje": "y", "redondeo": 8, "canto": 6, "color": "#f1f2f0"},
 {"nombre": "relieve", "forma": "prisma", "eje": "y", "largo": 12, "canto": 5, "en": [0, -8, 0], "color": "#f1f2f0",
  "perfil": [[20, 720], [430, 720], [380, 640, 60], [350, 180], [330, 40, 30], [120, 40, 30], [100, 180], [70, 640, 60]]},
 {"nombre": "mando", "forma": "torno", "eje": "y", "en": [225, -26, 120], "color": "#3b4045", "perfil": [[14, 0], [17, 3], [17, 18]]},
 {"nombre": "salida de humos", "forma": "tuberia", "diametro": 125, "codo": 85, "recorrido": [[225, 150, 760], [225, 150, 900], [90, 150, 900]]},
 {"nombre": "marca", "forma": "texto", "texto": "MARCA", "alto": 18, "relieve": 2, "negrita": true, "cara": "frente", "en": [225, -8, 215]}]
```

Lo que va delante tiene menos `y`: el frontal acaba en y = 1, el relieve sale hasta -8 y lo que se apoya en él empieza ahí. Un `torno` o un
`cilindro` crece hacia +y desde su punto: para que un mando sobresalga, ponlo a la distancia que sale, en negativo.
