using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("McCode²")]
[assembly: AssemblyCompany("McCodeHarness")]
[assembly: AssemblyVersion("1.1.0.0")]
class Launcher {
    [STAThread]
    static int Main(string[] args) {
        bool check = args.Length == 1 && args[0] == "--check";
        try {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            var start = new ProcessStartInfo(Path.Combine(root, @".venv\Scripts\python.exe"),
                check ? "-Bs -m packaging_check" : "-Bs -m mccode.app_entry");
            start.WorkingDirectory = root;
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.EnvironmentVariables["MCCODE_ROOT"] = root;
            start.EnvironmentVariables["PATH"] = Path.Combine(root, @".venv\Scripts") + ";" + start.EnvironmentVariables["PATH"];
            using (Process process = Process.Start(start)) {
                process.WaitForExit();
                if (process.ExitCode != 0 && !check)
                    MessageBox.Show("McCode could not start. Check the data folder and ensure the package is fully extracted.", "McCode");
                return process.ExitCode;
            }
        } catch (Exception e) {
            if (!check) MessageBox.Show(e.Message, "McCode");
            return 1;
        }
    }
}
