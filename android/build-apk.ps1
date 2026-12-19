param([string]$SigningKey)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$sdk = 'C:\android'; $tools = "$sdk\build-tools\36.0.0"; $jdk = 'C:\Program Files\Android\openjdk\jdk-21.0.8'
if ($env:JAVA_HOME -and (Test-Path -LiteralPath (Join-Path $env:JAVA_HOME 'bin\javac.exe'))) {
    $jdk = $env:JAVA_HOME
}
if (-not (Test-Path -LiteralPath (Join-Path $jdk 'bin\javac.exe'))) { throw 'Set JAVA_HOME to the installed JDK.' }
$build = [IO.Path]::GetFullPath((Join-Path $root 'build')); $dist = Join-Path $root 'dist'; $key = Join-Path $root 'keystore\mccode-companion.jks'
if ($SigningKey) {
 if (!(Test-Path -LiteralPath $SigningKey -PathType Leaf)) {throw 'Signing key not found'}
 $key = $SigningKey
}
$expectedBuild = [IO.Path]::GetFullPath((Join-Path $root 'build'))
if ($build -ne $expectedBuild -or (Split-Path -Parent $build) -ne [IO.Path]::GetFullPath($root)) { throw "Refusing to remove unexpected build path: $build" }
if (Test-Path -LiteralPath $build) {
    if ((Get-Item -LiteralPath $build).Attributes -band [IO.FileAttributes]::ReparsePoint) {
        throw "Refusing to remove a redirected build directory: $build"
    }
    Remove-Item -LiteralPath $build -Recurse -Force
}
New-Item -ItemType Directory -Force $build,$dist,(Split-Path $key),(Join-Path $root 'res\drawable'),(Join-Path $build 'dex') | Out-Null
Copy-Item (Join-Path (Split-Path $root) 'web\mccode.png') (Join-Path $root 'res\drawable\mccode.png') -Force
$safeRes=Join-Path $build 'resources'
New-Item -ItemType Directory -Force (Join-Path $safeRes 'raw') | Out-Null
Copy-Item -LiteralPath (Join-Path $root 'res\drawable'),(Join-Path $root 'res\values') -Destination $safeRes -Recurse
Copy-Item -LiteralPath (Join-Path $root 'res\raw\companion_header.js') -Destination (Join-Path $safeRes 'raw')
& "$tools\aapt2.exe" compile --dir $safeRes -o "$build\compiled.zip"
if ($LASTEXITCODE) { throw 'aapt2 resource compilation failed' }
& "$tools\aapt2.exe" link -I "$sdk\platforms\android-35\android.jar" --manifest (Join-Path $root 'AndroidManifest.xml') -o "$build\base.apk" --java "$build\generated" --auto-add-overlay -R "$build\compiled.zip"
if ($LASTEXITCODE) { throw 'aapt2 APK linking failed' }
New-Item -ItemType Directory -Force "$build\classes" | Out-Null
& "$jdk\bin\javac.exe" -encoding UTF-8 --release 8 -classpath "$sdk\platforms\android-35\android.jar" -d "$build\classes" (Join-Path $root 'src\com\mccode\companion\MainActivity.java')
if ($LASTEXITCODE) { throw 'Java compilation failed' }
$classFiles = @(Get-ChildItem -LiteralPath "$build\classes" -Recurse -File -Filter '*.class' | ForEach-Object { $_.FullName })
if ($classFiles.Count -eq 0) { throw 'No compiled classes found for D8' }
& "$tools\d8.bat" --min-api 26 --output "$build\dex" $classFiles
if ($LASTEXITCODE) { throw 'D8 failed' }
Copy-Item "$build\base.apk" "$build\unsigned.apk" -Force
Push-Location -LiteralPath "$build\dex"
try { & "$tools\aapt.exe" add "$build\unsigned.apk" 'classes.dex' } finally { Pop-Location }
if ($LASTEXITCODE) { throw 'APK dex insertion failed' }
& "$tools\zipalign.exe" -f 4 "$build\unsigned.apk" "$build\aligned.apk"
if ($LASTEXITCODE) { throw 'zipalign failed' }
if (!(Test-Path $key)) { & "$jdk\bin\keytool.exe" -genkeypair -keystore $key -storepass mccode-local -keypass mccode-local -alias mccode -keyalg RSA -keysize 2048 -validity 3650 -dname 'CN=McCode Companion, OU=Local, O=McCode, L=Local, ST=Local, C=US' }
& "$tools\apksigner.bat" sign --ks $key --ks-pass pass:mccode-local --key-pass pass:mccode-local --out "$dist\McCode-Companion.apk" "$build\aligned.apk"
if ($LASTEXITCODE) { throw 'APK signing failed' }
& "$tools\apksigner.bat" verify --verbose --print-certs "$dist\McCode-Companion.apk"
if ($LASTEXITCODE) { throw 'APK verification failed' }
