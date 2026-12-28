"""El guion fijo de LIV para AutoCAD: comprobar que el dibujo es el aprobado y cambiarlo, todo bajo el mismo bloqueo.

No es codigo libre. El texto es siempre este: viaja con LIV, se comprueba su huella antes de usarlo y Claude ni lo
escribe ni lo cambia. Solo recibe datos: los pasos (que capas borrar o juntar, cuanto escalar, cuanto mover), la huella
que debe tener el dibujo y las capas bloqueadas que la persona ha dejado abrir. Si la huella no es esa, no toca nada. Si
algo falla a la mitad, no queda nada hecho: tampoco una capa sin su candado.

Lo usa `plano`, con el clic de la persona en cada cambio, y el ensayo sobre una copia.
"""
from __future__ import annotations

import hashlib
import json

from .errores import Fallo

GUION = r'''
string modo = (string)data["modo"];
string espera = (string)data["espera"] ?? "";
var pasos = (data["pasos"] as JArray ?? new JArray()).OfType<JObject>().ToList();
var solo = new HashSet<string>((data["solo"] as JArray ?? new JArray()).Select(x => (string)x), StringComparer.OrdinalIgnoreCase);
int tarda = Math.Min((int?)data["tarda_ms"] ?? 0, 60000);
var fija = System.Globalization.CultureInfo.InvariantCulture;

Func<Transaction, OpenMode, List<Entity>> todos = (t, como) =>
{
    var tabla = (BlockTable)t.GetObject(db.BlockTableId, OpenMode.ForRead);
    var modelo = (BlockTableRecord)t.GetObject(tabla[BlockTableRecord.ModelSpace], OpenMode.ForRead);
    var lista = new List<Entity>();
    foreach (ObjectId id in modelo)
        if (!id.IsErased && t.GetObject(id, OpenMode.ForRead) is Entity e) lista.Add(e);
    return lista.OrderBy(e => e.Handle.Value).ToList();
};
Func<List<Entity>, string> huella = lista =>
{
    using (var suma = System.Security.Cryptography.SHA256.Create())
    {
        var texto = new System.Text.StringBuilder();
        foreach (var e in lista)
        {
            texto.Append(e.Handle.ToString()).Append('|').Append(e.GetType().Name).Append('|').Append(e.Layer).Append('|');
            try
            {
                var c = e.GeometricExtents;
                foreach (var v in new[] { c.MinPoint.X, c.MinPoint.Y, c.MinPoint.Z, c.MaxPoint.X, c.MaxPoint.Y, c.MaxPoint.Z })
                    texto.Append(v.ToString("R", fija)).Append(' ');
            }
            catch (Autodesk.AutoCAD.Runtime.Exception) { texto.Append("sin caja"); }
            texto.Append('\n');
        }
        return BitConverter.ToString(suma.ComputeHash(System.Text.Encoding.UTF8.GetBytes(texto.ToString()))).Replace("-", "").ToLowerInvariant();
    }
};

if (tarda > 0) System.Threading.Thread.Sleep(tarda);
using (var t = db.TransactionManager.StartTransaction())
{
    var lista = todos(t, OpenMode.ForRead);
    string antes = huella(lista);
    if (modo == "mira")
        return new Dictionary<string, object> { ["resultado"] = "MIRADO", ["huella"] = antes, ["objetos"] = lista.Count,
            ["archivo"] = doc.IsNamedDrawing ? doc.Name : "" };
    var conocidos = new[] { "borra", "capa", "escala", "mueve" };
    if (modo != "cambia" || espera.Length != 64 || pasos.Count == 0 || pasos.Any(p => !conocidos.Contains((string)p["que"])))
        return new Dictionary<string, object> { ["resultado"] = "SIN_DATOS", ["huella"] = antes, ["objetos"] = lista.Count };
    if (espera != antes)
        return new Dictionary<string, object> { ["resultado"] = "OTRO_DIBUJO", ["huella"] = antes, ["objetos"] = lista.Count };
    var abre = new HashSet<string>((data["abre"] as JArray ?? new JArray()).Select(x => (string)x), StringComparer.OrdinalIgnoreCase);
    var candados = new List<LayerTableRecord>();
    foreach (ObjectId id in (LayerTable)t.GetObject(db.LayerTableId, OpenMode.ForRead))
    {
        var suya = (LayerTableRecord)t.GetObject(id, OpenMode.ForRead);
        if (!suya.IsLocked || !abre.Contains(suya.Name)) continue;
        suya.UpgradeOpen();
        suya.IsLocked = false;
        candados.Add(suya);
    }
    var tocados = new HashSet<string>();
    foreach (var paso in pasos)
    {
        string que = (string)paso["que"], a = (string)paso["a"] ?? "";
        var de = new HashSet<string>((paso["de"] as JArray ?? new JArray()).Select(x => (string)x), StringComparer.Ordinal);
        double x = (double?)paso["x"] ?? 0.0, y = (double?)paso["y"] ?? 0.0;
        var matriz = que == "escala" ? Matrix3d.Scaling((double)paso["factor"], new Point3d(x, y, 0)) : Matrix3d.Displacement(new Vector3d(x, y, 0));
        if (que == "capa")
        {
            var capas = (LayerTable)t.GetObject(db.LayerTableId, OpenMode.ForRead);
            if (!capas.Has(a))
            {
                capas.UpgradeOpen();
                var nueva = new LayerTableRecord { Name = a, Color = Autodesk.AutoCAD.Colors.Color.FromColorIndex(Autodesk.AutoCAD.Colors.ColorMethod.ByAci, (short?)paso["color"] ?? 7) };
                capas.Add(nueva);
                t.AddNewlyCreatedDBObject(nueva, true);
            }
        }
        foreach (var e in lista)
        {
            if (e.IsErased || (solo.Count > 0 && !solo.Contains(e.Handle.ToString()))) continue;
            if ((que == "borra" || que == "capa") && !de.Contains(e.Layer)) continue;
            if (((LayerTableRecord)t.GetObject(e.LayerId, OpenMode.ForRead)).IsLocked)
                return new Dictionary<string, object> { ["resultado"] = "CAPA_BLOQUEADA", ["huella"] = antes, ["objetos"] = lista.Count };
            if (!e.IsWriteEnabled && candados.Count > 0) t.GetObject(e.ObjectId, OpenMode.ForWrite, false, true);
            if (!e.IsWriteEnabled) e.UpgradeOpen();
            if (que == "borra") e.Erase();
            else if (que == "capa") e.Layer = a;
            else e.TransformBy(matriz);
            tocados.Add(e.Handle.ToString());
        }
    }
    foreach (var suya in candados) suya.IsLocked = true;
    var quedan = todos(t, OpenMode.ForRead);
    string despues = huella(quedan);
    t.Commit();
    return new Dictionary<string, object> { ["resultado"] = "CAMBIADO", ["antes"] = antes, ["huella"] = despues,
        ["objetos"] = quedan.Count, ["tocados"] = tocados.Count };
}
'''.strip() + "\n"

# Si alguien toca una letra del guion sin querer, no se manda.
HUELLA = "bad08e88049c78522720de22aa9b9b53229d35a5f16199bbff27beaa18382c0e"
CAMPOS = {"modo", "espera", "pasos", "solo", "abre", "tarda_ms"}


def orden(para: str = "test", **datos) -> dict:
    """Lo que se manda a `dwg_send_code`: el texto de siempre y unos datos."""
    if hashlib.sha256(GUION.encode("utf-8")).hexdigest() != HUELLA:
        raise Fallo("El guion de AutoCAD no es el que viene con LIV. No lo uso.", "GUION_TOCADO", 500)
    if sobra := set(datos) - CAMPOS:
        raise ValueError(f"el guion no conoce «{sorted(sobra)[0]}»")
    return {"code": GUION, "data": datos, "usage_context": para}


def resultado(hoja: dict) -> dict:
    """Lo que contesta, o un fallo si no ha llegado al final."""
    dentro = hoja.get("result")
    if hoja.get("ok") is True and isinstance(dentro, str):
        dentro = json.loads(dentro)
    if hoja.get("ok") is not True or not isinstance(dentro, dict) or "resultado" not in dentro:
        # Si no llego a empezar, no ha tocado nada. Si se rompio dentro, su transaccion no se cerro y AutoCAD la deshace.
        # Cualquier otra cosa no dice nada: no se sabe.
        raise Fallo("El guion no ha terminado bien en AutoCAD.", {False: "GUION_NO_EMPEZO", True: "GUION_FALLO"}.get(hoja.get("executed"), "GUION_RARO"), 502)
    return dentro
