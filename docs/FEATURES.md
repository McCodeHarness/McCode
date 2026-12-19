# McCode² · 200-feature report

The development build has two catalogs. **Workbench** contains 100 tools for chats, projects, bot teams and recorded demos. **Innovation Hub** lists 100 capabilities for creation, design, verification and release work. Each entry below describes a task you can look up. Several entries share a screen or a control.

**Availability** — This is a preview. The public v1.0.3 installer, ZIP and source do not include these 200 entries. Some workflows need a connected model, local runtime or separate account. The inventory describes the intended use of each entry. It does not certify every output or guarantee that a model will succeed.

### Where to start

| If you want to… | Try this workflow |
| --- | --- |
| Fix a bug someone can show you | Record the steps with **Show Me**, remove sensitive frames, reproduce the problem with **Live replay**, then turn the recording into a **Playwright** test. |
| Stop a long chat from losing the thread | Use **Fault lines** to find conflicting requests, **Promise escrow** to check unfinished work and **Chat distiller** to prepare a handoff. |
| Launch in another language | Start with the string scanner, review the proposed translation keys, lock names and placeholders, then check the layout with longer sample text. |
| Make a product video | Use **Creation Studio** for a narrated explainer. Use **Director** to generate shots or **Presenter** to assemble recorded footage. Review the actual frames, speech and captions before publishing. |
| Pick accessible colors | **Color Lab** saves colors and magnifies a desktop pixel. The Workbench contrast matrix compares whole palettes. They share a screen picker. |
| Prepare a release | Review the test evidence in **Reality Capsules**, assemble release notes from recordings and inspect the local release archive before uploading anything. |

### Other changes in the development build

- **Working agent panel** starts collapsed. Expand it to see activity. The chat follows incoming text until you scroll manually, then resumes with the next answer.
- **Context meter** estimates the active input for the selected model. Automatic summaries carry forward between turns while the full discussion remains visible.
- **Models** opens the model manager. The selector lists starred models first, then the rest alphabetically. Bold names indicate responding models. Gray names indicate models that did not respond to their latest check.
- **Steer** sends new instructions to the active task by default. Choose **Queue** to save a message for later.
- **/persist** lets a supported model work through a longer task without requiring a particular provider. **Goal** sets the objective. **Harness²** starts off and runs its three trials only when enabled.
- **PC Assist** offers guidance or direct desktop input. **Identify PID** shows process numbers for windows. Selecting a badge sends the window reference to the current chat.
- **Connect devices** guides you through linking computers and phones. Android users can install the bundled companion through an authorized connection. iPhone users pair through the browser. Windows asks for administrator privileges at startup.
- **First-use setup** helps install missing local tools for models, audio, video, encryption and Android pairing. Some installers require confirmation. Bots can install packages inside their own Alpine computer.
- **Model guides** explain how to find each tool and check its output. The assistant can load instructions for a single group without adding the whole catalog to a conversation.

### Workbench · 1–100

#### 001–005 · Conversation review

| # | Feature | What it does |
| ---: | --- | --- |
| 1 | **Fault lines** | Spot places where instructions conflict with each other, then choose which requirement should win. |
| 2 | **Promise escrow** | Collect promises made during a chat, match them with proof, and track what is still owed. |
| 3 | **Counterfactual cut** | See which files, names, and later steps would change if one message were removed. |
| 4 | **Intent drift compass** | Check whether the conversation is drifting away from the goal you chose and notice side topics early. |
| 5 | **Question half-life** | Find unanswered questions, see how long they have been waiting, and prepare grouped follow-ups. |


#### 006–010 · Context planning

| # | Feature | What it does |
| ---: | --- | --- |
| 6 | **Message packer** | Arrange the most important chat messages into an ordered handoff that fits within a size limit. |
| 7 | **Duplicate detector** | Find repeated paragraphs in a chat and remove copies so the handoff is shorter without losing meaning. |
| 8 | **Capacity planner** | Compare artificial intelligence models by whether your planned input and expected answer fit their memory limits. |
| 9 | **Semantic chunker** | Split pasted code or notes into overlapping sections that stay within the size limit you set. |
| 10 | **Chat distiller** | Condense a long chat while keeping requirements, decisions, file references, and the newest messages. |


#### 011–015 · Project planning

| # | Feature | What it does |
| ---: | --- | --- |
| 11 | **Dependency DAG planner** | Map which tasks depend on others, find the longest chain, spot spare time, and catch loops. |
| 12 | **Monte Carlo forecaster** | Estimate a realistic range of finish dates from optimistic, expected, and pessimistic task timings. |
| 13 | **Sprint capacity assigner** | Assign work for a short work cycle using each person's skills, availability, vacations, and workload conflicts. |
| 14 | **Weighted feature priorities** | Rank possible features by changing what matters most and seeing which trade-offs stay strongest. |
| 15 | **Residual risk register** | Track risks, who owns them, how they will be reduced, and how much danger remains. |


#### 016–020 · API contracts

| # | Feature | What it does |
| ---: | --- | --- |
| 16 | **Contract comparison** | Compare two documents that describe how services communicate, and list changes that could break existing users. |
| 17 | **TypeScript client** | Create ready-to-use code for calling a service, then inspect the operations it discovered. |
| 18 | **Schema inference** | Work out the expected shape of data by studying several example messages. |
| 19 | **Payload validator** | Check whether layered data follows the expected shape and see exactly where problems occur. |
| 20 | **Boundary fixtures** | Create valid and invalid sample data, then compare expected outcomes with what the checker reports. |


#### 021–025 · Cross-chat analysis

| # | Feature | What it does |
| ---: | --- | --- |
| 21 | **Parallel universe merge** | Combine two separate work histories into one controlled handoff without losing important details. |
| 22 | **Translation stone** | Learn how two conversations use different names for the same things before translating instructions. |
| 23 | **Blindspot exchange** | Move useful risk checks from one conversation into another conversation that missed them. |
| 24 | **Failure fingerprint donor** | Match a new error with similar past failures and recover fixes that were tried nearby. |
| 25 | **Unfinished bridges** | Find work requested in one conversation but completed in another, then draft a way to connect them. |


#### 026–030 · Logs and traces

| # | Feature | What it does |
| ---: | --- | --- |
| 26 | **Log Explorer** | Open mixed logs, filter them by importance and time, and save only the lines you need. |
| 27 | **Template Diff** | Group similar log messages and compare which patterns are new or more frequent than before. |
| 28 | **Trace Waterfall** | Check a chain of timed steps, see where time was spent, and find the slowest path. |
| 29 | **Stack Triage** | Group duplicate Python and JavaScript error traces so repeated reports are easier to review. |
| 30 | **SLO Budget** | Measure how much service failure is allowed, how fast it is being used, and when it may run out. |


#### 031–035 · Test design and coverage

| # | Feature | What it does |
| ---: | --- | --- |
| 31 | **Pairwise designer** | Design a compact set of test combinations that still proves every chosen pair is covered. |
| 32 | **State planner** | Plan paths through a system's possible screens or situations so important changes between them are exercised. |
| 33 | **JUnit explorer** | Explore test results, inspect failures, spot unstable tests, and choose what to rerun. |
| 34 | **LCOV explorer** | Explore which lines and decision paths were exercised by tests, then compare changes between runs. |
| 35 | **Snapshot scrubber** | Hide values that change every run so snapshot comparisons show real differences instead of noise. |


#### 036–040 · Visual design

| # | Feature | What it does |
| ---: | --- | --- |
| 36 | **Eyedropper & contrast matrix** | Test text and background color pairs for readability, then suggest nearby colors that are easier to read. |
| 37 | **Token dependency editor** | Check how design settings reference each other, find loops, compare themes, and export them for a webpage. |
| 38 | **Responsive grid simulator** | Try layout rules at different screen widths and see exactly where the page stops adapting correctly. |
| 39 | **Fluid type scale** | Create text sizes that smoothly adapt to screen width and preview how they round at each size. |
| 40 | **Cascade specificity debugger** | Explain which style rule wins when several rules affect the same element on a webpage. |


#### 041–045 · Bot missions

| # | Feature | What it does |
| ---: | --- | --- |
| 41 | **Mission builder** | Run connected tasks with automated helpers while limiting how many work at once and checking results. |
| 42 | **Flight control** | Watch automated helpers progress, pause new assignments, resume work, or cancel active steps. |
| 43 | **Review inbox** | Review finished work, accept it, or send it back with feedback when it does not pass checks. |
| 44 | **Repair queue** | Retry failed work with a different helper or clearer instructions without repeating finished steps. |
| 45 | **Branch a mission** | Reuse accepted results and rerun only one branch of a larger job as its own mission. |


#### 046–050 · Bot assignment

| # | Feature | What it does |
| ---: | --- | --- |
| 46 | **Task router** | Rank automated helpers for a task using skills, required tools, experience, workload, and exclusions. |
| 47 | **Team optimizer** | Choose a small specialist team that covers the work without booking anyone twice at the same time. |
| 48 | **Bus factor simulator** | See how assignments change if a helper, tool, or model becomes unavailable. |
| 49 | **Queue balancer** | Rebalance active work by adjusting durations, importance, capacity, and the order of waiting tasks. |
| 50 | **Model diversity** | Create competing teams without revealing which is which, compare overlap, and combine their results. |


#### 051–055 · Team workflows

| # | Feature | What it does |
| ---: | --- | --- |
| 51 | **File ownership split** | Divide files among workers so each owns clear areas and only overlapping changes must wait. |
| 52 | **Contract-first build** | Agree how pieces will connect, build them in parallel, and then join their outputs. |
| 53 | **Reproduce-first bug hunt** | Reproduce a bug before diagnosing it, test competing explanations, and require proof it stays fixed. |
| 54 | **Blind estimation gate** | Collect independent estimates privately, reconcile big differences, and require a human decision before work starts. |
| 55 | **Locale consistency factory** | Use one shared glossary across languages, check translations both ways, and control release approval. |


#### 056–060 · Bot training

| # | Feature | What it does |
| ---: | --- | --- |
| 56 | **Qualification exams** | Run private test cases and grade completed evidence by skill area. |
| 57 | **Instruction A/B tests** | Compare two versions of assignment instructions without revealing which is which, using manual scores. |
| 58 | **Capability passport** | Turn evidence of demonstrated skills into a record and create practice tasks for missing areas. |
| 59 | **Cross-training ladder** | Chain expert demonstrations, learner practice, and peer review into a training sequence. |
| 60 | **Feedback loop** | Turn feedback on finished work into rules that guide future coached steps. |


#### 061–065 · Bot recovery

| # | Feature | What it does |
| ---: | --- | --- |
| 61 | **Failure clusters** | Group failed assignments by cause and retry selected failures with fixes aimed at each cause. |
| 62 | **Abandoned rescue** | Compare stopped attempts with newer completions and rebuild only the work still missing. |
| 63 | **Handoff surgeon** | Extract useful evidence and file paths, hide secrets, and prepare a compact handoff for a successor. |
| 64 | **Regression watch** | Track repeated outcomes over time and rerun old and new workers side by side when quality slips. |
| 65 | **Result verification** | Check saved results for required fields and correct structure, then prepare a reviewed repair job. |


#### 066–070 · Recording and replay

| # | Feature | What it does |
| ---: | --- | --- |
| 66 | **Show Me recorder** | Demonstrate a workflow in a throwaway browser while recording what was clicked and checked. |
| 67 | **Take editor** | Reorder recorded actions, add checks, fix what page part each action points to, and share the recording as data. |
| 68 | **Live replay** | Repeat a recorded journey on your own copy of the site or app using fresh values and inspect failures. |
| 69 | **Viewport matrix** | Replay the same journey at several screen widths to find where it stops working. |
| 70 | **Frame redaction** | Hide private information across captured screens and create a flattened copy for sharing. |


#### 071–075 · Interactive demos

| # | Feature | What it does |
| ---: | --- | --- |
| 71 | **Screenshot tour** | Build an interactive screenshot tour with editable clickable areas and a file others can open. |
| 72 | **Practice simulator** | Turn recorded actions into a scored practice course where people aim and click. |
| 73 | **Path branching demo** | Combine different recorded paths into one choose-your-path web demonstration with each branch checked. |
| 74 | **Timed stage show** | Present screenshots as a timed sequence with highlights, captions, motion, and controls for jumping around. |
| 75 | **Visual field manual** | Crop annotated before-and-after details into a printable illustrated guide. |


#### 076–080 · Browser tests

| # | Feature | What it does |
| ---: | --- | --- |
| 76 | **Playwright compiler** | Turn a demonstration into a repeatable check that runs in a web browser with clearly stated starting data. |
| 77 | **Variant matrix** | Generate combinations of extreme and unusual input values, then package repeatable checks for catching future breakage. |
| 78 | **Differential replay** | Run the same journey against two versions and report meaningful differences at chosen checkpoints. |
| 79 | **Repro minimizer** | Shrink a failing example step by step while keeping the failure intact. |
| 80 | **Accessibility twin** | Create a keyboard-only browser check and report whether important controls can be reached. |


#### 081–085 · User journeys

| # | Feature | What it does |
| ---: | --- | --- |
| 81 | **Route atlas** | Build a clickable map of screens and movements between them, including how often each path occurs. |
| 82 | **Journey synthesizer** | Piece together missing user journeys from observed starting points, endings, and approved bridge segments. |
| 83 | **Fork cost profiler** | Compare alternate demonstrations by cost and shared steps, then choose reusable segments. |
| 84 | **Interaction refactoring** | Turn repeated interaction patterns into reusable building blocks for checking web pages automatically. |
| 85 | **Coverage cartographer** | Find screen and action combinations that were never exercised, then export the shortest useful paths. |


#### 086–090 · Visual review

| # | Feature | What it does |
| ---: | --- | --- |
| 86 | **Screenshot redlining brief** | Draw evidence boxes over screenshots and export an annotated brief a builder can follow. |
| 87 | **Screenshot wireframer** | Turn selected screenshot regions into editable layers that adapt to screen size, then export a prototype. |
| 88 | **Motion contract editor** | Attach timing and movement rules to screen elements, preview them, and export formatting rules that respect reduced motion. |
| 89 | **Responsive contradiction explorer** | Compare element positions across screen widths, find layout conflicts, and generate concrete style fixes. |
| 90 | **Region frame compare** | Compare matching regions across aligned images using chosen sensitivity, color-coded difference maps, grouped differences, and a report. |


#### 091–095 · Code from recordings

| # | Feature | What it does |
| ---: | --- | --- |
| 91 | **State machine** | Condense recorded interactions into a small offline program with clear rules for uncertain choices. |
| 92 | **Progressive form** | Rebuild a multi-step form with editable rules and offline data submission. |
| 93 | **React component** | Create a reusable piece of screen behavior that follows the stages seen in the interaction. |
| 94 | **CLI compiler** | Turn a recorded journey into a branching, text-based program written in the Python language. |
| 95 | **Conversational twin** | Create an offline chat prototype with structured answers, corrections, undo, and checkpoints. |


#### 096–100 · Product storytelling

| # | Feature | What it does |
| ---: | --- | --- |
| 96 | **Decision comic** | Turn a recording into numbered storyboard panels with dialogue supported by evidence. |
| 97 | **Mute test kit** | Build anonymous comparisons of design variants and remove duplicate participant votes. |
| 98 | **Find-the-bug simulator** | Create a navigation challenge that asks participants to find a deliberately different outcome. |
| 99 | **Proof release notes** | Write launch notes whose claims link directly to evidence moments in selected recordings. |
| 100 | **Rehearsal teleprompter** | Sync narration, cues, captions, timing limits, and rehearsal controls for an offline presentation. |


### Innovation Hub · 101–200

#### 101–110 · Reality Capsules

| # | Feature | What it does |
| ---: | --- | --- |
| 101 | **Chained evidence ledger** | Link each recorded action to the previous one so you can check the order and spot edits. |
| 102 | **Task-start reality manifest** | Record which project, files and settings a task started with. |
| 103 | **Executable proof records** | Keep commands, results and exit codes together so someone else can check what passed. |
| 104 | **Visual proof slots** | Attach screenshots to the steps they illustrate. |
| 105 | **Portable .mcapsule export** | Bundle a task’s evidence in a .mcapsule file for review on another machine. |
| 106 | **Tamper-evident verification** | Check whether the recorded sequence or its files have changed since capture. |
| 107 | **Replay script generation** | Prepare commands for repeating recorded checks. Read the script before running it. |
| 108 | **Capsule rollback plan** | List the steps needed to undo a change. Review the plan before restoring files. |
| 109 | **Evidence trust score** | See how much evidence supports the result and where proof is missing. |
| 110 | **Shareable proof report** | Turn the record into a report that a teammate can read without running the task. |


#### 111–120 · Creation Studio

| # | Feature | What it does |
| ---: | --- | --- |
| 111 | **One-prompt promo pipeline** | Turn a product description into a sequence of scenes, from the opening line to the final invitation. |
| 112 | **UGC advert generator** | Draft a vertical ad with a fictional presenter, shot suggestions and captions. |
| 113 | **Whiteboard explainer renderer** | Build an explainer that reveals drawings and text as the story progresses. |
| 114 | **Local render queue** | Line up video jobs on your computer and follow their progress. |
| 115 | **VoiceStudio narration** | Turn a script into spoken narration and include it in the rendered video. |
| 116 | **Kinetic captions** | Time on-screen captions to each scene and save a separate subtitle file. |
| 117 | **Multi-aspect campaign renders** | Prepare portrait, square and landscape versions of a campaign. |
| 118 | **Automatic brand-kit extraction** | Find colors, logos and other reusable brand assets in a project. |
| 119 | **Product asset compositor** | Place product screenshots and images into mockups with motion and callouts. |
| 120 | **Publish-ready video package** | Gather the finished video and its supporting files for review before posting. |


#### 121–130 · Localization Lab

| # | Feature | What it does |
| ---: | --- | --- |
| 121 | **Polyglot hardcoded-string scanner** | Find user-facing text written directly into source files across several languages. |
| 122 | **Translatability classifier** | Separate text people will see from identifiers and other strings that should stay unchanged. |
| 123 | **Context-aware key generation** | Give each text snippet a reusable name based on where it appears. |
| 124 | **Translation memory** | Reuse earlier translations when the same wording appears again. |
| 125 | **Glossary and placeholder locking** | Keep required terms and fields such as a customer’s name intact during translation. |
| 126 | **Offline pseudo-localization** | Preview longer or accented text without contacting a translation service. |
| 127 | **Store-listing localization** | Prepare translated app names, descriptions and promotional text for store listings. |
| 128 | **RTL and layout risk report** | Find screens that may clip longer words or struggle with right-to-left text. |
| 129 | **Locale drift detector** | Compare language files to find missing or outdated translations after edits. |
| 130 | **Backed-up extraction rewrite** | Move selected text into translation files while keeping a backup of the source. |


#### 131–140 · Agent instructions

| # | Feature | What it does |
| ---: | --- | --- |
| 131 | **Visual AGENTS.md builder** | Create a project instruction file by choosing the rules you want agents to follow. |
| 132 | **Progressive-disclosure router** | Point agents to the relevant instructions only when a matching task comes up. |
| 133 | **Scenario subdocument generator** | Write a separate short guide for each recurring type of work. |
| 134 | **Token budget optimizer** | Estimate how much model space instructions use and find ways to shorten them. |
| 135 | **Instruction conflict linter** | Flag conflicting instructions, missing checks and references to files that no longer exist. |
| 136 | **Behavioral eval generation** | Generate example tasks to check whether an agent follows the instructions. |
| 137 | **Cross-harness compiler** | Turn one set of rules into instruction files for several coding assistants. |
| 138 | **Documentation freshness auditor** | Find references to commands or project paths that have changed. |
| 139 | **Team persona presets** | Choose starting instructions for different team roles. |
| 140 | **Instruction usage telemetry** | Track which instructions were requested so you can improve the ones that matter. |


#### 141–150 · Design and implementation review

| # | Feature | What it does |
| ---: | --- | --- |
| 141 | **Native EGM brainstorm flow** | Organize an idea into a draft, an independent review and a decision. |
| 142 | **Elephant specification drafting** | Write a detailed plan with requirements, trade-offs and acceptance checks. |
| 143 | **Zero-context goldfish review** | Give a fresh reviewer the draft without the original brainstorming discussion. |
| 144 | **Review finding tracker** | Track concerns raised during review and record what resolved them. |
| 145 | **Design decision matrix** | Compare proposed designs against the same decision criteria. |
| 146 | **Spec-to-implementation handoff** | Turn the reviewed plan into implementation tasks and checks. |
| 147 | **REA connector** | Bring findings from the existing decompiler into a project investigation. |
| 148 | **Evidence receipt viewer** | Trace a finding back to the file or observation that supports it. |
| 149 | **Investigation planner** | Choose what to inspect next and what would count as evidence. |
| 150 | **Reimagine implementation pipeline** | Use observed behavior to plan an independent implementation. |


#### 151–160 · Color Lab

| # | Feature | What it does |
| ---: | --- | --- |
| 151 | **Browser eyedropper** | Pick an on-screen color in a supported browser. |
| 152 | **Desktop pixel fallback** | Magnify the area around the pointer and sample a desktop pixel. |
| 153 | **Universal color conversion** | Convert a color between formats used in design and code. |
| 154 | **Image palette extraction** | Find the main colors in an image and turn them into a palette. |
| 155 | **WCAG contrast checker** | Check whether text stands out enough against its background for different text sizes. |
| 156 | **Design-token export** | Save a palette in formats a website or design system can reuse. |
| 157 | **Gradient and scale generator** | Create lighter and darker variations or a smooth transition between colors. |
| 158 | **Persistent color history** | Keep recently selected colors available for copying again. |
| 159 | **Theme simulation** | Preview color combinations in light and dark themes before changing the app. |
| 160 | **Design-system drift detector** | Find nearly identical colors and styles that have drifted away from the chosen palette. |


#### 161–170 · Time Travel

| # | Feature | What it does |
| ---: | --- | --- |
| 161 | **Semantic snapshot timeline** | Browse saved versions of the project by the changes they represent. |
| 162 | **Natural-language change autopsy** | Summarize what changed between two saved versions in plain language. |
| 163 | **Test-guided snapshot bisect** | Use a repeatable check to narrow down which saved version introduced a problem. |
| 164 | **Provenance heatmap** | See where lines of code came from and when they changed. |
| 165 | **Change risk radar** | Identify files that deserve extra review based on the project’s change history. |
| 166 | **Interactive architecture graph** | Explore which parts of the project rely on one another. |
| 167 | **Dead-code detector** | Flag functions or exports that appear unused so you can check before removing them. |
| 168 | **Dependency hygiene scan** | Look for problems in the project’s list of required packages. |
| 169 | **Refactor impact mapper** | Find references that may need updating when you rename or change a piece of code. |
| 170 | **Test-gap analyzer** | Identify parts of the project that appear to lack tests. |


#### 171–180 · Planning and collaboration

| # | Feature | What it does |
| ---: | --- | --- |
| 171 | **Prompt crystallizer** | Turn a rough idea into a task with clear boundaries and a way to tell when it is done. |
| 172 | **Assumption ledger** | List assumptions and turn the most consequential ones into questions or tests. |
| 173 | **Personal taste memory** | Record which design choices you accepted or rejected for future tasks. |
| 174 | **Multi-model vote arena** | Compare answers from several models and see where they disagree. |
| 175 | **Plan-diff approval** | Review the changes to an existing plan before accepting them. |
| 176 | **Sketch-and-voice task capture** | Combine a sketch and spoken notes into a task description. |
| 177 | **Delegation workbench** | Break a project into assignments and review who is responsible for each. |
| 178 | **Calibrated confidence badges** | Distinguish claims backed by evidence from guesses and open questions. |
| 179 | **Autopilot boundary editor** | Set limits on what the assistant may do on its own. |
| 180 | **Offline prompt queue** | Save prompts for later when the selected service is unavailable. |


#### 181–190 · Harness Gym

| # | Feature | What it does |
| ---: | --- | --- |
| 181 | **Harness genome encoding** | Save prompts, roles and tool instructions together as a configuration you can compare. |
| 182 | **Semantic mutation operators** | Make a specific change to a configuration, such as adding examples or clearer checks. |
| 183 | **Benchmark gym** | Compare configurations on a repeatable set of tasks with consistent scoring. |
| 184 | **Multi-objective fitness** | Compare quality, time and cost together when choosing a configuration. |
| 185 | **Harness lineage tree** | Trace how one candidate configuration was derived from another. |
| 186 | **Fitness landscape view** | View how candidate configurations compare across several measures. |
| 187 | **One-click genome promotion** | Apply a reviewed configuration to future work and keep a way back. |
| 188 | **Regression guardrails** | Check for regressions on separate tasks before accepting an apparent improvement. |
| 189 | **Cross-benchmark transfer evaluation** | See whether a better result holds up across different kinds of projects. |
| 190 | **Scheduled evolution experiment templates** | Prepare a recurring comparison with limits on how many variants to try. |


#### 191–200 · Release and project tools

| # | Feature | What it does |
| ---: | --- | --- |
| 191 | **Model cost and usage meter** | See recorded model usage and estimated charges when pricing is available. |
| 192 | **Context heatmap** | Find the messages and tool results taking up the most model space. |
| 193 | **Searchable conversation bookmarks** | Mark a useful point in a conversation and find it again later. |
| 194 | **Project memory cards** | Review and edit facts saved for the project. |
| 195 | **Automatic runbook generator** | Collect setup, testing, build and recovery steps into a project guide. |
| 196 | **Resilience center** | Review interrupted requests, service failures and stuck work in one place. |
| 197 | **Workspace health dashboard** | Check the state of the project, including tests, large files and backup freshness. |
| 198 | **Release evidence packager** | Bundle release notes, verification evidence and a checklist locally for review. |
| 199 | **Skill package generator** | Turn a repeated workflow into a reusable skill with instructions and example checks. |
| 200 | **Live improvement registry** | Browse the Innovation Hub catalog and see which section each capability belongs to. |
