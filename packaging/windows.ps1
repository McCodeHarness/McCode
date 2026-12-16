param([Parameter(Mandatory)][string]$BuildRoot)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
if (Test-Path -LiteralPath $BuildRoot) { throw 'Choose a new build directory outside the project.' }
$work = (New-Item -ItemType Directory -Path $BuildRoot).FullName
$stage = Join-Path $work 'stage'
$runtime = Join-Path $stage '.venv\Scripts'
$out = Join-Path $work 'output'
$archive = Join-Path $work 'source.zip'
git archive --format=zip -o $archive HEAD
if ($LASTEXITCODE) { throw 'git archive failed' }
Expand-Archive -LiteralPath $archive -DestinationPath $stage
$embed = Join-Path $work 'python.zip'
Invoke-WebRequest https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip -OutFile $embed
if ((Get-FileHash $embed).Hash -ne '4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3') { throw 'Unexpected runtime hash' }
Expand-Archive -LiteralPath $embed -DestinationPath $runtime
Set-Location -LiteralPath $stage
Copy-Item packaging/python312._pth $runtime -Force
'import pywin32_bootstrap' | Set-Content (Join-Path $runtime 'sitecustomize.py') -Encoding ascii
python -m pip install --no-compile --target .venv/Lib/site-packages -r packaging/versions.txt
if ($LASTEXITCODE) { throw 'Dependency install failed' }
Copy-Item packaging/packaging_check.py .
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /optimize+ /win32icon:web\mccode2.ico /out:McCode.exe packaging\Launcher.cs
if ($LASTEXITCODE) { throw 'Launcher compilation failed' }
& .\McCode.exe --check | Out-Null
if ($LASTEXITCODE) { throw 'See package-check.txt' }
python packaging/build.py $stage $out
if ($LASTEXITCODE) { throw 'Packaging failed' }
Get-ChildItem -LiteralPath $out -Exclude *.cab
