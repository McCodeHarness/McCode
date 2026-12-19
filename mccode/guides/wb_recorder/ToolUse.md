# wb_recorder

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Show Me recorder
Guide id: `recorder-1`
Demonstrate a workflow in a throwaway browser while recording what was clicked and checked.
Look for **Open test site**, **Try sample app**. Use a disposable test site. Check the saved sequence, assertions and screenshots. Replays can make changes.

## Take editor
Guide id: `recorder-2`
Reorder recorded actions, add checks, fix what page part each action points to, and share the recording as data.
Look for **Load example**, **Import JSON**. Use a disposable test site. Check the saved sequence, assertions and screenshots. Replays can make changes.

## Live replay
Guide id: `recorder-3`
Repeat a recorded journey on your own copy of the site or app using fresh values and inspect failures.
Look for **Load example**, **Run replay**, **Stop after action**. Use a disposable test site. Check the saved sequence, assertions and screenshots. Replays can make changes.

## Viewport matrix
Guide id: `recorder-4`
Replay the same journey at several screen widths to find where it stops working.
Look for **Load example**, **Test widths**, **Stop after action**. Use a disposable test site. Check the saved sequence, assertions and screenshots. Replays can make changes.

## Frame redaction
Guide id: `recorder-5`
Hide private information across captured screens and create a flattened copy for sharing.
Look for **Record a take**. Use a disposable test site. Check the saved sequence, assertions and screenshots. Replays can make changes.
