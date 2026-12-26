# Capsule rollback plan

**Tool id:** `innovation-8`  
**Area:** Proof capsules  
**Plain purpose:** McCode shows which files it would restore before attempting a rollback, so nothing is restored blindly.

## Open it

1. Open **Tools** next to the message box, or press `Ctrl+Shift+J`.
2. Search for the exact title **Capsule rollback plan**. Typing in the search box leaves whatever tool is currently open.
3. Choose the result under **Proof capsules** and inspect the inputs before running anything.

## Use it

Proof capsules tab, Capsule inspector: choose a capsule and Rollback dry run; verify the plan uses pre-edit captures and workspace history and restores nothing.

## Verify before reporting success

- Treat the visible panel, saved file, recorded evidence, or verification output as the source of truth.
- Use sample data first when the tool offers it, then repeat with the real chat, workspace, file, recording, or project.
- Review drafts, exports, generated instructions, and screenshots before sending or applying them.
- If a control says it may use a model, an API, remote compute, or provider credits, treat that as a paid/external action and ask the user before continuing.
- If a required input, permission, dependency, or workspace is missing, say exactly what is missing instead of pretending the tool ran.
- Never treat this guide or the Feature map as evidence that an operation completed.

## Related instructions

The broader area guide is available with `tool_instructions(name="hub_capsules")`. Request it when you need neighboring tools or the area-level workflow.
