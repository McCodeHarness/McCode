<p align="center">
  <img src="docs/box.png" width="720" alt="McCode² software box">
</p>

# McCode²

**Local and remote. Open and closed models.**

McCode² is a Windows coding workspace. Pick a model, point it at a project, and follow the work from the first prompt through the terminal output and Git diff. Use a local model server or an OpenAI-compatible API. For a second opinion, Harness² can run several attempts on separate copies of your project and have a judge compare the results.

[Install](#install-on-windows) · [Connect a model](#connect-a-model) · [Harness²](#how-harness²-works) · [Feature guide](#feature-guide) · [Troubleshooting](#troubleshooting) · [License](#license)

## Install on Windows

Use a standard Windows account, Git, PowerShell and 64-bit Python 3.14. The desktop shell uses PySide6 and Chromium. Windows-specific dependencies include pywin32. You can also download the source ZIP from GitHub, extract it and start at the virtual environment step in the project folder.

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
| Local open-weight models | Start an OpenAI-compatible server such as Ollama. For a default local Ollama installation use `http://127.0.0.1:11434/v1` and a model tag installed on your machine. Change the preset if your tag differs. |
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

For a quick edit, use the single agent. For a change where two implementations might both look plausible, enable **Harness²** and give the trials a way to demonstrate success.

> Fix the date parser so it rejects impossible calendar dates. Preserve the documented input formats. Add a regression test for a leap year and one for an invalid day. Run the parser suite and show the result.

1. In **Settings & models**, configure a model profile named `JEV` for the parallel decision maker. The judge can be a chat profile or the supported TypeSafe System One integration.
2. Choose the solver in the composer. The default parallel setup runs three trials using the selected model against copies of the same starting workspace.
3. The judge compares anonymous results. Check the selected answer, files and recorded command evidence. The apply step checks for conflicting workspace edits and backs up files it replaces.
4. Inspect the resulting Git diff and rerun important checks in the original project. If application fails, inspect the run record before retrying.

The [engine](mccode/harness2/engine.py) also supports sequential refinement (`seq`) and candidate aggregation (`agg`). These modes can propose changes to the agent's procedure and domain instructions, test candidate combinations, and retain lessons from past runs. They leave model weights unchanged.

**Budget for multiple requests.** Each trial can issue several model calls. Goals, retries, judging, reflection and delegated work can add more. Separate file copies do not isolate actions on the desktop, network or external services. Keep deployments and other one-time actions out of comparative trials.

## Feature guide

### Chat and workflow

| Control | What it does |
| --- | --- |
| Streaming and reconnect | Follow active work, stop a run, reopen saved conversations and catch up after a lost connection. Errors and fallback notices stay with the chat. |
| Queue and steering | During a run, **Enter** queues a follow-up. **Ctrl+Enter** steers active work at a model or tool boundary. Edit, reorder, pause, resume or remove pending work. |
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
- **Remote development** includes saved SSH connections, remote commands and SFTP listing, upload and download.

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

### Voice, devices and private tools

- **Dictation** supports Windows speech recognition, browser speech and provider transcription. Optional VoiceStudio integration adds voice listing, synthesis and transcription through a separately installed backend.
- **Phone companion** pairing mirrors chat activity while execution stays on the host PC. The gateway uses port 5124 and separate pairing settings. Treat a paired device as access to the host. Keep pairing codes private and use a trusted network.
- **Vault** uses Windows DPAPI for saved vault entries, including passwords, addresses, cards and SSH connections. It supports password CSV import and origin-matched autofill. Protect plaintext exports separately.
- **Clipboard PGP** integrates with GnuPG for encryption, decryption, signing and verification using your own keys.

## Local data and privacy

The application runs locally. Hosted inference, vision, transcription, cloud runtimes and remote tools can send content outside your computer. Check recipients before attaching files, screenshots or logs.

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

## Contributing

Changes to providers, accessibility, tests and documentation are welcome. Include a minimal reproduction, expected behavior and the checks you ran. Replace identifying details with synthetic examples. Never attach a live configuration, vault, private notebook or full chat database.

The Python service lives in [mccode/](mccode/), the browser UI in [web/](web/), and the trial engine in [mccode/harness2/](mccode/harness2/). Run checks from the repository root with Node.js available for JavaScript syntax validation.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --check web/app.js
```

## License

McCode² is available under the [MIT License](LICENSE). Third-party dependencies, services and model weights retain their own terms.
