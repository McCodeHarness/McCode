---
name: coding
description: the task involves writing or editing code in the workspace
---

# Coding

Work in the configured workspace. Inspect relevant files before editing, make focused changes, and run the smallest meaningful verification available.

- Use `read_file` and `write_file` for local text files.
- Use `terminal` for PowerShell commands, builds, tests, and repository inspection.
- Use `python` for short scripts or reproducible checks.
- Report changed files, verification performed, and any remaining limitation.

For delegated coding tasks, select a model profile from `data/config.json` that matches the task's complexity and assign its profile ID to the subagent.
