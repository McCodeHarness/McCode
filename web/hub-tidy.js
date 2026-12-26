(() => {
  "use strict";

  if (window.__hubTidyLoaded) return;
  window.__hubTidyLoaded = true;

  const qs = (selector, root = document) => root.querySelector(selector);
  const qsa = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const tabMeta = {
    registry: {
      short: "A complete map of the tools available in this workspace.",
      first: "Press “Load feature map”, then scan the plain-language descriptions before opening a specialist area.",
      tip: "See the complete feature map and learn what each capability does."
    },
    capsules: {
      short: "Capture proof that work happened, then verify and export that evidence.",
      first: "Start with “Refresh capsules” to see existing proof, or start a manual capsule before doing verification work.",
      tip: "Capture, inspect, verify, and export proof that work really happened."
    },
    studio: {
      short: "Plan and render launch videos locally, with explicit warnings before any paid image backend.",
      first: "Write a short brief, choose a format, and press “Create project”.",
      tip: "Plan and render local launch videos or user-generated-style ads."
    },
    localization: {
      short: "Find hardcoded user-facing text and prepare translation catalogs.",
      first: "Press “Scan workspace” before translating or rewriting anything.",
      tip: "Find hardcoded text, create translations, and check locale readiness."
    },
    agentos: {
      short: "Generate and check instructions that help coding agents understand this workspace.",
      first: "Press “Analyze workspace”, then “Preview system” before writing any files.",
      tip: "Generate, test, and export instructions that guide coding agents."
    },
    egm: {
      short: "Move from product idea to specification and handoff, or investigate another implementation with evidence receipts.",
      first: "Describe the idea in plain language and press “Start brainstorm”.",
      tip: "Turn product ideas into specifications, handoffs, and evidence-based investigations."
    },
    color: {
      short: "Pick colors, convert formats, extract palettes, and check contrast or design drift.",
      first: "Pick a color, press “Convert”, then use the palette tools when you need reusable tokens.",
      tip: "Pick colors, build palettes, export design tokens, and check contrast."
    },
    time: {
      short: "Explore project history, provenance, risk, dependencies, and refactoring impact.",
      first: "Open “Timeline” first, then ask a specific change question or run a checkpoint bisect.",
      tip: "Explore project history, risky changes, dependencies, and refactoring impact."
    },
    cognition: {
      short: "Capture intent, assumptions, sketches, voice notes, preferences, approvals, and automation boundaries.",
      first: "Write the outcome you want in the prompt box, then press “Crystallize intent”.",
      tip: "Capture intent, assumptions, preferences, approvals, and automation boundaries."
    },
    evolution: {
      short: "Test changes to agent instructions before promoting them into the active harness.",
      first: "Create a base genome, run the free static evaluation, and inspect the result before any paid trials.",
      tip: "Experiment with agent harness instructions and promote only verified changes."
    },
    release: {
      short: "Monitor workspace health and usage, then package release evidence and reusable workflows.",
      first: "Check “Workspace health” and “Usage meter” before packaging a release.",
      tip: "Monitor health and usage, then package release evidence and reusable runbooks."
    }
  };

  const cardMeta = {
    "Feature map": {
      eyebrow: "Start here",
      title: "Feature map: what McCode² can do",
      explanation: "A catalog of McCode tools in this workspace. Use it to discover what exists before opening a specialist area.",
      steps: ["Press “Load feature map”.", "Scan the plain-language descriptions.", "Open the matching area when you find a feature you want to try."]
    },
    "Run evidence ledger": {
      eyebrow: "Proof",
      title: "Proof capsules: record what happened",
      explanation: "A capsule is a tamper-evident evidence bundle. It records files, checks, notes, usage, and decisions so another person can inspect what changed.",
      steps: ["Name the task you are about to verify.", "Start a manual capsule before doing the work.", "Refresh the list and select the capsule when you are ready to inspect it."]
    },
    "Capsule inspector": {
      eyebrow: "Proof",
      title: "Inspect, verify, and export proof",
      explanation: "Choose a capsule on the left, then use these tools to check its hash chain, add evidence, finish it, or export a portable proof file.",
      steps: ["Select a capsule first.", "Verify the chain or open a report to inspect the evidence.", "Attach notes, screenshots, or observed checks before finishing and exporting."]
    },
    "UGC / launch video project": {
      eyebrow: "Create",
      title: "Plan a launch video",
      explanation: "Turn a plain-language brief into a reusable video project. The clearest briefs name the audience, the problem, the promise, and one proof moment.",
      steps: ["Edit the brief and audience.", "Choose the video type, shape, length, and style.", "Create the project, then select it before rendering."]
    },
    "Local render queue": {
      eyebrow: "Create",
      title: "Render and manage video jobs",
      explanation: "Rendering happens through local job records, so you can pause, resume, cancel, and refresh progress without losing the project.",
      steps: ["Choose or create a project first.", "Pick output shapes and whether narration should be used.", "Generate keyframes only when needed, then render and monitor the job list."]
    },
    "Hardcoded string scanner": {
      eyebrow: "Translate",
      title: "Find text that needs translation",
      explanation: "Scan the workspace for user-facing text that is hardcoded instead of routed through translation catalogs.",
      steps: ["Confirm the comma-separated language codes.", "Scan the workspace before generating translations.", "Use pseudo-localization first; model translation and rewrites are explicit advanced actions."]
    },
    "Internationalization operations": {
      eyebrow: "Translate",
      title: "Check translation quality and locale readiness",
      explanation: "These reports help you spot missing translations, layout problems for right-to-left languages, and text needed for localized store listings.",
      steps: ["Run the scanner at least once.", "Check drift to find missing or stale catalog entries.", "Use RTL and store-listing reports before a localized release."]
    },
    "Workspace-aware AGENTS.md builder": {
      eyebrow: "Agent instructions",
      title: "Write agent instructions for this workspace",
      explanation: "Analyze the project and generate AGENTS.md-style instructions tailored to the people and agent roles working here.",
      steps: ["Analyze the workspace first.", "Preview the generated system before writing files.", "Only write the agent-docs folder when the preview looks right."]
    },
    "Lint, evals and cross-harness compile": {
      eyebrow: "Agent instructions",
      title: "Check and export agent instructions",
      explanation: "Paste or preview instructions, then check their quality, generate behavior tests, and export versions for other agent harnesses.",
      steps: ["Put the instruction text in the editor.", "Lint it before relying on it.", "Generate evals or cross-harness exports when the instructions are stable."]
    },
    "Engineering-grade management": {
      eyebrow: "Plan",
      title: "Turn an idea into an implementation plan",
      explanation: "A structured brainstorm becomes a specification, review record, and implementation handoff that engineers and agents can use.",
      steps: ["Describe the idea without implementation jargon.", "Start a brainstorm and select the resulting project.", "Draft, review, and hand off the specification in order."]
    },
    "Reverse-engineering assistant (REA)": {
      eyebrow: "Investigate",
      title: "Investigate how another program works",
      explanation: "REA plans evidence gathering and clean-room reimplementation. It records what was observed, where it came from, and what remains uncertain.",
      steps: ["Write a specific investigation question.", "Check tool status or create an investigation plan.", "Attach evidence receipts before regenerating the clean-room brief."]
    },
    "Eyedropper and color converter": {
      eyebrow: "Design",
      title: "Pick, inspect, and convert colors",
      explanation: "Use browser or desktop sampling to capture a color, then convert it into common formats or build a graduated scale.",
      steps: ["Pick or type a color.", "Convert it to inspect formats.", "Use screen sampling only when the browser eyedropper is unavailable or insufficient."]
    },
    "Palette, tokens and drift": {
      eyebrow: "Design",
      title: "Build palettes and check design consistency",
      explanation: "Extract reusable palettes from images, export CSS tokens, simulate a theme, and check contrast or inconsistent color use.",
      steps: ["Extract a palette or use the current color.", "Export tokens or simulate a theme.", "Check contrast pairs and design drift before using the palette broadly."]
    },
    "Semantic time travel": {
      eyebrow: "Understand",
      title: "Explore the project’s history",
      explanation: "Use checkpoints and provenance to understand what changed, where risk is concentrated, and which test command can narrow down a regression.",
      steps: ["Open the timeline first.", "Use heatmap, risk, or architecture views for broader context.", "Ask a precise autopsy question or provide a test command for bisecting."]
    },
    "Code intelligence": {
      eyebrow: "Understand",
      title: "Find risks before you refactor",
      explanation: "Scan for unused code, dependency risk, missing tests, and the likely blast radius of changing a symbol.",
      steps: ["Run the broad scans first.", "Enter the exact symbol you plan to change.", "Review the blast radius before editing."]
    },
    "Intent crystallizer + assumptions": {
      eyebrow: "Think",
      title: "Turn rough input into clear requirements",
      explanation: "Convert a rough prompt, sketch, or voice note into clearer goals and track the assumptions that still need review.",
      steps: ["Write the outcome you want in plain language.", "Crystallize the intent and inspect the resulting contract.", "Capture assumptions, sketches, or transcripts that affect the requirement."]
    },
    "Taste, arena, boundaries and offline queue": {
      eyebrow: "Control",
      title: "Teach preferences and control automation",
      explanation: "Record taste, review plan changes, compare model profiles, queue work for later, and set enforceable limits on future agent behavior.",
      steps: ["Save preferences only when they are durable.", "Use plan approval when an agent changes how it intends to work.", "Review cost-bearing and boundary-changing actions carefully before pressing them."]
    },
    "Harness improvement gym": {
      eyebrow: "Experiment",
      title: "Test safer agent instructions",
      explanation: "A genome is an inspectable set of harness instructions. Mutate it, evaluate it locally for free, and only then decide whether real benchmark trials are worth the cost.",
      steps: ["Create a base genome.", "Choose one instruction file and one mutation operator.", "Run the free static evaluation before considering real trials."]
    },
    "Lineage and promotion": {
      eyebrow: "Experiment",
      title: "Compare versions and promote safely",
      explanation: "Inspect ancestry and evaluation evidence before promoting a genome. Promotion is guarded, and the previous genome is preserved for rollback.",
      steps: ["Evaluate a genome first.", "Run the regression check before promotion.", "Use transfer and lineage reports to understand whether improvement is broad or accidental."]
    },
    "Observability and recovery": {
      eyebrow: "Operate",
      title: "Monitor health, usage, and recovery",
      explanation: "Check provider usage, resilience state, workspace health, durable memories, and context pressure before release or heavy automation.",
      steps: ["Check usage and workspace health first.", "Review resilience or memory cards when behavior seems surprising.", "Enter a chat id only when you need a context heatmap."]
    },
    "Runbook, package and skill factory": {
      eyebrow: "Release",
      title: "Prepare release evidence and reusable workflows",
      explanation: "Generate a runbook, package local evidence, turn a repeated workflow into a reusable skill, and save searchable decisions or artifacts.",
      steps: ["Generate or refresh the runbook.", "Package evidence locally; packaging does not publish the release.", "Create a skill or bookmark only after the workflow is clear enough to reuse."]
    }
  };

  const actionMeta = {};
  addActionRows({
    refreshAll: ["Global actions", "Reload the workspace name and every list on this page. Use it after working elsewhere."],
    registryRefresh: ["Read the feature map", "Load the list of available tools. This is the best first step for discovering features."],

    capsuleStart: ["Capture and refresh", "Start recording a new evidence capsule for the task named above."],
    capsuleRefresh: ["Capture and refresh", "Reload the list of existing capsules without changing them."],
    capsuleVerify: ["Inspect the selected capsule", "Check that every event in the selected capsule still matches its tamper-evident hash chain."],
    capsuleReport: ["Inspect the selected capsule", "Create a readable text summary of the evidence in the selected capsule."],
    capsuleVisualReport: ["Inspect the selected capsule", "Create a visual proof report and show it in the frame below."],
    capsuleVisualBtn: ["Add evidence", "Attach the chosen screenshot or image to the selected capsule as visual proof."],
    capsuleNoteBtn: ["Add evidence", "Add a written observation or decision to the capsule ledger."],
    capsuleCheckBtn: ["Add evidence", "Record a command you ran outside McCode² and the exit code you observed."],
    capsuleFinish: ["Finish, export, or rehearse rollback", "Close the selected capsule and record your final result summary."],
    capsuleExport: ["Finish, export, or rehearse rollback", "Package the selected capsule as a portable .mcapsule evidence file."],
    capsuleRollback: ["Finish, export, or rehearse rollback", "Preview what reverting the recorded file changes would affect. This is only a dry run."],

    studioCreate: ["Plan the video", "Create a reusable video project from the brief and settings."],
    studioBrandKit: ["Plan the video", "Inspect colors, words, and style clues McCode² found in the workspace."],
    studioRefresh: ["Plan the video", "Reload projects and render jobs."],
    studioVisualize: ["Prepare scenes", "Generate still keyframes for each scene. Choose a free local backend or an explicitly marked API backend above."],
    studioRender: ["Render and control jobs", "Start rendering the selected project using the chosen aspect ratios and narration setting."],
    studioPause: ["Render and control jobs", "Temporarily stop the selected render job; its durable record is kept."],
    studioResume: ["Render and control jobs", "Continue the selected paused render job."],
    studioCancel: ["Render and control jobs", "Stop the selected render job and mark it canceled."],

    locScan: ["Find and prepare text", "Scan the workspace for user-facing hardcoded text that may need translation."],
    locTranslate: ["Find and prepare text", "Create safe test translations and catalog files without using a model."],
    locTranslateModel: ["Advanced actions: review first", "Translate extracted strings with the configured model. This may use provider credits."],
    locApply: ["Advanced actions: review first", "Rewrite scanned strings into generated translation keys after creating backups. Review the scope first."],
    locDrift: ["Check locale quality", "Compare source text and catalogs to find missing or stale translations."],
    locRtl: ["Check locale quality", "Check whether layouts are likely to work in right-to-left languages."],
    locStore: ["Check locale quality", "Draft localized app-store listing text for the selected languages."],

    agentAnalyze: ["Build instructions", "Inspect workspace structure and conventions before generating agent instructions."],
    agentPreview: ["Build instructions", "Generate a preview without writing files. This is the safest first action."],
    agentWrite: ["Save and inspect generated files", "Write generated agent documentation under .mccode/agent-docs in the workspace."],
    agentAudit: ["Save and inspect generated files", "Check whether generated instructions are fresh or missing important updates."],
    agentTelemetry: ["Save and inspect generated files", "Show how the generated instructions have been used."],
    agentLint: ["Check quality", "Check the pasted or generated AGENTS.md content for structural and clarity problems."],
    agentEvals: ["Check quality", "Generate behavioral tests that show whether agents follow the instructions."],
    agentCompile: ["Export compatibility files", "Create compatibility files for other agent harnesses after confirmation."],

    egmBrainstorm: ["Develop the idea", "Start a structured brainstorm and create a trackable project."],
    egmDraft: ["Develop the idea", "Turn the selected brainstorm into a draft specification."],
    egmReview: ["Develop the idea", "Review the draft. You can choose a model-backed review or a free deterministic local review."],
    egmHandoff: ["Develop the idea", "Create implementation-ready handoff notes for the selected project."],
    egmRefresh: ["Develop the idea", "Reload the list of engineering management projects."],

    reaStatus: ["Set up the investigation", "Check which local reverse-engineering tools are available."],
    reaPlan: ["Set up the investigation", "Create an investigation plan with evidence receipts for the question and target."],
    reaRefresh: ["Set up the investigation", "Reload the list of investigations."],
    reaFiles: ["Inspect a local binary", "List binary files in the workspace that local analysis tools may inspect."],
    reaAnalyze: ["Inspect a local binary", "Start local binary analysis. It can take minutes but does not use model credits."],
    reaJobStatus: ["Inspect a local binary", "Check the progress or result for the entered analysis job id."],
    reaAddReceipt: ["Build clean-room evidence", "Attach an observation, its source, and its limitations to the selected investigation."],
    reaBrief: ["Build clean-room evidence", "Regenerate a clean-room reimplementation brief from the current evidence receipts."],

    eyeDropper: ["Work with the current color", "Use the browser EyeDropper to sample a color when the browser supports it."],
    colorConvert: ["Work with the current color", "Convert the current color into common color formats."],
    colorScale: ["Work with the current color", "Create a graduated scale or gradient from the current color."],
    colorHistoryBtn: ["Work with the current color", "Show recently picked and converted colors."],
    cursorDropper: ["Sample pixels from the screen", "After a three-second countdown, sample the pixel beneath the Windows cursor."],
    magnifierBtn: ["Sample pixels from the screen", "Show magnified pixels around the cursor and use the center color."],
    desktopPixel: ["Sample pixels from the screen", "Read the color at the manually entered screen coordinates."],
    paletteExtract: ["Build a palette", "Extract a small palette from the selected image."],
    colorTokens: ["Use the palette", "Export the current or extracted colors as reusable CSS custom properties."],
    themeSimulate: ["Use the palette", "Preview how the current colors might behave as a theme."],
    colorDrift: ["Check design quality", "Scan project styles for inconsistent or ad-hoc colors."],
    contrastBtn: ["Check design quality", "Measure WCAG contrast between the two entered colors."],

    timeTimeline: ["Explore project history", "Show a timeline of meaningful project checkpoints."],
    timeHeatmap: ["Explore project history", "Show which files or areas carry the most evidence or churn."],
    timeRisk: ["Explore project history", "Highlight areas that look risky based on project history."],
    timeGraph: ["Explore project history", "Show how project modules depend on one another."],
    timeAutopsy: ["Ask questions and test checkpoints", "Explain when and why something changed, using evidence from checkpoints."],
    timeBisect: ["Ask questions and test checkpoints", "Compare checkpoints with your test command to narrow down when a problem appeared."],
    deadCode: ["Inspect code health", "Find code that appears unused."],
    depsScan: ["Inspect code health", "Summarize project dependencies and possible risk."],
    testGaps: ["Inspect code health", "Find important code that lacks nearby or matching tests."],
    impactBtn: ["Inspect code health", "Estimate what could be affected if the named symbol changes."],

    crystalBtn: ["Clarify intent", "Turn the rough prompt into clearer goals, constraints, and acceptance checks."],
    assumptionAdd: ["Track assumptions", "Add something you are taking for granted so it can be reviewed later."],
    assumptionRefresh: ["Track assumptions", "Reload the ledger of assumptions."],
    sketchCapture: ["Capture sketches", "Save the selected sketch or screenshot as a task or requirement artifact."],
    sketchVision: ["Capture sketches", "Ask the configured vision model to interpret the captured sketch. This may use provider credits."],
    voiceLocalTranscribe: ["Capture voice notes", "Transcribe the selected audio locally where support is available, without model API credits."],
    voiceTranscribe: ["Capture voice notes", "Send the selected audio to the configured transcription provider. This may use provider credits."],
    voiceCapture: ["Capture voice notes", "Save the current transcript text as a captured task."],

    tasteAdd: ["Teach preferences and delegate", "Save a durable design or behavior preference for future agent work."],
    delegationBtn: ["Teach preferences and delegate", "Show current delegation assignments across manager and worker agents."],
    planDiffBtn: ["Review plan changes", "Record the difference between the old and new plans for approval."],
    planApprove: ["Review plan changes", "Approve the most recently recorded plan change."],
    planReject: ["Review plan changes", "Reject the most recently recorded plan change."],
    planListBtn: ["Review plan changes", "Show previous plan approval decisions."],
    arenaBtn: ["Compare models carefully", "Send the prompt to multiple configured model profiles and compare answers. This may use provider credits."],
    offlineAdd: ["Queue work for later", "Store a prompt to run when a model provider becomes available."],
    offlineRefresh: ["Queue work for later", "Reload the offline prompt queue."],
    offlineActivate: ["Queue work for later", "Start any due offline prompts now. This can start model-backed runs."],
    boundariesLoad: ["Set automation boundaries", "Load enforceable autopilot and tool boundaries as JSON for review."],
    boundariesSave: ["Set automation boundaries", "Save the edited boundaries. These can restrict future agent behavior, so review carefully."],

    evoBase: ["Create and test genomes", "Create a baseline inspectable harness genome."],
    evoMutate: ["Create and test genomes", "Apply the selected mutation to the selected component of the current genome."],
    evoStatic: ["Create and test genomes", "Evaluate the genome locally without model calls."],
    evoTrials: ["Real trials: review cost first", "Run real benchmark trials through model providers. This may use provider credits."],
    evoLineage: ["Compare and check lineage", "Show the ancestry of harness genomes."],
    evoLandscape: ["Compare and check lineage", "Visualize evaluation scores across the genome lineage."],
    evoTransfer: ["Compare and check lineage", "Check whether gains transfer across tasks or harnesses."],
    evoPromoCheck: ["Compare and check lineage", "Check whether the current evaluation passes promotion guardrails."],
    evoSchedule: ["Change or automate the active harness", "Create a recurring local experiment schedule. It may use provider credits when it runs."],
    evoPromote: ["Change or automate the active harness", "Promote the genome into the active Harness² configuration only after guardrails pass."],
    evoRollback: ["Change or automate the active harness", "Restore the previously preserved Harness² genome."],

    usageBtn: ["Monitor health and memory", "Show local model and provider usage evidence."],
    resilienceBtn: ["Monitor health and memory", "Show recovery state, failure counters, and resilience controls."],
    healthBtn: ["Monitor health and memory", "Run workspace health checks and render the visual report."],
    memoryCardsBtn: ["Monitor health and memory", "Show durable facts McCode² remembers about this project."],
    memoryAdd: ["Monitor health and memory", "Save the entered durable project fact as a memory card."],
    contextBtn: ["Monitor health and memory", "Show a heatmap of context usage for the entered chat id."],
    runbookBtn: ["Prepare release evidence", "Generate or update a release runbook."],
    packageBtn: ["Prepare release evidence", "Package local evidence for release. This does not publish anything."],
    skillGenerate: ["Reuse workflows and decisions", "Turn the workflow text into a reusable skill definition."],
    bookmarkAdd: ["Reuse workflows and decisions", "Save a decision, artifact, or correction as a searchable bookmark."],
    bookmarkSearch: ["Reuse workflows and decisions", "Search bookmarks using the text in the bookmark field."]
  });

  const controlLabels = {
    agentText: "Agent instructions to check",
    memoryText: "Memory fact"
  };

  const fieldHints = {
    capsuleTask: "Name the work you are about to prove; this becomes the capsule title.",
    capsuleVisualFile: "Choose a screenshot or image that shows the result.",
    capsuleNote: "Write an observation or decision in plain language.",
    capsuleCheckCmd: "Enter the exact command you already ran.",
    capsuleCheckExit: "Use 0 for success; otherwise enter the exit code you observed.",
    studioBrief: "Describe the audience, problem, promise, and one concrete proof moment.",
    studioProduct: "Leave blank to use the workspace name.",
    studioAudience: "Who should this video persuade?",
    studioKind: "Choose the structure of the video.",
    studioAspect: "Choose the shape: vertical, widescreen, or square.",
    studioDuration: "Short launch videos are usually 8–15 seconds.",
    studioStyle: "Use a few visual style words, such as calm, bold, or cinematic.",
    studioRenderAspects: "Select one or more output shapes. Hold Ctrl or Cmd to choose multiple.",
    studioVoice: "Adds narration when local VoiceStudio support is available.",
    studioVisualBackend: "Auto uses free local images. API choices are explicit and may use credits.",
    studioImageProfile: "Optional named provider profile for image generation.",
    locLanguages: "Use comma-separated language codes, such as es, fr, de, ja.",
    agentPersonas: "Comma-separated roles the instructions should serve.",
    agentText: "Paste instructions here, or fill this editor by previewing the generated system first.",
    egmIdea: "Describe the feature or problem in plain language.",
    reaQuestion: "State what you want to learn, not what you assume the answer is.",
    reaTarget: "Optional path or package inside the workspace.",
    reaJobId: "Filled automatically after analysis starts; paste an existing id to check it.",
    reaReceipt: "Record the observation, where it came from, and what is still uncertain.",
    colorText: "Use the color picker or type a hex color such as #8b5cf6.",
    pixelX: "These are desktop screen coordinates, not browser page coordinates.",
    paletteFile: "Choose an image whose colors you want to reuse.",
    contrastA: "Enter a foreground and background color to test readability.",
    autopsyQuestion: "Ask a specific question, such as when a file or behavior changed.",
    bisectCommand: "Enter a test command that fails when the regression is present.",
    impactSymbol: "Enter the exact function, class, or variable name you plan to change.",
    crystalPrompt: "Write the outcome you want in plain language; sketches and transcripts can feed this too.",
    assumptionText: "Write one thing you are taking for granted.",
    sketchFile: "Choose a sketch, screenshot, or other image that explains the need.",
    voiceFile: "Choose an audio file containing the note you want transcribed.",
    tasteText: "Write a durable preference, not a one-off instruction.",
    planOld: "The plan before the proposed change.",
    planNew: "The replacement plan you want reviewed.",
    arenaProfiles: "Enter at least two configured model profile ids, separated by commas.",
    offlinePrompt: "Write the prompt that should wait until a provider is available.",
    offlineAuto: "When enabled, this prompt can start automatically and may use provider credits.",
    boundariesText: "JSON rules that can allow or deny future automated actions. Load before editing.",
    mutationComponent: "Choose which instruction file to mutate and what kind of mutation to apply.",
    memoryText: "Write one durable project fact worth remembering.",
    contextChatId: "Optional chat id used for context heatmaps, offline prompts, and bookmarks.",
    skillName: "Use lowercase words separated by hyphens.",
    skillWorkflow: "Write the repeatable steps in order, including verification evidence.",
    bookmarkText: "Write a decision, artifact path, or correction you may want to find later."
  };

  const goals = [
    {
      title: "Discover every feature",
      text: "Load the feature map and scan what exists.",
      tab: "registry",
      target: "registryRefresh",
      tip: "Open the feature map and highlight the loader."
    },
    {
      title: "Prove a change",
      text: "Capture evidence, verify it, and export proof.",
      tab: "capsules",
      target: "capsuleStart",
      tip: "Open proof capsules and highlight the manual capsule starter."
    },
    {
      title: "Make a launch video",
      text: "Plan a local promo, render it, and manage the job.",
      tab: "studio",
      target: "studioCreate",
      tip: "Open Video and launch studio and highlight project creation."
    },
    {
      title: "Translate an app",
      text: "Find hardcoded text before generating catalogs.",
      tab: "localization",
      target: "locScan",
      tip: "Open Translation and localization and highlight the scanner."
    },
    {
      title: "Understand history",
      text: "Inspect checkpoints, risk, dependencies, and impact.",
      tab: "time",
      target: "timeTimeline",
      tip: "Open Project history and highlight the timeline."
    },
    {
      title: "Control the agent",
      text: "Capture requirements, preferences, approvals, and boundaries.",
      tab: "cognition",
      target: "crystalBtn",
      tip: "Open the Intent and collaboration and highlight intent crystallization."
    },
    {
      title: "Improve the harness",
      text: "Test instruction changes before promoting them.",
      tab: "evolution",
      target: "evoBase",
      tip: "Open Harness improvement gym and highlight base genome creation."
    },
    {
      title: "Prepare a release",
      text: "Check health and package local evidence.",
      tab: "release",
      target: "healthBtn",
      tip: "Open Health and release operations and highlight workspace health."
    }
  ];

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function addActionRows(rows) {
    for (const [id, row] of Object.entries(rows)) {
      actionMeta[id] = { group: row[0], tip: row[1] };
    }
  }

  function safe(step) {
    try {
      step();
    } catch (error) {
      console.warn("Hub tidy enhancement step failed:", error);
    }
  }

  function init() {
    document.body.classList.add("hub-tidy");
    safe(enhanceCards);
    safe(enhanceTabs);
    safe(normalizeControls);
    safe(addFieldHints);
    safe(insertGuide);
    safe(reorganizeCards);
    safe(enhanceActions);
    safe(setupFeatureSearch);
    safe(setupTooltips);
    safe(setupSearchShortcut);
    safe(revealLaunchTarget);
    safe(() => {
      const active = qs(".tabs button.active") || qs(".tabs button[data-tab]");
      if (active) updateTabBrief(active.dataset.tab);
    });
  }

  function enhanceCards() {
    qsa(".card").forEach(card => {
      if (qs(".hub-card-header", card)) return;
      const heading = qs("h2", card);
      if (!heading) return;
      const originalTitle = heading.textContent.trim();
      const meta = cardMeta[originalTitle] || {};
      const header = el("div", "hub-card-header");
      card.insertBefore(header, heading);
      header.append(el("p", "hub-eyebrow", meta.eyebrow || "Feature"));
      header.append(heading);
      heading.textContent = meta.title || originalTitle;
      header.append(el("p", "hub-explainer", meta.explanation || "Use this panel to work with one feature area. Actions are grouped below and include hover help."));
      if (meta.steps && meta.steps.length) {
        const details = el("details", "hub-howto");
        const summary = el("summary", null, "How to use this panel");
        summary.setAttribute("data-tip", "Show or hide short beginner steps for this panel.");
        details.append(summary);
        const list = el("ol");
        meta.steps.forEach(step => list.append(el("li", null, step)));
        details.append(list);
        header.append(details);
      }
    });
  }

  function enhanceTabs() {
    qsa(".tabs button[data-tab]").forEach(button => {
      const meta = tabMeta[button.dataset.tab];
      if (meta) {
        button.setAttribute("data-tip", meta.tip);
        button.setAttribute("aria-label", `${button.textContent.trim()} — ${meta.short}`);
      }
      button.addEventListener("click", () => updateTabBrief(button.dataset.tab));
    });
  }

  function normalizeControls() {
    qsa(".card input, .card textarea, .card select").forEach(control => {
      if (control.type === "hidden" || control.closest("label")) return;
      const wrapper = el("label", "hub-generated-label");
      const caption = el("span", "hub-generated-label-text", controlLabels[control.id] || control.getAttribute("placeholder") || "Input");
      control.parentNode.insertBefore(wrapper, control);
      wrapper.append(caption, control);
    });

    qsa(".card label").forEach(label => {
      wrapLabelCaption(label);
      const controls = qsa("input, textarea, select", label).filter(control => control.type !== "hidden");
      if (controls.length > 1) label.classList.add("hub-multi-input-label");
    });
  }

  function wrapLabelCaption(label) {
    if (qs(".hub-label-caption", label) || qs(".hub-generated-label-text", label)) return;
    const textNodes = Array.from(label.childNodes).filter(node => node.nodeType === Node.TEXT_NODE && node.textContent.trim());
    if (!textNodes.length) return;
    const caption = el("span", "hub-label-caption");
    label.insertBefore(caption, textNodes[0]);
    textNodes.forEach(node => caption.append(node));
  }

  function addFieldHints() {
    for (const [id, hintText] of Object.entries(fieldHints)) {
      const control = document.getElementById(id);
      if (!control) continue;
      const label = control.closest("label");
      if (!label) continue;
      let hint = qs(".hub-field-help", label);
      if (!hint) {
        hint = el("small", "hub-field-help", hintText);
        hint.id = `hub-help-${id}`;
        label.append(hint);
      }
      qsa("input, textarea, select", label).forEach(field => {
        const describedBy = (field.getAttribute("aria-describedby") || "").split(/\s+/).filter(Boolean);
        if (!describedBy.includes(hint.id)) describedBy.push(hint.id);
        field.setAttribute("aria-describedby", describedBy.join(" "));
      });
    }
  }

  function insertGuide() {
    const nav = qs(".tabs");
    if (!nav || qs(".hub-guide")) return;

    const guide = el("details", "hub-guide");
    guide.open = true;

    const summary = el("summary", "hub-guide-summary");
    summary.setAttribute("data-tip", "Show or hide the beginner guide and feature search.");
    const summaryText = el("span", "hub-guide-summary-text");
    summaryText.append(
      el("strong", null, "Start here: choose a goal"),
      el("small", null, "Search every feature or use a guided shortcut. Press / to search.")
    );
    summary.append(el("span", "hub-guide-icon", "i"), summaryText, el("span", "hub-guide-open-note", "Beginner guide"));
    guide.append(summary);

    const body = el("div", "hub-guide-body");
    const layout = el("div", "hub-guide-layout");
    const discover = el("div", "hub-guide-discover");
    discover.append(el("p", "hub-guide-copy", "Each tab is a small control room. Purple buttons are primary starting points, buttons mentioning API use are explicit cost-bearing choices, and every control keeps its original behavior."));

    const searchLabel = el("label", "hub-feature-search");
    const searchInput = el("input");
    searchInput.type = "search";
    searchInput.placeholder = "Try proof, video, translate, color, history, or release";
    searchInput.setAttribute("autocomplete", "off");
    searchInput.setAttribute("data-tip", "Type a goal or feature word, then choose a matching result to open the right tab.");
    searchLabel.append(el("span", "hub-label-caption", "Find a feature"), searchInput);
    const results = el("div", "hub-search-results");
    results.hidden = true;
    discover.append(searchLabel, results);

    discover.append(el("h3", "hub-guide-subhead", "Common starting points"));
    const goalGrid = el("div", "hub-goal-grid");
    goals.forEach(goal => goalGrid.append(createGoalButton(goal)));
    discover.append(goalGrid);

    const brief = el("aside", "hub-tab-brief");
    const first = el("p", "hub-tab-brief-first");
    first.append(el("strong", null, "First step: "), el("span", "hub-tab-brief-first-text", ""));
    brief.append(
      el("span", "hub-tab-brief-label", "Current area"),
      el("strong", "hub-tab-brief-title", ""),
      el("p", "hub-tab-brief-purpose", ""),
      first
    );

    layout.append(discover, brief);
    body.append(layout);
    guide.append(body);
    nav.insertAdjacentElement("afterend", guide);
  }

  function createGoalButton(goal) {
    const button = el("button", "hub-goal");
    button.type = "button";
    button.setAttribute("data-tip", goal.tip);
    button.append(el("strong", null, goal.title), el("small", null, goal.text));
    button.addEventListener("click", () => activateFeature({ tab: goal.tab, target: goal.target, label: goal.title }));
    return button;
  }

  function updateTabBrief(tab) {
    const meta = tabMeta[tab];
    if (!meta) return;
    const title = qs(".hub-tab-brief-title");
    const purpose = qs(".hub-tab-brief-purpose");
    const first = qs(".hub-tab-brief-first-text");
    if (!title || !purpose || !first) return;
    title.textContent = tabName(tab);
    purpose.textContent = meta.short;
    first.textContent = meta.first;
  }

  function reorganizeCards() {
    qsa(".card").forEach(card => {
      if (card.dataset.hubOrganized === "true") return;
      card.dataset.hubOrganized = "true";
      const actionPanel = buildActionPanel(card);
      const setupNodes = [];
      const resultNodes = [];

      Array.from(card.children).forEach(child => {
        if (child.classList.contains("hub-card-header")) return;
        if (child.classList.contains("button-row")) {
          child.classList.add("hub-legacy-row");
          qsa("input, textarea, select", child).forEach(control => setupNodes.push(controlHost(control)));
          return;
        }
        if (child.matches("button")) return;
        if (child.matches("label, input, textarea, select, .form-grid")) {
          setupNodes.push(controlHost(child));
          return;
        }
        if (child.matches("pre.output, .list, .board, iframe, img, #registryStats")) {
          resultNodes.push(child);
          return;
        }
        if (child.matches("p")) child.classList.add("hub-supporting-copy");
      });

      const setup = makeSection("setup", "Set up", "Inputs and choices are grouped here.", setupNodes);
      const results = makeSection("results", "Review results", "Output, evidence, lists, and visual reports appear here.", resultNodes);
      if (setup) card.append(setup);
      if (actionPanel) card.append(actionPanel);
      if (results) card.append(results);
    });
  }

  function controlHost(node) {
    if (node.matches && node.matches("label, .form-grid")) return node;
    return node.closest ? node.closest("label") || node : node;
  }

  function makeSection(kind, title, note, nodes) {
    const unique = [];
    nodes.forEach(node => {
      if (node && !unique.includes(node) && !node.closest(".hub-section") && !node.closest(".hub-action-panel")) unique.push(node);
    });
    const topLevel = unique.filter(node => !unique.some(other => other !== node && other.contains(node)));
    if (!topLevel.length) return null;

    const section = el("section", `hub-section hub-section-${kind}`);
    section.append(makeSectionHead(title, note));
    const body = el("div", "hub-section-body");
    topLevel.forEach(node => body.append(node));
    section.append(body);
    return section;
  }

  function makeSectionHead(title, note) {
    const head = el("div", "hub-section-head");
    head.append(el("h3", null, title), el("small", "hub-section-note", note));
    return head;
  }

  function buildActionPanel(card) {
    const buttons = qsa("button", card);
    if (!buttons.length) return null;
    const panel = el("section", "hub-action-panel");
    panel.append(makeSectionHead("Actions", "Buttons are grouped by task; hover or focus one for a plain-language tip."));
    const clusters = new Map();

    buttons.forEach(button => {
      const meta = actionMeta[button.id] || {};
      const groupName = meta.group || "Actions";
      if (!clusters.has(groupName)) {
        const cluster = el("div", "hub-action-cluster");
        if (isCarefulGroup(groupName)) cluster.dataset.tone = "careful";
        const row = el("div", "hub-action-row");
        cluster.append(el("h4", "hub-action-title", groupName), row);
        clusters.set(groupName, { cluster, row });
        panel.append(cluster);
      }
      clusters.get(groupName).row.append(button);
    });

    return panel;
  }

  function isCarefulGroup(name) {
    return /review first|carefully|active harness|compatibility files|generated files|rollback/i.test(name);
  }

  function enhanceActions() {
    qsa("button").forEach(button => {
      const meta = actionMeta[button.id];
      if (meta) {
        button.setAttribute("data-tip", meta.tip);
        if (/credit|provider|API|model/i.test(meta.tip)) button.classList.add("hub-cost-action");
      } else if (!button.hasAttribute("data-tip") && !button.closest(".tabs")) {
        const label = button.textContent.trim().replace(/\s+/g, " ");
        button.setAttribute("data-tip", label ? `Use “${label}”.` : "Use this action.");
      }
    });
  }

  function setupFeatureSearch() {
    const input = qs(".hub-feature-search input");
    const results = qs(".hub-search-results");
    if (!input || !results) return;
    const index = buildFeatureIndex();
    input.addEventListener("input", () => renderSearchResults(input.value, index, results));
  }

  function buildFeatureIndex() {
    const entries = [];
    qsa(".tabs button[data-tab]").forEach(button => {
      const meta = tabMeta[button.dataset.tab] || {};
      entries.push({
        type: "Area",
        label: button.textContent.trim(),
        description: meta.short || "Open this feature area.",
        tab: button.dataset.tab,
        target: null
      });
    });

    for (const [id, meta] of Object.entries(actionMeta)) {
      const control = document.getElementById(id);
      if (!control) continue;
      const panel = control.closest(".tab-panel");
      entries.push({
        type: id === "refreshAll" ? "Global action" : "Action",
        label: control.textContent.trim().replace(/\s+/g, " "),
        description: meta.tip,
        tab: panel ? panel.id.replace(/^tab-/, "") : null,
        target: id
      });
    }
    return entries;
  }

  function renderSearchResults(query, index, container) {
    container.replaceChildren();
    const trimmed = query.trim();
    if (!trimmed) {
      container.hidden = true;
      return;
    }
    container.hidden = false;
    const terms = trimmed.toLowerCase().split(/\s+/).filter(Boolean);
    const ranked = index
      .map(entry => ({ entry, score: scoreEntry(entry, terms) }))
      .filter(row => row.score > 0)
      .sort((a, b) => b.score - a.score || a.entry.label.localeCompare(b.entry.label));

    if (!ranked.length) {
      container.append(el("p", "hub-search-empty", "No matching feature yet. Try “proof”, “video”, “translate”, “history”, or “release”."));
      return;
    }

    ranked.slice(0, 7).forEach(({ entry }) => {
      const button = el("button", "hub-search-result");
      button.type = "button";
      const area = entry.tab ? tabName(entry.tab) : "Global";
      const description = entry.description.length > 132 ? `${entry.description.slice(0, 129)}…` : entry.description;
      button.setAttribute("data-tip", entry.target ? `Open ${area} and highlight “${entry.label}”.` : `Open ${area}.`);
      button.append(
        el("strong", null, entry.label),
        el("small", null, `${entry.type} · ${area} — ${description}`)
      );
      button.addEventListener("click", () => activateFeature(entry));
      container.append(button);
    });
  }

  function scoreEntry(entry, terms) {
    const label = entry.label.toLowerCase();
    const text = `${entry.label} ${entry.description} ${entry.tab || ""}`.toLowerCase();
    let score = 0;
    for (const term of terms) {
      if (!text.includes(term)) return 0;
      if (label.startsWith(term)) score += 6;
      else if (label.includes(term)) score += 4;
      else score += 1;
    }
    if (entry.type === "Area") score += 1;
    return score;
  }

  function activateFeature(entry) {
    if (entry.tab) {
      const tabButton = qsa(".tabs button[data-tab]").find(button => button.dataset.tab === entry.tab);
      if (tabButton) tabButton.click();
    }
    if (entry.target) {
      window.setTimeout(() => highlightTarget(entry.target), entry.tab ? 90 : 0);
    }
  }

  function revealLaunchTarget() {
    const target = new URLSearchParams(window.location.search).get("target");
    if (!target) return;
    window.setTimeout(() => highlightTarget(target), 120);
  }

  function highlightTarget(id) {
    const target = document.getElementById(id);
    if (!target) return;
    const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const scroller = document.scrollingElement || document.documentElement;
    const rect = target.getBoundingClientRect();
    const destination = Math.max(0, rect.top + scroller.scrollTop - Math.max(90, window.innerHeight * 0.38));
    window.scrollTo({ top: destination, behavior: reduceMotion ? "auto" : "smooth" });
    if (typeof target.focus === "function") {
      try {
        target.focus({ preventScroll: true });
      } catch (error) {
        target.focus();
      }
    }
    target.classList.remove("hub-pulse");
    void target.offsetWidth;
    target.classList.add("hub-pulse");
    window.setTimeout(() => target.classList.remove("hub-pulse"), 1400);
  }

  function tabName(tab) {
    const button = qsa(".tabs button[data-tab]").find(item => item.dataset.tab === tab);
    return button ? button.textContent.trim() : tab || "Global";
  }

  function setupTooltips() {
    if (qs(".hub-tooltip")) return;
    const tip = el("div", "hub-tooltip");
    tip.id = "hubTooltip";
    tip.hidden = true;
    document.body.append(tip);

    let active = null;
    let previousDescription = null;

    const hide = () => {
      if (active) {
        if (previousDescription) active.setAttribute("aria-describedby", previousDescription);
        else active.removeAttribute("aria-describedby");
      }
      active = null;
      previousDescription = null;
      tip.classList.remove("is-visible");
      tip.hidden = true;
    };

    const show = target => {
      if (!target || active === target) return;
      const text = target.getAttribute("data-tip");
      if (!text) return;
      hide();
      active = target;
      previousDescription = target.getAttribute("aria-describedby");
      const describedBy = (previousDescription || "").split(/\s+/).filter(Boolean);
      if (!describedBy.includes(tip.id)) describedBy.push(tip.id);
      target.setAttribute("aria-describedby", describedBy.join(" "));
      tip.textContent = text;
      tip.hidden = false;
      positionTooltip(tip, target);
      tip.classList.add("is-visible");
    };

    document.addEventListener("pointerover", event => {
      if (event.pointerType === "touch") return;
      const target = event.target && event.target.nodeType === 1 ? event.target.closest("[data-tip]") : null;
      if (target) show(target);
    });
    document.addEventListener("pointerout", event => {
      if (!active) return;
      const next = event.relatedTarget;
      if (next && next.nodeType === 1 && active.contains(next)) return;
      hide();
    });
    document.addEventListener("focusin", event => {
      const target = event.target && event.target.nodeType === 1 ? event.target.closest("[data-tip]") : null;
      if (target) show(target);
    });
    document.addEventListener("focusout", hide);
    document.addEventListener("keydown", event => {
      if (event.key === "Escape") hide();
    });
    document.addEventListener("scroll", hide, true);
    window.addEventListener("resize", hide);
  }

  function positionTooltip(tip, target) {
    tip.style.left = "0px";
    tip.style.top = "0px";
    const rect = target.getBoundingClientRect();
    const box = tip.getBoundingClientRect();
    const margin = 8;
    let left = rect.left + rect.width / 2 - box.width / 2;
    left = Math.max(margin, Math.min(left, window.innerWidth - box.width - margin));
    let top = rect.bottom + 9;
    if (top + box.height > window.innerHeight - margin) top = rect.top - box.height - 9;
    if (top < margin) top = Math.max(margin, Math.min(rect.bottom + 9, window.innerHeight - box.height - margin));
    tip.style.left = `${Math.round(left)}px`;
    tip.style.top = `${Math.round(top)}px`;
  }

  function setupSearchShortcut() {
    document.addEventListener("keydown", event => {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      const target = event.target;
      if (target && target.nodeType === 1 && (target.matches("input, textarea, select") || target.isContentEditable)) return;
      const input = qs(".hub-feature-search input");
      if (!input) return;
      event.preventDefault();
      input.focus();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
