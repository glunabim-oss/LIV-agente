"""Que hace un programa que LIV ha escrito para Revit, AutoCAD o Blender, leido en el propio codigo.

Sirve para la tarjeta de permiso: lo que el modelo dice que hace va con su nombre, y al lado va esto, que no depende de el. Se
buscan por su nombre las ordenes conocidas que cambian cosas. Es una ayuda para leer, no un certificado: una orden puede estar
y no llegar a usarse, y otra que no este en la lista, o que se llame de forma indirecta, no se ve. Por eso no encontrar algo se
dice como lo que es («no he visto llamadas conocidas para…»), y nunca como que no lo hace. Lo que LIV si puede asegurar es de
sus propios guiones, que son fijos y se comprueban antes de mandarlos.
"""
from __future__ import annotations

import re

_TROZOS = {"cs": re.compile(r'(?s)@"(?:[^"]|"")*"|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*.*?\*/'),
           "py": re.compile(r'(?s)""".*?"""|\'\'\'.*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|#[^\n]*'),
           "lisp": re.compile(r'(?s)"(?:\\.|[^"\\])*"|;[^\n]*')}
# De cada programa: que se dice, si es para ojear bien, y como se reconoce en el codigo.
REVIT = (
    ("Borra elementos del modelo.", True, r"\.Delete\s*\("),
    ("Guarda o sincroniza el modelo.", True, r"\.Save(As)?\s*\(|SynchronizeWithCentral"),
    ("Saca archivos: exporta o imprime.", True, r"\.Export(Image)?\s*\(|SubmitPrint|PrintManager"),
    ("Lee o escribe archivos de tu PC.", True, r"\b(File|Directory|FileInfo|FileStream|StreamWriter|StreamReader)\b\s*[.(]"),
    ("Mete en el modelo familias, vínculos o archivos.", False, r"\.LoadFamily|\.Link\s*\(|\.Import\s*\(|RevitLinkType\.Create|ImageType\.Create"),
    ("Crea elementos o vistas nuevos.", False, r"\b(?!Transaction|List|HashSet)\w+\.Create\w*\s*\(|\.New(Family|Detail|Model|Room|Tag|Dimension|TextNote|Area|Space|Duct|Pipe)\w*\s*\("),
    ("Hace copias.", False, r"\.Duplicate\s*\(|\.Copy(Element|Elements)\s*\("),
    ("Mueve, gira o refleja elementos.", False, r"\.(Move|Rotate|Mirror)(Element|Elements)?\s*\("),
    ("Cambia qué se ve en las vistas y cómo.", False, r"SetCategoryHidden|\.HideElements|UnhideElements|HideCategor|IsolateElement|IsolateCategor|OverrideGraphic|"
                                                       r"SetElementOverrides|SetCategoryOverrides|SetFilter(Visibility|Overrides)|CropBox|ViewTemplateId\s*=|AreAnnotationCategoriesHidden|"
                                                       r"SetWorksetVisibility|DetailLevel\s*=|DisplayStyle\s*=|\.Scale\s*=[^=]"),
    ("Cambia datos de elementos: nombres o parámetros.", False, r"\.Set(ValueString)?\s*\(|\.Name\s*=[^=]"),
)
AUTOCAD = (
    ("Borra objetos del dibujo.", True, r"\.Erase\s*\("),
    ("Guarda el dibujo.", True, r"\.Save(As)?\s*\(|QSAVE"),
    ("Saca archivos: exporta o imprime.", True, r"\.DxfOut|\.Export|Wblock|PlotEngine|PlotFactory"),
    ("Lee o escribe archivos de tu PC.", True, r"\b(File|Directory|FileStream|StreamWriter|StreamReader)\b\s*[.(]"),
    ("Crea objetos nuevos.", False, r"\.AppendEntity|AddNewlyCreatedDBObject"),
    ("Mueve, gira o escala objetos.", False, r"\.TransformBy\s*\("),
    ("Cambia capas o el aspecto de los objetos.", False, r"\.(Layer|LayerId|Color|ColorIndex|Linetype|LineWeight|IsOff|IsFrozen|IsLocked)\s*=[^=]"),
    ("Cambia textos.", False, r"\.(TextString|Contents)\s*=[^=]"),
)
BLENDER = (
    ("Borra cosas de la escena.", True, r"\.remove\s*\(|\.delete\s*\(|\.clear\s*\(|read_factory_settings"),
    ("Guarda el archivo de Blender.", True, r"save_(as_)?mainfile"),
    ("Saca archivos: exporta o hace una imagen.", True, r"export|\.render\.render|\.save_render"),
    ("Lee o escribe archivos de tu PC.", True, r"\bopen\s*\(|\bshutil\b|\bpathlib\b|import_scene|wm\.\w*import"),
    ("Crea objetos nuevos.", False, r"primitive_\w+_add|\.objects\.new|\.meshes\.new|_add\s*\("),
    ("Cambia materiales o colores.", False, r"\.materials\b|diffuse_color|\.inputs\["),
    ("Mueve, gira o escala objetos.", False, r"\.(location|rotation_euler|scale|dimensions)\b[^\n=]*=[^=]|ops\.transform\."),
)
# Con esto, el codigo puede hacer cosas que aqui no se ven.
FUERA = {"cs": r"\b(Process|HttpClient|WebClient|WebRequest|Socket|Registry|Activator|DllImport|dynamic|GetMethod|InvokeMember|PostCommand|SendStringToExecute)\b"
               r"|Reflection|Assembly\.|\.Command(Async)?\s*\(|CSharpScript",
         "py": r"\b(subprocess|socket|requests|urllib|ctypes|importlib|eval|exec|__import__|getattr)\b|\bos\.",
         "lisp": r"."}
DE = {"revit": ("cs", REVIT), "autocad": ("cs", AUTOCAD), "blender": ("py", BLENDER)}
NO = {"Borra": "borrar", "Guarda": "guardar", "Saca": "sacar archivos"}      # lo que se dice que no se ha visto


def lee(programa: str, codigo: str, lisp: bool = False) -> tuple[list[str], list[str]]:
    """Lo que hace, y de eso lo que hay que mirar bien. En LISP las ordenes son de AutoCAD y no se sabe leerlas: se dice."""
    if lisp or programa not in DE:
        return [], ["No puedo comprobar qué hace leyéndolo: puede cambiar cualquier cosa. Si no lo esperabas, di que no."]
    lengua, cuales = DE[programa]
    limpio = _TROZOS[lengua].sub(lambda m: " " if m[0][:2] in ("//", "/*") or m[0][0] == "#" else '""', codigo)
    hace = [dice for dice, ojo, busca in cuales if not ojo and re.search(busca, limpio)]
    ojo = [dice for dice, malo, busca in cuales if malo and re.search(busca, limpio)]
    if re.search(FUERA[lengua], limpio):
        ojo.append("Usa cosas de fuera del programa, y de esas no sé decirte qué hacen. Si no lo esperabas, di que no.")
    else:
        faltan = [NO[dice.split()[0]] for dice, malo, busca in cuales if malo and dice.split()[0] in NO and not re.search(busca, codigo, re.I)]
        if faltan:
            hace.append("No he visto llamadas conocidas para " + (", ".join(faltan[:-1]) + " ni " if len(faltan) > 1 else "") + faltan[-1] + ".")
    return hace, ojo
