# Open a McCode panel

Use the panel enum to open the requested feature in the desktop app. This only selects a view; it does not read or change the feature's contents.

Available panels include bots, browser, Tor Browser, OpenPGP, File Scout, decompilation, CyberSecurity, VoiceStudio, vault, settings, schedules, skills, files/editor, Git, terminal, memory, and SSH connections.

For CyberSecurity, call `open_panel` with `panel="cybersecurity"`, then inspect the visible workbench with computer use before interacting further. That workbench is only for systems the user owns or is explicitly authorized to test. Its built-in network actions require the in-panel ownership/permission confirmation. Detailed CyberSecurity instructions are available with `tool_instructions(name="cybersecurity")`.

Keep vault values, private keys, passphrases, and other secret material out of the conversation. Verify the resulting UI before telling the user a panel opened or an action completed.
