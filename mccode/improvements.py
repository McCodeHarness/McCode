"""Machine-readable inventory of McCode² capabilities.

The registry is intentionally executable documentation: the API, UI, tests and
release notes all read the same source of truth.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Iterable


@dataclass(frozen=True)
class Improvement:
    n: int
    group: str
    title: str
    description: str
    novel: bool = False
    surface: str = ""


def _items() -> Iterable[Improvement]:
    rows = []

    def add(group, title, description, novel=False, surface=""):
        rows.append(Improvement(len(rows) + 1, group, title, description, novel, surface))

    group = "Proof capsules"
    add(group, "Chained evidence ledger", "McCode keeps an ordered, tamper-evident record of the tools, model replies, file changes, and checks involved in a run.", True, "capsules")
    add(group, "Task-start reality manifest", "Before work starts, McCode saves a snapshot list of important project files and their content fingerprints, so later claims can be compared with the original state.", True, "capsules")
    add(group, "Executable proof records", "The exact check command, result, output, and running time are saved instead of merely claiming that something passed.", True, "capsules")
    add(group, "Visual proof slots", "Browser shots, desktop shots, and images you attach can be saved as visual proof for work that changes what appears on screen.", True, "capsules")
    add(group, "Portable .mcapsule export", "A finished capsule can be saved as one portable evidence package, with a separate file that shows whether anything changed afterward.", True, "capsules")
    add(group, "Tamper-evident verification", "McCode rechecks a capsule's fingerprints and warns if evidence was edited, removed, or put in a different order.", True, "capsules")
    add(group, "Replay script generation", "Each exported package includes a reviewable script that can repeat the recorded checks when they still apply.", True, "capsules")
    add(group, "Capsule rollback plan", "McCode shows which files it would restore before attempting a rollback, so nothing is restored blindly.", True, "capsules")
    add(group, "Evidence trust score", "A clear 0-100 score shows how strong the evidence is, including whether checks, files, images, and replay instructions are present.", True, "capsules")
    add(group, "Shareable proof report", "Each capsule can produce a shareable report with pictures, file changes, a timeline, and the evidence score.", True, "capsules")

    group = "Video and launch studio"
    add(group, "One-prompt promo pipeline", "Turn one product idea into a short video plan with a hook, problem, demo, proof moment, and closing ask, then render it as a video package.", True, "studio")
    add(group, "UGC advert generator", "Create clearly labeled fictional creator-style ads with a persona, phone-shot guidance, captions, and vertical video without renting a separate UGC service.", True, "studio")
    add(group, "Whiteboard explainer renderer", "Create hand-drawn-style explainer videos locally, complete with progressive drawing motion, a moving hand cue, and narration timing.", True, "studio")
    add(group, "Local render queue", "Video jobs run locally with progress, logs, pause, resume, cancel, and saved outputs.", surface="studio")
    add(group, "VoiceStudio narration", "When VoiceStudio is installed, projects can create narration locally and mix it into the finished video.", surface="studio")
    add(group, "Kinetic captions", "Captions follow the timing and emphasis of each scene instead of appearing as one flat transcript.", surface="studio")
    add(group, "Multi-aspect campaign renders", "One campaign can create matching vertical, square, and widescreen videos while keeping the pacing and layout consistent.", True, "studio")
    add(group, "Automatic brand-kit extraction", "McCode can inspect the project for colors, font hints, product names, images, and metadata so creative output matches the product.", True, "studio")
    add(group, "Product asset compositor", "Screenshots, icons, and product images can be arranged into moving device or card mockups with callouts.", surface="studio")
    add(group, "Publish-ready video package", "Each finished video package can include the video, poster image, captions, script, source list, and platform-ready metadata.", True, "studio")

    group = "Translation and localization"
    add(group, "Polyglot hardcoded-string scanner", "Scan many kinds of app and website files for text that a user can see and may need translated.", surface="localization")
    add(group, "Translatability classifier", "Separate real user-facing text from links, identifiers, file paths, colors, and formatting keys, with reasons you can inspect.", surface="localization")
    add(group, "Context-aware key generation", "Create stable translation keys from the file, nearby structure, and text so small edits do not needlessly break translations.", surface="localization")
    add(group, "Translation memory", "Approved translations are remembered and reused instead of translating the same text again.", surface="localization")
    add(group, "Glossary and placeholder locking", "Brand names, special terms, and fill-in blanks are protected so translation does not damage them.", surface="localization")
    add(group, "Offline pseudo-localization", "Preview longer, accented, and right-to-left text locally before paying a model to translate anything.", surface="localization")
    add(group, "Store-listing localization", "Create app-store and Play-store titles, subtitles, and descriptions for each selected language.", False, "localization")
    add(group, "RTL and layout risk report", "Warn about translation problems that can break layouts, such as joined phrases, fixed widths, text direction, and truncation.", False, "localization")
    add(group, "Locale drift detector", "Notice when source text changes leave some languages missing, stale, or untranslated.", surface="localization")
    add(group, "Backed-up extraction rewrite", "Simple hardcoded text can be replaced with translation lookups after a backup, while unsafe cases are skipped and explained.", False, "localization")

    group = "Agent instructions"
    add(group, "Visual AGENTS.md builder", "A visual editor helps create short project instructions for agents instead of one overwhelming wall of text.", surface="agentos")
    add(group, "Progressive-disclosure router", "The main instruction file can act as a small table of contents, pointing agents to detailed guides only when the matching work appears.", True, "agentos")
    add(group, "Scenario subdocument generator", "Create focused guides for debugging, testing, release, security, interface work, and data tasks, each with clear conditions for when to use it.", True, "agentos")
    add(group, "Token budget optimizer", "Measure how much model memory always-loaded instructions use, then compress the least valuable parts to fit a chosen budget.", True, "agentos")
    add(group, "Instruction conflict linter", "Find contradictory, vague, duplicated, stale, or unverifiable instructions before they confuse the agent.", surface="agentos")
    add(group, "Behavioral eval generation", "Turn important instruction rules into small test prompts and checks so you can measure whether agents actually follow them.", False, "agentos")
    add(group, "Cross-harness compiler", "Write instructions once and export them in formats used by several coding assistants.", True, "agentos")
    add(group, "Documentation freshness auditor", "Compare instructions with current scripts, file locations, and test commands so outdated guidance is flagged.", surface="agentos")
    add(group, "Team persona presets", "Start from instruction presets for roles such as maintainer, reviewer, release helper, designer, or security reviewer.", surface="agentos")
    add(group, "Instruction usage telemetry", "See how much always-loaded instructions may cost and which detailed guides agents actually open, so unused guidance can be pruned.", surface="agentos")

    group = "Planning and reverse engineering"
    add(group, "Native EGM brainstorm flow", "Guided questions turn a rough idea into a durable project brief before implementation begins.", surface="egm")
    add(group, "Elephant specification drafting", "Turn an approved project brief into a versioned implementation specification.", surface="egm")
    add(group, "Zero-context goldfish review", "A fresh review pass inspects the specification and its evidence without relying on assumptions from the drafting conversation.", surface="egm")
    add(group, "Review finding tracker", "Track each review finding with its importance, owner, status, and supporting evidence.", surface="egm")
    add(group, "Design decision matrix", "Record the options considered, the trade-offs, and why the chosen design won so future agents do not relitigate it.", surface="egm")
    add(group, "Spec-to-implementation handoff", "Turn an approved specification into an implementation brief and verification plan that can be checked.", surface="egm")
    add(group, "REA connector", "Guide careful reverse-engineering investigations through the local decompiler integration while preserving evidence records.", surface="egm")
    add(group, "Evidence receipt viewer", "Show where each reverse-engineering observation came from, how confident it is, and what it does not prove.", surface="egm")
    add(group, "Investigation planner", "Turn a question about how something works into a bounded plan for collecting evidence.", surface="egm")
    add(group, "Reimagine implementation pipeline", "Turn evidence-backed findings into a clean-room implementation brief and regression-test plan for your own project.", True, "egm")

    group = "Color and design"
    add(group, "Browser eyedropper", "Pick a color from the screen in supporting Chromium browsers using the browser's eyedropper.", surface="color")
    add(group, "Desktop pixel fallback", "When the browser eyedropper is unavailable, use a Windows cursor sampler and magnifier to copy colors beneath the mouse in other windows.", surface="color")
    add(group, "Universal color conversion", "Convert colors between common formats and inspect brightness and readability information.", surface="color")
    add(group, "Image palette extraction", "Extract reusable colors from screenshots, logos, and product art, then merge duplicates and order them usefully.", surface="color")
    add(group, "WCAG contrast checker", "Check whether text and background color combinations are easy enough to read for normal and large text.", surface="color")
    add(group, "Design-token export", "Export a palette as web design tokens in several common formats.", surface="color")
    add(group, "Gradient and scale generator", "Create lighter and darker color scales and gradients from one starting color, with readability information attached.", surface="color")
    add(group, "Persistent color history", "Keep a local history of picked colors so they can be copied again later.", surface="color")
    add(group, "Theme simulation", "Preview light and dark theme variations and catch readability problems before editing site styling.", surface="color")
    add(group, "Design-system drift detector", "Scan project styling for nearly duplicate colors and values that do not match the design system, then suggest consolidation.", surface="color")

    group = "Project history and code intelligence"
    add(group, "Semantic snapshot timeline", "Browse saved project checkpoints in a searchable timeline with labels and summaries of what changed.", surface="time")
    add(group, "Natural-language change autopsy", "Ask plain questions such as when something broke, then search checkpoint changes and file differences for the answer.", True, "time")
    add(group, "Test-guided snapshot bisect", "Replay a failing check against older checkpoints to narrow down which change introduced the problem.", True, "time")
    add(group, "Provenance heatmap", "Use a color-coded view to see which files and lines changed recently or often, and where supporting evidence exists.", True, "time")
    add(group, "Change risk radar", "Estimate which areas are risky by looking at change frequency, connections, missing tests, and maintenance warning signs.", surface="time")
    add(group, "Interactive architecture graph", "See an interactive local map of how Python and JavaScript files depend on each other.", surface="time")
    add(group, "Dead-code detector", "Cautiously flag Python functions and JavaScript exports that appear unused, with confidence and evidence.", surface="time")
    add(group, "Dependency hygiene scan", "Inventory package dependencies and warn about uncertain versions or missing lockfile hygiene using local information first.", surface="time")
    add(group, "Refactor impact mapper", "Before editing a function, class, or route, trace the files, tests, and screens that may be affected.", surface="time")
    add(group, "Test-gap analyzer", "Find changed or frequently edited files that do not have nearby tests, then suggest useful test targets.", surface="time")

    group = "Intent and collaboration"
    add(group, "Prompt crystallizer", "Turn a vague request into a clear goal, acceptance checks, risks, and explicit boundaries before work begins.", True, "cognition")
    add(group, "Assumption ledger", "Write down assumptions, rank how damaging they would be if wrong, and turn them into questions or tests.", True, "cognition")
    add(group, "Personal taste memory", "Remember durable design and product preferences so future agents can apply them deliberately.", True, "cognition")
    add(group, "Multi-model vote arena", "Ask several configured models the same bounded question and compare their answers and disagreements side by side.", surface="cognition")
    add(group, "Plan-diff approval", "When a plan changes during work, show exactly what changed instead of replacing it with a fresh wall of text.", False, "cognition")
    add(group, "Sketch-and-voice task capture", "Turn annotated screenshots, sketches, and voice notes into structured implementation tasks.", True, "cognition")
    add(group, "Delegation workbench", "See parallel assignments, owners, scope, state, timestamps, and completion evidence on one durable board.", surface="cognition")
    add(group, "Calibrated confidence badges", "Label answers as verified, inferred, or unknown so confidence is tied to evidence instead of tone.", surface="cognition")
    add(group, "Autopilot boundary editor", "Choose what agents may do unattended, what needs approval, and what is forbidden, using plain language backed by enforceable limits.", surface="cognition")
    add(group, "Offline prompt queue", "Save drafts and instructions while networks or models are unavailable, then run them when service returns.", surface="cognition")

    group = "Harness improvement gym"
    add(group, "Harness genome encoding", "Turn prompts, tool guidance, hooks, skills, and helper roles into one inspectable bundle of harness behavior.", True, "evolution")
    add(group, "Semantic mutation operators", "Change that bundle in controlled ways, such as tightening, splitting, exemplifying, removing duplication, or adding verification.", True, "evolution")
    add(group, "Benchmark gym", "Run representative workspace tasks in isolated trials and score them with fixed checklists.", True, "evolution")
    add(group, "Multi-objective fitness", "Score harness behavior for success, cost, speed, memory use, evidence quality, and safety at the same time.", True, "evolution")
    add(group, "Harness lineage tree", "Show every behavior change as a family tree with its parent, kind of change, test results, and promotion state.", True, "evolution")
    add(group, "Fitness landscape view", "Use a local visual map to see which instruction changes helped or hurt across tasks and generations.", True, "evolution")
    add(group, "One-click genome promotion", "Promote a winning behavior bundle into the active HarnessÂ² library while keeping the previous version for rollback.", True, "evolution")
    add(group, "Regression guardrails", "Block promotion when reserved regression tests get worse, even if the average score improves.", surface="evolution")
    add(group, "Cross-benchmark transfer evaluation", "Compare a behavior bundle across several kinds of benchmark tasks instead of trusting one narrow average.", surface="evolution")
    add(group, "Scheduled evolution experiment templates", "Schedule recurring harness experiments with clear budgets, evidence requirements, and a free static-check default.", surface="evolution")

    group = "Health and release operations"
    add(group, "Model cost and usage meter", "Group token usage and request counts by model, chat, and feature; estimated dollar cost appears only when prices are configured.", surface="release")
    add(group, "Context heatmap", "Show which parts of a prompt use the most model memory so you can prune before hitting limits.", surface="release")
    add(group, "Searchable conversation bookmarks", "Save important decisions and artifacts as searchable local bookmarks inside long sessions.", surface="release")
    add(group, "Project memory cards", "Show durable project facts as editable cards instead of hiding them in key-value memory.", surface="release")
    add(group, "Automatic runbook generator", "Detect setup, test, build, and recovery commands and turn them into a current operations runbook.", surface="release")
    add(group, "Resilience center", "Put provider outages, interrupted streams, stale queues, and recovery actions in one diagnostic view.", surface="release")
    add(group, "Workspace health dashboard", "Show Git state, tests, large files, dependency hygiene, and backup freshness in one project health view.", surface="release")
    add(group, "Release evidence packager", "Package release notes, runbooks, health evidence, proof capsules, and a publication checklist locally without publishing anything.", surface="release")
    add(group, "Skill package generator", "Turn a repeatable workflow into a versioned McCode skill package with documentation and a test checklist.", surface="release")
    add(group, "Complete feature map", "Open the complete in-product feature map and see which part of McCode handles each capability.", surface="release")
    return rows


IMPROVEMENTS = tuple(_items())
NOVEL_IDS = frozenset(item.n for item in IMPROVEMENTS if item.novel)


def catalog():
    return [asdict(item) for item in IMPROVEMENTS]


def grouped():
    groups = []
    for item in IMPROVEMENTS:
        if not groups or groups[-1]['name'] != item.group:
            groups.append({'name': item.group, 'items': []})
        groups[-1]['items'].append(asdict(item))
    return groups


def validate():
    errors = []
    if len(IMPROVEMENTS) != 100:
        errors.append(f'expected 100 improvements, found {len(IMPROVEMENTS)}')
    if [item.n for item in IMPROVEMENTS] != list(range(1, 101)):
        errors.append('improvement numbering is not contiguous from 1 to 100')
    if len(NOVEL_IDS) != 35:
        errors.append(f'expected exactly 35 novel improvements, found {len(NOVEL_IDS)}')
    if len({item.title for item in IMPROVEMENTS}) != len(IMPROVEMENTS):
        errors.append('duplicate improvement titles')
    return errors


def markdown():
    lines = ['# McCode² feature map', '',
             'Generated from `mccode/improvements.py`; edit that registry, not this generated list.', '']
    for group in grouped():
        lines += [f'## {group["name"]}', '']
        for item in group['items']:
            lines.append(f"{item['n']}. **{item['title']}** — {item['description']}")
        lines.append('')
    return chr(10).join(lines)
