# McCode² Companion

Native Android 8.0+ WebView shell for McCode running on a desktop computer. On
first launch, enter the desktop gateway URL shown by McCode's device-pairing
setup. The companion remembers the selected server and offers Retry connection
and Change server when the gateway is unavailable. It contains no model execution
or desktop business logic and does not embed a server address, pairing token, or
signing key.

ADB is used only to install the APK. USB forwarding is not required. The desktop
must remain awake with McCode running and reachable from the phone.

Build locally from the repository root:

```powershell
& .\android\build-apk.ps1
```

The resulting signed APK is `android\dist\McCode-Companion.apk`. The local signing keystore remains under `android\keystore` and is never packaged.
