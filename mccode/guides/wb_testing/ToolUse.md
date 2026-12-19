# wb_testing

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Pairwise designer
Guide id: `testing-1`
Design a compact set of test combinations that still proves every chosen pair is covered.
Look for **Sample**, **Design tests**, **Send CSV to composer**. Check the test count and known failures against the input file. An empty result may mean a parsing problem.

## State planner
Guide id: `testing-2`
Plan paths through a system's possible screens or situations so important changes between them are exercised.
Look for **Sample graph**, **Plan coverage**, **Send plan to composer**. Check the test count and known failures against the input file. An empty result may mean a parsing problem.

## JUnit explorer
Guide id: `testing-3`
Explore test results, inspect failures, spot unstable tests, and choose what to rerun.
Look for **Sample XML**, **Choose XML files**, **Parse / refresh**, **Send rerun list to composer**. Check the test count and known failures against the input file. An empty result may mean a parsing problem.

## LCOV explorer
Guide id: `testing-4`
Explore which lines and decision paths were exercised by tests, then compare changes between runs.
Look for **Sample LCOV**, **Choose LCOV files**, **Choose source file**, **Analyze**. Check the test count and known failures against the input file. An empty result may mean a parsing problem.

## Snapshot scrubber
Guide id: `testing-5`
Hide values that change every run so snapshot comparisons show real differences instead of noise.
Look for **Sample snapshot**, **Choose snapshots**, **Scrub and compare**, **Send diff to composer**. Check the test count and known failures against the input file. An empty result may mean a parsing problem.
