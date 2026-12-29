---
name: trabajar-en-sketchup
donde: pc
description: Cómo funciona SketchUp por dentro y cómo se trabaja bien en él: por qué un sólido no cierra, caras que parpadean o desaparecen, componentes y etiquetas, importar un DWG, secciones, escenas y peso del modelo. Úsala al revisar u ordenar un modelo de SketchUp o si preguntan cómo se hace algo ahí.
---

# Trabajar en SketchUp

Para modelar un equipo o una pieza, la habilidad es `modelar-equipo`. Esta es para el modelo entero: entenderlo, revisarlo, ordenarlo y
contestar cómo se hace algo. Si el SketchUp de la persona está en español, los menús salen con otro nombre: di el nombre en español que
corresponda y, entre paréntesis, el inglés.

## Lo que puedes hacer tú y lo que no

- Con `usar_programa`: `estado`, `mirar_modelo`, `revisar_modelo`, `ver` (una imagen), `boceto`, `crear_equipo`, `colocar` copias de un
  componente, `mover` y girar, `borrar` lo que está suelto y `guardar_copia`.
- No puedes empujar una cara, editar dentro de un componente, poner etiquetas a lo que ya hay, hacer secciones ni escenas, ni importar o
  exportar. Eso lo hace la persona: dile los pasos, cortos y en orden. No digas que lo harás tú.
- Antes de opinar de su modelo, míralo: `mirar_modelo` para saber qué hay y `revisar_modelo` para lo que está mal.

## Cómo piensa SketchUp

- Solo hay aristas y caras. Una cara existe si sus aristas cierran un contorno en un mismo plano.
- **Lo suelto se pega.** Dos geometrías sueltas que se tocan se unen y se cortan; por eso mover una se lleva la otra. Un grupo o un
  componente lo evita: lo primero al acabar un volumen es agruparlo.
- **Grupo o componente.** Un grupo es para algo único. Un componente se repite: al editar uno cambian todos, y pesa mucho menos que copiar
  grupos. Para cambiar solo uno: botón derecho, «Hacer único» (Make Unique).
- **Etiquetas** (Tags, antes capas). Controlan qué se ve, no separan la geometría. Van en grupos y componentes; las aristas y caras, siempre sin
  etiqueta. Es el error de quien viene de AutoCAD.
- **El punto de inserción** de un componente es el origen de sus ejes. Se cambia con botón derecho, «Cambiar ejes» (Change Axes).
- **Tolerancia.** Los puntos a menos de una milésima de pulgada (0,025 mm) son el mismo, y no se crean aristas más cortas. Con detalles muy pequeños
  faltan caras: se modela a mayor escala, por ejemplo por 100, y se reduce al final.
- Cada cara tiene anverso y reverso. En un volumen bien hecho se ve el anverso por fuera; el reverso a la vista da problemas al exportar o al
  hacer un render. Se arregla con «Invertir caras» (Reverse Faces) y «Orientar caras» (Orient Faces).

## Averías y su arreglo

| Lo que ve | Por qué | Qué hacer |
|---|---|---|
| Dos caras que parpadean | Dos grupos con una cara en el mismo plano | Separarlas 1 mm o más, dar grosor a la de encima, o meterlas en el mismo grupo para que se unan |
| Un volumen no es sólido | Falta una cara, hay una cara o arista dentro, o dos volúmenes unidos por una arista | «Información de la entidad» (Entity Info) dice si es sólido. Buscar el hueco, borrar lo de dentro. La extensión Solid Inspector lo señala |
| Se corta el modelo al acercarse | Geometría muy lejos del origen, un campo visual muy abierto, o la vista sin perspectiva | Mover todo cerca del origen, borrar lo que quedó lejos, campo visual de 30 a 35 grados, «Zoom a la extensión» |
| No se puede seleccionar o editar | Está dentro de un grupo, bloqueado, o su etiqueta está oculta | Doble clic para entrar; botón derecho, «Desbloquear»; mirar las etiquetas |
| Va lento | Demasiadas aristas, sombras, texturas grandes, cosas sin usar | Componentes en vez de copias, ocultar por etiquetas, quitar sombras y niebla, y «Purgar sin usar» en Información del modelo, Estadísticas |
| Las herramientas de sólidos no van | Alguno de los dos no es sólido, o no se solapan | Arreglar primero el que falle; para restar, el primero que se pulsa es el que corta |

## Medidas y escala

- Unidades: Información del modelo, Unidades. Para instalaciones, milímetros. Plantilla en milímetros desde el principio.
- Medida exacta: se escribe sin pulsar en ningún sitio, justo después de empezar la línea, mover o empujar, y Entrar. Se puede poner la unidad: `250mm`.
- Copiar en fila: Mover con Ctrl, escribir la distancia, y después `x5` para cinco copias o `/5` para repartir cinco en ese tramo.
- Escalar todo el modelo a una medida conocida: con la cinta métrica, medir dos puntos, escribir lo que tendría que medir y aceptar.
  Dentro de un grupo, cambia solo ese grupo.

## Traer un plano de AutoCAD

1. En el DWG: una copia, sin capas que sobren, cerca del origen y mejor por debajo de 15 MB. Tú puedes dejárselo así con `plano_autocad`.
2. Archivo, Importar, tipo AutoCAD, y en Opciones la unidad del plano. Es lo que más se equivoca: si entra enorme o diminuto, es la unidad.
   Para un plano en planta, «Import Linework Flattened» lo deja todo a cota 0.
3. Comprobar una medida conocida con la cinta antes de dibujar nada encima.
4. Agruparlo, ponerle su etiqueta y bloquearlo. Se modela encima, en otros grupos.

Las versiones de suscripción (Go, Pro, Studio) importan y exportan DWG y DXF.

## Enseñarlo y sacarlo

- **Sección**: herramienta Plano de sección, pulsar una cara; las flechas fijan la dirección. Solo hay una activa en cada contexto. El relleno pide que
  cada volumen cortado sea cerrado: si uno sale vacío, no es sólido; botón derecho en el plano, Troubleshoot Section Fill, señala dónde. File, Export,
  Section Slice la saca aparte.
- **Escenas**: guardan la vista, las etiquetas visibles, la sección y el estilo. Una por cada lámina, y LayOut las coge de ahí.
- **Listado de materiales**: Generate Report cuenta componentes por su definición y lo saca en CSV. Por eso importa que cada equipo sea un
  componente con buen nombre.
- **A Revit o BIM**: clasificar los componentes con su tipo IFC (el clasificador) y exportar IFC. Comprueba el resultado con OpenBIM si está conectado.

## Al revisar un modelo suyo

Cuenta primero lo que cambia algo: medidas en otra unidad, piezas repetidas en el mismo sitio, sólidos abiertos que haya que medir, geometría suelta. Di cuál es
cada una por su nombre y qué hacer. No propongas rehacer lo que funciona, y no arregles nada que no te haya pedido.
Si no estás seguro de dónde está un menú en su versión, dilo y búscalo en help.sketchup.com antes de inventarlo.
