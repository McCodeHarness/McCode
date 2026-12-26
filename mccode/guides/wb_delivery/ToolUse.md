# wb_delivery

Open Tools next to the message box or press Ctrl+Shift+J. Search by tool title. Use a sample first, then select the intended chat, workspace or file. Verify results against the source. Review any draft before sending or starting bots.

These are user interface instructions. Ask for tool_instructions(name="computer") when desktop access is available and appropriate. Otherwise guide the user. Never treat a guide as an executable tool. Check the displayed result before reporting success. Review private information before exporting or sending anything.

## Dependency DAG planner
Guide id: `delivery-1`
Map which tasks depend on others, find the longest chain, spot spare time, and catch loops.
Look for **Add task**, **Sample**, **Calculate**, **Save**. Check task dates, missing dependencies and the working hours assumed by the forecast.

## Monte Carlo forecaster
Guide id: `delivery-2`
Estimate a realistic range of finish dates from optimistic, expected, and pessimistic task timings.
Look for **Add task**, **Sample**, **Run simulation**, **Save**. Check task dates, missing dependencies and the working hours assumed by the forecast.

## Sprint capacity assigner
Guide id: `delivery-3`
Assign work for a short work cycle using each person's skills, availability, vacations, and workload conflicts.
Look for **Add person**, **Add task**, **Sample**, **Assign sprint**. Check task dates, missing dependencies and the working hours assumed by the forecast.

## Weighted feature priorities
Guide id: `delivery-4`
Rank possible features by changing what matters most and seeing which trade-offs stay strongest.
Look for **Add feature**, **Sample**, **Prioritize**, **Save**. Check task dates, missing dependencies and the working hours assumed by the forecast.

## Residual risk register
Guide id: `delivery-5`
Track risks, who owns them, how they will be reduced, and how much danger remains.
Look for **Add risk**, **Sample**, **Analyze risks**, **Save**. Check task dates, missing dependencies and the working hours assumed by the forecast.
