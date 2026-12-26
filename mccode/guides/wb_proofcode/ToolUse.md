# wb_proofcode

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Playwright compiler
Guide id: `proofcode-1`
Turn a demonstration into a repeatable check that runs in a web browser with clearly stated starting data.
Look for **Use current take**, **Load example**, **Use pasted JSON**, **Compile spec**. Check the generated test against the selected recording. Report test results only after running it against a safe fixture.

## Variant matrix
Guide id: `proofcode-2`
Generate combinations of extreme and unusual input values, then package repeatable checks for catching future breakage.
Look for **Use current take**, **Load example**, **Use selected recording**, **Use pasted JSON**. Check the generated test against the selected recording. Report test results only after running it against a safe fixture.

## Differential replay
Guide id: `proofcode-3`
Run the same journey against two versions and report meaningful differences at chosen checkpoints.

## Repro minimizer
Guide id: `proofcode-4`
Shrink a failing example step by step while keeping the failure intact.

## Accessibility twin
Guide id: `proofcode-5`
Create a keyboard-only browser check and report whether important controls can be reached.
