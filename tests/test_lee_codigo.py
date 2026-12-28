"""Lo que LIV lee por su cuenta en un codigo antes de pedir el clic."""
import unittest

from nucleo import lee_codigo


class LeeTests(unittest.TestCase):
    def test_what_changes_things_is_found_in_each_program(self):
        casos = (("revit", "doc.Delete(ids);", "Borra elementos del modelo."), ("revit", "doc.SaveAs(ruta);", "Guarda o sincroniza el modelo."),
                 ("revit", "doc.Export(dir, n, o);", "Saca archivos: exporta o imprime."), ("revit", "File.WriteAllText(r, t);", "Lee o escribe archivos de tu PC."),
                 ("autocad", "e.Erase();", "Borra objetos del dibujo."), ("autocad", "db.SaveAs(r, v);", "Guarda el dibujo."),
                 ("blender", "bpy.data.objects.remove(o)", "Borra cosas de la escena."), ("blender", "bpy.ops.wm.save_as_mainfile(filepath=r)", "Guarda el archivo de Blender."))
        for programa, codigo, dice in casos:
            self.assertIn(dice, lee_codigo.lee(programa, codigo)[1], codigo)
        for programa, codigo, dice in (("revit", "Wall.Create(doc, c, n, false);", "Crea elementos o vistas nuevos."), ("revit", 'p.Set("x");', "Cambia datos de elementos: nombres o parámetros."),
                                       ("autocad", 'e.Layer = "0";', "Cambia capas o el aspecto de los objetos."), ("blender", "o.location = (0, 0, 1)", "Mueve, gira o escala objetos.")):
            self.assertIn(dice, lee_codigo.lee(programa, codigo)[0], codigo)

    def test_it_does_not_take_a_comment_for_an_order(self):
        hace, ojo = lee_codigo.lee("revit", "// aqui no hay doc.Delete(ids)\nv.Scale = 50;")
        self.assertEqual(ojo, [])
        self.assertNotIn("borre", hace[-1], "pero tampoco asegura que no borra")

    def test_it_only_says_that_it_does_not_when_it_can_know(self):
        self.assertIn("No he visto llamadas conocidas para borrar, guardar ni sacar archivos.", lee_codigo.lee("revit", "v.Scale = 50;")[0])
        for codigo in ('Process.Start("x");', 't.GetMethod("De" + "lete").Invoke(doc, a);', "ed.Command(x);"):
            hace, ojo = lee_codigo.lee("revit" if "ed." not in codigo else "autocad", codigo)
            self.assertEqual((hace, len(ojo)), ([], 1), codigo)
            self.assertIn("no sé decirte", ojo[0])
        for programa, lisp in (("autocad", True), ("otro", False)):
            self.assertIn("No puedo comprobar", lee_codigo.lee(programa, '(command "ERASE")', lisp)[1][0])


if __name__ == "__main__":
    unittest.main()
