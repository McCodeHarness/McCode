# wb_contract

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Contract comparison
Guide id: `contract-1`
Compare two documents that describe how services communicate, and list changes that could break existing users.
Look for **Load JSON**, **Compare versions**, **Load example**. Try one valid example and one invalid example. Check the reported fields, required values and types.

## TypeScript client
Guide id: `contract-2`
Create ready-to-use code for calling a service, then inspect the operations it discovered.
Look for **Load JSON**, **Generate client**, **Load example**. Try one valid example and one invalid example. Check the reported fields, required values and types.

## Schema inference
Guide id: `contract-3`
Work out the expected shape of data by studying several example messages.
Look for **Load JSON**, **Infer schema**, **Load example**. Try one valid example and one invalid example. Check the reported fields, required values and types.

## Payload validator
Guide id: `contract-4`
Check whether layered data follows the expected shape and see exactly where problems occur.
Look for **Load JSON**, **Validate payload**, **Load example**. Try one valid example and one invalid example. Check the reported fields, required values and types.

## Boundary fixtures
Guide id: `contract-5`
Create valid and invalid sample data, then compare expected outcomes with what the checker reports.
Look for **Load JSON**, **Generate cases**, **Load example**. Try one valid example and one invalid example. Check the reported fields, required values and types.
