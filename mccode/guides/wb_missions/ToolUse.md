# wb_missions

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Mission builder
Guide id: `missions-1`
Run connected tasks with automated helpers while limiting how many work at once and checking results.
Look for **Add step**, **Save playbook**, **Load saved plan**, **Export plan**. Check assigned bots, dependencies and workspace. Starting an actual mission may make changes and consume model credits.

## Flight control
Guide id: `missions-2`
Watch automated helpers progress, pause new assignments, resume work, or cancel active steps.
Look for **Create mission**. Check assigned bots, dependencies and workspace. Starting an actual mission may make changes and consume model credits.

## Review inbox
Guide id: `missions-3`
Review finished work, accept it, or send it back with feedback when it does not pass checks.

## Repair queue
Guide id: `missions-4`
Retry failed work with a different helper or clearer instructions without repeating finished steps.

## Branch a mission
Guide id: `missions-5`
Reuse accepted results and rerun only one branch of a larger job as its own mission.
