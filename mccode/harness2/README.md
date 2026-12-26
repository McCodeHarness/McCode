# Harness² in McCode

Adapted Propose–Probe–Compose orchestration and mission text from
`reference/harness2` (Copyright 2026 Google LLC, Apache-2.0; see that repository's
LICENSE). The upstream prompt copyright/license header is retained.

Interactive chat uses `parallel`: three independent solution trials start from
the same source snapshot concurrently, then a read-only judge compares anonymous
deliverables and recorded check results. Only the chosen files are applied.
All three trials use the model selected in the chat composer. Selection uses a
configured profile whose ID or display name is `JEV` when one exists; otherwise
it falls back to the selected chat model. The hub presents the trials as
`Trial 1 - Manny`, `Trial 2 - Moe`, and `Trial 3 - Jack`, with the selector shown
as `Jev · Decision maker` (the required JEV model profile), while retaining stable
internal rollout IDs for saved evidence.
Previously learned harness trees are reused; selection evidence is saved without
putting a separate reflection agent on the response path. This is a latency-focused
adaptation, rather than the full research training cycle on every chat message.
The default limits are 24 model/tool turns and 300 seconds per solver, eight turns
and 60 seconds for selection, and 480 seconds for the complete cycle. These are
ceilings, not expected response times. Provider cooldowns still count toward them.

Interactive trials use a completion grace period: after the first valid result,
remaining trials get up to 30 seconds; after two valid results, that window
shrinks to at most 10 seconds. The deadline never extends, canceled trials are
drained, and unfinished files are excluded from selection. Short text-only
answers use one compact comparison call (or exact-answer consensus) instead of
a file-browsing judge. Results with command evidence retain the full review.
Interactive provider calls yield on cooldowns longer than 15 seconds; the judge
uses a five-second wait budget and one request attempt. Provider quotas remain
respected; another candidate can proceed instead of waiting behind that route.

Visible trial messages, tool calls/results, and provider waits stream into the
chat and are restored from saved events on reopening. Private model reasoning is
not displayed. Verify the UI with `scripts/verify_progress_ui.py` and a live
three-trial repair with `scripts/verify_harness2_parallel.py`.

`seq` carries compose checkpoints through successive rounds; `agg` independently
proposes invariant/domain candidates, probes each, then independently composes
final harnesses. All rollouts use **one task-start source snapshot**. Trial
workspaces are retained with their run evidence. Editors see
trajectories and complete produced files; final selection sees anonymous replies,
complete produced files and the common source, **never trajectories or harnesses**.
Proposers, composers and reflectors also receive the common source under
`context/source/`. Every deliverable includes `STATUS.json` with success,
failure and elapsed-time evidence and `CHECKS.json` with recorded terminal and
Python arguments, exit codes, and stdout. Blind selection can inspect `CHECKS.json`
without receiving trajectories or harnesses; rollout failures also appear in
trajectories.
Selection failure does not arbitrarily adopt a candidate. Evidence-supported
reflection and adopted harnesses persist in a mode/domain experience library.

## Capability boundary

This deployment supports file/artifact tasks, **not an OS sandbox**. Agent wiring
must choose `runtime.RestrictedRuntime` whenever `_h2_restricted` is present, use
its `schemas()`, and route **every** tool call through `run()` (including hallucinated
MCP/internal tools). Trial solvers use McCode's normal tool runtime: terminal commands,
Python, builds and tests, MCP, browser and desktop control, subagents, and hooks are
available when applicable. Solvers should run relevant checks and preserve their actual
test or build evidence in the trial record. The proposer, composer, selector, and
reflector stay in the scoped-file evidence runtime; their component and evidence
boundaries remain enforced.

Runtime policy:

* Trial solver: normal McCode tools in its temporary snapshot workspace.
* Proposer/composer: `{"writable": ["context/harness"]}`; only surface paths.
* Selector/reflector: `{"writable": []}`; read-only.
* `_h2_max_rounds`: bounded model/tool iterations; agent must consume this value.
* `_h2_stage_timeout`: engine-enforced per-session wall timeout.

Paths must be canonical relative paths; absolute paths (including Windows drive
paths), traversal, device names, alternate data streams, symlinks and junctions
are rejected. An independent local process racing path checks is outside this
application-level boundary. Application limits are not kernel-enforced quotas.

Snapshots exclude `.git`, `.venv`, `venv`, `node_modules`, `__pycache__`, `dist`,
`build`, `data`, `.pytest_cache`, `temp`, and `reference`. Symbolic links and
Windows reparse points are omitted from the snapshot and inventory. Eligible files above 20 MiB,
5,000 files, or 300 MiB total **fail clearly** rather than silently producing an
empty snapshot. Text tools support UTF-8 files up to 1,000,000 bytes; no binary
execution or file deletion tool. Snapshot copying is not an atomic filesystem
snapshot: changes detected during copying fail the run.

Apply-back checks hashes of every changed destination against task-start contents
before any writes, preserves backups, rejects unsafe paths, and atomically replaces
each file. It is not a multi-file filesystem transaction or a lock against other
processes; a concurrent external writer during commit remains a limitation.
Generated, cache, and dependency directories are excluded from the changed-file
set.

Settings under `harness2`: `k` 1–4 (interactive default 3), `mode` parallel/seq/agg,
`max_rounds` 1–100, `stage_timeout` 1–600 seconds, `run_timeout` 1–7200 seconds, optional
solver/improver/selector profiles, `classify`, `reflect`. Cancellation propagates
to child calls. Harness² is McCode's permanent workflow for messages and
follow-ups; Goal mode is compatible with it. Bounded turns, stage
and run timeouts, and apply-back conflict checks remain in effect.

Run ` .venv\Scripts\python scripts\verify_harness2.py --mode seq` (or `agg`)
for a live model smoke check in a synthetic workspace. It checks the applied
file contents and rejects silent stage fallbacks. Reports and isolated lessons
are stored under `data/harness2/validation/`, outside the production library.
