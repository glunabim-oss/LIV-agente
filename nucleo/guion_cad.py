"""El guion fijo de LIV para AutoCAD: comprobar que el dibujo es el aprobado y cambiarlo, todo bajo el mismo bloqueo.

No es codigo libre. El texto es siempre este: viaja con LIV, se comprueba su huella antes de usarlo y Claude ni lo
escribe ni lo cambia. Solo recibe datos: que capas quitar, cuanto escalar, cuanto mover y la huella que debe tener el
dibujo. Si la huella no es esa, no toca nada.

Hoy solo lo usa el ensayo, sobre una copia, y si la persona lo permite en ese momento.
"""
from __future__ import annotations

import hashlib
import json

from .errores import Fallo

GUION = r'''
string modo = (string)data["modo"];
string espera = (string)data["espera"] ?? "";
var quitar = new HashSet<string>((data["quitar"] as JArray ?? new JArray()).Select(x => (string)x), StringComparer.OrdinalIgnoreCase);
var solo = new HashSet<string>((data["solo"] as JArray ?? new JArray()).Select(x => (string)x), StringComparer.OrdinalIgnoreCase);
double factor = (double?)data["factor"] ?? 1.0;
double bx = (double?)data["base_x"] ?? 0.0, by = (double?)data["base_y"] ?? 0.0;
double dx = (double?)data["dx"] ?? 0.0, dy = (double?)data["dy"] ?? 0.0;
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
        return new Dictionary<string, object> { ["resultado"] = "MIRADO", ["huella"] = antes, ["objetos"] = lista.Count };
    if (modo != "cambia" || espera.Length != 64)
        return new Dictionary<string, object> { ["resultado"] = "SIN_DATOS", ["huella"] = antes, ["objetos"] = lista.Count };
    if (espera != antes)
        return new Dictionary<string, object> { ["resultado"] = "OTRO_DIBUJO", ["huella"] = antes, ["objetos"] = lista.Count };
    var van = lista.Where(e => solo.Count == 0 || solo.Contains(e.Handle.ToString())).ToList();
    var capas = van.Select(e => e.LayerId).Distinct().Select(id => (LayerTableRecord)t.GetObject(id, OpenMode.ForRead));
    if (capas.Any(c => c.IsLocked))
        return new Dictionary<string, object> { ["resultado"] = "CAPA_BLOQUEADA", ["huella"] = antes, ["objetos"] = lista.Count };
    var matriz = Matrix3d.Displacement(new Vector3d(dx, dy, 0)) * Matrix3d.Scaling(factor, new Point3d(bx, by, 0));
    int borrados = 0, movidos = 0;
    foreach (var e in van)
    {
        e.UpgradeOpen();
        if (quitar.Contains(e.Layer)) { e.Erase(); borrados++; }
        else if (factor != 1.0 || dx != 0.0 || dy != 0.0) { e.TransformBy(matriz); movidos++; }
    }
    var quedan = todos(t, OpenMode.ForRead);
    string despues = huella(quedan);
    t.Commit();
    return new Dictionary<string, object> { ["resultado"] = "CAMBIADO", ["antes"] = antes, ["huella"] = despues,
        ["objetos"] = quedan.Count, ["borrados"] = borrados, ["movidos"] = movidos };
}
'''.strip() + "\n"

# Si alguien toca una letra del guion sin querer, no se manda.
HUELLA = "71b2357f5928b31d8497aa5f4ce889a0ecf04043ae9c0b3aac6d47452b5a3bb0"
CAMPOS = {"modo", "espera", "quitar", "solo", "factor", "base_x", "base_y", "dx", "dy", "tarda_ms"}


def orden(**datos) -> dict:
    """Lo que se manda a `dwg_send_code`: el texto de siempre y unos datos."""
    if hashlib.sha256(GUION.encode("utf-8")).hexdigest() != HUELLA:
        raise Fallo("El guion de AutoCAD no es el que viene con LIV. No lo uso.", "GUION_TOCADO", 500)
    if sobra := set(datos) - CAMPOS:
        raise ValueError(f"el guion no conoce «{sorted(sobra)[0]}»")
    return {"code": GUION, "data": datos, "usage_context": "test"}


def resultado(hoja: dict) -> dict:
    """Lo que contesta, o un fallo si no ha llegado al final."""
    dentro = hoja.get("result")
    if hoja.get("ok") is True and isinstance(dentro, str):
        dentro = json.loads(dentro)
    if hoja.get("ok") is not True or not isinstance(dentro, dict) or "resultado" not in dentro:
        raise Fallo("El guion no ha terminado bien en AutoCAD.", "GUION_NO_COMPILA" if hoja.get("compiled") is False else "GUION_FALLO", 502)
    return dentro
