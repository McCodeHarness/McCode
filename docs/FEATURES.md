# McCode² tool catalog

Open **Tools** beside the composer or press **Ctrl+Shift+J** to search every tool by the job you want to do. The catalog below is organized by task rather than by implementation history. Several entries share a screen or a control, so use the in-product search when you are unsure where to start.

**Availability** — The source tree includes the complete catalog. Some workflows need a connected model, local runtime, external program or separate account. Actions that can spend model credits are labeled or ask first. The inventory describes intended use; it does not certify every output or guarantee that a model will succeed.

### Where to start

| If you want to… | Try this workflow |
| --- | --- |
| Fix a bug someone can show you | Record the steps with **Show Me**, remove sensitive frames, reproduce the problem with **Live replay**, then turn the recording into a **Playwright** test. |
| Stop a long chat from losing the thread | Use **Fault lines** to find conflicting requests, **Promise escrow** to check unfinished work and **Chat distiller** to prepare a handoff. |
| Launch in another language | Start with the string scanner, review the proposed translation keys, lock names and placeholders, then check the layout with longer sample text. |
| Make a product video | Use **Video and launch studio** for a narrated explainer. Use **Director** to generate shots or **Presenter** to assemble recorded footage. Review the actual frames, speech and captions before publishing. |
| Pick accessible colors | Use the eyedropper and desktop pixel tools to capture colors, then use the contrast matrix to compare whole palettes. |
| Prepare a release | Review the test evidence in **Proof capsules**, assemble release notes from recordings and inspect the local release archive before uploading anything. |

### Workspace behavior at a glance

- **Working agent panel** starts collapsed. Expand it to see activity. The chat follows incoming text until you scroll manually, then resumes with the next answer.
- **Context meter** estimates the active input for the selected model. Automatic summaries carry forward between turns while the full discussion remains visible.
- **Models** opens the model manager. The selector lists starred models first, then the rest alphabetically. Bold names indicate responding models. Gray names indicate models that did not respond to their latest check.
- **Steer** sends new instructions to the active task by default. Choose **Queue** to save a message for later.
- **/persist** lets a supported model work through a longer task without requiring a particular provider. **Goal** sets the objective. **Harness²** starts off and runs its three trials only when enabled.
- **PC Assist** offers guidance or direct desktop input. **Identify PID** shows process numbers for windows. Selecting a badge sends the window reference to the current chat.
- **Connect devices** guides you through linking computers and phones. Android users can install the bundled companion through an authorized connection. iPhone users pair through the browser. Windows asks for administrator privileges at startup.
- **First-use setup** helps install missing local tools for models, audio, video, encryption and Android pairing. Some installers require confirmation. Bots can install packages inside their own Alpine computer.
- **Model guides** explain how to find each tool and check its output. The assistant can load instructions for a single group without adding the whole catalog to a conversation.

### Conversation, project, bot, and demo tools · 1–100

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


### Proof, creation, design, and release tools · 101–200

#### 101–110 · Proof capsules

| # | Feature | What it does |
| ---: | --- | --- |
| 101 | **Chained evidence ledger** | McCode keeps an ordered, tamper-evident record of the tools, model replies, file changes, and checks involved in a run. |
| 102 | **Task-start reality manifest** | Before work starts, McCode saves a snapshot list of important project files and their content fingerprints, so later claims can be compared with the original state. |
| 103 | **Executable proof records** | The exact check command, result, output, and running time are saved instead of merely claiming that something passed. |
| 104 | **Visual proof slots** | Browser shots, desktop shots, and images you attach can be saved as visual proof for work that changes what appears on screen. |
| 105 | **Portable .mcapsule export** | A finished capsule can be saved as one portable evidence package, with a separate file that shows whether anything changed afterward. |
| 106 | **Tamper-evident verification** | McCode rechecks a capsule's fingerprints and warns if evidence was edited, removed, or put in a different order. |
| 107 | **Replay script generation** | Each exported package includes a reviewable script that can repeat the recorded checks when they still apply. |
| 108 | **Capsule rollback plan** | McCode shows which files it would restore before attempting a rollback, so nothing is restored blindly. |
| 109 | **Evidence trust score** | A clear 0-100 score shows how strong the evidence is, including whether checks, files, images, and replay instructions are present. |
| 110 | **Shareable proof report** | Each capsule can produce a shareable report with pictures, file changes, a timeline, and the evidence score. |


#### 111–120 · Video and launch studio

| # | Feature | What it does |
| ---: | --- | --- |
| 111 | **One-prompt promo pipeline** | Turn one product idea into a short video plan with a hook, problem, demo, proof moment, and closing ask, then render it as a video package. |
| 112 | **UGC advert generator** | Create clearly labeled fictional creator-style ads with a persona, phone-shot guidance, captions, and vertical video without renting a separate UGC service. |
| 113 | **Whiteboard explainer renderer** | Create hand-drawn-style explainer videos locally, complete with progressive drawing motion, a moving hand cue, and narration timing. |
| 114 | **Local render queue** | Video jobs run locally with progress, logs, pause, resume, cancel, and saved outputs. |
| 115 | **VoiceStudio narration** | When VoiceStudio is installed, projects can create narration locally and mix it into the finished video. |
| 116 | **Kinetic captions** | Captions follow the timing and emphasis of each scene instead of appearing as one flat transcript. |
| 117 | **Multi-aspect campaign renders** | One campaign can create matching vertical, square, and widescreen videos while keeping the pacing and layout consistent. |
| 118 | **Automatic brand-kit extraction** | McCode can inspect the project for colors, font hints, product names, images, and metadata so creative output matches the product. |
| 119 | **Product asset compositor** | Screenshots, icons, and product images can be arranged into moving device or card mockups with callouts. |
| 120 | **Publish-ready video package** | Each finished video package can include the video, poster image, captions, script, source list, and platform-ready metadata. |


#### 121–130 · Translation and localization

| # | Feature | What it does |
| ---: | --- | --- |
| 121 | **Polyglot hardcoded-string scanner** | Scan many kinds of app and website files for text that a user can see and may need translated. |
| 122 | **Translatability classifier** | Separate real user-facing text from links, identifiers, file paths, colors, and formatting keys, with reasons you can inspect. |
| 123 | **Context-aware key generation** | Create stable translation keys from the file, nearby structure, and text so small edits do not needlessly break translations. |
| 124 | **Translation memory** | Approved translations are remembered and reused instead of translating the same text again. |
| 125 | **Glossary and placeholder locking** | Brand names, special terms, and fill-in blanks are protected so translation does not damage them. |
| 126 | **Offline pseudo-localization** | Preview longer, accented, and right-to-left text locally before paying a model to translate anything. |
| 127 | **Store-listing localization** | Create app-store and Play-store titles, subtitles, and descriptions for each selected language. |
| 128 | **RTL and layout risk report** | Warn about translation problems that can break layouts, such as joined phrases, fixed widths, text direction, and truncation. |
| 129 | **Locale drift detector** | Notice when source text changes leave some languages missing, stale, or untranslated. |
| 130 | **Backed-up extraction rewrite** | Simple hardcoded text can be replaced with translation lookups after a backup, while unsafe cases are skipped and explained. |


#### 131–140 · Agent instructions

| # | Feature | What it does |
| ---: | --- | --- |
| 131 | **Visual AGENTS.md builder** | A visual editor helps create short project instructions for agents instead of one overwhelming wall of text. |
| 132 | **Progressive-disclosure router** | The main instruction file can act as a small table of contents, pointing agents to detailed guides only when the matching work appears. |
| 133 | **Scenario subdocument generator** | Create focused guides for debugging, testing, release, security, interface work, and data tasks, each with clear conditions for when to use it. |
| 134 | **Token budget optimizer** | Measure how much model memory always-loaded instructions use, then compress the least valuable parts to fit a chosen budget. |
| 135 | **Instruction conflict linter** | Find contradictory, vague, duplicated, stale, or unverifiable instructions before they confuse the agent. |
| 136 | **Behavioral eval generation** | Turn important instruction rules into small test prompts and checks so you can measure whether agents actually follow them. |
| 137 | **Cross-harness compiler** | Write instructions once and export them in formats used by several coding assistants. |
| 138 | **Documentation freshness auditor** | Compare instructions with current scripts, file locations, and test commands so outdated guidance is flagged. |
| 139 | **Team persona presets** | Start from instruction presets for roles such as maintainer, reviewer, release helper, designer, or security reviewer. |
| 140 | **Instruction usage telemetry** | See how much always-loaded instructions may cost and which detailed guides agents actually open, so unused guidance can be pruned. |


#### 141–150 · Planning and reverse engineering

| # | Feature | What it does |
| ---: | --- | --- |
| 141 | **Native EGM brainstorm flow** | Guided questions turn a rough idea into a durable project brief before implementation begins. |
| 142 | **Elephant specification drafting** | Turn an approved project brief into a versioned implementation specification. |
| 143 | **Zero-context goldfish review** | A fresh review pass inspects the specification and its evidence without relying on assumptions from the drafting conversation. |
| 144 | **Review finding tracker** | Track each review finding with its importance, owner, status, and supporting evidence. |
| 145 | **Design decision matrix** | Record the options considered, the trade-offs, and why the chosen design won so future agents do not relitigate it. |
| 146 | **Spec-to-implementation handoff** | Turn an approved specification into an implementation brief and verification plan that can be checked. |
| 147 | **REA connector** | Guide careful reverse-engineering investigations through the local decompiler integration while preserving evidence records. |
| 148 | **Evidence receipt viewer** | Show where each reverse-engineering observation came from, how confident it is, and what it does not prove. |
| 149 | **Investigation planner** | Turn a question about how something works into a bounded plan for collecting evidence. |
| 150 | **Reimagine implementation pipeline** | Turn evidence-backed findings into a clean-room implementation brief and regression-test plan for your own project. |


#### 151–160 · Color and design

| # | Feature | What it does |
| ---: | --- | --- |
| 151 | **Browser eyedropper** | Pick a color from the screen in supporting Chromium browsers using the browser's eyedropper. |
| 152 | **Desktop pixel fallback** | When the browser eyedropper is unavailable, use a Windows cursor sampler and magnifier to copy colors beneath the mouse in other windows. |
| 153 | **Universal color conversion** | Convert colors between common formats and inspect brightness and readability information. |
| 154 | **Image palette extraction** | Extract reusable colors from screenshots, logos, and product art, then merge duplicates and order them usefully. |
| 155 | **WCAG contrast checker** | Check whether text and background color combinations are easy enough to read for normal and large text. |
| 156 | **Design-token export** | Export a palette as web design tokens in several common formats. |
| 157 | **Gradient and scale generator** | Create lighter and darker color scales and gradients from one starting color, with readability information attached. |
| 158 | **Persistent color history** | Keep a local history of picked colors so they can be copied again later. |
| 159 | **Theme simulation** | Preview light and dark theme variations and catch readability problems before editing site styling. |
| 160 | **Design-system drift detector** | Scan project styling for nearly duplicate colors and values that do not match the design system, then suggest consolidation. |


#### 161–170 · Project history and code intelligence

| # | Feature | What it does |
| ---: | --- | --- |
| 161 | **Semantic snapshot timeline** | Browse saved project checkpoints in a searchable timeline with labels and summaries of what changed. |
| 162 | **Natural-language change autopsy** | Ask plain questions such as when something broke, then search checkpoint changes and file differences for the answer. |
| 163 | **Test-guided snapshot bisect** | Replay a failing check against older checkpoints to narrow down which change introduced the problem. |
| 164 | **Provenance heatmap** | Use a color-coded view to see which files and lines changed recently or often, and where supporting evidence exists. |
| 165 | **Change risk radar** | Estimate which areas are risky by looking at change frequency, connections, missing tests, and maintenance warning signs. |
| 166 | **Interactive architecture graph** | See an interactive local map of how Python and JavaScript files depend on each other. |
| 167 | **Dead-code detector** | Cautiously flag Python functions and JavaScript exports that appear unused, with confidence and evidence. |
| 168 | **Dependency hygiene scan** | Inventory package dependencies and warn about uncertain versions or missing lockfile hygiene using local information first. |
| 169 | **Refactor impact mapper** | Before editing a function, class, or route, trace the files, tests, and screens that may be affected. |
| 170 | **Test-gap analyzer** | Find changed or frequently edited files that do not have nearby tests, then suggest useful test targets. |


#### 171–180 · Intent and collaboration

| # | Feature | What it does |
| ---: | --- | --- |
| 171 | **Prompt crystallizer** | Turn a vague request into a clear goal, acceptance checks, risks, and explicit boundaries before work begins. |
| 172 | **Assumption ledger** | Write down assumptions, rank how damaging they would be if wrong, and turn them into questions or tests. |
| 173 | **Personal taste memory** | Remember durable design and product preferences so future agents can apply them deliberately. |
| 174 | **Multi-model vote arena** | Ask several configured models the same bounded question and compare their answers and disagreements side by side. |
| 175 | **Plan-diff approval** | When a plan changes during work, show exactly what changed instead of replacing it with a fresh wall of text. |
| 176 | **Sketch-and-voice task capture** | Turn annotated screenshots, sketches, and voice notes into structured implementation tasks. |
| 177 | **Delegation workbench** | See parallel assignments, owners, scope, state, timestamps, and completion evidence on one durable board. |
| 178 | **Calibrated confidence badges** | Label answers as verified, inferred, or unknown so confidence is tied to evidence instead of tone. |
| 179 | **Autopilot boundary editor** | Choose what agents may do unattended, what needs approval, and what is forbidden, using plain language backed by enforceable limits. |
| 180 | **Offline prompt queue** | Save drafts and instructions while networks or models are unavailable, then run them when service returns. |


#### 181–190 · Harness improvement gym

| # | Feature | What it does |
| ---: | --- | --- |
| 181 | **Harness genome encoding** | Turn prompts, tool guidance, hooks, skills, and helper roles into one inspectable bundle of harness behavior. |
| 182 | **Semantic mutation operators** | Change that bundle in controlled ways, such as tightening, splitting, exemplifying, removing duplication, or adding verification. |
| 183 | **Benchmark gym** | Run representative workspace tasks in isolated trials and score them with fixed checklists. |
| 184 | **Multi-objective fitness** | Score harness behavior for success, cost, speed, memory use, evidence quality, and safety at the same time. |
| 185 | **Harness lineage tree** | Show every behavior change as a family tree with its parent, kind of change, test results, and promotion state. |
| 186 | **Fitness landscape view** | Use a local visual map to see which instruction changes helped or hurt across tasks and generations. |
| 187 | **One-click genome promotion** | Promote a winning behavior bundle into the active HarnessÂ² library while keeping the previous version for rollback. |
| 188 | **Regression guardrails** | Block promotion when reserved regression tests get worse, even if the average score improves. |
| 189 | **Cross-benchmark transfer evaluation** | Compare a behavior bundle across several kinds of benchmark tasks instead of trusting one narrow average. |
| 190 | **Scheduled evolution experiment templates** | Schedule recurring harness experiments with clear budgets, evidence requirements, and a free static-check default. |


#### 191–200 · Health and release operations

| # | Feature | What it does |
| ---: | --- | --- |
| 191 | **Model cost and usage meter** | Group token usage and request counts by model, chat, and feature; estimated dollar cost appears only when prices are configured. |
| 192 | **Context heatmap** | Show which parts of a prompt use the most model memory so you can prune before hitting limits. |
| 193 | **Searchable conversation bookmarks** | Save important decisions and artifacts as searchable local bookmarks inside long sessions. |
| 194 | **Project memory cards** | Show durable project facts as editable cards instead of hiding them in key-value memory. |
| 195 | **Automatic runbook generator** | Detect setup, test, build, and recovery commands and turn them into a current operations runbook. |
| 196 | **Resilience center** | Put provider outages, interrupted streams, stale queues, and recovery actions in one diagnostic view. |
| 197 | **Workspace health dashboard** | Show Git state, tests, large files, dependency hygiene, and backup freshness in one project health view. |
| 198 | **Release evidence packager** | Package release notes, runbooks, health evidence, proof capsules, and a publication checklist locally without publishing anything. |
| 199 | **Skill package generator** | Turn a repeatable workflow into a versioned McCode skill package with documentation and a test checklist. |
| 200 | **Complete feature map** | Open the complete in-product feature map and see which part of McCode handles each capability. |
