// LIV.exe: el programa que abre el icono de LIV en Windows.
//
// Lanza INICIAR_LIV.cmd sin su ventana negra y no decide nada: preparar, actualizar y volver atras lo sigue haciendo el iniciador, que
// es el que esta probado. Aqui solo se ensena un cartel mientras abre, se guarda lo que dice en un registro, y si algo falla se cuenta.
// Se compila con el .NET Framework que ya trae Windows (C# 5): no hay que instalar nada. Las actualizaciones de LIV no lo cambian.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

[assembly: AssemblyTitle("LIV")]
[assembly: AssemblyProduct("LIV")]
[assembly: AssemblyCompany("GELA Engineering Lab")]
[assembly: AssemblyDescription("LIV")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

static class Programa
{
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern int SetCurrentProcessExplicitAppUserModelID(string id);

    [STAThread]
    static int Main(string[] args)
    {
        try { SetCurrentProcessExplicitAppUserModelID("GELA.LIV"); } catch (Exception) { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string aqui = AppDomain.CurrentDomain.BaseDirectory;
        if (!File.Exists(Path.Combine(aqui, "INICIAR_LIV.cmd")))
        {
            MessageBox.Show("A LIV le faltan archivos. Vuelve a instalarla: tus datos no se pierden.", "LIV", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        // «callada» es para las comprobaciones: sin carteles que esperen un clic.
        Cartel cartel = new Cartel(aqui, args.Contains("callada"));
        Application.Run(cartel);
        return cartel.Sale;
    }
}

class Cartel : Form
{
    public int Sale;
    readonly bool callada;
    readonly string registro;
    readonly Process liv;
    readonly Label dice = new Label();
    readonly Timer reloj = new Timer();
    long leido;
    string resto = "";
    string abre = "Abriendo LIV\u2026";
    bool visible = true;

    // Lo que el iniciador escribe, y lo que se le cuenta a la persona. Va en ASCII: es como sale de una consola.
    static readonly string[][] FRASES = {
        new[] { "LIV se trae su propio Python", "Preparando LIV por primera vez\u2026" },
        new[] { "Preparando lo que LIV necesita", "Preparando LIV\u2026 Tarda un minuto." },
        new[] { "Poniendo la version", "Poniendo la versi\u00f3n nueva\u2026" },
        new[] { "La version nueva no ha arrancado", "Vuelvo a la versi\u00f3n de antes\u2026" },
        new[] { "Puesta. Abriendo LIV otra vez", "Abriendo LIV\u2026" },
    };

    public Cartel(string aqui, bool callada)
    {
        this.callada = callada;
        Text = "Abriendo LIV";                          // «LIV» a secas es la ventana de verdad: a esa la busca nucleo/ventana.py
        FormBorderStyle = FormBorderStyle.None;
        StartPosition = FormStartPosition.CenterScreen;
        ShowInTaskbar = false;
        BackColor = Color.FromArgb(0xf3, 0xf9, 0xfe);
        AutoScaleMode = AutoScaleMode.Dpi;
        ClientSize = new Size(360, 190);
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }
        PictureBox marca = new PictureBox();
        marca.SetBounds(148, 32, 64, 64);
        marca.SizeMode = PictureBoxSizeMode.Zoom;
        try { marca.Image = new Icon(Icon, 256, 256).ToBitmap(); } catch (Exception) { }
        dice.SetBounds(20, 116, 320, 44);
        dice.TextAlign = ContentAlignment.TopCenter;
        dice.Font = new Font("Segoe UI", 11f);
        dice.ForeColor = Color.FromArgb(0x0b, 0x21, 0x47);
        dice.Text = abre;
        Controls.Add(marca);
        Controls.Add(dice);

        string casa = Casa();
        Directory.CreateDirectory(casa);
        registro = Path.Combine(casa, "arranque-" + Process.GetCurrentProcess().Id + ".txt");
        Limpia(casa);
        ProcessStartInfo como = new ProcessStartInfo();
        como.FileName = Path.Combine(Environment.SystemDirectory, "cmd.exe");
        // La salida va derecha a un archivo, no a este programa: si a LIV.exe lo cierran, LIV sigue como si nada.
        como.Arguments = "/d /s /c \"\"" + Path.Combine(aqui, "INICIAR_LIV.cmd") + "\" < nul > \"" + registro + "\" 2>&1\"";
        como.WorkingDirectory = aqui;
        como.UseShellExecute = false;
        como.CreateNoWindow = true;
        como.EnvironmentVariables["LIV_SIN_CONSOLA"] = "1";
        liv = Process.Start(como);
        reloj.Interval = 200;
        reloj.Tick += delegate { Mira(); };
        reloj.Start();
    }

    // La misma cuenta que instalar\casa.cmd: quien venia de ALPHA guarda ahi lo suyo.
    static string Casa()
    {
        string gela = Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA")
            ?? Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "GELA");
        string liv = Path.Combine(gela, "LIV"), alpha = Path.Combine(gela, "ALPHA");
        return Path.Combine(!Directory.Exists(liv) && Directory.Exists(alpha) ? alpha : liv, "agente");
    }

    static void Limpia(string casa)
    {
        try
        {
            foreach (FileInfo viejo in new DirectoryInfo(casa).GetFiles("arranque-*.txt").OrderByDescending(f => f.LastWriteTimeUtc).Skip(4))
                try { viejo.Delete(); } catch (Exception) { }      // el de una LIV abierta no se deja, y esta bien
        }
        catch (Exception) { }
    }

    string Nuevo()
    {
        try
        {
            using (FileStream f = new FileStream(registro, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            {
                f.Seek(leido, SeekOrigin.Begin);
                byte[] trozo = new byte[Math.Min(65536, Math.Max(0, f.Length - leido))];
                int n = f.Read(trozo, 0, trozo.Length);
                leido += n;
                return Encoding.Default.GetString(trozo, 0, n);
            }
        }
        catch (IOException) { return ""; }
        catch (UnauthorizedAccessException) { return ""; }
    }

    void Mira()
    {
        bool acabo = liv.HasExited;                    // antes de leer: lo ultimo que dijo entra seguro
        for (string trozo = Nuevo(); trozo.Length > 0; trozo = Nuevo())
        {
            string[] lineas = (resto + trozo).Split('\n');
            resto = lineas[lineas.Length - 1];
            for (int i = 0; i < lineas.Length - 1; i++) Oye(lineas[i]);
        }
        if (acabo) Acaba();
    }

    void Oye(string linea)
    {
        if (linea.Contains("esta abierta y responde") || linea.Contains("Abre esta direccion")) { Ensena(false); return; }
        foreach (string[] f in FRASES)
            if (linea.Contains(f[0])) { dice.Text = f[1]; Ensena(true); return; }
    }

    void Ensena(bool si)
    {
        if (si == visible) return;
        visible = si;
        if (si) Show(); else Hide();
    }

    void Acaba()
    {
        reloj.Stop();
        Sale = liv.ExitCode;
        Ensena(false);
        if (Sale != 0 && !callada)
        {
            string ultimas = "";
            try
            {
                using (StreamReader r = new StreamReader(new FileStream(registro, FileMode.Open, FileAccess.Read, FileShare.ReadWrite), Encoding.Default))
                    ultimas = string.Join("\n", r.ReadToEnd().Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0).Reverse().Take(6).Reverse());
            }
            catch (Exception) { }
            if (MessageBox.Show("LIV no ha podido abrir o se ha cerrado con un error.\n\n" + ultimas + "\n\n\u00bfAbro el registro, para mandarlo?",
                "LIV", MessageBoxButtons.YesNo, MessageBoxIcon.Warning) == DialogResult.Yes)
                try { Process.Start("notepad.exe", "\"" + registro + "\""); } catch (Exception) { }
        }
        Close();
    }
}
