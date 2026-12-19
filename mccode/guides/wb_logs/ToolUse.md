# wb_logs

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Log Explorer
Guide id: `logs-1`
Open mixed logs, filter them by importance and time, and save only the lines you need.
Look for **Example**, **Choose files**, **Run**. Check time units and compare a flagged event with the original log line. Remove secrets from exported samples.

## Template Diff
Guide id: `logs-2`
Group similar log messages and compare which patterns are new or more frequent than before.
Look for **Example**, **Choose files**, **Compare**. Check time units and compare a flagged event with the original log line. Remove secrets from exported samples.

## Trace Waterfall
Guide id: `logs-3`
Check a chain of timed steps, see where time was spent, and find the slowest path.

## Stack Triage
Guide id: `logs-4`
Group duplicate Python and JavaScript error traces so repeated reports are easier to review.
Look for **Example**, **Choose files**, **Run**, **Add source files**. Check time units and compare a flagged event with the original log line. Remove secrets from exported samples.

## SLO Budget
Guide id: `logs-5`
Measure how much service failure is allowed, how fast it is being used, and when it may run out.
Look for **Example**, **Choose files**, **Run**, **Add incident**. Check time units and compare a flagged event with the original log line. Remove secrets from exported samples.
