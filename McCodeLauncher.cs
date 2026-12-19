using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Threading;
using System.Windows.Forms;

static class McCodeLauncher
{
    static readonly string Root = Path.GetDirectoryName(
        System.Reflection.Assembly.GetExecutingAssembly().Location);

    static int Main()
    {
        try
        {
            var splash = new Splash();
            splash.Show();
            bool cancelled = false;
            splash.FormClosed += (s, e) => cancelled = true;

            string appExe = Path.Combine(Root, @"dist\McCodeApp\McCodeApp.exe");
            if (File.Exists(appExe))
            {
                // The server binds fixed ports (5123/5124), so a second instance
                // always dies during startup. Hand control to the running one.
                var running = Process.GetProcessesByName("McCodeApp");
                if (running.Length > 0)
                {
                    splash.SetStatus("McCode² is already running...");
                    for (int i = 0; i < 60 && !ServerUp() && !cancelled; i++)
                    {
                        Thread.Sleep(500);
                        Application.DoEvents();
                    }
                    if (ServerUp())
                    {
                        FocusMcCodeWindow();
                        splash.Close();
                        return 0;
                    }
                    // Stale: process alive but the server is not serving — restart it.
                    foreach (var stale in running)
                    {
                        try { stale.Kill(); stale.WaitForExit(5000); } catch { }
                    }
                }
                splash.SetStatus("Opening McCode²...");
                Application.DoEvents();
                var psi = new ProcessStartInfo { FileName = appExe, WorkingDirectory = Root, UseShellExecute = false };
                psi.EnvironmentVariables["MCCODE_ROOT"] = Root;
                Process.Start(psi);
                for (int i = 0; i < 90 && !cancelled; i++)
                {
                    if (McCodeWindowOpen()) break;
                    Thread.Sleep(500);
                    Application.DoEvents();
                }
                splash.Close();
                return 0;
            }

            // No bundled app — fall back to running from source with a healthy Python.
            // A venv is machine-local by nature (pyvenv.cfg hard-codes one absolute
            // interpreter path), so resolution mirrors Resolve-McCodePython.ps1:
            // per-machine venv first, legacy shared venv second, self-heal third.
            string python = ResolvePython();
            if (python == null)
            {
                splash.SetStatus("Building Python environment (first run on this machine)...");
                Application.DoEvents();
                RunPythonBuild();
                python = ResolvePython();
            }
            if (python == null)
            {
                splash.Close();
                MessageBox.Show(
                    "No working Python environment was found or built.\n\n" +
                    "Run Start-McCode.cmd once in " + Root + " to build it,\n" +
                    "or install Python 3.12+ so it is visible on the Windows PATH.",
                    "McCode²", MessageBoxButtons.OK, MessageBoxIcon.Error);
                return 1;
            }

            if (!ServerUp())
            {
                splash.SetStatus("Starting McCode² server...");
                Application.DoEvents();
                Spawn(python, "-m mccode");
                for (int i = 0; i < 60 && !ServerUp() && !cancelled; i++)
                {
                    Thread.Sleep(500);
                    Application.DoEvents();
                }
                if (!ServerUp())
                {
                    splash.Close();
                    MessageBox.Show("McCode² server did not start on 127.0.0.1:5123.",
                        "McCode²", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    return 1;
                }
            }

            if (cancelled) return 0;
            splash.SetStatus("Opening McCode² window...");
            Application.DoEvents();
            Spawn(python, "-m mccode.desktop");

            // Keep the splash up until the Qt window appears (init can take ~30s).
            for (int i = 0; i < 90 && !cancelled; i++)
            {
                if (McCodeWindowOpen()) break;
                Thread.Sleep(500);
                Application.DoEvents();
            }
            splash.Close();
            return 0;
        }
        catch (Exception ex)
        {
            MessageBox.Show("McCode² failed to launch:\n" + ex.Message,
                "McCode²", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    // A python.exe that merely exists is not enough: a venv whose base interpreter
    // is missing still HAS the file but exits nonzero. Prove it runs.
    static bool PythonWorks(string exe)
    {
        try
        {
            if (!File.Exists(exe)) return false;
            var psi = new ProcessStartInfo
            {
                FileName = exe,
                Arguments = "-c \"import sys\"",
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true
            };
            using (var p = Process.Start(psi))
            {
                if (!p.WaitForExit(10000)) { try { p.Kill(); } catch { } return false; }
                return p.ExitCode == 0;
            }
        }
        catch { return false; }
    }

    static string ResolvePython()
    {
        string local = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            @"McCode\venv\Scripts\python.exe");
        if (PythonWorks(local)) return local;
        string legacy = Path.Combine(Root, @".venv\Scripts\python.exe");
        if (PythonWorks(legacy)) return legacy;
        return null;
    }

    // Delegate the heavy lifting (PATH scan, venv creation, pip install) to the
    // PowerShell resolver, which is the single maintained implementation.
    static void RunPythonBuild()
    {
        try
        {
            string script = Path.Combine(Root, "Resolve-McCodePython.ps1");
            if (!File.Exists(script)) return;
            string args = "-NoProfile -ExecutionPolicy Bypass -Command \"& { . '" + script +
                "'; $null = Resolve-McCodePython -Root '" + Root + "' }\"";
            var psi = new ProcessStartInfo
            {
                FileName = "powershell.exe",
                Arguments = args,
                WorkingDirectory = Root,
                UseShellExecute = false,
                CreateNoWindow = true
            };
            using (var p = Process.Start(psi))
            {
                while (!p.HasExited)
                {
                    p.WaitForExit(500);
                    Application.DoEvents();
                }
            }
        }
        catch { }
    }

    static bool ServerUp()
    {
        try
        {
            using (var http = new HttpClient { Timeout = TimeSpan.FromSeconds(2) })
            using (var r = http.GetAsync("http://127.0.0.1:5123/api/chats").Result)
                return (int)r.StatusCode < 500;
        }
        catch { return false; }
    }

    [System.Runtime.InteropServices.DllImport("user32.dll")]
    static extern bool SetForegroundWindow(IntPtr hWnd);

    static void FocusMcCodeWindow()
    {
        try
        {
            var p = Process.GetProcessesByName("McCodeApp")
                .Concat(Process.GetProcessesByName("python"))
                .Concat(Process.GetProcessesByName("pythonw"))
                .FirstOrDefault(x =>
                {
                    try { return x.MainWindowTitle.Contains("McCode²"); }
                    catch { return false; }
                });
            if (p != null && p.MainWindowHandle != IntPtr.Zero)
                SetForegroundWindow(p.MainWindowHandle);
        }
        catch { }
    }

    static bool McCodeWindowOpen()
    {
        return Process.GetProcessesByName("python")
            .Concat(Process.GetProcessesByName("pythonw"))
            .Concat(Process.GetProcessesByName("McCodeApp"))
            .Any(p =>
            {
                try { return p.MainWindowTitle.Contains("McCode²"); }
                catch { return false; }
            });
    }

    static void Spawn(string python, string args)
    {
        var psi = new ProcessStartInfo
        {
            FileName = python,
            Arguments = args,
            WorkingDirectory = Root,
            UseShellExecute = false,
            CreateNoWindow = true
        };
        Process.Start(psi);
    }

    sealed class Splash : Form
    {
        readonly Label status = new Label();
        readonly PictureBox pic = new PictureBox();
        readonly Label title = new Label();

        public Splash()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            TopMost = true;
            Width = 340; Height = 150;
            BackColor = Color.FromArgb(23, 18, 25);
            ShowInTaskbar = false;

            string png = Path.Combine(Root, @"web\mccode.png");
            string ico = Path.Combine(Root, @"web\mccode.ico");
            if (File.Exists(png))
            {
                using (var src = Image.FromFile(png))
                {
                    var bmp = new Bitmap(48, 48);
                    using (var g = Graphics.FromImage(bmp))
                    {
                        g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                        g.DrawImage(src, 0, 0, 48, 48);
                    }
                    pic.Image = bmp;
                }
            }
            if (File.Exists(ico)) Icon = new Icon(ico, new Size(48, 48));
            pic.SetBounds(146, 18, 48, 48);
            pic.SizeMode = PictureBoxSizeMode.StretchImage;

            title.Text = "McCode²";
            title.ForeColor = Color.FromArgb(244, 237, 245);
            title.Font = new Font("Segoe UI", 14f, FontStyle.Bold);
            title.AutoSize = false;
            title.TextAlign = ContentAlignment.MiddleCenter;
            title.SetBounds(0, 70, 340, 30);

            status.Text = "Starting...";
            status.ForeColor = Color.FromArgb(181, 155, 186);
            status.Font = new Font("Segoe UI", 9f);
            status.AutoSize = false;
            status.TextAlign = ContentAlignment.MiddleCenter;
            status.SetBounds(0, 105, 340, 25);

            Controls.Add(pic); Controls.Add(title); Controls.Add(status);
        }

        public void SetStatus(string text)
        {
            if (InvokeRequired) { Invoke(new Action(() => status.Text = text)); return; }
            status.Text = text;
        }
    }
}
