# Decompilation and Cybersecurity

## Decompilation workspace

The **Decompile** workspace inspects binaries that already belong to the selected project. It supports common executable, library, firmware, archive, object-file, WebAssembly, class-file, and Android APK formats. Selection is constrained to the active workspace; symbolic links and junctions are skipped, empty files are rejected, and files over 2 GiB are not imported. McCode performs static analysis only and never executes the selected binary.

Ghidra jobs write their project files, logs, and exported decompiler output under `data/decompilation/<job-id>`. Android APK jobs use apktool and write decoded resources and Smali output under the same job directory. Results are deliberately kept outside the project source tree.

## First-use setup

On Windows, the first analysis can download pinned portable copies of Ghidra, JDK 25, and apktool into the user's local McCode runtime cache. Downloads are size- and SHA-256-checked before use. No machine-specific installation path is required.

You may use existing installations instead:

- `MCCODE_GHIDRA_HOME` — directory containing `support/analyzeHeadless.bat`
- `MCCODE_GHIDRA_JAVA_HOME` — a supported 64-bit JDK 25 installation
- `MCCODE_APK_TOOL_HOME` — directory containing `Apktool/apktool*.jar` and optionally `apkeasytool.exe`

The Decompile panel reports readiness before analysis starts. Ghidra 12.x analysis requires a supported JDK; apktool can use the same managed Java runtime. If APK Easy Tool is installed separately, its interactive GUI can also be opened from the panel, but the GUI is not required for the built-in headless APK decoder.

## Output interpretation

The Ghidra post-analysis script exports C-like decompiler output for functions. This is a reverse-engineered approximation, not original source code. The optional correctness criterion lets the user record what a successful explanation would demonstrate; it guides later review but is not treated as proof that the interpretation is correct.

Only analyze binaries, firmware, or applications that you own or are explicitly authorized to inspect.

## Cybersecurity baseline

The **Security** workspace provides a deliberately low-impact baseline for a single user-supplied origin after the user confirms ownership or authorization. It checks HTTPS/TLS behavior, response security headers, and cookie flags. Optional common-port checks only establish TCP connections and do not send service payloads. It does not crawl, authenticate, submit forms, brute force, exploit, or perform active vulnerability scanning. Private, loopback, link-local, and reserved addresses are rejected.

McCode can report whether tools such as Nmap, OWASP ZAP, Nuclei, and testssl are present, but it does not silently install or invoke active assessment tools. Any active security testing requires a separately scoped, explicit-permission workflow. The built-in baseline is not a substitute for a professional penetration test.

## Related browser and research behavior

The embedded browser keeps downloads in `data/downloads`; the Downloads control opens that folder once files exist. Chat and browser spellchecking use the bundled Chromium dictionary when enabled in Settings. The internal agent `browser` tool is distinct from the Windows desktop-control `computer` tool. Delegated public research normally uses search and fetch tools; desktop control remains reserved for the primary agent workflow.
