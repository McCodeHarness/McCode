<p align="center">
  <img src="docs/box.png" width="720" alt="McCode² software box">
</p>

# McCode²

**Local and remote. Open and closed models.**

McCode² brings chat, code editing, terminal sessions, browser automation and bot teams into one Windows workspace. Connect a local model through Ollama, use a hosted API, or bring your own RunPod or Kaggle runtime. Follow each tool call, review the Git diff and check the test output before you commit.

**[Download the Windows installer](https://github.com/McCodeHarness/McCode/releases/download/v1.0.3/McCode-1.0.3-windows-x64.msi)** · [Portable ZIP](https://github.com/McCodeHarness/McCode/releases/download/v1.0.3/McCode-1.0.3-windows-x64-portable.zip) · [Release notes and checksums](https://github.com/McCodeHarness/McCode/releases/tag/v1.0.3)

[Install](#install-on-windows) · [Connect a model](#connect-a-model) · [Harness²](#how-harness²-works) · [Feature guide](#feature-guide) · [In development](#in-development) · [200-feature preview](#the-200-feature-preview) · [Troubleshooting](#troubleshooting) · [License](#license)

[Local files](#search-edit-and-restore-local-files) · [File Scout](#file-scout) · [Tor Browser](#tor-browser) · [VoiceStudio](#voicestudio-and-dictation) · [OpenPGP](#openpgp-notepad) · [Security review](#three-review-tools) · [Devices](#pair-and-manage-other-devices)

### Using v1.0.3

- **Switch models mid-project.** The context meter uses the selected profile’s context window and accounts for the response allowance separately. A large estimate no longer makes you confirm every send. The provider still enforces its own limits.
- **Steer a running task.** Send a correction with Enter. Use **Queue** when the next request should wait until the current task ends.
- **Choose when to run trials.** Harness² starts unchecked. Enable **Use ²** to run parallel attempts and compare their results. Leave it unchecked for ordinary chat without the trial report.

**New in development** · [Explore all 200 features and what they do](#the-200-feature-preview)

## Install on Windows

### Download a ready-to-run build

| Download | Best for | How to start |
| --- | --- | --- |
| [Windows x64 installer](https://github.com/McCodeHarness/McCode/releases/download/v1.0.3/McCode-1.0.3-windows-x64.msi) | A per-user installation with a Start menu shortcut | Run the MSI, then open **McCode²** from Start. |
| [Portable Windows x64 ZIP](https://github.com/McCodeHarness/McCode/releases/download/v1.0.3/McCode-1.0.3-windows-x64-portable.zip) | Running without installing | Extract the entire ZIP to a short, writable path and double-click **McCode.exe**. Leave the runtime and application folders beside it. |
| [SHA-256 checksums](https://github.com/McCodeHarness/McCode/releases/download/v1.0.3/SHA256SUMS.txt) | Verifying your download | Run `Get-FileHash .\McCode-1.0.3-windows-x64.msi` in PowerShell and compare the hash for that filename. |

These unsigned builds include the desktop interface, Python runtime, web server and File Scout dependencies. Windows may display an unknown publisher warning. Use the project release page and compare hashes before opening the package. No compilation is required. Install Git for version control and Ghidra separately if needed.

The MSI installs to `%LOCALAPPDATA%\McCodeHarness`. Remove it from Windows **Installed apps**. Back up your local data before replacing an installation. The portable copy keeps application data beside the launcher, so moving that folder can also move credentials or chat history. Close any other McCode server before starting a different copy. The launcher can reuse a server on port 5123.

### First use on Windows x64

Opening McCode alone does not download these programs. Both Windows packages reuse existing installations where possible. Downloads use your regular internet connection and write files outside the portable folder.

| When you first use… | What happens if the program is missing |
| --- | --- |
| [Tor Browser](#tor-browser) | McCode checks the Tor Project publisher signature, installs a per-user copy and opens the browser panel. |
| Ollama Local | Sending a request or clicking the selected model’s test indicator downloads Ollama 0.40.23 (1.82 GB) and starts its local server. Allow 4.5 GB free for setup, plus model storage. Background health checks skip setup. |
| [Voice Studio](#voicestudio-and-dictation) | McCode runs the VoiceStudio 0.6.1 installer (175 MB) silently for the default local service. Speech dependencies and models can require more downloads. |
| [Encrypt/Decrypt](#openpgp-notepad) | Choose **Set up GnuPG…** and confirm to open the GnuPG 2.5.24 setup wizard (6 MB). You can decline and return later. |
| [Bot computer](#manage-agents-and-their-linux-computer) | The first start downloads verified QEMU and Alpine Linux components and creates a persistent guest for the bots. Existing guest disks and snapshots stay in place. |

McCode checks the size and SHA-256 digest of the [Ollama](https://github.com/ollama/ollama/releases/tag/v0.40.23), [VoiceStudio](https://github.com/debpalash/VoiceStudio/releases/tag/v0.6.1) and [GnuPG](https://gnupg.org/download/) downloads against values in [first_use.py](mccode/first_use.py) before extracting or running them. VoiceStudio’s installer is unsigned. If verification fails, retry later or install the program yourself.

**Choose your Ollama model.** Setup provides the runtime only. Use an installed tag or run `ollama pull <model-tag>` with a published tag of your choice. For the McCode-managed runtime use `& "$env:LOCALAPPDATA\McCodeHarness\runtimes\Ollama\ollama.exe" list` in PowerShell and substitute `pull <model-tag>` for `list` to download a model. Set the local profile’s model field to the exact tag shown by `list`. The sample tag may be unavailable on your machine. Cloud providers and custom endpoints skip local Ollama setup.

### Run from source


Use a standard Windows account, Git, PowerShell and 64-bit Python 3.12 (tested with 3.12.10). The desktop shell uses PySide6 and Chromium. Windows-specific dependencies include pywin32. You can also download the source ZIP from GitHub, extract it and start at the virtual environment step in the project folder.

```powershell
git clone https://github.com/McCodeHarness/McCode.git
cd McCode
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe -m mccode
```

Leave that terminal open. Visit [127.0.0.1:5123](http://127.0.0.1:5123) for the web UI. To use the integrated browser and desktop controls, run the following in a second terminal in the same project folder.

```powershell
.\.venv\Scripts\python.exe -m mccode.desktop
```

Close the desktop window and press **Ctrl+C** in the server terminal when finished. Check running background jobs and any paid GPU sessions separately.

> [!IMPORTANT]
> Agents can execute commands, change files and interact with applications using your Windows permissions. Start with a disposable project or a clean Git branch. Keep the service on loopback and use trusted models, tools and workspaces. A workspace folder alone provides no operating-system isolation.

## Connect a model

The [model catalog](mccode/model_catalog.json) contains **64 profiles across 30 providers**. A provider specifies the endpoint and authentication. A profile pairs a provider with a model ID. The catalog supplies configuration only. Bring your own model weights, accounts, keys and compute as needed.

1. Open **Settings & models** and select a workspace folder for the project you want to change.
2. Under **Providers**, check the address and credentials for one provider. Under **Model profiles**, choose or add a profile with the exact model ID served by that endpoint.
3. Save, select the profile in the chat composer and click **Test selected model**. This sends a short completion that may use credits. Test tool calling separately before assigning a coding task.
4. For your first run, leave Harness², automatic fallback and goal mode off. Start a new chat and try the example below.

> Read this project and identify its test command. Explain which files support your conclusion. Do not edit files or run commands yet.

Then ask for a small change with a concrete check. For example, give the agent a failing test, ask for the smallest fix, and review the diff and test output before committing.

### Pick a connection

| Route | What to configure |
| --- | --- |
| Local open-weight models | Select Ollama Local for automatic setup or start another OpenAI-compatible server. For a default local Ollama installation use `http://127.0.0.1:11434/v1` and a model tag installed on your machine. Change the preset if your tag differs. |
| Hosted open or closed models | Enter the provider's compatible API base URL and your own key. McCode appends `/chat/completions`. Check the domain before adding credentials. Some presets need an account-specific URL. |
| Anthropic | Choose Claude Sonnet 4.6 or Opus 4.6. Set `ANTHROPIC_API_KEY` before launch. These profiles use the [OpenAI compatibility endpoint](https://platform.claude.com/docs/en/api/openai-sdk). Some native Claude features are unavailable. |
| RunPod | Use your own Pod and credentials. Review the managed session controls below before starting compute. |
| Kaggle | The direct Qwen profile sends text to a separately configured notebook worker. It requires your own authenticated runtime and notebook setup. |
| Google Colab | The Colab bridge connects an Ollama runtime through a named tunnel. It requires a compatible Colab MCP service and your own tunnel configuration and credentials. |

A provider can support chat while lacking streaming, vision or tool calling. For a text-only model, set `vision_profile` to the ID of a configured image-capable profile. Images then go to that provider. Automatic fallback can send work to another configured provider after a quota or credit error. Check your routing choices before sharing private material.

### Optional service setup

- For Colab, set `MCCODE_TUNNEL_HOST` and `MCCODE_TUNNEL_ID` and save your named tunnel credentials in `data/colab-tunnel.json`. Configure the Colab MCP service separately.
- For Kaggle, install `kaggle` and `cryptography` in the virtual environment and authenticate the Kaggle client. Replace `YOUR_KAGGLE_USER` throughout `kaggle/runtime/direct/` with your username. Create a private dataset called Qwen4 Inbox matching `inbox.json` and a private GPU notebook matching `warm/kernel-metadata.json`. Check that the notebook can access the dataset before sending any work.
- For File Scout with Google Sheets, install `tools/file_crawler/requirements.txt` with pip and supply your own OAuth configuration. See [File Scout](tools/file_crawler/README.md).

### GPU sessions and costs

**RunPod** provides power controls, readiness checks, a price ceiling, capacity retries, idle shutdown and a session timer. Review the Pod ID, model, inference credentials, hourly ceiling and time limits. A zero maximum session duration disables the absolute time limit. When capacity is exhausted, the controller can provision a replacement Community Pod within its configured price ceiling. Check the provider dashboard after stopping work. Usage reports can lag, and persistent storage can continue to cost money.

**Kaggle** has a separate text-only path and GPU quota display. It does not run the local coding tool loop. The [adapter](mccode/kaggle_chat.py) checks for a Python environment, submission worker, warm notebook and inbox configuration. A profile alone cannot create a signed-in notebook session. Keep account-specific notebook files and authentication material private.

## How Harness² works

**Harness² is off by default.** Check **Use ²** for multi-trial work. Sending or retrying uses the checkbox as it appears at that moment. Clearing it hides trial reports, including those from earlier turns when you reopen a chat. A turn already running keeps its original mode.

For a quick edit, use the single agent. For a change where two implementations might both look plausible, enable **Harness²** and give the trials a way to demonstrate success.

> Fix the date parser so it rejects impossible calendar dates. Preserve the documented input formats. Add a regression test for a leap year and one for an invalid day. Run the parser suite and show the result.

1. In **Settings & models**, configure a model profile named `JEV` for the parallel decision maker. The judge can be a chat profile or the supported TypeSafe System One integration.
2. Choose the solver in the composer. The default parallel setup runs three trials using the selected model against copies of the same starting workspace.
3. The judge compares anonymous results. Check the selected answer, files and recorded command evidence. The apply step checks for conflicting workspace edits and backs up files it replaces.
4. Inspect the resulting Git diff and rerun important checks in the original project. If application fails, inspect the run record before retrying.

The [engine](mccode/harness2/engine.py) also supports sequential refinement (`seq`) and candidate aggregation (`agg`). These modes can propose changes to the agent's procedure and domain instructions, test candidate combinations, and retain lessons from past runs. They leave model weights unchanged.

**Budget for multiple requests.** Each trial can issue several model calls. Goals, retries, judging, reflection and delegated work can add more. Separate file copies do not isolate actions on the desktop, network or external services. Keep deployments and other one-time actions out of comparative trials.

## Feature guide

### Start a project and organize conversations

- **Task brief** turns a desired outcome and acceptance criteria into an editable prompt. Choose whether to request a plan first and run verification. Review the draft in the composer before sending. Unfinished briefs can be recovered on the same device.
- **Workspace selection** remembers up to eight recent folders. McCode warns when a folder looks like build output and can suggest a matching source folder. Reopening an older chat can also reveal a workspace mismatch.
- **Recent chats** support pinning, renaming and deletion. Mark a thread **Active**, **Parked** or **Done** to organize the sidebar. Pins and status labels are local to the device.
- **Branch** explores a different direction in a new conversation. **Revert** rolls the current conversation back to an earlier prompt for editing. Stop the active run first. To undo file changes, use workspace history or Git separately.
- Click the thread badge to copy an `@thread:` reference or **Shift+click** to insert it in the composer. Response actions can draft a request to implement an idea, clarify it or suggest an alternative. **Jump to latest** brings you back to live output after reading earlier messages.

### Customize the workspace and model picker

The dark plum interface has collapsible side panels, a resizable sidebar and adjustable space for chats and tools. Drag the divider above the tools, use its arrow keys or double-click to reset it. The session panel collects edited files, links and images while terminal transcripts stay in the bottom dock. Click the build version for release history.

Use the **Models** button to search and star models. The dot beside it tests the selected model. The dropdown to the right lists starred models alphabetically, followed by a divider and the other models in alphabetical order. Bold names responded at the latest check. Gray names did not respond. You can still select one to retry. Unchecked models use regular text.

In **Models**, filter by **Coding**, **Vision**, **Fast** and **Long context**. These filters use profile descriptions. Edit **Task specialization** in Settings to describe a custom profile. Each profile can set its own output limit and become the default. Settings also control spell checking, the context compaction threshold and provider request intervals.

### Set a model’s context window

In **Settings**, set **Context window (tokens)** to the input and output capacity of that model. Set **Max output tokens** separately to limit the reply. Leave the context field blank to use known model metadata or the configured default. If neither supplies a size, the meter labels the 128k fallback as a default.

The meter updates when you switch models and includes a rough allowance for images and your draft. It estimates input before compaction. A full bar no longer interrupts sending or steering. McCode can compact long conversations automatically, and the provider can still reject a request that exceeds its actual limit.

### Manage agents and their Linux computer

From **Bots**, add or edit workers, select allowed built-in tools and MCP servers for each, choose **Set manager**, then **Start team chat**. The activity view shows agent work as it happens. Use **Scheduled tasks** to inspect upcoming runs and past results, run a task immediately or pause it.

**The bots have their own persistent Linux computer.** This Alpine Linux guest runs under QEMU and is reserved for the bots. A bot with access to the `bot_computer` tool can start the guest, run commands in its own workspace, inspect the results and continue its work across sessions.

The first time a bot starts its computer, McCode downloads [QEMU](https://qemu.weilnetz.de/w64/2026/), an [Alpine Linux cloud image](https://dl-cdn.alpinelinux.org/alpine/v3.24/releases/cloud/) and temporary 7-Zip and pycdlib setup tools. McCode verifies each download against a pinned SHA-256 digest, generates a unique SSH key and creates an 8 GiB virtual disk. Allow approximately 393 MB of downloads, 8 GiB of free space and several minutes for the first boot. Enable **OpenSSH Client** in Windows Optional Features if missing. McCode falls back to software emulation if Windows Hypervisor Platform is unavailable.

Use **Bots → Bot computer** to check status, set up and start the guest on the bots’ behalf, shut it down or manage snapshots. Checking status alone does not initiate setup. Shut down the guest before saving or restoring a named snapshot. Restoring discards changes the bots made after that snapshot.

Back up the entire `data/bot-runtime` directory with the guest stopped. The disk, snapshots and SSH key belong together. Setup leaves an incomplete installation untouched so you can restore it from backup.

### Recover files and manage terminal sessions

Open workspace history to compare checkpoints, inspect changed paths and open a file in the editor. Restore a specific file from a checkpoint when only that change needs to be reversed.

The terminal lets you select a shell and working directory, run with **Ctrl+Enter**, copy output or clear the visible transcript. The privilege badge shows the current Windows permission level. **Elevate** requests Windows approval. The separate process cleanup action can interrupt McCode child processes, including MCP servers, so check active work first.

### Pair and manage other devices

Open **Settings & models → Manage devices** to see pairing addresses, identify recently active devices and disconnect individual clients. From a trusted phone or computer, open the host address and enter a device name and pairing code. The host must stay awake.

When the desktop is idle with an empty composer, it can follow incoming remote work. If you are drafting or running another task, use **Open updated chat** when ready. Reconnecting clients catch up from saved history. On supported phones, dictation inserts text into the draft for review before sending.

### Chat and workflow

| Control | What it does |
| --- | --- |
| Streaming and reconnect | Follow active work, stop a run, reopen saved conversations and catch up after a lost connection. Errors and fallback notices stay with the chat. |
| Queue and steering | During a run, **Enter**, **Ctrl+Enter** or **Steer** applies your message at the next model or tool boundary. Select **Queue** to save a follow-up for later. With an empty composer, **Steer** promotes the next queued message. Edit, reorder, pause, resume or remove pending work. |
| Goals | Keep working toward a stated result across bounded sessions. Edit, pause, resume or cancel the goal. |
| Context and memory | Inspect the context window and largest messages, compact long threads, manage cross-chat memory and reference chats by thread ID. |
| Navigation | **Ctrl+K** opens the command palette. **Ctrl+F** searches the conversation. **Alt+Shift+F** toggles focus mode. Jump between answers and revisit recent workspaces. |
| Prompts and output | Save prompt recipes, paste or attach images and files, inspect rendered code and diagrams, browse session files, links and images, and export chats as Markdown. |
| Scheduling | Run prompts once, at intervals, on five-field cron schedules or when limits reset. Choose a workspace, model and time zone. Keep the PC awake and the service running. |
| Model management | Switch profiles, test connections, configure output and context limits, pace requests by provider and share cooldowns across concurrent work. |

### Files, terminal and computer use

- **Workspace tools** include file browsing, editing, Git diffs, workspace snapshots and recovery. The activity panel tracks observed changes. Concurrent edits by other programs can appear in the same list.
- **Terminal dock** shares PowerShell output with the agent and subagents. Run CMD commands, Python or background jobs with PIDs and logs. **Kill & Relaunch** resets the foreground shell. Independent background jobs can outlive it. Use standard permissions unless elevation is essential.
- **Browser and desktop** tools include embedded Chromium, bookmarks, Playwright automation, screenshots, mouse and keyboard control. Agents coordinate access to the shared desktop. Optional integrations include a crawler service and Tor Browser.
- **Review tools** include source security checks and interfaces for authorized site checks and binary analysis. External tooling such as Ghidra and Apktool requires separate installation. Review findings manually and use these features only on assets you have permission to inspect.
- **Remote development** includes saved SSH connections, remote commands and SFTP listing, upload and download. The client supports passwords, key files and SSH agents. It accepts the first host key and saves it in `data/ssh_known_hosts`. Confirm the server identity before connecting.

### Teams, skills and MCP

Create named bots with roles, instructions and model profiles. Assign a manager and delegate bounded tasks to workers. Give independent workers separate files and a shared acceptance test. Provider pacing can still serialize requests. A subagent can also receive a Harness² assignment for a comparison of its own.

To create a reusable skill, add `skills/review-tests/SKILL.md` under the application folder. For example, save these instructions and ask the agent to load `review-tests`.

```markdown
# Review tests

Find the behavior changed by the current diff. Match each behavior to a test.
Report missing cases with filenames and a short example. Leave files unchanged.
```

The Model Context Protocol client supports local **stdio** commands and **Streamable HTTP** endpoints. Under **Settings & models → MCP servers**, enter a JSON object keyed by server name. Replace this example URL with a server you control before testing.

```json
{
  "project-tools": {
    "transport": "streamable_http",
    "url": "https://example.com/mcp"
  }
}
```

Browse the official MCP Registry, Smithery, PulseMCP, MCP.so and Glama from the marketplace hub. Search capabilities vary by catalog. Review imported manifests, commands, arguments, environment variables and permissions before connecting. A local MCP server runs code on your computer.

## File Scout

Use File Scout to monitor public links over time. For example, ask McCode “Watch the public reports page for PDFs with annual in the filename. Check every hour, then show me the first ten matches.” Include the page URL. The agent starts the local service on demand. To run the dashboard separately, use the repository root and your McCode virtual environment.

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\tools\file_crawler\requirements.txt
.\.venv\Scripts\python.exe -m tools.file_crawler.server
```

Open [File Scout](http://127.0.0.1:5127/). Closing the tab leaves the service running. Use **Stop** to end a scan.

### Build a search

1. Enter one query per line or add starting URLs under **Sources and crawl controls**. The query builder can restrict a search to a site, phrase, title or URL. Review the generated terms before starting. Bing RSS and DuckDuckGo need no key. Brave and Google results via Serper require keys from those services.
2. For annual reports, set the filename to `*annual*` and the extension to `pdf`. Partial names work too. Use `?` for one character and `*` for any sequence. Separate multiple extensions with spaces or commas. Each populated filter must match.
3. To find pages mentioning a phrase, clear both file fields, including the default extensions, and enter **Web text**. Matching is literal and case-insensitive across the first 1,048,576 characters of raw HTML, including comments and scripts. With file filters active, this checks the linking page. It does not read the contents of linked PDFs.
4. Check the dates before starting. **Equal dates always mean the last 24 hours**, even if you selected a historical date. Different dates include both days in the default America/New_York time zone. A date filter excludes unknown dates. For older reports, widen the range or ask the agent to clear both date bounds. The broader date policy also accepts publication or modification evidence.
5. Set the interval to at least 60 seconds, choose 1–1,000 pages per cycle and allow 1–4 concurrent requests. Search indexes, robots rules, unavailable pages and missing metadata all affect coverage. For sparse results, try a direct starting URL and fewer filters.

The agent's `crawler` tool supports `list`, `create`, `configure`, `save`, `start`, `status`, `results` and `stop`. Creating another bot through the agent requires the native desktop window. Use the returned `instance_id` for follow-up requests. Each bot has its own run, results and Sheets queue. Saving replaces the shared settings preset. A start request returns immediately, so check status later. The agent returns up to 200 results at a time.

### Indexing, exports and archives

File Scout keeps a SQLite queue of URLs and a local results index under `data/file-crawler/`. It records each search-term and file-URL pair once. Two queries can therefore return the same file. Normal discovery stores links and metadata. Check the destination and sharing permissions before opening files.

- **CSV** exports up to one million rows with the search term, hosting URL, date and download link. No Google account is required.
- **Google Sheets** can append matches as they arrive. Enable the Sheets API for your desktop OAuth client, put its JSON at `data/google-client.json` or choose a different path in advanced settings, enter your own account email and select **Connect Google & create sheet**. For an existing sheet, provide its URL, worksheet and authorized credentials. Give any service account edit access. A local delivery journal keeps pending rows across retries. Export necessary data before purging matches or pending deliveries.
- **Website archive** saves a readable local copy of public pages from one origin. Enter the final homepage URL, an absolute parent folder and a limit of 1–5,000 URLs. Optionally include linked images and PDFs. The dashboard lists limits of 8 MiB per file and 500 MiB overall. Archives run separately from searches and Sheets. The agent can use `archive_start`, `archive_status` and `archive_stop`.

## Search, edit and restore local files

Select a project workspace before editing. Try “Find every Python call to load_settings, read the surrounding code and show me the smallest change.” Local discovery walks the folder on demand. It skips `.git`, `node_modules`, `.venv`, `__pycache__`, `dist`, `build` and `backup`. If results are truncated, narrow the folder or filename pattern.

| Tool | Practical behavior |
| --- | --- |
| `list_files` | Use a filename glob such as `*.py` and enable recursion for nested directories. Returns up to 200 entries. |
| `search_text` | Searches recursively for a case-insensitive literal. Returns up to 100 matching lines with paths, line numbers and 500-character previews. Skips files above 2,000,000 bytes. Both discovery tools stop after 20,000 scanned entries. |
| `read_file` | Reads UTF-8 text in chunks of up to 100,000 characters. Use a zero-based character offset to continue. |
| `edit_file` | Replaces an exact passage. Include enough surrounding text to make the match unique or deliberately set `replace_all`. |
| `write_file` | Creates parent directories and writes the entire UTF-8 file, replacing existing contents. |
| `undo` | Restores one previous copy at a time. Edits and writes keep up to three prior copies under `backup/`. Changes from shell commands and other applications bypass this rotation. |
| `history` | Take a named snapshot, list versions, compare files, inspect old contents or restore a file or version. Review the diff first. A full restore with `prune` also deletes newer files absent from the snapshot. |

## Browser, Tor and desktop automation

| What you need | Where to start | What happens |
| --- | --- | --- |
| A quick answer from a public page | Ask for a web search, then ask to read a result | `web_search` returns up to ten titles, snippets and URLs. `web_fetch` reads a selected page without taking over a tab. |
| A site with a login or forms | **Browser** | The desktop shell hosts Chromium with tabs, navigation, a download folder, searchable bookmarks and persistent sessions. The browser tool can inspect a page, switch tabs and interact with controls. |
| The separate Tor Browser | **Tor Browser** in the desktop toolbar | McCode attaches the installed browser, checks its route and can open supported addresses. |
| A native Windows program | Ask the agent to inspect the desktop | A vision-capable model can use screenshots, pointer actions, dragging, scrolling, typing and keyboard shortcuts. Coordinate actions use the primary screen. |

### Tor Browser

Popping out, minimizing or docking the panel reuses the existing browser. If you close the browser or Windows cannot confirm its status, use **Retry opening Tor Browser** to reconnect.

**First use on Windows x64.** Open **Tor Browser** on the desktop toolbar. McCode looks for an existing installation first. If it cannot find one, the first request to open Tor downloads the current official Windows bundle and signature from the Tor Project in the background. This initial download uses your regular internet connection. Starting McCode or checking browser status alone does not download Tor.

McCode requires a valid Windows signature from The Tor Project before running the installer. When GnuPG and the signing key are available, McCode also checks the [OpenPGP signature](https://support.torproject.org/tor-browser/getting-started/verifying-tor-browser/). McCode installs the portable browser under `%LOCALAPPDATA%\McCodeHarness\Tor Browser`, checks the bundle and opens it in the panel. Later launches reuse the installed browser. The portable ZIP also uses this per-user folder.

If installation fails, check the message in the panel. Use **Retry opening Tor Browser** or follow the official download link. An incomplete destination is left untouched. If you already have a custom installation, set `MCCODE_TOR_BROWSER_PATH` to the installed browser location before starting McCode. Select **Tor Browser**, complete any connection prompt in its window, and use the arrow beside the button to **Pop out Tor Browser** or **Dock Tor Browser**. The desktop can bring a detached window back into view.

The `tor_browser` tool can check installation and connection status, list tabs, inspect page elements, click or type into a selected control, or work from a fresh window screenshot. It supports HTTPS destinations and HTTP or HTTPS onion addresses. If the embedded browser closes or the route cannot be verified within 90 seconds, navigation stops. McCode does not retry that destination through ordinary Chromium.

Only that browser uses its Tor connection. Model requests, search, File Scout and other integrations use their own connections. Text or screenshots sent to a hosted model can include information visible in the browser. Keep sensitive sessions separate.

### Desktop coordination

A desktop workflow holds control across several actions. Release it before asking another agent to work with the mouse or keyboard. The activity panel shows progress. Use **Stop** to interrupt the run and inspect the application before resuming. Pages, files and tool output may contain untrusted instructions.

## VoiceStudio and dictation

**Voice Studio** on the Windows toolbar opens the built-in panel. The separate app installs automatically on first local start if missing. McCode looks for the Windows app under `%LOCALAPPDATA%\Programs\VoiceStudio` and its service at `http://127.0.0.1:3900`. For a custom installation, set `voicestudio.exe` and `voicestudio.url` inside the local configuration's `voicestudio` object. Custom paths and remote services skip automatic installation.

| Task | Example request |
| --- | --- |
| Check the connection | “Check VoiceStudio status, start it if necessary and list the available voices.” |
| Generate narration | “Read the first paragraph of the release notes in the default voice and save it to voice/intro.wav.” |
| Make subtitles | “Transcribe the project recording demo.wav as WebVTT and save the result beside it.” |

The `voice` tool supports `status`, `start`, `voices`, `speak` and `transcribe`. Speech accepts up to 4,096 characters per request, a model and voice, language, delivery instructions and speed from 0.25× to 4×. Choose WAV, MP3, Opus, AAC, FLAC or PCM. The output extension must match. Without a filename, audio goes in the project's `voice/` folder. Transcription can return text, JSON, detailed JSON, SRT or VTT. See the [VoiceStudio guide](skills/voicestudio/SKILL.md) for tool arguments.

For **dictating a prompt**, open **Settings & models → Speech input**. Choose local Windows recognition, browser recognition or a provider transcription API. The provider option uses a provider ID and transcription model and can send recorded audio off the computer. Review the draft before sending.

## Encryption, passwords and security

### OpenPGP Notepad

The desktop **Encrypt\Decrypt** button opens a built-in text editor that uses `gpg.exe` for cryptographic operations. Kleopatra is optional. If GnuPG is missing, use **Set up GnuPG…** or install it independently. McCode uses a dedicated keyring under `%LOCALAPPDATA%\McCode\OpenPGP`. Treat that folder as sensitive even when the application runs from a portable ZIP.

1. Choose **Import key file** or paste an armored key and use **Import Notepad**. Compare the key fingerprint with a trusted copy before choosing a recipient.
2. Type a message or select **Read clipboard**. The plaintext limit is 2 MiB. Select **Encrypt for me**, **Encrypt for others**, **Encrypt with password** or a combination. Add **Sign as** to sign the message. Signing alone leaves the message readable.
3. Choose **Encrypt Notepad** and complete any GnuPG prompt. Use **Copy** to put the result on the clipboard. For a message you want to read later, include your own encryption key as a recipient.
4. To read a received message, paste it into the notepad, choose a private key if necessary and use **Decrypt / Verify Notepad**. Check the reported signer and fingerprint. Avoid pasting private keys or plaintext into chat.

### Personal vault and browser credentials

The [vault](mccode/vault.py) stores local entries using Windows DPAPI tied to the Windows user. The release starts empty. **Personal vault** manages passwords, addresses, payment details, saved SSH connections and imported bookmarks. Password CSV imports can contain plaintext. Keep import files outside shared folders.

The agent can list entry metadata and request autofill. Password matching uses the saved origin, including scheme and port. Review the current browser address before filling. The desktop can offer to save updated credentials after a form submission. This storage is separate from model settings, the OpenPGP keyring and browser sessions.

### Three review tools

| Control | What it reviews | What you can do with the result |
| --- | --- | --- |
| **Security review** | Local, read-only source review for possible embedded credentials, outbound credential transfer, unsafe command or SQL construction, deserialization, HTML insertion, disabled TLS checks and unsafe paths | Choose a project, run the review, filter findings by severity and download the report. Review each match in context. Pattern checks can miss problems or flag safe code. |
| **CyberSecurity** | An authorized website baseline covering the homepage, HTTPS certificate, response headers and cookie flags, with an optional connection-only check | Confirm ownership or permission before the check. Inspect the evidence and recommendations or download JSON. The panel blocks private and reserved addresses and does not submit forms or log in. |
| **Decompile** | Static inspection of a selected workspace binary with Ghidra, or Android package decoding with Apktool | Record what the analysis should establish, inspect the job log and history, and download generated C where available. The review criterion is a note for the reviewer. Decompiled output can differ from the original source. |

For **Decompile**, supply your own Ghidra and Java installations with `MCCODE_GHIDRA_HOME` and `MCCODE_GHIDRA_JAVA_HOME`. Set `MCCODE_APK_TOOL_HOME` for APK Easy Tool. The panel limits selection to project files, skips symbolic links and accepts supported binaries up to 2 GiB. Only analyze material you are authorized to inspect.


## Local data and privacy

The application runs locally. The phone companion uses a separate gateway on port 5124. Keep the service on a trusted network. Anyone with access to the running local settings interface may be able to view configured keys. Hosted inference, vision, transcription, cloud runtimes and remote tools can send content outside your computer. Check recipients before attaching files, screenshots or logs.

| Path | Contents |
| --- | --- |
| `mccode/model_catalog.json` | Public provider and profile presets |
| `data/config.json` and `data/config.backup.json` | Local settings and backup, potentially including credentials entered in settings |
| `.env.local/secrets.env` | Optional local environment values, one `NAME=value` per line |
| `data/mccode.sqlite` | Chats, memory, activity, queued work and schedules |
| `data/harness2/` | Trial workspaces, checks, backups and experience library |
| `data/logs/model-requests.jsonl` | Model request timing, routing, status and retry diagnostics |
| `data/mobile.json` | Device gateway settings |

For providers with an `api_key_env` field, use the named environment variable or the local secrets file. Restart the service after changing environment values. Keep the entire `data/` and `.env.local` trees private. Treat transcripts, terminal logs, backups and trial workspaces as copies of sensitive project material. Inspect staged files before publishing changes.

## Troubleshooting

| Symptom | First check |
| --- | --- |
| The UI won't open | Check the server terminal for startup errors and confirm port 5123 is free. Run from the project root with the virtual environment's Python. |
| A preset returns 401, 403 or 404 | Confirm the provider host, API base path, model ID, key and account access. Remove a duplicated `/chat/completions` suffix. |
| Chat works but tools fail | Check the model's tool-calling support, the selected workspace and any missing external executable. |
| Requests wait or return 429 | Review the provider's minimum interval, rate-limit cooldown and quota. Pause queued work before retrying. |
| Parallel mode will not start | Verify the `JEV` profile and its provider. Use single-agent mode while configuring the judge. |
| The browser tool cannot start | Install Chromium using the same virtual environment as McCode. For embedded controls, launch the desktop shell. |

## In development

> **These features are being tested separately.** The v1.0.3 downloads and the current public source do not include them. The names and workflows below may change before release.

### Show Me

Record how a feature should work by performing the steps once. For example, open a local test site, click **Add teammate**, enter a sample name, send the invitation and check that **Invite sent** appears.

That recording can become a Playwright test, a guided demo or a set of screenshots for a bug report. Replay it at phone and desktop widths to find the first step that breaks. Redact sensitive areas before sharing screenshots. Replay performs real actions on the selected test server, so use disposable accounts and sample data.

### Bot missions

Split a job into dependent steps and assign each step to a bot. Run independent steps together, pause for review, retry a failed step or branch the mission to try another approach. The Linux guest belongs to the bots. A new install action lets them add Alpine packages inside that guest. In testing, a bot installed `jq` and `tree` and used them again after a guest restart.

### Video tools

- **Director** generates short shots locally with Wan 2.1. Arrange up to 20 shots within a one-minute timeline, reuse completed shots, add captions and audio, and export with FFmpeg. Source frames are smaller than 1080p and are upscaled for delivery. CPU generation can take many minutes per shot.
- **Presenter** edits footage you have permission to use. Trim a take, normalize its audio, add a gentle camera push, cut to a product image and finish with a branded card. The vertical export is 1080 × 1920 at 24 fps.
- **GPU kit** packages a portrait, WAV recording and performance directions for a separate LTX rendering environment. It requires compatible hardware and model files. Full GPU rendering and presenter realism are still unverified.

## The 200-feature preview

[Open the full report with every row expanded](docs/FEATURES.md) or browse the groups below.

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

<details>
<summary>001–005 · Conversation review</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 1 | **Fault lines** | Spot places where instructions conflict with each other, then choose which requirement should win. |
| 2 | **Promise escrow** | Collect promises made during a chat, match them with proof, and track what is still owed. |
| 3 | **Counterfactual cut** | See which files, names, and later steps would change if one message were removed. |
| 4 | **Intent drift compass** | Check whether the conversation is drifting away from the goal you chose and notice side topics early. |
| 5 | **Question half-life** | Find unanswered questions, see how long they have been waiting, and prepare grouped follow-ups. |

</details>

<details>
<summary>006–010 · Context planning</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 6 | **Message packer** | Arrange the most important chat messages into an ordered handoff that fits within a size limit. |
| 7 | **Duplicate detector** | Find repeated paragraphs in a chat and remove copies so the handoff is shorter without losing meaning. |
| 8 | **Capacity planner** | Compare artificial intelligence models by whether your planned input and expected answer fit their memory limits. |
| 9 | **Semantic chunker** | Split pasted code or notes into overlapping sections that stay within the size limit you set. |
| 10 | **Chat distiller** | Condense a long chat while keeping requirements, decisions, file references, and the newest messages. |

</details>

<details>
<summary>011–015 · Project planning</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 11 | **Dependency DAG planner** | Map which tasks depend on others, find the longest chain, spot spare time, and catch loops. |
| 12 | **Monte Carlo forecaster** | Estimate a realistic range of finish dates from optimistic, expected, and pessimistic task timings. |
| 13 | **Sprint capacity assigner** | Assign work for a short work cycle using each person's skills, availability, vacations, and workload conflicts. |
| 14 | **Weighted feature priorities** | Rank possible features by changing what matters most and seeing which trade-offs stay strongest. |
| 15 | **Residual risk register** | Track risks, who owns them, how they will be reduced, and how much danger remains. |

</details>

<details>
<summary>016–020 · API contracts</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 16 | **Contract comparison** | Compare two documents that describe how services communicate, and list changes that could break existing users. |
| 17 | **TypeScript client** | Create ready-to-use code for calling a service, then inspect the operations it discovered. |
| 18 | **Schema inference** | Work out the expected shape of data by studying several example messages. |
| 19 | **Payload validator** | Check whether layered data follows the expected shape and see exactly where problems occur. |
| 20 | **Boundary fixtures** | Create valid and invalid sample data, then compare expected outcomes with what the checker reports. |

</details>

<details>
<summary>021–025 · Cross-chat analysis</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 21 | **Parallel universe merge** | Combine two separate work histories into one controlled handoff without losing important details. |
| 22 | **Translation stone** | Learn how two conversations use different names for the same things before translating instructions. |
| 23 | **Blindspot exchange** | Move useful risk checks from one conversation into another conversation that missed them. |
| 24 | **Failure fingerprint donor** | Match a new error with similar past failures and recover fixes that were tried nearby. |
| 25 | **Unfinished bridges** | Find work requested in one conversation but completed in another, then draft a way to connect them. |

</details>

<details>
<summary>026–030 · Logs and traces</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 26 | **Log Explorer** | Open mixed logs, filter them by importance and time, and save only the lines you need. |
| 27 | **Template Diff** | Group similar log messages and compare which patterns are new or more frequent than before. |
| 28 | **Trace Waterfall** | Check a chain of timed steps, see where time was spent, and find the slowest path. |
| 29 | **Stack Triage** | Group duplicate Python and JavaScript error traces so repeated reports are easier to review. |
| 30 | **SLO Budget** | Measure how much service failure is allowed, how fast it is being used, and when it may run out. |

</details>

<details>
<summary>031–035 · Test design and coverage</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 31 | **Pairwise designer** | Design a compact set of test combinations that still proves every chosen pair is covered. |
| 32 | **State planner** | Plan paths through a system's possible screens or situations so important changes between them are exercised. |
| 33 | **JUnit explorer** | Explore test results, inspect failures, spot unstable tests, and choose what to rerun. |
| 34 | **LCOV explorer** | Explore which lines and decision paths were exercised by tests, then compare changes between runs. |
| 35 | **Snapshot scrubber** | Hide values that change every run so snapshot comparisons show real differences instead of noise. |

</details>

<details>
<summary>036–040 · Visual design</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 36 | **Eyedropper & contrast matrix** | Test text and background color pairs for readability, then suggest nearby colors that are easier to read. |
| 37 | **Token dependency editor** | Check how design settings reference each other, find loops, compare themes, and export them for a webpage. |
| 38 | **Responsive grid simulator** | Try layout rules at different screen widths and see exactly where the page stops adapting correctly. |
| 39 | **Fluid type scale** | Create text sizes that smoothly adapt to screen width and preview how they round at each size. |
| 40 | **Cascade specificity debugger** | Explain which style rule wins when several rules affect the same element on a webpage. |

</details>

<details>
<summary>041–045 · Bot missions</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 41 | **Mission builder** | Run connected tasks with automated helpers while limiting how many work at once and checking results. |
| 42 | **Flight control** | Watch automated helpers progress, pause new assignments, resume work, or cancel active steps. |
| 43 | **Review inbox** | Review finished work, accept it, or send it back with feedback when it does not pass checks. |
| 44 | **Repair queue** | Retry failed work with a different helper or clearer instructions without repeating finished steps. |
| 45 | **Branch a mission** | Reuse accepted results and rerun only one branch of a larger job as its own mission. |

</details>

<details>
<summary>046–050 · Bot assignment</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 46 | **Task router** | Rank automated helpers for a task using skills, required tools, experience, workload, and exclusions. |
| 47 | **Team optimizer** | Choose a small specialist team that covers the work without booking anyone twice at the same time. |
| 48 | **Bus factor simulator** | See how assignments change if a helper, tool, or model becomes unavailable. |
| 49 | **Queue balancer** | Rebalance active work by adjusting durations, importance, capacity, and the order of waiting tasks. |
| 50 | **Model diversity** | Create competing teams without revealing which is which, compare overlap, and combine their results. |

</details>

<details>
<summary>051–055 · Team workflows</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 51 | **File ownership split** | Divide files among workers so each owns clear areas and only overlapping changes must wait. |
| 52 | **Contract-first build** | Agree how pieces will connect, build them in parallel, and then join their outputs. |
| 53 | **Reproduce-first bug hunt** | Reproduce a bug before diagnosing it, test competing explanations, and require proof it stays fixed. |
| 54 | **Blind estimation gate** | Collect independent estimates privately, reconcile big differences, and require a human decision before work starts. |
| 55 | **Locale consistency factory** | Use one shared glossary across languages, check translations both ways, and control release approval. |

</details>

<details>
<summary>056–060 · Bot training</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 56 | **Qualification exams** | Run private test cases and grade completed evidence by skill area. |
| 57 | **Instruction A/B tests** | Compare two versions of assignment instructions without revealing which is which, using manual scores. |
| 58 | **Capability passport** | Turn evidence of demonstrated skills into a record and create practice tasks for missing areas. |
| 59 | **Cross-training ladder** | Chain expert demonstrations, learner practice, and peer review into a training sequence. |
| 60 | **Feedback loop** | Turn feedback on finished work into rules that guide future coached steps. |

</details>

<details>
<summary>061–065 · Bot recovery</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 61 | **Failure clusters** | Group failed assignments by cause and retry selected failures with fixes aimed at each cause. |
| 62 | **Abandoned rescue** | Compare stopped attempts with newer completions and rebuild only the work still missing. |
| 63 | **Handoff surgeon** | Extract useful evidence and file paths, hide secrets, and prepare a compact handoff for a successor. |
| 64 | **Regression watch** | Track repeated outcomes over time and rerun old and new workers side by side when quality slips. |
| 65 | **Result verification** | Check saved results for required fields and correct structure, then prepare a reviewed repair job. |

</details>

<details>
<summary>066–070 · Recording and replay</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 66 | **Show Me recorder** | Demonstrate a workflow in a throwaway browser while recording what was clicked and checked. |
| 67 | **Take editor** | Reorder recorded actions, add checks, fix what page part each action points to, and share the recording as data. |
| 68 | **Live replay** | Repeat a recorded journey on your own copy of the site or app using fresh values and inspect failures. |
| 69 | **Viewport matrix** | Replay the same journey at several screen widths to find where it stops working. |
| 70 | **Frame redaction** | Hide private information across captured screens and create a flattened copy for sharing. |

</details>

<details>
<summary>071–075 · Interactive demos</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 71 | **Screenshot tour** | Build an interactive screenshot tour with editable clickable areas and a file others can open. |
| 72 | **Practice simulator** | Turn recorded actions into a scored practice course where people aim and click. |
| 73 | **Path branching demo** | Combine different recorded paths into one choose-your-path web demonstration with each branch checked. |
| 74 | **Timed stage show** | Present screenshots as a timed sequence with highlights, captions, motion, and controls for jumping around. |
| 75 | **Visual field manual** | Crop annotated before-and-after details into a printable illustrated guide. |

</details>

<details>
<summary>076–080 · Browser tests</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 76 | **Playwright compiler** | Turn a demonstration into a repeatable check that runs in a web browser with clearly stated starting data. |
| 77 | **Variant matrix** | Generate combinations of extreme and unusual input values, then package repeatable checks for catching future breakage. |
| 78 | **Differential replay** | Run the same journey against two versions and report meaningful differences at chosen checkpoints. |
| 79 | **Repro minimizer** | Shrink a failing example step by step while keeping the failure intact. |
| 80 | **Accessibility twin** | Create a keyboard-only browser check and report whether important controls can be reached. |

</details>

<details>
<summary>081–085 · User journeys</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 81 | **Route atlas** | Build a clickable map of screens and movements between them, including how often each path occurs. |
| 82 | **Journey synthesizer** | Piece together missing user journeys from observed starting points, endings, and approved bridge segments. |
| 83 | **Fork cost profiler** | Compare alternate demonstrations by cost and shared steps, then choose reusable segments. |
| 84 | **Interaction refactoring** | Turn repeated interaction patterns into reusable building blocks for checking web pages automatically. |
| 85 | **Coverage cartographer** | Find screen and action combinations that were never exercised, then export the shortest useful paths. |

</details>

<details>
<summary>086–090 · Visual review</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 86 | **Screenshot redlining brief** | Draw evidence boxes over screenshots and export an annotated brief a builder can follow. |
| 87 | **Screenshot wireframer** | Turn selected screenshot regions into editable layers that adapt to screen size, then export a prototype. |
| 88 | **Motion contract editor** | Attach timing and movement rules to screen elements, preview them, and export formatting rules that respect reduced motion. |
| 89 | **Responsive contradiction explorer** | Compare element positions across screen widths, find layout conflicts, and generate concrete style fixes. |
| 90 | **Region frame compare** | Compare matching regions across aligned images using chosen sensitivity, color-coded difference maps, grouped differences, and a report. |

</details>

<details>
<summary>091–095 · Code from recordings</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 91 | **State machine** | Condense recorded interactions into a small offline program with clear rules for uncertain choices. |
| 92 | **Progressive form** | Rebuild a multi-step form with editable rules and offline data submission. |
| 93 | **React component** | Create a reusable piece of screen behavior that follows the stages seen in the interaction. |
| 94 | **CLI compiler** | Turn a recorded journey into a branching, text-based program written in the Python language. |
| 95 | **Conversational twin** | Create an offline chat prototype with structured answers, corrections, undo, and checkpoints. |

</details>

<details>
<summary>096–100 · Product storytelling</summary>

| # | Feature | What it does |
| ---: | --- | --- |
| 96 | **Decision comic** | Turn a recording into numbered storyboard panels with dialogue supported by evidence. |
| 97 | **Mute test kit** | Build anonymous comparisons of design variants and remove duplicate participant votes. |
| 98 | **Find-the-bug simulator** | Create a navigation challenge that asks participants to find a deliberately different outcome. |
| 99 | **Proof release notes** | Write launch notes whose claims link directly to evidence moments in selected recordings. |
| 100 | **Rehearsal teleprompter** | Sync narration, cues, captions, timing limits, and rehearsal controls for an offline presentation. |

</details>

### Innovation Hub · 101–200

<details>
<summary>101–110 · Reality Capsules</summary>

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

</details>

<details>
<summary>111–120 · Creation Studio</summary>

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

</details>

<details>
<summary>121–130 · Localization Lab</summary>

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

</details>

<details>
<summary>131–140 · Agent instructions</summary>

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

</details>

<details>
<summary>141–150 · Design and implementation review</summary>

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

</details>

<details>
<summary>151–160 · Color Lab</summary>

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

</details>

<details>
<summary>161–170 · Time Travel</summary>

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

</details>

<details>
<summary>171–180 · Planning and collaboration</summary>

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

</details>

<details>
<summary>181–190 · Harness Gym</summary>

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

</details>

<details>
<summary>191–200 · Release and project tools</summary>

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

</details>

## Building the Windows packages

See the [packaging instructions](packaging/README.md) for the runtime layout, launcher and installer build.

## Contributing

Changes to providers, accessibility, tests and documentation are welcome. Include a minimal reproduction, expected behavior and the checks you ran. Replace identifying details with synthetic examples. Never attach a live configuration, vault, private notebook or full chat database.

The Python service lives in [mccode/](mccode/), the browser UI in [web/](web/), and the trial engine in [mccode/harness2/](mccode/harness2/). Run checks from the repository root with Node.js available for JavaScript syntax validation.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --check web/app.js
```

## License

McCode² is available under the [MIT License](LICENSE). Third-party dependencies, services and model weights retain their own terms.
