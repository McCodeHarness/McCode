"""Curated knowledge about configured MCP servers: what each one is for,
when a model should reach for it, and how to use it correctly.

This is the instruction layer the harness never had: without it a model sees
only opaque server names (phantom, notrack, muse ...) and cannot know what
any of them do. Entries here are curated defaults; a `description` or
`guidance` key on the server entry in config.json overrides them per server.
"""

# name -> (what it is, when to use it / how to behave)
CURATED = {
 'filesystem': (
  'Official filesystem server rooted at the local drives or folders exposed in the user configuration — read, write, move and search files within those roots.',
  'Only for paths OUTSIDE the current workspace; the built-in read_file/write_file/edit_file/list_files/search_text tools are faster for anything inside it.'),
 'firebase': (
  'Firebase tooling for the configured project — hosting, Firestore, Auth, Functions, Storage, emulators, deploys.',
  'Use for Firebase work in the configured project. Deploys and destructive Firebase operations are real-world actions: confirm intent with the user first.'),
 'github': (
  'Official GitHub server — repositories, issues, pull requests, file contents, code search, actions.',
  'Use for GitHub work instead of scraping the website. Prefer the gh CLI via terminal when a repo is already cloned locally; use this server for cross-repo search and issue/PR management.'),
 'github-mcp-server': (
  'GitHub Copilot hosted MCP endpoint (remote).',
  'Currently disabled; overlapping with the github server — enable only if the local one is insufficient.'),
 'appstoreconnect': (
  'Custom App Store Connect bridge for the configured Apple developer account — apps, builds, TestFlight, beta testers, app metadata.',
  'Use for iOS/macOS app-release tasks. Real store actions (submitting builds, changing metadata) affect the live listing — verify intent before mutating.'),
 'browser-bridge': (
  'Custom bridge to a configured IDE-extension browser session.',
  'Use only when the user asks for that specific browser; otherwise the built-in browser tool or computer-use server is more reliable.'),
 'browsermcp': (
  'BrowserMCP — drives the user\'s real Chrome browser through its extension, with the user\'s logged-in sessions.',
  'Use when a task needs the user\'s authenticated web sessions (sites they are already logged into). It shares the visible browser: do not use it for background research — use web_search/web_fetch.'),
 'playwright': (
  'Microsoft Playwright MCP — scripted control of a dedicated browser instance.',
  'McCode prefers its built-in browser tool and the computer-use server; reach for this only when you need Playwright-specific selectors or assertions the built-ins lack.'),
 'google-gmail': (
  'Gmail access for the configured Google account — search, read, send, draft and label mail.',
  'Use for email tasks. Sending real email is a real-world side effect: confirm content and recipient before sending anything the user did not explicitly dictate.'),
 'google-calendar': (
  'Google Calendar server (remote, OAuth).',
  'Currently disabled. Enable for calendar reads/writes; creating real events is a side effect — verify details first.'),
 'davinci-resolve-bridge': (
  'DaVinci Resolve bridge on this PC — projects, timelines, clips, fusion, color, render jobs.',
  'Use for video editing and rendering in Resolve. Render jobs are long: start them durable, poll progress, and never block a whole run waiting.'),
 'fxhoudini': (
  'Houdini FX control — procedural 3D/VFX scenes, simulations, geometry, rendering (FXHoudiniMCP).',
  'Use for Houdini work. Sims and renders are heavy: draft at low resolution first, cache to disk, and verify with viewport screenshots.'),
 'phantom': (
  'Phantom crypto wallet server — wallet state and transactions on Solana/Ethereum chains.',
  'Financial transactions are irreversible real-world actions. Never sign or broadcast a transaction without the user explicitly confirming the exact amount and destination in the current conversation.'),
 'snipe-bot': (
  'Solana token sniping/trading bot control.',
  'Trades real funds. Read-only inspection is fine; never execute trades without explicit per-transaction user confirmation.'),
 'notrack': (
  'Configured local privacy/anti-tracking helper server.',
  'Capabilities are user-defined; inspect mcp_catalog for its exact tools before assuming behavior.'),
 'computer-use': (
  'McCode\'s structured Windows GUI automation — accessibility-tree element indexes, OCR, window-relative clicks/keys, screenshots.',
  'PREFERRED for all Windows desktop work, far more reliable than pixel guessing. Ownership is exclusive and lasts the whole workflow. When finished you MUST call its end_computer_use so the overlay closes and the user regains a clean desktop.'),
 'muse': (
  'Configured local bridge server.',
  'Capabilities are user-defined; inspect mcp_catalog for its exact tools before assuming behavior.'),
 'sarnai-board': (
  'Configured remote collaboration board service.',
  'Remote collaboration board; inspect available tools via mcp_catalog when a task involves it.'),
 'cloudflare': (
  'Cloudflare account management — workers, DNS, pages, storage.',
  'Currently disabled. DNS and worker changes are production infrastructure mutations; confirm before applying.'),
 'mercury': (
  'Mercury banking (remote).',
  'Currently disabled. Banking data is sensitive and payments are irreversible — read-only unless the user explicitly directs a transaction.'),
 'gcloud-mcp': (
  'Google Cloud CLI server.',
  'Currently disabled; enable for GCP project operations.'),
 'google-agentregistry': (
  'Google Agent Registry (remote).',
  'Currently disabled.'),
 'google-pubsub': (
  'Google Pub/Sub (remote).',
  'Currently disabled; enable for message-queue work on GCP.'),
 'google-cloud-assist': (
  'Gemini Cloud Assist (remote).',
  'Currently disabled.'),
 'youtube': (
  'YouTube metadata/transcripts/search via a community server.',
  'Currently disabled. Enable for video transcript extraction; the built-in web_fetch already handles simple page reads.'),
 'rapidapi-smsto': (
  'SMS sending through RapidAPI smsto.',
  'Currently disabled. Sending real SMS costs money and reaches real phones — confirm recipient and text before sending.'),
 'stripe': (
  'Stripe payments, billing, customers, subscriptions.',
  'Currently disabled. Charges, refunds and subscription changes are real financial actions — never mutate without explicit user confirmation.'),
 'azure': (
  'Microsoft Azure cloud resources.',
  'Currently disabled; enable for Azure work.'),
 'netlify': (
  'Netlify sites, deploys and configuration.',
  'Use for web deploys. Production deploys are live-site mutations — confirm before deploying unless the user asked for it directly.'),
 'voicestudio': (
  'Local VoiceStudio server — text-to-speech, transcription, voice cloning.',
  'The built-in voice tool covers the same app more directly; use this only if a needed capability is missing there.'),
 'colab': (
  "Google Colab GPU compute — allocate runtimes, execute Python, run durable processes and transfer files. Runtime types and quota depend on the user's Colab account; authentication uses locally configured Colab credentials.",
  'Use for GPU-heavy work the local machine cannot do: Blender/Cycles rendering, ML training, large batch compute. Rules: colab_start picks the GPU tier; render/execute in small resumable pieces; checkpoint outputs off the runtime continuously because preemption loses everything; ALWAYS colab_stop when done — idle runtimes burn the user\'s compute-unit balance. Check what is running with colab_sessions.'),
}

FALLBACK = (
 'MCP server (no curated description).',
 'Inspect it with mcp_catalog/mcp_schema before use; do not assume capabilities.')


def server_card(name, cfg_entry=None):
    """(description, guidance) for one server: config override wins, then curated, then fallback."""
    cfg_entry = cfg_entry or {}
    desc, guide = CURATED.get(name, FALLBACK)
    if cfg_entry.get('description'):
        desc = str(cfg_entry['description'])
    if cfg_entry.get('guidance'):
        guide = str(cfg_entry['guidance'])
    return desc, guide


def catalog_lines(mcp_servers):
    """One compact line per non-disabled server, for prompt injection."""
    rows = []
    for name, cfg in (mcp_servers or {}).items():
        if cfg.get('disabled'):
            continue
        desc, guide = server_card(name, cfg)
        rows.append((name, desc, guide))
    return rows


def prompt_section(mcp_servers, connected=(), cap=5200):
    """The ALWAYS-ON 'MCP servers' instruction block for agent system prompts.

    Compact enough to sit in every prompt: one line per server with what/when,
    plus the discovery workflow. `connected` marks servers already live so the
    model knows their tools are immediately callable.
    """
    rows = catalog_lines(mcp_servers)
    if not rows:
        return ''
    connected = set(connected or ())
    lines = ['MCP SERVERS — external capabilities you can use. Each starts off; '
             'connect one with mcp_enable, inspect it with mcp_catalog/mcp_schema, invoke with mcp_call '
             '(the user can also toggle servers in the Active MCPs panel). What each one is for:']
    used = len(lines[0])
    for name, desc, guide in rows:
        state = ' [CONNECTED — tools already available]' if name in connected else ''
        line = f'- {name}{state}: {desc} WHEN/HOW: {guide}'
        if used + len(line) > cap:
            lines.append('- (further servers omitted for length — call mcp_catalog for the full list)')
            break
        lines.append(line)
        used += len(line)
    return '\n'.join(lines)


def tool_guidance_document(mcp_servers):
    """The full tool_guidance.md seeded into every Harness² base harness.

    Frontier harnesses ship exactly this: what each tool surface is, when to
    choose it, and the pitfalls. Written for McCode's real tool set.
    """
    rows = catalog_lines(mcp_servers)
    server_text = '\n'.join(f'- **{n}** — {d}\n  When/how: {g}' for n, d, g in rows) or '- (none configured)'
    return f"""# Tool guidance

McCode gives you several overlapping tool surfaces. Choosing the right one is
most of the job; using a tool wrong costs more time than not using it.

## Execution and files
- **terminal** — all shell work: builds, tests, installers, CLI tools, git. Runs captured inside McCode; never open shells through the GUI. Timeouts are SECONDS — use 120+ for builds, `background=true` for servers, then poll the log.
- **python** — quick computation, parsing, scripting. print() your results.
- **read_file / edit_file / write_file / list_files / search_text** — workspace file work. ALWAYS read before editing; edit_file for surgical changes, write_file only for new files. Discover real paths before guessing them.
- **undo / history** — every run snapshots the workspace; use them to inspect or revert, never manual copy-paste versioning.

## Research and web
- **web_search + web_fetch** — default for ALL public research. Fast, headless, parallelizable, never touches a visible window.
- **browser** — only when the user asks for the in-app Browser or a site needs interaction/login.
- **computer / computer-use MCP** — Windows GUI automation of last resort for desktop apps; never for web research. computer-use (UIA elements, OCR) beats pixel guessing. Release ownership and call end_computer_use when done.
- **crawler** — continuous public file discovery feeding File Scout and the Google Sheet.

## Delegation and verification
- **subagent** — spawn liberally for bounded subtasks; parallel calls in one turn run concurrently. Large input, small output is the right shape. Give explicit file ownership.
- **todo_write** — any 3+ step task gets a checklist; keep exactly one in_progress.
- **skills** — the skills library (150+ workflows) is your first stop for any recurring kind of task: load one with skills(name=...), follow it, and prefer it over improvising.
- Verify everything with tool output before claiming success. A prose promise is not execution. Never fabricate results.

## MCP servers (connect with mcp_enable, inspect with mcp_catalog, call with mcp_call)
{server_text}

## Memory
- **memory** — durable cross-chat facts about the user and their projects. Store what would save rediscovery next time.
"""
