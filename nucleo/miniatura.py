"""Como se ve un archivo por dentro, sin abrirlo: una pagina de un PDF, o la miniatura que Windows sabe sacar de el
(la misma del Explorador: con AutoCAD, Revit o SketchUp instalados, tambien la de sus archivos).

Lo hace Windows en este PC: no se instala nada, no sale nada fuera y no se toca el original.
"""
from __future__ import annotations

import base64
import os
import subprocess
import threading
import time
from pathlib import Path

from . import lugar, pc
from .errores import Fallo

LADO = 1600                     # puntos de ancho de una pagina
MINI = 1024                     # y de una miniatura
ESPERA = 40                     # segundos
GUARDA = 8                      # las ultimas vistas, para no repetir al volver a una
PNG = b"\x89PNG\r\n\x1a\n"
_UNA = threading.Lock()         # una a la vez: cada una arranca un PowerShell
_VISTAS: dict = {}

PAGINA = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Data.Pdf.PdfPageRenderOptions, Windows.Data.Pdf, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$como = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$conAlgo = $como | Where-Object { $_.IsGenericMethod -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$conNada = $como | Where-Object { -not $_.IsGenericMethod } | Select-Object -First 1
function Espera($que, $clase) { $t = $conAlgo.MakeGenericMethod($clase).Invoke($null, @($que)); $null = $t.Wait(-1); $t.Result }
$papel = Espera ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:LIV_FOTO)) ([Windows.Storage.StorageFile])
$pdf = Espera ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($papel)) ([Windows.Data.Pdf.PdfDocument])
$n = [Math]::Max(0, [Math]::Min([int]$env:LIV_PAGINA, [int]$pdf.PageCount) - 1)
$hoja = $pdf.GetPage([uint32]$n)
$medida = New-Object Windows.Data.Pdf.PdfPageRenderOptions
$medida.DestinationWidth = [uint32]$env:LIV_LADO
$sale = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
$t = $conNada.Invoke($null, @($hoja.RenderToStreamAsync($sale, $medida)))
$null = $t.Wait(-1)
$lee = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($sale.GetInputStreamAt(0))
$deja = [System.IO.File]::Create($env:LIV_SALE)
$lee.CopyTo($deja)
$deja.Close()
[Console]::Out.Write([string]$pdf.PageCount)
"""

MINIATURA = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class LivMiniatura {
  [StructLayout(LayoutKind.Sequential)] public struct Medida { public int ancho, alto; }
  [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  public interface IFabrica { [PreserveSig] int GetImage(Medida cuanto, int como, out IntPtr foto); }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHCreateItemFromParsingName(string ruta, IntPtr nada, [MarshalAs(UnmanagedType.LPStruct)] Guid que, [MarshalAs(UnmanagedType.Interface)] out IFabrica sale);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr cosa);
  public static bool Saca(string de, string a, int lado) {
    IFabrica f; IntPtr foto;
    SHCreateItemFromParsingName(de, IntPtr.Zero, typeof(IFabrica).GUID, out f);
    Medida m; m.ancho = lado; m.alto = lado;
    if (f.GetImage(m, 9, out foto) != 0 || foto == IntPtr.Zero) return false;
    try { using (Bitmap b = Image.FromHbitmap(foto)) b.Save(a, ImageFormat.Png); } finally { DeleteObject(foto); }
    return true;
  }
}
'@
if ([LivMiniatura]::Saca($env:LIV_FOTO, $env:LIV_SALE, [int]$env:LIV_LADO)) { [Console]::Out.Write('1') }
"""


def _pide(guion: str, ruta: Path, lado: int, pagina: int = 1) -> tuple[bytes, int]:
    """(imagen, paginas). Vacia si Windows no sabe."""
    lugar.CAPTURAS.mkdir(parents=True, exist_ok=True)
    sale = lugar.CAPTURAS / f"vista-{os.getpid()}-{time.monotonic_ns()}.png"
    orden = base64.b64encode(guion.encode("utf-16-le")).decode("ascii")
    try:
        hecho = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", orden],
                               env={**os.environ, "LIV_FOTO": str(ruta), "LIV_SALE": str(sale), "LIV_LADO": str(lado), "LIV_PAGINA": str(pagina)},
                               capture_output=True, timeout=ESPERA, creationflags=pc.SIN_VENTANA)
        datos = sale.read_bytes() if hecho.returncode == 0 and sale.is_file() else b""
    except (OSError, subprocess.SubprocessError):
        return b"", 0
    finally:
        try:
            sale.unlink()
        except OSError:
            pass
    dicho = hecho.stdout.decode("ascii", "ignore").strip()
    return (datos if datos.startswith(PNG) else b""), int(dicho) if dicho.isdigit() else 0


def pagina(ruta: Path, n: int, lado: int) -> bytes:
    """Una pagina de un PDF, con ese ancho en puntos. Para ponerla en un informe."""
    if not pc.WINDOWS:
        raise Fallo("Las páginas de un PDF las dibuja Windows.", "VISTA_WINDOWS", 415)
    with _UNA:
        datos, _ = _pide(PAGINA, ruta, lado, n)
    if not datos:
        raise Fallo(f"Windows no ha podido dibujar esa página de «{ruta.name}».", "VISTA_NADA", 415)
    return datos


def saca(ruta: Path, pagina: int = 1) -> tuple[bytes, int]:
    """La imagen de un archivo, en PNG, y cuantas paginas tiene. Falla, diciendolo, si no hay forma de verlo."""
    if not pc.WINDOWS:
        raise Fallo("La vista previa de este tipo de archivo la saca Windows.", "VISTA_WINDOWS", 415)
    clave = (str(ruta), ruta.stat().st_mtime_ns, pagina)
    with _UNA:
        if clave in _VISTAS:
            return _VISTAS[clave]
        datos, paginas = _pide(PAGINA, ruta, LADO, pagina) if ruta.suffix.lower() == ".pdf" else (b"", 0)
        if not datos:
            datos, paginas = _pide(MINIATURA, ruta, MINI)[0], 1
        if not datos:
            raise Fallo("Windows no tiene vista previa de este archivo. Ábrelo con su programa.", "VISTA_NADA", 415)
        while len(_VISTAS) >= GUARDA:
            _VISTAS.pop(next(iter(_VISTAS)))
        _VISTAS[clave] = (datos, max(1, paginas))
        return _VISTAS[clave]
