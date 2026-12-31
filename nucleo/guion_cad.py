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
import re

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

# El otro guion solo lee: las lineas del plano, para dibujarlo en la ventana. Va por partes, para no tener a AutoCAD parado:
# cada parte acaba por puntos o por tiempo, y dice por donde se sigue. De cada objeto, sus trazos en una reja de 32.767:
# 1 una linea, 2 el recuadro de un texto o de algo que no se sabe dibujar, 3 el borde de un sombreado.
TRAZOS = r'''
var marco = (data["marco"] as JArray).Select(v => (double)v).ToArray();
int desde = (int?)data["desde"] ?? 0, tope = Math.Min((int?)data["tope"] ?? 0, 60000), plazo = Math.Min((int?)data["plazo_ms"] ?? 0, 4000);
const double REJA = 32767.0;
double lado = Math.Max(marco[2] - marco[0], marco[3] - marco[1]);
if (!(lado > 0) || tope <= 0 || plazo <= 0) return new Dictionary<string, object> { ["resultado"] = "SIN_DATOS" };
double pasa = REJA / lado;
var reloj = System.Diagnostics.Stopwatch.StartNew();
int puntos = 0, fuera = 0, hechos = 0;
bool corto = false;
var sale = new System.IO.MemoryStream();
var pluma = new System.IO.BinaryWriter(sale);
var suyos = new List<KeyValuePair<byte, List<ushort>>>();

Action<byte, List<Point3d>> traza = (tipo, linea) =>
{
    var van = new List<ushort>();
    foreach (var p in linea)
    {
        double x = (p.X - marco[0]) * pasa, y = (p.Y - marco[1]) * pasa;
        if (!(x >= 0 && y >= 0 && x <= REJA && y <= REJA)) { fuera++; return; }
        ushort a = (ushort)Math.Round(x), b = (ushort)Math.Round(y);
        if (van.Count >= 2 && van[van.Count - 2] == a && van[van.Count - 1] == b) continue;
        van.Add(a); van.Add(b);
        if (van.Count >= 60000) break;
    }
    if (van.Count < 4 || suyos.Count >= 60000) return;
    suyos.Add(new KeyValuePair<byte, List<ushort>>(tipo, van));
    puntos += van.Count / 2;
};
Action<Entity, Matrix3d> caja = (e, m) =>
{
    var c = e.GeometricExtents;
    c.TransformBy(m);
    double x0 = c.MinPoint.X, y0 = c.MinPoint.Y, x1 = c.MaxPoint.X, y1 = c.MaxPoint.Y;
    traza(2, new List<Point3d> { new Point3d(x0, y0, 0), new Point3d(x1, y0, 0), new Point3d(x1, y1, 0), new Point3d(x0, y1, 0), new Point3d(x0, y0, 0) });
};
Action<Transaction, Entity, Matrix3d, int> mete = null;
Action<Transaction, ObjectId, Matrix3d, int> dentro = (t, bloque, m, hondo) =>
{
    foreach (ObjectId id in (BlockTableRecord)t.GetObject(bloque, OpenMode.ForRead))
    {
        if (puntos > tope * 2 || reloj.ElapsedMilliseconds > plazo * 2) { corto = true; return; }
        if (id.IsErased || !(t.GetObject(id, OpenMode.ForRead) is Entity e) || e is AttributeDefinition || !e.Visible) continue;
        var capa = (LayerTableRecord)t.GetObject(e.LayerId, OpenMode.ForRead);
        if (capa.IsOff || capa.IsFrozen) continue;
        mete(t, e, m, hondo + 1);
    }
};
mete = (t, e, m, hondo) =>
{
    if (hondo > 6 || e is Ray || e is Xline || e is Wipeout) return;
    var linea = new List<Point3d>();
    if (e is Line recta) { linea.Add(recta.StartPoint); linea.Add(recta.EndPoint); }
    else if (e is Polyline poli)
    {
        int n = poli.NumberOfVertices;
        for (int i = 0; i < n; i++)
        {
            linea.Add(poli.GetPoint3dAt(i));
            if (poli.GetBulgeAt(i) != 0.0 && (i < n - 1 || poli.Closed))
                for (int k = 1; k < 7; k++) linea.Add(poli.GetPointAtParameter(i + k / 7.0));
        }
        if (poli.Closed && n > 0) linea.Add(poli.GetPoint3dAt(0));
    }
    else if (e is Curve curva)
    {
        double ini = curva.StartParam, fin = curva.EndParam;
        var c = curva.GeometricExtents;
        c.TransformBy(m);
        double grande = Math.Max(c.MaxPoint.X - c.MinPoint.X, c.MaxPoint.Y - c.MinPoint.Y) * pasa;
        int n = e is Polyline2d || e is Polyline3d ? Math.Max(1, Math.Min(5000, (int)Math.Round(fin - ini))) : Math.Max(6, Math.Min(48, (int)(grande / 60)));
        for (int k = 0; k <= n; k++) linea.Add(curva.GetPointAtParameter(ini + (fin - ini) * k / n));
    }
    else if (e is Dimension cota && !cota.DimBlockId.IsNull) { dentro(t, cota.DimBlockId, m, hondo); return; }
    else if (e is BlockReference bloque)
    {
        dentro(t, bloque.BlockTableRecord, m * bloque.BlockTransform, hondo);
        foreach (ObjectId id in bloque.AttributeCollection)
            if (!id.IsErased && t.GetObject(id, OpenMode.ForRead) is AttributeReference dato && !dato.Invisible && dato.Visible) caja(dato, m);
        return;
    }
    else if (e is Hatch trama)
    {
        var plano = m * Matrix3d.PlaneToWorld(trama.Normal);
        for (int i = 0; i < trama.NumberOfLoops && i < 400; i++)
        {
            var vuelta = trama.GetLoopAt(i);
            linea = new List<Point3d>();
            if (vuelta.IsPolyline) foreach (BulgeVertex v in vuelta.Polyline) linea.Add(new Point3d(v.Vertex.X, v.Vertex.Y, trama.Elevation).TransformBy(plano));
            else
                foreach (Curve2d c in vuelta.Curves)
                {
                    var tramo = c.GetInterval();
                    int n = c is LineSegment2d ? 1 : 10;
                    for (int k = 0; k <= n; k++)
                    {
                        var p = c.EvaluatePoint(tramo.LowerBound + (tramo.UpperBound - tramo.LowerBound) * k / n);
                        linea.Add(new Point3d(p.X, p.Y, trama.Elevation).TransformBy(plano));
                    }
                }
            traza(3, linea);
        }
        return;
    }
    else { caja(e, m); return; }
    traza(1, linea.Select(p => p.TransformBy(m)).ToList());
};

using (var t = db.TransactionManager.StartTransaction())
{
    var tabla = (BlockTable)t.GetObject(db.BlockTableId, OpenMode.ForRead);
    var modelo = (BlockTableRecord)t.GetObject(tabla[BlockTableRecord.ModelSpace], OpenMode.ForRead);
    var lista = modelo.Cast<ObjectId>().Where(id => !id.IsErased).OrderBy(id => id.Handle.Value).ToList();
    int i = desde;
    for (; i < lista.Count && puntos < tope && reloj.ElapsedMilliseconds < plazo; i++)
    {
        if (!(t.GetObject(lista[i], OpenMode.ForRead) is Entity e)) continue;
        suyos.Clear();
        try { if (e.Visible) mete(t, e, Matrix3d.Identity, 0); }
        catch (System.Exception)
        {
            suyos.Clear();
            try { caja(e, Matrix3d.Identity); } catch (System.Exception) { }
        }
        if (suyos.Count == 0) continue;
        hechos++;
        pluma.Write(e.Handle.Value);
        pluma.Write((ushort)suyos.Count);
        foreach (var uno in suyos)
        {
            pluma.Write(uno.Key);
            pluma.Write((ushort)(uno.Value.Count / 2));
            foreach (var v in uno.Value) pluma.Write(v);
        }
    }
    pluma.Flush();
    var junto = new System.IO.MemoryStream();
    using (var prensa = new System.IO.Compression.GZipStream(junto, System.IO.Compression.CompressionLevel.Optimal, true)) prensa.Write(sale.ToArray(), 0, (int)sale.Length);
    return new Dictionary<string, object> { ["resultado"] = "TRAZADO", ["datos"] = Convert.ToBase64String(junto.ToArray()), ["sigue"] = i < lista.Count ? i : -1,
        ["objetos"] = hechos, ["puntos"] = puntos, ["fuera"] = fuera, ["corto"] = corto };
}
'''.strip() + "\n"
HUELLA_TRAZOS = "c7175b7091ca8aa314e9fea93328f42ce298f18e568c1cc45f6714e4bed2d153"
CAMPOS_TRAZOS = {"marco", "desde", "tope", "plazo_ms"}

# Para comparar dos revisiones no se abre nada en AutoCAD: se lee el archivo en su memoria, sin tocarlo y sin que salga en
# pantalla. Son otros dos guiones que solo leen: las mismas lineas de antes, pero de un archivo, y lo que lleva dentro.
ABRE = r'''
using (var bd = new Database(false, true))
{
try { bd.ReadDwgFile((string)data["archivo"], FileOpenMode.OpenForReadAndAllShare, true, ""); }
catch (Autodesk.AutoCAD.Runtime.Exception mal) { return new Dictionary<string, object> { ["resultado"] = "NO_SE_ABRE", ["porque"] = mal.ErrorStatus.ToString() }; }
'''.strip() + "\n"
TRAZOS_ARCHIVO = ABRE + re.sub(r"\bdb\.", "bd.", TRAZOS) + "}\n"
HUELLA_TRAZOS_ARCHIVO = "235cc23f4ed61f1c04119162eabaab35dbc8cffd157da2a0323514570f26f0cd"

CENSO = r'''
int desde = (int?)data["desde"] ?? 0, tope = Math.Min((int?)data["tope"] ?? 0, 20000), plazo = Math.Min((int?)data["plazo_ms"] ?? 0, 15000);
if (desde < 0 || tope <= 0 || plazo <= 0) return new Dictionary<string, object> { ["resultado"] = "SIN_DATOS" };
const int LETRAS = 1500000;
var fija = System.Globalization.CultureInfo.InvariantCulture;
var reloj = System.Diagnostics.Stopwatch.StartNew();

Func<double, string> num = v => double.IsNaN(v) || double.IsInfinity(v) ? "" : (Math.Round(v, 6) + 0.0).ToString("R", fija);
Func<string, int, string> limpio = (s, cabe) =>
{
    var out_ = new System.Text.StringBuilder();
    foreach (char c in s ?? "")
    {
        if (out_.Length >= cabe) break;
        out_.Append(c == '\n' || c == '\r' ? '\n' : char.IsControl(c) ? ' ' : c);
    }
    return out_.ToString().Trim();
};
Func<string, string> resumen = s =>
{
    using (var suma = System.Security.Cryptography.SHA256.Create())
        return BitConverter.ToString(suma.ComputeHash(System.Text.Encoding.UTF8.GetBytes(s)), 0, 8).Replace("-", "").ToLowerInvariant();
};
// La forma de un objeto sin su sitio: los puntos, contados desde el primero.
Func<List<Point3d>, string, string> forma = (puntos, mas) =>
{
    var s = new System.Text.StringBuilder(mas);
    foreach (var p in puntos)
        foreach (var v in new[] { p.X - puntos[0].X, p.Y - puntos[0].Y, p.Z - puntos[0].Z }) s.Append(' ').Append((Math.Round(v, 4) + 0.0).ToString("R", fija));
    return resumen(s.ToString());
};
Func<double, string> corto = v => (Math.Round(v, 6) + 0.0).ToString("R", fija);

// De cada objeto: tipo, capa, su punto, lo que ocupa, su largo o su medida, cuantos puntos, su forma, lo que dice, su nombre y su aspecto.
Func<Transaction, Entity, string, string[]> ficha = (t, e, hoja) =>
{
    var puntos = new List<Point3d>();
    string tipo = e.GetType().Name, texto = "", nombre = "", mas = "";
    double valor = double.NaN;
    string x0 = "", y0 = "", x1 = "", y1 = "";
    try { var c = e.GeometricExtents; x0 = num(c.MinPoint.X); y0 = num(c.MinPoint.Y); x1 = num(c.MaxPoint.X); y1 = num(c.MaxPoint.Y); puntos.Add(c.MinPoint); puntos.Add(c.MaxPoint); }
    catch (Autodesk.AutoCAD.Runtime.Exception) { }
    var caja = puntos.ToList();
    try
    {
        if (e is DBText letra) { texto = letra.TextString; puntos = new List<Point3d> { letra.Position }; mas = corto(letra.Height) + " " + corto(letra.Rotation); }
        else if (e is MText parrafo) { texto = parrafo.Text; puntos = new List<Point3d> { parrafo.Location }; mas = corto(parrafo.TextHeight) + " " + corto(parrafo.Rotation); }
        else if (e is Table tabla)
        {
            var filas = new List<string>();
            int largo = 0;
            for (int f = 0; f < tabla.Rows.Count && largo < 6000; f++)
            {
                var celdas = new List<string>();
                for (int k = 0; k < tabla.Columns.Count; k++) { string dice_ = ""; try { dice_ = tabla.Cells[f, k].TextString; } catch (System.Exception) { } celdas.Add(limpio(dice_, 200).Replace('\n', ' ')); }
                filas.Add(string.Join(" | ", celdas));
                largo += filas[filas.Count - 1].Length;
            }
            texto = string.Join("\n", filas);
            puntos = new List<Point3d> { tabla.Position };
            mas = tabla.Rows.Count + "x" + tabla.Columns.Count;
        }
        else if (e is BlockReference bloque)
        {
            var suyo = (BlockTableRecord)t.GetObject(bloque.IsDynamicBlock ? bloque.DynamicBlockTableRecord : bloque.BlockTableRecord, OpenMode.ForRead);
            nombre = suyo.Name;
            var datos = new List<string>();
            foreach (ObjectId id in bloque.AttributeCollection)
                if (!id.IsErased && t.GetObject(id, OpenMode.ForRead) is AttributeReference dato && !string.IsNullOrWhiteSpace(dato.TextString)) datos.Add(limpio(dato.Tag, 60) + "=" + limpio(dato.TextString, 200).Replace('\n', ' '));
            texto = string.Join("\n", datos);
            var escala = bloque.ScaleFactors;
            mas = corto(bloque.Rotation) + " " + corto(escala.X) + " " + corto(escala.Y) + " " + corto(escala.Z);
            puntos = new List<Point3d> { bloque.Position };
            // Uno dinamico cambia de medida sin cambiar de nombre. Lo que ocupa va tambien con sus letras: de ellas no cuenta.
            if (bloque.IsDynamicBlock)
                foreach (DynamicBlockReferenceProperty p in bloque.DynamicBlockReferencePropertyCollection)
                    if (p.PropertyName != "Origin") mas += " " + p.PropertyName + "=" + (p.Value is double d ? corto(d) : Convert.ToString(p.Value, fija));
        }
        else if (e is Dimension cota)
        {
            valor = cota.Measurement;
            texto = string.IsNullOrEmpty(cota.DimensionText) || cota.DimensionText == "<>" ? "" : cota.DimensionText;
            mas = corto(valor);
        }
        else if (e is MLeader llamada) { if (llamada.ContentType == ContentType.MTextContent && llamada.MText != null) texto = llamada.MText.Text; }
        else if (e is Hatch trama) { nombre = trama.PatternName; mas = trama.PatternName + " " + trama.NumberOfLoops; try { valor = trama.Area; mas += " " + corto(valor); } catch (Autodesk.AutoCAD.Runtime.Exception) { } }
        else if (e is Viewport ventana)
        {
            valor = ventana.CustomScale;
            puntos = new List<Point3d> { ventana.CenterPoint };
            mas = corto(ventana.Width) + " " + corto(ventana.Height) + " " + corto(ventana.CustomScale);
        }
        else if (e is Polyline poli)
        {
            puntos = new List<Point3d>();
            var s = new System.Text.StringBuilder(poli.Closed ? "c" : "a");
            for (int i = 0; i < poli.NumberOfVertices; i++) { puntos.Add(poli.GetPoint3dAt(i)); if (poli.GetBulgeAt(i) != 0.0) s.Append(' ').Append(i).Append(':').Append(corto(poli.GetBulgeAt(i))); }
            mas = s.ToString();
            valor = poli.Length;
        }
        else if (e is Circle circulo) { puntos = new List<Point3d> { circulo.Center }; valor = circulo.Radius; mas = corto(valor); }
        else if (e is Arc arco) { puntos = new List<Point3d> { arco.Center, arco.StartPoint, arco.EndPoint }; valor = arco.Length; mas = corto(arco.Radius); }
        else if (e is Line recta) { puntos = new List<Point3d> { recta.StartPoint, recta.EndPoint }; valor = recta.Length; }
        else if (e is Curve curva && !(e is Ray) && !(e is Xline))
        {
            double ini = curva.StartParam, fin = curva.EndParam;
            puntos = new List<Point3d>();
            for (int k = 0; k <= 16; k++) puntos.Add(curva.GetPointAtParameter(ini + (fin - ini) * k / 16));
            valor = curva.GetDistanceAtParameter(fin) - curva.GetDistanceAtParameter(ini);
        }
    }
    catch (System.Exception) { }
    if (puntos.Count == 0) puntos = caja;
    if (puntos.Count == 0) puntos.Add(Point3d.Origin);
    return new[] { e.Handle.ToString(), tipo, limpio(e.Layer, 255), hoja, num(puntos[0].X), num(puntos[0].Y), x0, y0, x1, y1, num(valor), puntos.Count.ToString(fija),
        forma(puntos, tipo + " " + nombre + " " + mas), limpio(texto, 6000), limpio(nombre, 255), e.ColorIndex.ToString(fija) + " " + limpio(e.Linetype, 80) + (e.Visible ? "" : " oculto") };
};

using (var bd = new Database(false, true))
{
    try { bd.ReadDwgFile((string)data["archivo"], FileOpenMode.OpenForReadAndAllShare, true, ""); }
    catch (Autodesk.AutoCAD.Runtime.Exception mal) { return new Dictionary<string, object> { ["resultado"] = "NO_SE_ABRE", ["porque"] = mal.ErrorStatus.ToString() }; }
    using (var t = bd.TransactionManager.StartTransaction())
    {
        var todos = new List<KeyValuePair<string, ObjectId>>();
        foreach (DBDictionaryEntry una in (DBDictionary)t.GetObject(bd.LayoutDictionaryId, OpenMode.ForRead))
        {
            var hoja = (Layout)t.GetObject(una.Value, OpenMode.ForRead);
            bool primera = !hoja.ModelType;
            foreach (ObjectId id in (BlockTableRecord)t.GetObject(hoja.BlockTableRecordId, OpenMode.ForRead))
            {
                if (id.IsErased) continue;
                // La primera ventana de una presentacion es la propia hoja: cambia con solo acercar la vista.
                if (primera && id.ObjectClass.Name == "AcDbViewport") { primera = false; continue; }
                todos.Add(new KeyValuePair<string, ObjectId>(hoja.ModelType ? "" : limpio(hoja.LayoutName, 120), id));
            }
        }
        todos = todos.OrderBy(x => x.Key, StringComparer.Ordinal).ThenBy(x => x.Value.Handle.Value).ToList();
        const char CAMPO = (char)31, FILA = (char)30;
        var sale = new System.Text.StringBuilder();
        int i = desde, sin = 0;
        for (; i < todos.Count && i - desde < tope && sale.Length < LETRAS && reloj.ElapsedMilliseconds < plazo; i++)
        {
            if (!(t.GetObject(todos[i].Value, OpenMode.ForRead) is Entity e)) { sin++; continue; }
            sale.Append(string.Join(CAMPO.ToString(), ficha(t, e, todos[i].Key))).Append(FILA);
        }
        var dice = new Dictionary<string, object> { ["resultado"] = "LEIDO", ["total"] = todos.Count, ["sigue"] = i < todos.Count ? i : -1, ["sin"] = sin };
        if (desde == 0)
        {
            var bloques = new Dictionary<string, object>();
            var fuera = new Dictionary<string, object>();
            var ocultas = new List<string>();
            bool enteros = true;
            foreach (ObjectId id in (LayerTable)t.GetObject(bd.LayerTableId, OpenMode.ForRead))
            {
                var capa = (LayerTableRecord)t.GetObject(id, OpenMode.ForRead);
                if (capa.IsOff || capa.IsFrozen) ocultas.Add(limpio(capa.Name, 255));
            }
            var reloj2 = System.Diagnostics.Stopwatch.StartNew();
            foreach (ObjectId id in (BlockTable)t.GetObject(bd.BlockTableId, OpenMode.ForRead))
            {
                var bloque = (BlockTableRecord)t.GetObject(id, OpenMode.ForRead);
                if (bloque.IsLayout || bloque.IsAnonymous || bloque.Name.StartsWith("*") || bloque.Name.Contains("|")) continue;
                if (bloque.IsFromExternalReference) { fuera[limpio(bloque.Name, 255)] = limpio(bloque.PathName, 400); continue; }
                if (bloques.Count >= 3000 || reloj2.ElapsedMilliseconds > 5000) { enteros = false; break; }
                var dentro = new System.Text.StringBuilder();
                foreach (ObjectId suyo in bloque)
                {
                    if (suyo.IsErased || !(t.GetObject(suyo, OpenMode.ForRead) is Entity e)) continue;
                    var f = ficha(t, e, "");
                    dentro.Append(f[1]).Append('|').Append(f[2]).Append('|').Append(f[4]).Append('|').Append(f[5]).Append('|').Append(f[12]).Append('|').Append(f[13]).Append('\n');
                }
                bloques[limpio(bloque.Name, 255)] = resumen(dentro.ToString());
            }
            dice["bloques"] = bloques;
            dice["bloques_enteros"] = enteros;
            dice["fuera"] = fuera;
            dice["ocultas"] = ocultas;
            dice["unidad"] = bd.Insunits.ToString();
        }
        var junto = new System.IO.MemoryStream();
        var crudo = System.Text.Encoding.UTF8.GetBytes(sale.ToString());
        using (var prensa = new System.IO.Compression.GZipStream(junto, System.IO.Compression.CompressionLevel.Optimal, true)) prensa.Write(crudo, 0, crudo.Length);
        dice["datos"] = Convert.ToBase64String(junto.ToArray());
        return dice;
    }
}
'''.strip() + "\n"
HUELLA_CENSO = "f154bcda0421b82db6c6c998682f35dcc26b3927540582ac3ef8c631e1beeacd"
CAMPOS_CENSO = {"archivo", "desde", "tope", "plazo_ms"}


def _lee(texto: str, huella: str, campos: set[str], datos: dict) -> dict:
    if hashlib.sha256(texto.encode("utf-8")).hexdigest() != huella:
        raise Fallo("El guion que lee el plano no es el que viene con LIV. No lo uso.", "GUION_TOCADO", 500)
    if sobra := set(datos) - campos:
        raise ValueError(f"el guion no conoce «{sorted(sobra)[0]}»")
    return {"code": texto, "data": datos, "usage_context": "project"}


def orden_trazos(**datos) -> dict:
    """Lo que se manda para leer las lineas: las del dibujo de delante o, con `archivo`, las de ese. No cambia nada."""
    if "archivo" in datos:
        return _lee(TRAZOS_ARCHIVO, HUELLA_TRAZOS_ARCHIVO, CAMPOS_TRAZOS | {"archivo"}, datos)
    return _lee(TRAZOS, HUELLA_TRAZOS, CAMPOS_TRAZOS, datos)


def orden_censo(**datos) -> dict:
    """Lo que se manda para saber que lleva dentro un archivo. No lo abre en pantalla ni lo cambia."""
    return _lee(CENSO, HUELLA_CENSO, CAMPOS_CENSO, datos)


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
