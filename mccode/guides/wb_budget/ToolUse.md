# wb_budget

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Message packer
Guide id: `budget-1`
Arrange the most important chat messages into an ordered handoff that fits within a size limit.
Look for **Pack messages**, **Load sample rows**, **Review in composer**. Compare the result with the selected model’s input limit and leave room for the answer. Retain the current request.

## Duplicate detector
Guide id: `budget-2`
Find repeated paragraphs in a chat and remove copies so the handoff is shorter without losing meaning.
Look for **Scan duplicates**, **Build deduplicated handoff**, **Load sample**, **Review in composer**. Compare the result with the selected model’s input limit and leave room for the answer. Retain the current request.

## Capacity planner
Guide id: `budget-3`
Compare artificial intelligence models by whether your planned input and expected answer fit their memory limits.
Look for **Plan capacity**, **Load sample models**, **Review in composer**. Compare the result with the selected model’s input limit and leave room for the answer. Retain the current request.

## Semantic chunker
Guide id: `budget-4`
Split pasted code or notes into overlapping sections that stay within the size limit you set.
Look for **Create packets**, **Load sample**, **Preview all packets**, **Review in composer**. Compare the result with the selected model’s input limit and leave room for the answer. Retain the current request.

## Chat distiller
Guide id: `budget-5`
Condense a long chat while keeping requirements, decisions, file references, and the newest messages.
Look for **Distill chat**, **Load sample**, **Use live chat**, **Review in composer**. Compare the result with the selected model’s input limit and leave room for the answer. Retain the current request.
