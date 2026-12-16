# Windows builds

Use a clean checkout of the release commit on Windows x64. The build uses Python 3.12 x64 with pip and the standard library Windows Installer bindings, Git, PowerShell and the .NET Framework 4.x C# compiler. Choose a short, new staging path outside the checkout.

```powershell
.\packaging\windows.ps1 -BuildRoot C:\build\mc101
```

The script exports committed files, verifies the SHA-256 of the CPython embeddable distribution, installs the pinned packages, builds the desktop launcher and starts an offline check. It creates a per-user MSI, a portable ZIP and a checksum file under `output`. The intermediate cabinet is already embedded in the MSI. No code signing is performed. MSI identifiers and timestamps are generated per build.

- `Launcher.cs` starts the bundled interpreter in the application folder. `McCode.exe --check` checks imports, server health through an in-process test client, the empty vault and model catalog. Read `package-check.txt` in the application directory. No model request is needed.
- `build.py` packages a fresh staging tree. Do not use a working installation. The package includes the Python license, installed dependency metadata, front-end notices and font licenses. The application license applies to original McCode code.
- Before release, extract the ZIP into a new directory, run the check again and verify both hashes. For an administrative extraction use `msiexec /a path-to-installer.msi TARGETDIR=C:\build\extracted /qn`. Test upgrades separately and keep backups of local data.
