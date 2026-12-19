# Take editor

**Tool id:** `recorder-2`  
**Area:** Show Me  
**Plain purpose:** Reorder recorded actions, add checks, fix what page part each action points to, and share the recording as data.

## Open it

1. Open **Tools** next to the message box, or press `Ctrl+Shift+J`.
2. Search for the exact title **Take editor**. Typing in the search box leaves whatever tool is currently open.
3. Choose the result under **Show Me** and inspect the inputs before running anything.

## Use it

Look for **Load example**, **Import JSON**. Use a disposable test site. Check the saved sequence, assertions and screenshots. Replays can make changes.

## Verify before reporting success

- Treat the visible panel, saved file, recorded evidence, or verification output as the source of truth.
- Use sample data first when the tool offers it, then repeat with the real chat, workspace, file, recording, or project.
- Review drafts, exports, generated instructions, and screenshots before sending or applying them.
- If a control says it may use a model, an API, remote compute, or provider credits, treat that as a paid/external action and ask the user before continuing.
- If a required input, permission, dependency, or workspace is missing, say exactly what is missing instead of pretending the tool ran.
- Never treat this guide or the Feature map as evidence that an operation completed.

## Related instructions

The broader area guide is available with `tool_instructions(name="wb_recorder")`. Request it when you need neighboring tools or the area-level workflow.
