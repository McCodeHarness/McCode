# Result verification

**Tool id:** `recovery-5`  
**Area:** Bot recovery console  
**Plain purpose:** Check saved results for required fields and correct structure, then prepare a reviewed repair job.

## Open it

1. Open **Tools** next to the message box, or press `Ctrl+Shift+J`.
2. Search for the exact title **Result verification**. Typing in the search box leaves whatever tool is currently open.
3. Choose the result under **Bot recovery console** and inspect the inputs before running anything.

## Use it

Look for **Load sample**, **Validate now**, **Review correction mission**. Confirm which task failed and why. Verify the repair against the original failure before closing it.

## Verify before reporting success

- Treat the visible panel, saved file, recorded evidence, or verification output as the source of truth.
- Use sample data first when the tool offers it, then repeat with the real chat, workspace, file, recording, or project.
- Review drafts, exports, generated instructions, and screenshots before sending or applying them.
- If a control says it may use a model, an API, remote compute, or provider credits, treat that as a paid/external action and ask the user before continuing.
- If a required input, permission, dependency, or workspace is missing, say exactly what is missing instead of pretending the tool ran.
- Never treat this guide or the Feature map as evidence that an operation completed.

## Related instructions

The broader area guide is available with `tool_instructions(name="wb_recovery")`. Request it when you need neighboring tools or the area-level workflow.
