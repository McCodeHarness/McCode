/* McCode² native tool workspace. Tools operate on a snapshot. Only the user sends messages. */
(()=>{
'use strict';
const byline={"thread-1": "Spot places where instructions conflict with each other, then choose which requirement should win.", "thread-2": "Collect promises made during a chat, match them with proof, and track what is still owed.", "thread-3": "See which files, names, and later steps would change if one message were removed.", "thread-4": "Check whether the conversation is drifting away from the goal you chose and notice side topics early.", "thread-5": "Find unanswered questions, see how long they have been waiting, and prepare grouped follow-ups.", "budget-1": "Arrange the most important chat messages into an ordered handoff that fits within a size limit.", "budget-2": "Find repeated paragraphs in a chat and remove copies so the handoff is shorter without losing meaning.", "budget-3": "Compare artificial intelligence models by whether your planned input and expected answer fit their memory limits.", "budget-4": "Split pasted code or notes into overlapping sections that stay within the size limit you set.", "budget-5": "Condense a long chat while keeping requirements, decisions, file references, and the newest messages.", "delivery-1": "Map which tasks depend on others, find the longest chain, spot spare time, and catch loops.", "delivery-2": "Estimate a realistic range of finish dates from optimistic, expected, and pessimistic task timings.", "delivery-3": "Assign work for a short work cycle using each person's skills, availability, vacations, and workload conflicts.", "delivery-4": "Rank possible features by changing what matters most and seeing which trade-offs stay strongest.", "delivery-5": "Track risks, who owns them, how they will be reduced, and how much danger remains.", "contract-1": "Compare two documents that describe how services communicate, and list changes that could break existing users.", "contract-2": "Create ready-to-use code for calling a service, then inspect the operations it discovered.", "contract-3": "Work out the expected shape of data by studying several example messages.", "contract-4": "Check whether layered data follows the expected shape and see exactly where problems occur.", "contract-5": "Create valid and invalid sample data, then compare expected outcomes with what the checker reports.", "resonance-1": "Combine two separate work histories into one controlled handoff without losing important details.", "resonance-2": "Learn how two conversations use different names for the same things before translating instructions.", "resonance-3": "Move useful risk checks from one conversation into another conversation that missed them.", "resonance-4": "Match a new error with similar past failures and recover fixes that were tried nearby.", "resonance-5": "Find work requested in one conversation but completed in another, then draft a way to connect them.", "logs-1": "Open mixed logs, filter them by importance and time, and save only the lines you need.", "logs-2": "Group similar log messages and compare which patterns are new or more frequent than before.", "logs-3": "Check a chain of timed steps, see where time was spent, and find the slowest path.", "logs-4": "Group duplicate Python and JavaScript error traces so repeated reports are easier to review.", "logs-5": "Measure how much service failure is allowed, how fast it is being used, and when it may run out.", "testing-1": "Design a compact set of test combinations that still proves every chosen pair is covered.", "testing-2": "Plan paths through a system's possible screens or situations so important changes between them are exercised.", "testing-3": "Explore test results, inspect failures, spot unstable tests, and choose what to rerun.", "testing-4": "Explore which lines and decision paths were exercised by tests, then compare changes between runs.", "testing-5": "Hide values that change every run so snapshot comparisons show real differences instead of noise.", "design-1": "Test text and background color pairs for readability, then suggest nearby colors that are easier to read.", "design-2": "Check how design settings reference each other, find loops, compare themes, and export them for a webpage.", "design-3": "Try layout rules at different screen widths and see exactly where the page stops adapting correctly.", "design-4": "Create text sizes that smoothly adapt to screen width and preview how they round at each size.", "design-5": "Explain which style rule wins when several rules affect the same element on a webpage.", "missions-1": "Run connected tasks with automated helpers while limiting how many work at once and checking results.", "missions-2": "Watch automated helpers progress, pause new assignments, resume work, or cancel active steps.", "missions-3": "Review finished work, accept it, or send it back with feedback when it does not pass checks.", "missions-4": "Retry failed work with a different helper or clearer instructions without repeating finished steps.", "missions-5": "Reuse accepted results and rerun only one branch of a larger job as its own mission.", "routing-1": "Rank automated helpers for a task using skills, required tools, experience, workload, and exclusions.", "routing-2": "Choose a small specialist team that covers the work without booking anyone twice at the same time.", "routing-3": "See how assignments change if a helper, tool, or model becomes unavailable.", "routing-4": "Rebalance active work by adjusting durations, importance, capacity, and the order of waiting tasks.", "routing-5": "Create competing teams without revealing which is which, compare overlap, and combine their results.", "protocol-1": "Divide files among workers so each owns clear areas and only overlapping changes must wait.", "protocol-2": "Agree how pieces will connect, build them in parallel, and then join their outputs.", "protocol-3": "Reproduce a bug before diagnosing it, test competing explanations, and require proof it stays fixed.", "protocol-4": "Collect independent estimates privately, reconcile big differences, and require a human decision before work starts.", "protocol-5": "Use one shared glossary across languages, check translations both ways, and control release approval.", "training-1": "Run private test cases and grade completed evidence by skill area.", "training-2": "Compare two versions of assignment instructions without revealing which is which, using manual scores.", "training-3": "Turn evidence of demonstrated skills into a record and create practice tasks for missing areas.", "training-4": "Chain expert demonstrations, learner practice, and peer review into a training sequence.", "training-5": "Turn feedback on finished work into rules that guide future coached steps.", "recovery-1": "Group failed assignments by cause and retry selected failures with fixes aimed at each cause.", "recovery-2": "Compare stopped attempts with newer completions and rebuild only the work still missing.", "recovery-3": "Extract useful evidence and file paths, hide secrets, and prepare a compact handoff for a successor.", "recovery-4": "Track repeated outcomes over time and rerun old and new workers side by side when quality slips.", "recovery-5": "Check saved results for required fields and correct structure, then prepare a reviewed repair job.", "recorder-1": "Demonstrate a workflow in a throwaway browser while recording what was clicked and checked.", "recorder-2": "Reorder recorded actions, add checks, fix what page part each action points to, and share the recording as data.", "recorder-3": "Repeat a recorded journey on your own copy of the site or app using fresh values and inspect failures.", "recorder-4": "Replay the same journey at several screen widths to find where it stops working.", "recorder-5": "Hide private information across captured screens and create a flattened copy for sharing.", "playable-1": "Build an interactive screenshot tour with editable clickable areas and a file others can open.", "playable-2": "Turn recorded actions into a scored practice course where people aim and click.", "playable-3": "Combine different recorded paths into one choose-your-path web demonstration with each branch checked.", "playable-4": "Present screenshots as a timed sequence with highlights, captions, motion, and controls for jumping around.", "playable-5": "Crop annotated before-and-after details into a printable illustrated guide.", "proofcode-1": "Turn a demonstration into a repeatable check that runs in a web browser with clearly stated starting data.", "proofcode-2": "Generate combinations of extreme and unusual input values, then package repeatable checks for catching future breakage.", "proofcode-3": "Run the same journey against two versions and report meaningful differences at chosen checkpoints.", "proofcode-4": "Shrink a failing example step by step while keeping the failure intact.", "proofcode-5": "Create a keyboard-only browser check and report whether important controls can be reached.", "storymap-1": "Build a clickable map of screens and movements between them, including how often each path occurs.", "storymap-2": "Piece together missing user journeys from observed starting points, endings, and approved bridge segments.", "storymap-3": "Compare alternate demonstrations by cost and shared steps, then choose reusable segments.", "storymap-4": "Turn repeated interaction patterns into reusable building blocks for checking web pages automatically.", "storymap-5": "Find screen and action combinations that were never exercised, then export the shortest useful paths.", "scenepatch-1": "Draw evidence boxes over screenshots and export an annotated brief a builder can follow.", "scenepatch-2": "Turn selected screenshot regions into editable layers that adapt to screen size, then export a prototype.", "scenepatch-3": "Attach timing and movement rules to screen elements, preview them, and export formatting rules that respect reduced motion.", "scenepatch-4": "Compare element positions across screen widths, find layout conflicts, and generate concrete style fixes.", "scenepatch-5": "Compare matching regions across aligned images using chosen sensitivity, color-coded difference maps, grouped differences, and a report.", "fabric-1": "Condense recorded interactions into a small offline program with clear rules for uncertain choices.", "fabric-2": "Rebuild a multi-step form with editable rules and offline data submission.", "fabric-3": "Create a reusable piece of screen behavior that follows the stages seen in the interaction.", "fabric-4": "Turn a recorded journey into a branching, text-based program written in the Python language.", "fabric-5": "Create an offline chat prototype with structured answers, corrections, undo, and checkpoints.", "remix-1": "Turn a recording into numbered storyboard panels with dialogue supported by evidence.", "remix-2": "Build anonymous comparisons of design variants and remove duplicate participant votes.", "remix-3": "Create a navigation challenge that asks participants to find a deliberately different outcome.", "remix-4": "Write launch notes whose claims link directly to evidence moments in selected recordings.", "remix-5": "Sync narration, cues, captions, timing limits, and rehearsal controls for an offline presentation."}, features=[["capsules", "Chained evidence ledger", "Proof capsules tab, Run evidence ledger: enter a task and Start manual capsule; verify chained tool, model, file and verification events in Capsule inspector."], ["capsules", "Task-start reality manifest", "Proof capsules tab, Run evidence ledger: before work, enter a task and Start manual capsule; verify the starting workspace file/hash manifest in the inspector."], ["capsules", "Executable proof records", "Proof capsules tab, Capsule inspector: enter a check command and observed exit, then Record observed check; verify the stored command, exit, output tail and duration."], ["capsules", "Visual proof slots", "Proof capsules tab, Capsule inspector: choose an image and Attach screenshot evidence; verify it appears with the capsule and in the Visual proof report."], ["capsules", "Portable .mcapsule export", "Proof capsules tab, Capsule inspector: Finish capsule, then Export .mcapsule; verify the zip-compatible package and hash-binding sidecar manifest."], ["capsules", "Tamper-evident verification", "Proof capsules tab, Capsule inspector: choose a capsule and Verify hash chain; verify edited, reordered or missing ledger entries are detected."], ["capsules", "Replay script generation", "Proof capsules tab, Capsule inspector: Export .mcapsule; verify the package includes a local replay script and explicit review-before-run guidance."], ["capsules", "Capsule rollback plan", "Proof capsules tab, Capsule inspector: choose a capsule and Rollback dry run; verify the plan uses pre-edit captures and workspace history and restores nothing."], ["capsules", "Evidence trust score", "Proof capsules tab, Capsule inspector: open Proof report; verify the 0-100 trust score and chain, check, file, visual and replayability breakdown."], ["capsules", "Shareable proof report", "Proof capsules tab, Capsule inspector: open Proof report and Visual proof report; verify shareable Markdown/HTML with visuals, trust, files and timeline."], ["studio", "One-prompt promo pipeline", "Video and launch studio tab: enter a brief, choose Promo, Create project, then Render selected; verify the hook/problem/demo/proof/CTA storyboard and video package."], ["studio", "UGC advert generator", "Video and launch studio tab: choose UGC ad and 9:16, Create project, then Render selected; verify labeled fictional script, persona, phone-shot notes, captions and render."], ["studio", "Whiteboard explainer renderer", "Video and launch studio tab: choose Hand-drawn explainer, Create project, then Render selected; verify progressive strokes, moving hand cue and narration timing."], ["studio", "Local render queue", "Video and launch studio tab, Local render queue: choose aspects and Render selected; use Pause, Resume or Cancel, and verify progress, logs and retained outputs."], ["studio", "VoiceStudio narration", "Video and launch studio tab, Local render queue: enable VoiceStudio narration when available, Render selected, and verify local narration is muxed into the render."], ["studio", "Kinetic captions", "Video and launch studio tab: Render selected; verify scene-aware captions and an SRT file timed to the storyboard rather than a flat transcript."], ["studio", "Multi-aspect campaign renders", "Video and launch studio tab, Local render queue: select 9:16, 1:1 and 16:9, Render selected, and verify coordinated variants preserve pacing and composition."], ["studio", "Automatic brand-kit extraction", "Video and launch studio tab: Inspect mined brand kit; verify colors, typography hints, local fonts, product names, metadata and image assets from the project."], ["studio", "Product asset compositor", "Video and launch studio tab: create and render a project; verify screenshots, icons and product images become moving device/card mockups with callouts."], ["studio", "Publish-ready video package", "Video and launch studio tab: Render selected; verify MP4, poster, SRT, script, source manifest and platform-specific metadata files are included."], ["localization", "Polyglot hardcoded-string scanner", "Translation and localization tab: Scan workspace; verify user-facing strings are found in Python, JS/TS, JSX/TSX, HTML, C#, Java, Kotlin, Swift and Dart files."], ["localization", "Translatability classifier", "Translation and localization tab: Scan workspace; verify URLs, identifiers, paths, colors, keys and code-like strings are separated from likely user-facing text, with confidence reasons."], ["localization", "Context-aware key generation", "Translation and localization tab: Scan workspace; verify keys are stable, semantic and derived from file, nearby structure and source text."], ["localization", "Translation memory", "Translation and localization tab: Model translate \u00b7 API use; verify repeated strings use approved translations instead of being retranslated."], ["localization", "Glossary and placeholder locking", "Translation and localization tab: Model translate \u00b7 API use; verify brand terms and interpolation tokens remain protected through translation and validation."], ["localization", "Offline pseudo-localization", "Translation and localization tab: Pseudo-localize + catalogs; verify expansion, accents, RTL markers and placeholder preservation without spending model credits."], ["localization", "Store-listing localization", "Translation and localization tab: set Languages, then Store listings; verify per-language app-store and Play-store title, subtitle and description files."], ["localization", "RTL and layout risk report", "Translation and localization tab: RTL layout report; verify concatenation, hard-coded direction, fixed-width, icon-meaning and truncation risks are surfaced."], ["localization", "Locale drift detector", "Translation and localization tab: Drift report; verify later source edits appear as missing, stale or untranslated strings for each locale."], ["localization", "Backed-up extraction rewrite", "Translation and localization tab: Apply extraction rewrite; verify backups are made, simple strings become translation calls and unsafe skips are detailed."], ["agentos", "Visual AGENTS.md builder", "Agent instructions tab: Analyze workspace, then Preview system; verify a concise always-loaded AGENTS.md operating manual is produced."], ["agentos", "Progressive-disclosure router", "Agent instructions tab: Analyze workspace, then Preview system; verify the root file is a tiny routing table that opens scenario files only for matching work."], ["agentos", "Scenario subdocument generator", "Agent instructions tab: Preview system or Write .mccode/agent-docs; verify debugging, testing, release, security, UI and data playbooks with activation criteria."], ["agentos", "Token budget optimizer", "Agent instructions tab: Preview system; verify always-loaded instructions are measured, value-ranked and compressed within the configured budget."], ["agentos", "Instruction conflict linter", "Agent instructions tab: paste or preview markdown, then Lint markdown; verify contradictions, stale paths, vagueness, missing verification and duplicates."], ["agentos", "Behavioral eval generation", "Agent instructions tab: Generate behavioral evals; verify important rules become small test prompts and checks for measuring instruction quality."], ["agentos", "Cross-harness compiler", "Agent instructions tab: Compile cross-harness; verify one source produces AGENTS.md, CLAUDE.md, Cursor rules and Devin-compatible rule formats."], ["agentos", "Documentation freshness auditor", "Agent instructions tab: Freshness audit; verify rules are compared with package scripts, file moves and test commands, and obsolete guidance is flagged."], ["agentos", "Team persona presets", "Agent instructions tab: edit Personas, then Analyze workspace or Preview system; verify the chosen role presets are deliberately composed."], ["agentos", "Instruction usage telemetry", "Agent instructions tab: Usage telemetry; verify estimated always-loaded cost and which scenario documents were opened are shown for pruning."], ["egm", "Native EGM brainstorm flow", "Planning and reverse engineering tab, Engineering-grade management: enter an idea and Start brainstorm; verify a durable concept brief bounded to that idea."], ["egm", "Elephant specification drafting", "Planning and reverse engineering tab: after brainstorm, Draft spec; verify a full-context, versioned implementation specification is produced."], ["egm", "Zero-context goldfish review", "Planning and reverse engineering tab: Review spec \u00b7 optional API use; verify the fresh pass inspects the document and cited evidence without drafting-chat context."], ["egm", "Review finding tracker", "Planning and reverse engineering tab: Review spec; verify each finding has severity, owner, resolution state and a link back to evidence."], ["egm", "Design decision matrix", "Planning and reverse engineering tab: Draft spec; verify the design decision matrix records trade-offs, alternatives and why the chosen direction won."], ["egm", "Spec-to-implementation handoff", "Planning and reverse engineering tab: Implementation handoff; verify approved specifications become checkable implementation briefs and verification plans."], ["egm", "REA connector", "Planning and reverse engineering tab, REA: check Tool status, enter a question/target and Investigation plan + receipts; verify local Ghidra/apktool guidance and receipts."], ["egm", "Evidence receipt viewer", "Planning and reverse engineering tab, REA: write an observation and Attach receipt; verify it displays with confidence, source and limitations."], ["egm", "Investigation planner", "Planning and reverse engineering tab, REA: enter a question and optional target, then Investigation plan + receipts; verify a bounded binary/web/runtime evidence plan."], ["egm", "Reimagine implementation pipeline", "Planning and reverse engineering tab, REA: attach evidence, then Regenerate clean-room brief; verify an implementation brief and regression-test plan are produced."], ["color", "Browser eyedropper", "Color and design tab: Browser eyedropper; in a supporting Chromium browser, sample a pixel and verify the color appears in the input and details."], ["color", "Desktop pixel fallback", "Color and design tab: Pick under mouse in 3 seconds, hover any window, and verify the pixel color beneath the Windows cursor is copied."], ["color", "Universal color conversion", "Color and design tab: enter a color and Convert; verify hex, RGB, HSL, HSV, OKLCH and CSS text plus luminance/contrast metadata."], ["color", "Image palette extraction", "Color and design tab: choose a Palette image and Extract palette; verify dominant colors are merged and ordered by luminance."], ["color", "WCAG contrast checker", "Color and design tab: enter the contrast pair and WCAG contrast; verify the ratio plus AA/AAA results for normal and large text."], ["color", "Design-token export", "Color and design tab: extract a palette, then Export CSS tokens; verify CSS custom properties, Tailwind config, JSON tokens and scss variables."], ["color", "Gradient and scale generator", "Color and design tab: set a seed color and Scale + gradient; verify tints, shades and ramps with contrast metadata plus generated gradient endpoints."], ["color", "Persistent color history", "Color and design tab: History; verify picked colors are stored locally with source and timestamp, and can be copied again with one click."], ["color", "Theme simulation", "Color and design tab: Simulate theme; verify light/dark pairs are previewed and contrast regressions are reported before CSS edits."], ["color", "Design-system drift detector", "Color and design tab: Scan design drift; verify near-duplicate colors and off-token values in workspace CSS include consolidation suggestions."], ["time", "Semantic snapshot timeline", "Project history tab, Semantic time travel: Timeline; verify a searchable checkpoint timeline with labels, inferred kinds and changed-file summaries."], ["time", "Natural-language change autopsy", "Project history tab: enter an Autopsy question and Explain change; verify bounded results cite checkpoint transitions and file/content diffs."], ["time", "Test-guided snapshot bisect", "Project history tab: enter a failing Bisect command and Bisect checkpoints; verify restorable checkpoints are replayed to narrow the introducing change."], ["time", "Provenance heatmap", "Project history tab: Provenance heatmap; verify colors show recency, churn/authorship and checkpoint/capsule evidence without overstating authorship."], ["time", "Change risk radar", "Project history tab: Risk radar; verify churn, centrality, missing tests and maintainability combine into a heuristic risk score."], ["time", "Interactive architecture graph", "Project history tab: Architecture graph; verify Python and JavaScript import edges appear in a local interactive mermaid/graph view."], ["time", "Dead-code detector", "Project history tab, Code intelligence: Dead code; verify flags for unused Python functions and JavaScript exports include confidence and evidence."], ["time", "Dependency hygiene scan", "Project history tab, Code intelligence: Dependencies; verify offline manifest/lockfile hygiene and floating-version warnings, with no network vulnerability claims."], ["time", "Refactor impact mapper", "Project history tab, Code intelligence: enter a Refactor symbol and Blast radius; verify importers, tests and UI references are traced."], ["time", "Test-gap analyzer", "Project history tab, Code intelligence: Test gaps; verify changed or high-churn files lacking nearby tests include suggested test targets."], ["cognition", "Prompt crystallizer", "Intent and collaboration tab, Intent crystallizer + assumptions: enter a prompt and Crystallize intent; verify objective, acceptance checks, risks and non-goals."], ["cognition", "Assumption ledger", "Intent and collaboration tab: enter a New assumption, Add assumption and Refresh ledger; verify blast-radius ranking and conversion into questions or tests."], ["cognition", "Personal taste memory", "Intent and collaboration tab: enter a Taste principle and Learn taste; verify local memory lets agents deliberately apply accepted or rejected choices."], ["cognition", "Multi-model vote arena", "Intent and collaboration tab: enter the Prompt and Arena profiles, then Run model arena \u00b7 API use; verify answers, disagreements and evidence stay visible."], ["cognition", "Plan-diff approval", "Intent and collaboration tab: edit Plan before/after, Record plan diff, then Approve or Reject; verify the exact plan changes are shown."], ["cognition", "Sketch-and-voice task capture", "Intent and collaboration tab: choose a sketch and Capture sketch task, or transcribe a voice note then Capture transcript task; verify a structured implementation task."], ["cognition", "Delegation workbench", "Intent and collaboration tab: Delegation board; verify parallel assignments show owner, task scope, state, timestamps and completion evidence."], ["cognition", "Calibrated confidence badges", "Intent and collaboration tab: inspect output after Crystallize intent; verify verified facts, inference and unknowns carry evidence-linked confidence labels."], ["cognition", "Autopilot boundary editor", "Intent and collaboration tab: Load and edit Autopilot boundaries JSON, then Save enforceable boundaries; verify unattended, approval-required and forbidden scopes."], ["cognition", "Offline prompt queue", "Intent and collaboration tab: enter Offline prompt and Queue offline; use Refresh queue or Activate due prompts, and verify prompts persist until providers recover."], ["evolution", "Harness genome encoding", "Harness improvement gym tab: Create base genome; verify prompts, tool guidance, hooks, skills and subagent roles are encoded as an inspectable genome."], ["evolution", "Semantic mutation operators", "Harness improvement gym tab: choose a component/operator and Mutate current; verify semantic changes such as tighten, split, exemplify, dedupe or add-verification."], ["evolution", "Benchmark gym", "Harness improvement gym tab: Run real trials \u00b7 API use; verify representative tasks execute in isolated temporary workspaces with deterministic scoring rubrics."], ["evolution", "Multi-objective fitness", "Harness improvement gym tab: Static evaluate \u00b7 free or Run real trials \u00b7 API use; verify success, cost, latency, context, verification quality and safety scores."], ["evolution", "Harness lineage tree", "Harness improvement gym tab, Lineage and promotion: Lineage; verify every mutation shows parents, operator, evaluation and promotion status in a tree."], ["evolution", "Fitness landscape view", "Harness improvement gym tab, Lineage and promotion: Fitness landscape; verify a visual map shows helpful and harmful instruction changes across tasks and generations."], ["evolution", "One-click genome promotion", "Harness improvement gym tab, Lineage and promotion: Promote current genome; verify the winner enters the active Harness\u00b2 library and rollback remains available."], ["evolution", "Regression guardrails", "Harness improvement gym tab: Regression check; verify promotion is blocked when held-out regressions exceed the configured margin despite average fitness gains."], ["evolution", "Cross-benchmark transfer evaluation", "Harness improvement gym tab: Transfer report; verify the genome is compared across benchmark domains rather than recommended from one overfit average."], ["evolution", "Scheduled evolution experiment templates", "Harness improvement gym tab: Schedule experiment; verify the recurring template includes mutation budgets, lineage/landscape evidence instructions and a static no-credit default."], ["release", "Model cost and usage meter", "Health and release operations tab, Observability and recovery: Usage meter; verify tokens and requests are grouped by model, chat and feature, with dollars only for priced profiles."], ["release", "Context heatmap", "Health and release operations tab: optionally enter a chat id and Context heatmap; verify the largest prompt contributors are visualized for pruning."], ["release", "Searchable conversation bookmarks", "Health and release operations tab: enter Bookmark text, then Add bookmark or Search bookmarks; verify decisions and artifacts remain searchable locally."], ["release", "Project memory cards", "Health and release operations tab: Memory cards or add a durable fact with Add card; verify project facts appear as editable cards rather than hidden key/value memory."], ["release", "Automatic runbook generator", "Health and release operations tab: Generate runbook; verify detected setup, test, build and recovery commands form a current operational runbook."], ["release", "Resilience center", "Health and release operations tab: Resilience center; verify provider outages, interrupted streams, stale queues and recovery actions appear together."], ["release", "Workspace health dashboard", "Health and release operations tab: Workspace health; verify git state, tests, large files, dependency hygiene and backup freshness appear in one visual health view."], ["release", "Release evidence packager", "Health and release operations tab: Package release; verify notes, runbooks, health, proof capsules and checklist are packaged locally and nothing is published."], ["release", "Skill package generator", "Health and release operations tab: enter Skill name and Workflow, then Generate reusable skill; verify a versioned package with test checklist and documentation."], ["release", "Complete feature map", "Feature map tab: Load feature map; verify the tools appear with plain descriptions and implementation areas."]];
const suites=new Map(), tools=new Map(), chatScoped=new Set('thread resonance fossil orbit jury garden echo'.split(' '));
const domainInfo={
 chat:{title:'Work with this chat',description:'Understand long conversations, preserve decisions, and stay inside the model’s memory.'},
 plan:{title:'Plan and build',description:'Shape the next piece of work, inspect code, design screens, and write clear instructions.'},
 proof:{title:'Check and prove',description:'Test changes, inspect evidence, and understand what changed.'},
 create:{title:'Create and show',description:'Make videos, demos, translations, colors, and reusable prototypes.'},
 automate:{title:'Automate with bots',description:'Coordinate helpers, missions, recovery, and review.'},
 release:{title:'Improve and release',description:'Measure health, improve the harness, and package work safely.'}
};
const suiteDomains={
 thread:'chat',budget:'chat',resonance:'chat',
 delivery:'plan',contract:'plan',design:'plan',
 logs:'proof',testing:'proof',proofcode:'proof',
 recorder:'create',playable:'create',storymap:'create',scenepatch:'create',fabric:'create',remix:'create',
 missions:'automate',routing:'automate',protocol:'automate',training:'automate',recovery:'automate'
};
const surfaceAliases={agent_docs:'agentos',rea:'egm',insights:'time',collaboration:'cognition',core:'release'};
const innovationSurfaces={
 capsules:{tab:'capsules',title:'Proof capsules',domain:'proof',description:'Capture, verify, export, and replay evidence that work happened.'},
 studio:{tab:'studio',title:'Video and launch studio',domain:'create',description:'Plan, narrate, render, and package product videos and launch assets locally.'},
 localization:{tab:'localization',title:'Translation and localization',domain:'create',description:'Find user-facing text, translate it safely, and check layout risks.'},
 agentos:{tab:'agentos',title:'Agent instructions',domain:'plan',description:'Write concise project instructions, scenario guides, evaluations, and handoffs.'},
 egm:{tab:'egm',title:'Planning and reverse engineering',domain:'plan',description:'Move from an idea to a reviewed specification or investigate how another program behaves.'},
 color:{tab:'color',title:'Color and design tokens',domain:'create',description:'Pick colors, check readability, extract palettes, and export design tokens.'},
 time:{tab:'time',title:'Project history and code intelligence',domain:'proof',description:'Understand how a project changed, where risk lives, and what a refactor may affect.'},
 cognition:{tab:'cognition',title:'Intent and collaboration',domain:'chat',description:'Clarify requests, record assumptions, compare answers, and control how much autonomy the agent has.'},
 evolution:{tab:'evolution',title:'Harness improvement gym',domain:'release',description:'Test harness behavior changes before promoting them.'},
 release:{tab:'release',title:'Health and release operations',domain:'release',description:'Inspect usage, project health, recovery state, runbooks, bookmarks, and release evidence.'}
};
const innovationTargets={
 1:'capsuleStart',2:'capsuleStart',3:'capsuleCheckBtn',4:'capsuleVisualBtn',5:'capsuleExport',6:'capsuleVerify',7:'capsuleExport',8:'capsuleRollback',9:'capsuleReport',10:'capsuleVisualReport',
 11:'studioCreate',12:'studioCreate',13:'studioCreate',14:'studioRender',15:'studioRender',16:'studioRender',17:'studioRender',18:'studioBrandKit',19:'studioVisualize',20:'studioRender',
 21:'locScan',22:'locScan',23:'locScan',24:'locTranslate',25:'locTranslate',26:'locTranslate',27:'locStore',28:'locRtl',29:'locDrift',30:'locApply',
 31:'agentAnalyze',32:'agentPreview',33:'agentPreview',34:'agentPreview',35:'agentLint',36:'agentEvals',37:'agentCompile',38:'agentAudit',39:'agentAnalyze',40:'agentTelemetry',
 41:'egmBrainstorm',42:'egmDraft',43:'egmReview',44:'egmReview',45:'egmDraft',46:'egmHandoff',47:'reaStatus',48:'reaRefresh',49:'reaPlan',50:'reaBrief',
 51:'eyeDropper',52:'cursorDropper',53:'colorConvert',54:'paletteExtract',55:'contrastBtn',56:'colorTokens',57:'colorScale',58:'colorHistoryBtn',59:'themeSimulate',60:'colorDrift',
 61:'timeTimeline',62:'timeAutopsy',63:'timeBisect',64:'timeHeatmap',65:'timeRisk',66:'timeGraph',67:'deadCode',68:'depsScan',69:'impactBtn',70:'testGaps',
 71:'crystalBtn',72:'assumptionAdd',73:'tasteAdd',74:'arenaBtn',75:'planDiffBtn',76:'sketchCapture',77:'delegationBtn',78:'crystalBtn',79:'boundariesLoad',80:'offlineAdd',
 81:'evoBase',82:'evoMutate',83:'evoTrials',84:'evoStatic',85:'evoLineage',86:'evoLandscape',87:'evoPromote',88:'evoPromoCheck',89:'evoTransfer',90:'evoSchedule',
 91:'usageBtn',92:'contextBtn',93:'bookmarkSearch',94:'memoryCardsBtn',95:'runbookBtn',96:'resilienceBtn',97:'healthBtn',98:'packageBtn',99:'skillGenerate',100:'registryRefresh'
};
const innovationTabOverrides={100:'registry'};
const host=document.createElement('section');
host.id='toolWorkspace';host.hidden=true;
const mainColumn=document.querySelector('main'),mainFooter=mainColumn?.querySelector(':scope > footer');
if(mainColumn)mainColumn.insertBefore(host,mainFooter||null);else document.body.append(host);
const shadow=host.attachShadow({mode:'open'});
const make=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e};
const button=(title,fn,cls)=>{const b=make('button',title,cls);b.type='button';b.onclick=fn;return b};
const css=make('link');css.rel='stylesheet';css.href=(window.MCCODE_PHONE_PREFIX||'')+'/static/lab/lab.css';
const dlg=make('dialog');dlg.setAttribute('aria-label','McCode tools');
shadow.append(css,dlg);
dlg.setAttribute('aria-modal','true');
dlg.addEventListener('keydown',e=>{
 if(e.key==='Escape'){e.preventDefault();if(shelf.hidden)dlg.close();else hideShelf()}
 if(e.key==='Tab'){
 const list=[...dlg.querySelectorAll('button,input,select,textarea,summary,a[href],[tabindex="0"]')].filter(el=>!el.closest('[inert]')&&!el.disabled&&el.getClientRects().length);
 if(e.shiftKey&&shadow.activeElement===list[0]){e.preventDefault();list.at(-1)?.focus()}
 else if(!e.shiftKey&&shadow.activeElement===list.at(-1)){e.preventDefault();list[0]?.focus()}
 }
 e.stopPropagation();
});
const top=make('header'), home=button('✦  Tools',()=>{category='home';show()}, 'brand'), search=make('input'), count=make('small'), close=button('Back to chat  ×',()=>dlg.close());
search.type='search';search.placeholder='Find a tool…';search.setAttribute('aria-label','Search tools');
function openStudio(name){
 const panel=make('dialog'),frame=make('iframe');
 panel.style.cssText='padding:0;border:none;background:#15121b;width:97vw;height:95vh;max-width:100vw;max-height:100vh';
 frame.style.cssText='border:none;width:100%;height:100%;display:block';
 frame.title=name==='cinema'?'Director':name==='gpu'?'GPU kit':'Presenter';
 frame.src=(window.MCCODE_PHONE_PREFIX||'')+'/static/lab/'+name+'.html';
 const back=e=>{if(e.origin===location.origin && e.source===frame.contentWindow && e.data==='mc-close-director')panel.close()};
 window.addEventListener('message',back);
 const prior=shadow.activeElement;panel.onclose=()=>{window.removeEventListener('message',back);panel.remove();host.hidden=!dlg.open;prior?.focus()};
 panel.append(frame);document.body.append(panel);panel.showModal();host.hidden=true;frame.focus();
}
top.append(home,search,count,button('Director',()=>openStudio('cinema')),button('Presenter',()=>openStudio('presenter')),button('GPU kit',()=>openStudio('gpu')),close);
const main=make('main'),nav=make('nav'),body=make('article'),notice=make('footer');
notice.setAttribute('role','status');
main.append(nav,body);dlg.append(top,main,notice);
let active='',category='home',generation=0,noticeTimer;
function note(msg){clearTimeout(noticeTimer);notice.textContent=msg;noticeTimer=setTimeout(()=>notice.textContent='Local workspace  ·  Drafts are never sent automatically',6000)}
function read(key,fallback){try{return JSON.parse(localStorage.getItem('mclab:'+key)??'null')??fallback}catch{return fallback}}
function save(key,value){try{localStorage.setItem('mclab:'+key,JSON.stringify(value));return true}catch{note('Storage full or unavailable. Export a copy before closing.');return false}}
const pins=new Set(read('pins',[])),recent=read('recent',[]);
function pin(id){const b=button('',e=>{e.stopPropagation();if(pins.has(id))pins.delete(id);else pins.add(id);save('pins',[...pins]);update();if(!active)catalog()},'star');
function update(){b.textContent=pins.has(id)?'★':'☆';b.setAttribute('aria-label','Pin '+tools.get(id).title);b.setAttribute('aria-pressed',pins.has(id))}update();return b}
function domainOf(suite){return suite?.domain||suiteDomains[suite?.id]||'plan'}
function navAction(id,title){
 const chosen=id===(active?tools.get(active)?.suite.id:category)||id===category;
 return button(title,()=>{category=id;show()},chosen?'chosen':'')
}
function navigation(){
 nav.replaceChildren();
 for(const [id,title] of [['home','Home'],['pins','★  Pinned'],['recent','Recent'],['all','All tools']])nav.append(navAction(id,title));
 for(const [domain,info] of Object.entries(domainInfo)){
  const rows=[...suites.values()].filter(suite=>domainOf(suite)===domain).sort((a,b)=>a.title.localeCompare(b.title));
  if(!rows.length)continue;
  const heading=make('div',info.title,'domain-label');heading.title=info.description;nav.append(heading);
  for(const suite of rows)nav.append(navAction(suite.id,suite.title));
 }
}
function tile(parent,small,title,description,fn,pinId=''){
 const box=make('div',null,'tile'),b=button('',fn);
 b.append(make('small',small),make('strong',title),make('span',description));
 box.append(b);if(pinId)box.append(pin(pinId));parent.append(box);
}
function renderHome(){
 count.textContent='';
 const intro=make('p','Start with a job, or search every tool by what you want to do. Nothing sends your draft automatically.','muted');
 const starters=make('section',null,'tiles');
 const startRows=[
  ['Prove a change','innovation-1'],['Clean up this chat','budget-5'],['Make a launch video','innovation-11'],
  ['Translate an app','innovation-21'],['Pick and check colors','innovation-51'],['Understand project history','innovation-61'],
  ['Run a bot mission','missions-1'],['Improve agent instructions','innovation-31']
 ];
 for(const [label,id] of startRows){
  const tool=tools.get(id);if(!tool)continue;
  tile(starters,label,tool.title,tool.description,()=>show(id),id);
 }
 const browse=make('section',null,'tiles domain-tiles');
 for(const [id,info] of Object.entries(domainInfo)){
  const amount=[...tools.values()].filter(tool=>domainOf(tool.suite)===id).length;
  if(!amount)continue;
  tile(browse,amount+(amount===1?' tool':' tools'),info.title,info.description,()=>{category='domain:'+id;show()});
 }
 body.replaceChildren(make('h2','What would you like to do?'),intro,make('h3','Start with a job'),starters,make('h3','Browse by kind of work'),browse);
 body.scrollTop=0;
}
function catalog(){
 const query=search.value.toLowerCase().trim(),q=query.split(/\s+/).filter(Boolean);
 if(category==='home'&&!q.length){renderHome();return}
 let items=[...tools.values()].filter(t=>q.every(k=>(t.title+' '+t.description+' '+t.suite.title+' '+domainInfo[domainOf(t.suite)]?.title).toLowerCase().includes(k)));
 if(category==='pins')items=items.filter(t=>pins.has(t.id));
 else if(category==='recent')items=items.filter(t=>recent.includes(t.id));
 else if(category==='all'||category==='home'){}
 else if(category.startsWith('domain:'))items=items.filter(t=>domainOf(t.suite)===category.slice(7));
 else items=items.filter(t=>category===t.suite.id);
 items.sort((a,b)=>category==='recent'?recent.indexOf(a.id)-recent.indexOf(b.id):Number(pins.has(b.id))-Number(pins.has(a.id))||a.title.localeCompare(b.title));
 count.textContent=items.length+(items.length===1?' result':' results');
 const cards=make('section',null,'tiles');
 const domain=category.startsWith('domain:')?domainInfo[category.slice(7)]:null;
 const title=domain?.title||suites.get(category)?.title||({pins:'Pinned tools',recent:'Recently used',all:'All tools'}[category]||(q.length?'Search results':'What would you like to do?'));
 const detail=domain?.description||(q.length?'Results across every part of McCode.':'');
 const heading=make('h2',title);
 body.replaceChildren(heading);
 if(detail)body.append(make('p',detail,'muted'));
 body.append(cards);
 for(const t of items)tile(cards,t.suite.title,t.title,t.description,()=>show(t.id),t.id);
 if(!cards.childElementCount)cards.append(make('p','No tools here yet. Try Home, All tools, or change the search.'));
 body.scrollTop=0;
}
function normalize(c){
 return {id:c.id,title:c.title||'',events:c.events||[],messages:(c.messages||[]).map(m=>({role:m.role,text:Array.isArray(m.content)?m.content.filter(x=>x?.type==='text').map(x=>x.text).join('\n'):String(m.content??'')}))};
}
async function readChat(id){return normalize(await api('/chats/'+encodeURIComponent(id)))}
function files(){
 return new Promise(resolve=>{
 const picker=make('input');picker.type='file';picker.multiple=true;
 picker.oncancel=()=>resolve([]);
 picker.onchange=async()=>{
 const selected=Array.from(picker.files);
 if(selected.length>250||selected.reduce((n,f)=>n+f.size,0)>8000000){note('Select up to 250 text files totaling at most 8 MB.');return resolve([])}
 try{resolve(await Promise.all(selected.map(async f=>({path:f.webkitRelativePath||f.name,content:await f.text()}))))}
 catch{note('File could not be read');resolve([])}};
 picker.click()})
}
// Compose a set of project-relative files across folders. Keep paths in memory only.
const selection=new Map();
let project='',browserVersion=0;
const shelf=make('section',null,'shelf'),source=button('Project files',openShelf);
top.insertBefore(source,close);dlg.append(shelf);shelf.hidden=true;
function syncShelf(){
 if(project!==cfg?.workspace){selection.clear();project=cfg?.workspace||''}
 source.textContent=selection.size?'Files · '+selection.size:'Project files';
}
function hideShelf(){browserVersion++;shelf.hidden=true;main.inert=false;top.inert=false;source.focus()}
async function openShelf(){
 syncShelf();
 const path=project;
 const controls=make('div',null,'row'),dir=make('strong'),listing=make('div',null,'stack'),chosen=make('div',null,'stack');
 const filter=make('input');filter.type='search';filter.placeholder='Filter folder';
 const rewind=button('↑ Parent',()=>browse(parent));
 let parent='',entries=[];
 controls.append(rewind,filter,button('Clear',()=>{selection.clear();refresh()}),button('Done',hideShelf,'primary'));
 const column=make('div',null,'filelist');column.append(listing,chosen);
 shelf.replaceChildren(make('h2','Project files'),make('p','Choose text files across folders. File tools will use this selection when you ask them to load files. Clear it to use the system picker. Paths are forgotten when the Tools workspace closes.','muted'),controls,dir,column);
 shelf.hidden=false;main.inert=true;top.inert=true;filter.focus();
 function refresh(){
  syncShelf();listing.replaceChildren();chosen.replaceChildren(make('strong',selection.size+' of 250 selected'));
  for(const [key] of selection)chosen.append(button('×  '+key,()=>{selection.delete(key);refresh()}));
  for(const e of entries){
   if(!e.name.toLowerCase().includes(filter.value.toLowerCase()))continue;
   if(e.directory){listing.append(button('▸  '+e.name,()=>browse(e.path)));continue}
   const key=e.path.slice(path.replace(/[\\/]+$/,'').length+1).replaceAll('\\','/');
   const label=make('label'),box=make('input');box.type='checkbox';box.checked=selection.has(key);
   box.onchange=()=>{if(box.checked&&selection.size<250)selection.set(key,e.path);else selection.delete(key);refresh()};
   label.append(box,make('span',e.name));listing.append(label);
  }
 }
 async function browse(folder){
  const version=++browserVersion;
  try{
   const data=await api('/files?path='+encodeURIComponent(folder));
   if(version!==browserVersion)return;
   if(!data.path||!path||!(data.path+'\\').toLowerCase().startsWith(path.replace(/[\\/]+$/,'').toLowerCase()+'\\'))throw Error('Select a workspace folder first.');
   dir.textContent=data.path;parent=data.parent;rewind.disabled=data.path.replace(/[\\/]+$/,'')===path.replace(/[\\/]+$/,'');
   entries=data.entries||[];filter.value='';refresh();
  }catch(e){if(version===browserVersion)dir.textContent=e.message}
 }
 filter.oninput=refresh;browse(path);
}
async function selectedFiles(){
 syncShelf();
 if(!selection.size)return files();
 const batch=[...selection],items=[];
 let size=0;
 try{
  for(const [path,full] of batch){
   if(!dlg.open)return [];
   const {content}=await api('/file?path='+encodeURIComponent(full));
   size+=new TextEncoder().encode(content).length;
   if(size>8000000)throw Error('Choose at most 8 MB of text.');
   items.push({path,content});
  }
  return items
 }catch(e){note('Could not load selection. '+e.message);return []}
}

let takes=[],sceneProject='',cleanups=[];
function cleanup(){for(const fn of cleanups.splice(0))try{fn()}catch{}}
async function show(id=''){
 cleanup();
 const token=++generation;
 active=id;navigation();search.value='';
 if(!id){catalog();return}
 const t=tools.get(id),root=make('section',null,'tool'),line=make('div',null,'row');
 line.append(button('‹  Back',()=>show()),make('small',t.suite.title),pin(id),button('Refresh snapshot',()=>show(id)));
 body.replaceChildren(line,make('h2',t.title),make('p',t.description,'muted'),root);body.scrollTop=0;
 count.textContent='';
 recent.splice(0,recent.length,...[id,...recent.filter(x=>x!==id)].slice(0,12));save('recent',recent);
 const alive=()=>token===generation&&dlg.open;
 const workspace=cfg?.workspace||'',base=JSON.stringify([workspace,id,chatScoped.has(t.suite.id)?chatId:null])+':',cid=chatId;
 const prompt=document.querySelector('#prompt'),draft=prompt.value;
 const models=(cfg?.profiles||[]).map(p=>({id:p.id,name:p.name||p.model,model:p.model,selected:p.id===document.querySelector('#profile')?.value,context:ctxCapacity(p)||0,max_tokens:Number(p.max_tokens)||0}));
 let chat=normalize({});
 root.textContent='Reading conversation…';
 if(cid)try{chat=await readChat(cid)}catch{if(alive())note('Chat unavailable. Paste text to work offline.')}
 if(!alive())return;
 root.replaceChildren();if(!shadow.activeElement||shadow.activeElement===search)line.firstChild.focus();
  let roster={bots:[],assignments:[]};
 if(['missions','protocol','training','routing','recovery'].includes(t.suite.id)){
  try{const value=await api('/bot-roster');roster={...roster,...value,assignments:(value.assignments||[]).map(a=>({...a,status:['queued','running'].includes(a.status)?'active':a.status}))}}
  catch{note('Could not read the bot roster.')}
  if(!alive())return
 }
 const scene=['recorder','proofcode','storymap','scenepatch','fabric','remix','playable'].includes(t.suite.id);
 if(sceneProject!==workspace){sceneProject=workspace;takes=[]}
 const useTake=raw=>{
  if(!alive())return;
  const take=suites.get('recorder').engine.protect(structuredClone(raw));take.id=take.id||crypto.randomUUID();
  takes=[take,...takes.filter(v=>v.id!==take.id)].slice(0,12);
  updateTakes()
 };
 const picker=make('select');picker.setAttribute('aria-label','Active recording');
 function updateTakes(){
  picker.replaceChildren(...(takes.length?takes.map(v=>new Option(v.title+' · '+v.steps.length+' steps',v.id)):[new Option('No recording selected','')]))
 }
 if(scene){
  updateTakes();
  picker.onchange=()=>{const selected=takes.find(v=>v.id===picker.value);if(selected){useTake(selected);show(id)}};
  line.append(picker,button('Record',()=>show('recorder-1')),button('Edit / export',()=>show('recorder-2')),button('Forget selected',()=>{takes.shift();show(id)}));
 }
 const ctx={take:structuredClone(takes[0]||null),takes:structuredClone(takes),useTake,preview:data=>api('/show-me',data),cleanup:fn=>cleanups.push(fn),roster,fleet:plan=>{if(alive())suites.get('missions').engine.prepare(plan)},
 missions:async data=>{if(!alive()||workspace!==cfg?.workspace)throw Error('Workspace changed. Refresh the snapshot.');
 return typeof data==='string'?api('/missions/'+encodeURIComponent(data)):api('/missions',data)},
 workspace,draft,models,chat,alive,files:selectedFiles,readChat,note,
 chats:async()=>(await api('/chats')).map(({id,title})=>({id,title})),
 git:async()=>{if(workspace!==cfg?.workspace)throw Error('Workspace changed. Refresh the snapshot.');
 const r=(await api('/git')).diff;if(r.exit_code!==0)throw Error('Cannot read Git changes. Paste a patch instead.');
 if(r.output.length>=60000)throw Error('Diff may be truncated. Paste a smaller patch.');return r.output},
 load:(key,fallback)=>read(base+key,fallback),save:(key,value)=>save(base+key,value),
 put:text=>{if(!alive()||!text)return;if(chatId!==cid||workspace!==cfg?.workspace)return note('Conversation or project changed. Copy the result instead.');
 prompt.value+=(prompt.value?'\n\n':'')+text;prompt.dispatchEvent(new Event('input',{bubbles:true}));dlg.close();prompt.focus()},
 copy:async text=>{try{await navigator.clipboard.writeText(String(text));note('Copied')}catch{note('Clipboard unavailable. Select the result to copy manually.')}},
 download:(name,text)=>{const a=make('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));a.download=String(name).replace(/[^\w. -]/g,'_');a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)}
 };
 const surface=make('div',null,'stack');root.append(surface);try{await t.mount(surface,ctx)}catch(err){if(alive())root.textContent='Unable to open tool. '+err.message;console.error(err)}
}
search.oninput=()=>{if(active){cleanup();active='';generation++;category='home';navigation()}catalog()};
search.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();body.querySelector('.tile button')?.click()}};
let restoreFocus=null;
function setHostOpen(on){host.hidden=!on;document.body.classList.toggle('tool-workspace-open',!!on)}
dlg.onclose=()=>{cleanup();selection.clear();hideShelf();setHostOpen(false);const focus=restoreFocus;restoreFocus=null;if(focus?.isConnected)focus.focus();else document.querySelector('#mcWorkbench')?.focus();generation++;body.replaceChildren()};
function open(id=''){if(!dlg.open){syncShelf();restoreFocus=document.activeElement;setHostOpen(true);dlg.show()}else setHostOpen(true);category='home';note('Local workspace  ·  Drafts are never sent automatically');const wanted=tools.has(id)?id:'';show(wanted);if(id&&!wanted&&id.startsWith('innovation-'))innovationsReady.finally(()=>{if(dlg.open&&tools.has(id))show(id)});if(!id)search.focus()}
// Surface tools where the corresponding work already happens.
function openTarget(target){
 if(!target)return;
 if(target.surface){openSurface(target.surface);return}
 if(target.tool){open(target.tool);return}
 const suite=typeof target==='string'?target:target.suite;
 open();category=suite;show();
}
function shortcut(dialog,targets){
 const header=dialog?.querySelector('.dialog-header');
 if(!header)return;
 header.querySelectorAll('[data-lab-link]').forEach(node=>node.remove());
 for(const target of targets||[]){
  if(!target||!target.label)continue;
  if(target.suite&&!suites.has(target.suite)&&!target.surface&&!target.tool)continue;
  const b=button(target.label,()=>{dialog.close();openTarget(target)});
  b.dataset.labLink=target.label;
  b.title='Open the related tool without leaving the current project';
  header.lastElementChild.before(b);
 }
}
const existing=document.querySelector('#workbench'),contextDialog=document.querySelector('#contextInspector');
const links={
 'Git changes':[
  {surface:'time',label:'Understand history'},
  {suite:'proofcode',label:'Create checks'}
 ],
 'Files & editor':[
  {surface:'time',label:'Understand code'},
  {surface:'agentos',label:'Improve instructions'}
 ],
 'Workspace history':[
  {surface:'time',label:'Analyze history'},
  {surface:'capsules',label:'Capture proof'}
 ],
 'Version history':[
  {surface:'time',label:'Analyze history'},
  {surface:'capsules',label:'Capture proof'}
 ],
 'Review code save':[
  {suite:'proofcode',label:'Create checks'},
  {surface:'capsules',label:'Capture proof'}
 ],
 'Agent activity':[
  {suite:'logs',label:'Inspect logs'},
  {suite:'thread',label:'Review chat'}
 ],
 'Chats':[
  {suite:'resonance',label:'Connect chats'},
  {surface:'cognition',label:'Clarify intent'}
 ],
 'Bots':[
  {suite:'missions',label:'Plan missions'},
  {suite:'training',label:'Coach bots'},
  {suite:'recovery',label:'Recover work'}
 ],
 'Bot computer':[
  {suite:'missions',label:'Plan missions'},
  {suite:'training',label:'Coach bots'}
 ],
 'Project folder':[
  {surface:'release',label:'Check project health'},
  {surface:'time',label:'Understand history'}
 ],
 'Schedules & cron':[
  {suite:'routing',label:'Plan bot work'},
  {surface:'release',label:'Check usage'}
 ]
};
if(existing)new MutationObserver(()=>{
 shortcut(existing,links[document.querySelector('#workbenchTitle')?.textContent]);
}).observe(document.querySelector('#workbenchTitle'),{childList:true,characterData:true,subtree:true});
if(contextDialog)new MutationObserver(()=>{
 if(contextDialog.open)shortcut(contextDialog,[{suite:'budget',label:'Plan context'},{surface:'release',label:'Context heatmap'}]);
}).observe(contextDialog,{attributes:true,attributeFilter:['open']});


function refreshOpenCatalog(){if(dlg.open&&!active){navigation();catalog()}}
function registerSuite(suite,quiet=false){
 suites.set(suite.id,suite);
 for(const t of suite.tools){
  if(tools.has(t.id))throw Error('Duplicate tool '+t.id);
  tools.set(t.id,{...t,description:byline[t.id]||t.description,suite});
 }
 if(!quiet)refreshOpenCatalog();
}
function normalizedSurface(value){return surfaceAliases[value]||value}
function mountInnovation(item,meta){
 return target=>{
  const wrap=make('div',null,'innovation-embed');
  const frame=make('iframe');
  frame.className='innovation-frame';
  frame.title=item.title;
  const params=new URLSearchParams({embedded:'1',tab:innovationTabOverrides[item.n]||meta.tab,feature:item.title});
  if(innovationTargets[item.n])params.set('target',innovationTargets[item.n]);
  frame.src=(window.MCCODE_PHONE_PREFIX||'')+'/innovations?'+params.toString();
  wrap.append(frame);target.append(wrap);
 }
}
async function registerInnovations(){
 try{
  const data=await api('/innovations/catalog');
  const rows=Array.isArray(data.items)?data.items:[];
  const grouped=new Map();
  for(const item of rows){
   const surface=normalizedSurface(item.surface),meta=innovationSurfaces[surface];
   if(!meta||!item?.title)continue;
   if(!grouped.has(surface))grouped.set(surface,[]);
   grouped.get(surface).push({id:'innovation-'+item.n,title:item.title,description:item.description,mount:mountInnovation(item,meta)});
  }
  for(const [surface,items] of grouped){
   const meta=innovationSurfaces[surface];
   registerSuite({id:'innovation-'+surface,title:meta.title,domain:meta.domain,description:meta.description,engine:{surface},tools:items},true);
  }
  refreshOpenCatalog();
 }catch(error){
  console.warn('Capability catalog unavailable',error);
 }
}
let innovationsReady=registerInnovations();
function openSurface(surface){
 const normalized=normalizedSurface(surface);
 open();
 innovationsReady.finally(()=>{
  const suiteId='innovation-'+normalized;
  if(dlg.open&&suites.has(suiteId)){category=suiteId;show()}
 });
}
function openDomain(domain){
 open();
 category='domain:'+domain;show();
}
window.McLab={register:registerSuite,open,openSurface,openDomain,list:()=>Array.from(tools.values(),tool=>({id:tool.id,title:tool.title,description:tool.description,suite:tool.suite.id,suiteTitle:tool.suite.title,domain:domainOf(tool.suite),embedded:!!tool.suite.engine?.surface}))};
document.querySelector('#mcWorkbench').onclick=()=>open();
document.addEventListener('keydown',e=>{if(e.ctrlKey&&e.shiftKey&&e.key.toLowerCase()==='j'&&!e.altKey){e.preventDefault();if(!dlg.open)open()}},true);
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&dlg.open&&!host.hidden){e.preventDefault();e.stopPropagation();if(shelf.hidden)dlg.close();else hideShelf()}},true);
})();










