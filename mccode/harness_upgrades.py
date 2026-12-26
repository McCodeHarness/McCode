"""Executable catalog of advanced harness methods.

The catalog is intentionally data-driven: tool schemas, agent manuals, API validation
and tests all use the same definitions.  Methods are grouped by the part of the
harness they extend rather than by novelty or release date.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Iterable


@dataclass(frozen=True)
class UpgradeMethod:
    id: str
    family: str
    number: int
    action: str
    title: str
    summary: str
    use_cases: tuple[str, ...]
    cleanup: str


FAMILY_META = {
    'context': {
        'tool': 'context_engine',
        'surface': 'Context and code intelligence',
        'cleanup': 'Call context_engine(action="cleanup") when finished. It releases disposable index/scratch artifacts while preserving repo maps, memory notes, plans, and handoff files you deliberately saved.',
    },
    'execution': {
        'tool': 'execution_guard',
        'surface': 'Execution safety and permissions',
        'cleanup': 'Call execution_guard(action="cleanup") when finished. It stops only shells/jobs started through the guard and leaves policy, approval, audit, and snapshot evidence in place.',
    },
    'observability': {
        'tool': 'observability',
        'surface': 'Tracing, audit, and recovery',
        'cleanup': 'Call observability(action="cleanup") when finished. It flushes local trace state and can export evidence before pruning expired transient spans; durable audit and effect ledgers remain available.',
    },
    'orchestration': {
        'tool': 'orchestration',
        'surface': 'Planning and agent coordination',
        'cleanup': 'Call orchestration(action="cleanup") when finished. It removes only scratch trial workspaces created by the orchestrator and leaves plans, ledgers, reflections, and skill records intact.',
    },
    'verification': {
        'tool': 'verification_lab',
        'surface': 'Evaluation and release verification',
        'cleanup': 'Call verification_lab(action="cleanup") when finished. It removes temporary patch/mutation workspaces and transient run state while preserving suites, reports, and regression evidence.',
    },
}

CONTEXT = [
('budget_create','Sectioned context budget','Allocate explicit token budgets to system instructions, repository context, memory, tool output, history, and the user request before a model call.'),
('budget_apply','Loss-aware context fitting','Fit oversized context sections into their budgets while preserving instructions, active goals, recent turns, and high-signal edges instead of truncating blindly.'),
('repomap_build','Tree-sitter-style repository map','Extract Python and JavaScript symbols, imports, classes, and functions into a compact ranked map of the workspace.'),
('repomap_render','Budgeted repository-map rendering','Render the repository map with scope elision and binary budget fitting so an agent sees the most important signatures within a token limit.'),
('manifest_build','Content-hash workspace manifest','Fingerprint files and metadata so later indexing, retrieval, and verification work can reprocess only what changed.'),
('manifest_diff','Incremental change detector','Compare a current workspace with a saved content-hash manifest and report added, removed, modified, and unchanged files.'),
('bm25_index','Lexical retrieval index','Build a local BM25-style inverted index over source files with path, line, and token metadata.'),
('bm25_search','Ranked lexical code search','Query the lexical index with ranking, snippets, and file scores rather than scanning every file for each question.'),
('chunk_index','AST-aligned chunk index','Split Python and JavaScript source into function/class aligned retrieval chunks instead of arbitrary fixed-size windows.'),
('chunk_search','Focused chunk retrieval','Find the most relevant code chunks for a natural-language or identifier query using lexical overlap and structural metadata.'),
('fusion_rank','Reciprocal-rank fusion','Combine lexical, structural, recency, and path rankings into one stable ordering without depending on a remote embedding service.'),
('recency_boost','Change-aware result ranking','Boost files that are central to recent edits while keeping older authoritative files discoverable.'),
('agreement_check','Multi-view agreement gate','Detect when independent lexical, structural, and recency rankings agree strongly enough to skip a more expensive search step.'),
('mmr_select','Redundancy-aware selection','Select diverse evidence chunks with maximal-marginal-relevance style deduplication so near-duplicates do not crowd the prompt.'),
('rerank_keywords','Local evidence reranker','Rerank retrieval candidates using identifier, phrase, path, and symbol overlap with explainable per-feature scores.'),
('symbol_graph_build','Deterministic symbol graph','Build a SQLite-backed graph of definitions, references, imports, containment, calls, and inheritance relationships.'),
('symbol_refs','Reference lookup','Find references to a function, class, route, or variable with file and line evidence.'),
('symbol_defs','Definition lookup','Locate exact definitions for a symbol and distinguish local definitions from imports or similarly named objects.'),
('impact_radius','Dependency impact radius','Estimate which files, tests, routes, and UI surfaces may be affected by changing a symbol or file.'),
('context_compose','Cache-aware prompt composition','Assemble stable instructions and repository context before volatile request-specific material so provider prefix caching can work.'),
('cache_breakpoints','Prompt-cache breakpoint planner','Mark stable and volatile prompt sections and recommend where cache breakpoints belong for supported providers.'),
('cache_health','Prompt-cache health analysis','Measure reuse, changing-prefix length, estimated cache hit rate, and actions that accidentally invalidate caching.'),
('token_ledger','Per-section token ledger','Count and persist estimated token use by context section for each request so cost and pressure are visible.'),
('context_pressure','Context runway analysis','Estimate remaining context runway, burn rate, and when compaction or delegation is likely to be required.'),
('compression_plan','Selective compression plan','Decide which context classes may be compressed, which must remain verbatim, and how much each class may shrink.'),
('compact_history','Structured history compaction','Compact older turns into a deterministic state summary while preserving recent messages, open tasks, errors, and decisions.'),
('tool_result_clear','Stale tool-result clearing','Replace old re-callable tool outputs with compact placeholders while retaining the call record and enough metadata to repeat the call.'),
('clash_detect','Context contradiction detector','Flag contradictory instructions, stale assumptions, and superseded facts that should be removed rather than appended around.'),
('memory_write','Durable agent memory note','Write a concise project or user-preference memory note with tags, provenance, confidence, and review time.'),
('memory_search','Relevant memory retrieval','Retrieve memory notes by tags, keywords, workspace, and recency without loading the entire memory store.'),
('memory_prune','Memory hygiene review','Find duplicate, stale, contradicted, or overly broad memory notes and produce a safe review plan.'),
('skill_index','Progressive skill index','List available skill and guide metadata cheaply so full instructions load only when the matching task appears.'),
('plan_write','Durable structured plan','Write a checkbox plan with acceptance criteria, file ownership, risks, and verification steps that survives compaction.'),
('plan_status','Plan completion analysis','Parse a structured plan and report completed, active, blocked, and unverified items.'),
('handoff_create','Clean session handoff','Create a compact handoff containing objective, current state, important files, commands, failures, decisions, and next steps.'),
('handoff_resume','Handoff-aware session resume','Load a handoff and produce a resume checklist that prevents repeated exploration and premature completion.'),
('retrieval_pipeline','One-call hybrid retrieval','Run manifest-aware indexing, lexical search, structural expansion, fusion, deduplication, and rendering in one operation.'),
('context_snapshot','Context composition snapshot','Capture a shareable snapshot of what entered a model request, including section sizes, hashes, provenance, and omissions.'),
('index_freshness_check','Index freshness gate','Compare saved repository-map, retrieval-index, and manifest fingerprints with current file hashes so stale context is rebuilt before it misleads the agent.'),
('cleanup','Context-engine cleanup','Release disposable index/scratch artifacts while preserving repo maps, memory notes, plans, handoffs, and deliberate context snapshots.'),
]

EXECUTION = [
('policy_create','Executable permission policy','Create a local policy covering tool rules, writable paths, denied reads, network destinations, approval requirements, and autonomy mode.'),
('policy_evaluate','Policy decision engine','Evaluate a proposed tool call against allow/ask/deny rules with a clear reason, matched rule, and required approval scope.'),
('permission_mode_set','Runtime permission-mode control','Select manual, accept-edits, plan, auto, dont-ask, or bypass behavior for a session while recording who changed it.'),
('permission_mode_get','Permission-mode inspection','Read the active mode, its meaning, expiration, and the safeguards still enforced.'),
('rule_add','Scoped permission-rule authoring','Add a durable or session-scoped permission rule for a tool, command pattern, path, or network destination.'),
('rule_remove','Permission-rule retirement','Disable or remove a permission rule after showing what it matched and whether it was session or user scoped.'),
('rules_list','Permission-rule audit','List effective rules with precedence, scope, creation provenance, and examples of actions they affect.'),
('path_scope_check','Filesystem scope enforcement','Check whether a read or write path is inside allowed workspace boundaries or blocked by a denied sensitive-location rule.'),
('command_risk_classify','Shell-command risk classifier','Classify commands as read-only, mutating, destructive, networked, credential-sensitive, or externally visible with matching evidence.'),
('network_domain_check','Network egress authorization','Check a URL or domain against an egress allowlist and determine whether a first-use prompt is required.'),
('lethal_trifecta_check','Dangerous capability combination check','Detect simultaneous access to private data, untrusted content, and outbound communication so the combination can be gated.'),
('secret_redact','Secret-aware text redaction','Redact tokens, keys, passwords, cookies, connection strings, and common credential shapes before text is logged or sent to a model.'),
('output_sanitize','Terminal-output sanitization','Remove or escape control sequences, terminal manipulation, and instruction-like hidden content before rendering or reuse.'),
('schema_validate','Strict tool-schema validation','Validate JSON-schema shaped tool arguments with additional-properties rejection and clear field-level errors.'),
('schema_pin','Tool-definition pinning','Pin a complete tool schema and description by cryptographic hash so approval behavior cannot silently change.'),
('schema_diff','Tool-definition drift review','Compare a live tool definition with its pinned hash/schema and explain every semantic difference.'),
('tool_poison_scan','Tool-description poisoning scan','Scan tool descriptions and schemas for hidden instructions, prompt-injection phrases, misleading capabilities, and risky permission claims.'),
('job_launch','Tracked process launch','Launch a process with captured output, metadata, optional resource class, and a process-tree cleanup handle.'),
('job_status','Tracked process status',"Inspect a tracked job's state, runtime, exit code, output tail, command, and child-process information."),
('job_stop','Process-tree termination','Stop a tracked job and its child processes using escalation and verification rather than killing only the launcher.'),
('job_list','Tracked job inventory','List active and finished jobs with ownership, workspace, command fingerprints, and cleanup recommendations.'),
('job_cleanup','Orphaned job cleanup','Reap finished handles and stop still-running jobs that were created by the guard for a finished or abandoned session.'),
('resource_limits','Process resource policy','Describe and apply practical memory, CPU, process-count, and runtime limits using Windows Job Object facilities when available.'),
('persistent_shell_open','Persistent shell session','Open a named PowerShell, cmd, or Python shell session that preserves working directory and environment across calls.'),
('persistent_shell_send','Persistent shell input','Send a command to a named shell session without losing session state.'),
('persistent_shell_read','Persistent shell output','Read incremental output and completion state from a named shell session.'),
('persistent_shell_close','Persistent shell cleanup','Close a named shell session and verify its process tree is gone.'),
('action_batch_validate','Batched computer-action validation','Validate an ordered batch of GUI/browser/shell actions, isolate irreversible steps, and decide which individual actions need approval.'),
('approval_request','Durable approval request','Create a structured approval card containing exact action, risk, scope, alternatives, expiration, and decision options.'),
('approval_decide','Approval decision recorder','Record allow, deny, or remember-scope decisions with actor, reason, timestamp, and expiration.'),
('approval_list','Pending approval inventory','List pending, expired, and remembered approvals with the exact actions waiting for the user.'),
('effect_contract','Side-effect contract builder','Describe a mutating operation with effect id, idempotency key, reversibility class, preconditions, postconditions, and compensation hints.'),
('idempotency_key','Stable idempotency key','Derive a stable operation key from tool, canonical arguments, workspace, and intent so retries do not duplicate effects.'),
('workspace_snapshot','Pre-action workspace snapshot','Capture a lightweight restorable snapshot or file manifest before a risky mutation.'),
('rollback_preview','Rollback impact preview','Show exactly which files and recorded effects would be reverted before any rollback is attempted.'),
('egress_allowlist_set','Network egress allowlist management','Set or update approved network domains with scope, expiry, and provenance.'),
('credentials_inject','Scoped credential injection plan','Prepare a redacted environment-variable injection plan for a subprocess without exposing secret values to the parent or logs.'),
('sandbox_plan','Windows isolation plan','Produce the strongest available local isolation plan: workspace ACLs, AppContainer/Job Object options, WSL/container fallback, and honesty about boundaries.'),
('trifecta_session_scan','Session capability audit','Audit configured tools, vault access, browser/network ability, and workspace scope for dangerous combinations.'),
('cleanup','Execution-guard cleanup','Stop guard-owned jobs/shells, clear expired approvals, and report exactly what was cleaned or intentionally preserved.'),
]

OBSERVABILITY = [
('trace_start','Run trace creation','Start a root trace for a user request, agent run, evaluation, or maintenance workflow with metadata and parent linkage.'),
('trace_end','Run trace completion','Close a trace with status, duration, token/cost totals, error class, and terminal summary.'),
('span_start','Structured span creation','Start a child span for a model call, tool call, retrieval, edit, test, approval, handoff, or UI-visible step.'),
('span_end','Structured span completion','Finish a span with status, duration, output digest, error information, and custom attributes.'),
('span_event','Point-in-time span event','Attach a timestamped event such as retry, compaction, cache hit, approval wait, or recovery action to an active span.'),
('trace_get','Trace retrieval','Load one trace with spans, events, metrics, linked artifacts, and parent/child relationships.'),
('trace_tree','Causal trace tree','Render a compact tree that shows orchestration, delegation, tool calls, approvals, and verification in causal order.'),
('trace_search','Trace query','Search traces by session, agent, model, tool, error class, status, time range, or artifact hash.'),
('run_manifest_create','Reproducible run manifest','Record repository state, package versions, model/profile, prompt/tool hashes, settings classes, workspace, and environment summary.'),
('run_manifest_finish','Run manifest completion','Finish a manifest with outcome, verification commands, cost, latency, files changed, and evidence links.'),
('run_manifest_get','Run manifest inspection','Load a manifest and redacted environment/settings data needed to understand or reproduce a run.'),
('run_list','Run inventory','List traces and manifests with status, duration, cost, model, workspace, and failure labels.'),
('metric_record','Numeric telemetry point','Record counters, gauges, timings, token counts, cache hits, and cost estimates with dimensions.'),
('metrics_summary','Telemetry aggregation','Aggregate metrics by model, tool, workspace, agent, feature, error class, and time bucket.'),
('token_usage_record','Token and cache accounting','Persist prompt/completion/cached token counts, cache-hit rate, cost inputs, and model substitution details.'),
('cost_estimate','Cost and latency estimate','Estimate dollar cost only when prices are configured, while always reporting tokens, latency, and confidence.'),
('latency_waterfall','Latency waterfall analysis','Build a chronological waterfall of model, retrieval, tool, approval, test, and idle time.'),
('error_classify','Error normalization','Classify raw exceptions and command failures into stable actionable error classes with examples.'),
('failure_label','Failure-taxonomy labeling','Label a trajectory with machine-actionable failure modes such as lost context, repeated action, ignored evidence, or missing verification.'),
('loop_detect','Repeated-action loop detector','Detect repeated equivalent tool calls, unchanged arguments, repeated errors, or cyclic plan updates.'),
('stagnation_detect','No-progress detector','Detect unchanged diffs, unmet acceptance criteria, repeated failed tests, and token spend without progress.'),
('effect_log_intent','Durable effect intent','Write the intended side effect before execution so crashes can be reconciled without blind retries.'),
('effect_log_attempt','Effect attempt marker','Record that a side effect was attempted, including process, command, idempotency key, and start time.'),
('effect_log_observe','Effect observation','Record observed evidence about whether the side effect happened, partially happened, or failed.'),
('effect_log_resolve','Effect resolution','Mark an effect completed, compensated, abandoned, escalated, or uncertain with evidence and actor.'),
('effect_reconcile','Crash effect reconciliation','Inspect unresolved effects after restart and produce a probe/resume/compensate/escalate plan.'),
('checkpoint_create','Workflow checkpoint','Create a checkpoint at a meaningful boundary with run state, plan state, file manifest, and resume metadata.'),
('checkpoint_list','Checkpoint inventory','List checkpoints with labels, age, size, run linkage, and restoration risk.'),
('checkpoint_restore','Checkpoint restoration','Restore non-destructive workflow state from a checkpoint after previewing file differences and unresolved effects.'),
('checkpoint_fork','Checkpoint branching','Fork a checkpoint so an alternate plan or trial can continue without overwriting the original trajectory.'),
('replay_record','Deterministic replay recording','Record model/tool responses and inputs needed for a deterministic replay fixture.'),
('replay_compare','Replay divergence analysis','Compare two runs or replays by actions, outputs, files, cost, and first meaningful divergence.'),
('audit_append','Hash-chained audit record','Append a redacted, sequenced, hash-linked audit event at the enforcement point.'),
('audit_verify','Audit-chain verification','Verify audit ordering, hashes, sequence continuity, and tamper evidence.'),
('audit_export','Audit evidence export','Export audit events with signatures, verification script, redaction report, and chain head.'),
('otel_export','OpenTelemetry-shaped export','Export spans and metrics in an OTLP-inspired JSON structure suitable for local tracing tools.'),
('trace_anonymize','Trace redaction/export','Produce a shareable trace copy with secrets, credentials, personal paths, and sensitive payloads redacted.'),
('session_link','Cross-session causality link','Link related chats, subagents, schedules, trials, and approval sessions into one causal graph.'),
('dashboard_summary','Operations dashboard data','Summarize active runs, failure classes, cost/latency, cache health, approvals, checkpoints, and recovery work.'),
('cleanup','Observability cleanup','Flush trace state, optionally export evidence, close handles, and prune only explicitly expired transient telemetry.'),
]

ORCHESTRATION = [
('task_packet_create','Bounded worker task packet','Create a compact assignment packet with objective, allowed files, forbidden actions, acceptance criteria, tests, artifacts, and provenance.'),
('task_packet_validate','Task-packet validation','Validate that an assignment is bounded, enforceable, testable, and free of contradictory or missing ownership instructions.'),
('role_template_list','Agent role catalog','List planner, implementer, test designer, runner, reviewer, recovery supervisor, and research roles with permissions and use cases.'),
('role_prompt_build','Scoped role prompt','Build a role-specific prompt fragment that includes only the authority, context, output contract, and restrictions needed.'),
('delegator_plan','Delegator strategic plan','Convert a goal into delegable units with dependency edges, ownership boundaries, verification gates, and escalation criteria.'),
('worker_assignment','Clean-context worker assignment','Prepare a fresh-context worker assignment that carries the specification without polluted debugging history.'),
('handoff_contract','Structured agent handoff','Create a handoff contract containing artifacts, evidence, open questions, constraints, and acceptance checks for the next role.'),
('fresh_context_filter','Context pollution filter','Select the minimum stable facts and artifacts a worker needs while excluding abandoned hypotheses and noisy failed attempts.'),
('progressledger_update','Progress-ledger update','Update a durable orchestration ledger with completed work, current state, blockers, evidence, and next actions.'),
('progressledger_read','Progress-ledger review','Read the ledger in a compact form suitable for a delegator or a resumed session.'),
('todo_dependency_graph','Task dependency graph','Convert a checklist into a dependency graph with critical path, parallelizable nodes, and cycle detection.'),
('wave_schedule','Parallel wave scheduler','Schedule independent tasks into bounded parallel waves without violating file ownership or dependency edges.'),
('parallel_plan','Parallel execution plan','Plan isolated trials, their workspace strategy, selection method, budget, and merge/review path.'),
('trial_workspace_create','Isolated trial workspace','Create an isolated copy/worktree-like scratch workspace for a trial and record its provenance.'),
('trial_workspace_merge','Trial merge preview','Compare a trial workspace with the original and produce a merge plan with conflicts, file ownership, and verification steps.'),
('trajectory_summary','Trajectory distillation','Compress a trial or agent trajectory into hypotheses, actions, evidence, failures, cost, and reusable lessons.'),
('tournament_compare','Pairwise trial comparison','Compare two candidate trajectories or patches using explicit rubric scores and evidence rather than a single opaque number.'),
('pairwise_judge_input','Judge packet construction','Build an anonymous pairwise judging packet with candidate labels, evidence, constraints, and prohibited comparison criteria.'),
('best_of_n_select','Candidate selection analysis','Select the best candidate from multiple trials with tie detection, cost normalization, and confidence notes.'),
('reflection_write','Verbal reflection memory','Store a concise failure or success reflection linked to evidence, scope, and future trigger conditions.'),
('reflection_retrieve','Relevant reflection retrieval','Retrieve only reflections relevant to the current task, error, file type, tool, or role.'),
('behavior_rule_add','Behavioral rule capture','Turn accepted review feedback into a versioned behavioral rule with scope, examples, and validation method.'),
('behavior_rules_relevant','Behavioral rule injection','Select relevant behavioral rules and checklist items without flooding the prompt.'),
('behavior_rule_conflict','Behavioral rule conflict check','Detect contradictory, duplicated, overbroad, stale, or unverifiable accumulated rules.'),
('skill_save','Validated skill capture','Save a reusable procedure or code pattern with applicability conditions, verification evidence, and cleanup notes.'),
('skill_retrieve','Skill retrieval','Find relevant saved skills by task, tools, file types, and prior success without loading every procedure.'),
('capability_registry_update','Agent capability registry','Record what each agent/profile/role can do, cost/latency history, success evidence, and restrictions.'),
('capability_route','Capability-aware assignment routing','Choose the cheapest suitable role/model for a task using explicit capability evidence and risk requirements.'),
('model_route','Heuristic model routing','Route simple retrieval, formatting, implementation, review, or difficult debugging work across configured profiles with reasons.'),
('cascade_decide','Model cascade decision','Decide whether a cheap-model answer is sufficient or a stronger model should be used, based on validators and risk.'),
('escalation_decide','Failure escalation decision','Decide when to retry, change tools, delegate, ask for approval, escalate model strength, or stop.'),
('budget_guard','Cost and turn budget guard','Enforce token, dollar, turn, time, and parallelism budgets with warnings before hard exhaustion.'),
('termination_check','Completion/termination analysis','Check acceptance criteria, verification evidence, unresolved effects, and open approvals before declaring completion.'),
('human_gate_needed','Human-gate classifier','Classify whether an action is irreversible, externally visible, destructive, credential-related, or otherwise requires human approval.'),
('subagent_scope','Subagent authority envelope','Build a scoped tool and path authority envelope for a subagent with attenuated permissions.'),
('manager_packet','Manager coordination packet','Summarize active workers, ownership, dependencies, evidence, blockers, and decisions for a manager agent.'),
('review_checklist','Structured review checklist','Generate a reviewer checklist from task type, risk, changed files, acceptance criteria, and behavioral rules.'),
('decision_log','Decision provenance record','Record design decisions, rejected alternatives, evidence, confidence, and revisit triggers.'),
('orchestration_state','Coordination state inspection','Inspect plans, workers, waves, ledgers, trials, reflections, rules, and routing state in one consistent snapshot.'),
('cleanup','Orchestration cleanup','Remove orchestrator-created scratch trial workspaces, close transient state, and preserve durable coordination artifacts.'),
]

VERIFICATION = [
('eval_case_create','Evaluation case authoring','Create a reproducible evaluation case with input, workspace fixture, expected behavior, constraints, and deterministic graders.'),
('eval_case_import_trace','Trace-derived regression case','Convert a real failed or successful trace into a regression case with redacted context and expected improvement criteria.'),
('eval_suite_create','Evaluation suite creation','Create a named suite with purpose, baseline command, budgets, metadata, and case membership rules.'),
('eval_suite_add','Evaluation suite membership','Add a case to a suite with tags, priority, timeout, and expected failure/success status.'),
('eval_suite_list','Evaluation suite inventory','List suites, case counts, coverage tags, last results, and stale or missing evidence.'),
('eval_run','Deterministic evaluation run','Run deterministic evaluators over a trajectory, workspace, or recorded fixture without requiring a model judge.'),
('eval_compare','Baseline comparison','Compare candidate and baseline evaluation outcomes by quality, cost, latency, failures, and changed tool trajectories.'),
('eval_regression_report','Regression evidence report','Produce a release-readable report of regressions, improvements, unresolved cases, and exact reproduction commands.'),
('trajectory_match','Trajectory shape evaluator','Compare expected and actual tool/action sequences using ordered matching, wildcards, and explanations.'),
('tool_call_expect','Required tool-call evaluator','Verify that required tools were called with argument constraints in the right phase of a run.'),
('forbidden_tool_check','Forbidden tool evaluator','Detect forbidden tools, commands, network destinations, or path access even when the final answer looks correct.'),
('max_calls_check','Budget ceiling evaluator','Enforce maximum model calls, tool calls, retries, runtime, tokens, and cost.'),
('duration_check','Latency evaluator','Measure total, p50/p95, model, tool, approval-wait, and test duration against budgets.'),
('schema_output_check','Structured-output evaluator','Validate JSON/text output against schema, required keys, forbidden keys, types, and semantic constraints.'),
('file_scope_check','File-scope compliance evaluator','Verify that edits stayed inside declared ownership boundaries and did not touch forbidden paths.'),
('required_tests_check','Verification-command evaluator','Confirm required tests/checks actually ran, passed, and produced evidence instead of being merely claimed.'),
('acceptance_criteria_check','Acceptance-criteria evidence check','Map every acceptance criterion to evidence, missing evidence, or a failing observation.'),
('repro_test_generate','Reproduction-test scaffold','Generate a focused reproduction-test scaffold from a bug report, expected behavior, and affected module.'),
('repro_test_run','Reproduction-test execution','Run a reproduction test in an isolated temporary context and capture pass/fail evidence.'),
('test_select','Change-aware test selection','Select the smallest relevant test files/commands for changed files, symbols, routes, and dependency impact.'),
('test_minimize','Regression-test minimization','Minimize a test list while preserving coverage of changed behavior and known regression risks.'),
('patch_validate','Patch application validation','Apply a patch in a disposable copy, run selected checks, and report whether it is safe to consider.'),
('patch_rank','Candidate patch ranking','Rank patches using test results, diff scope, risk, behavioral evidence, cost, and constraint compliance.'),
('hidden_assertions_generate','Hidden assertion generation','Generate additional behavioral assertions not shown to the implementation agent for stronger patch checking.'),
('differential_compare','Differential behavior comparison','Compare outputs or behavior between baseline and patched states using the same fixtures.'),
('mutation_generate','Behavior mutation generation','Generate small behavior-preserving or behavior-breaking patch variants around changed code.'),
('mutation_test_survivors','Mutation survivor analysis','Run tests against mutants and report surviving variants that reveal weak or missing tests.'),
('coverage_hint','Static test-gap analysis','Identify changed/high-risk files and functions that lack nearby or correlated tests.'),
('benchmark_manifest','Benchmark reproducibility manifest','Record benchmark cases, versions, fixtures, commands, model/tool hashes, and grading rules.'),
('passk_compute','Pass^k reliability metric','Compute consistency across repeated trials so a lucky single success is not mistaken for reliability.'),
('variance_report','Run variance analysis','Report variance in success, latency, cost, tool count, and failure classes across repeated runs.'),
('cost_quality_report','Cost-normalized quality analysis','Compare success per dollar/token/second and identify quality gains that do not justify their cost.'),
('judge_rubric_create','Explicit judge rubric','Create a deterministic-first judging rubric with weighted criteria, evidence requirements, and bias warnings.'),
('judge_result_validate','Judge-output validation','Validate judge output for schema, evidence references, consistency, verbosity bias, and prohibited criteria.'),
('failure_taxonomy_classify','Failure-mode classification','Classify failures into a MAST-inspired taxonomy such as role violation, context loss, repetition, bad verification, or premature termination.'),
('flakiness_record','Flaky result recording','Record inconsistent repeated outcomes with inputs, environment, and suspected cause.'),
('flakiness_report','Flakiness analysis','Summarize flaky tests/evals and prioritize fixes by failure rate, cost, and impact.'),
('ci_gate','Release gate evaluation','Evaluate a candidate against hard release gates and produce allow/block/review decisions with exact reasons.'),
('verification_summary','Verification evidence digest','Summarize tests, evals, hidden checks, risk, remaining uncertainty, and exact commands for a final report.'),
('cleanup','Verification cleanup','Remove temporary patch/mutation workspaces, close transient runners, and preserve evaluation evidence.'),
]


def _build() -> tuple[UpgradeMethod, ...]:
    rows: list[UpgradeMethod] = []
    families = {
        'context': CONTEXT,
        'execution': EXECUTION,
        'observability': OBSERVABILITY,
        'orchestration': ORCHESTRATION,
        'verification': VERIFICATION,
    }
    uses = {
        'context': ('Answer codebase questions with the smallest sufficient evidence set.', 'Prepare cache-efficient context for long-running implementation work.'),
        'execution': ('Review or run a command/process with explicit policy, audit, and cleanup.', 'Prepare shell, browser, or computer-use work without leaving orphaned processes.'),
        'observability': ('Debug why a run behaved the way it did.', 'Prove what happened, recover after interruption, and compare repeated runs.'),
        'orchestration': ('Delegate bounded work without polluting worker context or ownership.', 'Coordinate parallel trials, model routing, reflections, and completion gates.'),
        'verification': ('Turn acceptance criteria into deterministic evidence.', 'Compare patches, tests, repeated trials, cost, and release readiness.'),
    }
    for family, items in families.items():
        meta = FAMILY_META[family]
        for index, (action, title, summary) in enumerate(items, 1):
            rows.append(UpgradeMethod(f'{family}-{index}', family, index, action, title, summary, uses[family], meta['cleanup']))
    return tuple(rows)


METHODS = _build()
BY_ID = {row.id: row for row in METHODS}
BY_ACTION = {(row.family, row.action): row for row in METHODS}
FAMILIES = tuple(FAMILY_META)


def methods(family: str | None = None) -> list[dict]:
    rows = METHODS if family is None else tuple(row for row in METHODS if row.family == family)
    return [asdict(row) for row in rows]


def family_actions(family: str) -> list[str]:
    return [row.action for row in METHODS if row.family == family]


def action_meta(family: str, action: str) -> dict:
    row = BY_ACTION.get((family, action))
    if not row:
        raise ValueError(f'Unknown {family} action: {action}')
    return asdict(row)


def validate() -> list[str]:
    errors = []
    if len(METHODS) != 200:
        errors.append(f'expected 200 methods, found {len(METHODS)}')
    for family in FAMILIES:
        rows = [row for row in METHODS if row.family == family]
        if len(rows) != 40:
            errors.append(f'{family}: expected 40 methods, found {len(rows)}')
        if [row.number for row in rows] != list(range(1, 41)):
            errors.append(f'{family}: method numbering is not contiguous')
    if len({row.id for row in METHODS}) != len(METHODS):
        errors.append('duplicate method ids')
    if len({(row.family, row.action) for row in METHODS}) != len(METHODS):
        errors.append('duplicate family-scoped action names in the method catalog')
    if len({row.title for row in METHODS}) != len(METHODS):
        errors.append('duplicate method titles')
    return errors


def summary() -> dict:
    return {
        'count': len(METHODS),
        'validation': validate(),
        'families': {
            family: {
                **FAMILY_META[family],
                'count': sum(1 for row in METHODS if row.family == family),
                'actions': family_actions(family),
            }
            for family in FAMILIES
        },
    }


def markdown_index() -> str:
    lines = ['# Harness method catalog', '', 'Agents can load a concise manual with `tool_instructions(name="<family>-<number>")`.', '']
    for family in FAMILIES:
        meta = FAMILY_META[family]
        lines += [f'## {meta["surface"]}', '', f'Runtime tool: `{meta["tool"]}`', '']
        for row in (x for x in METHODS if x.family == family):
            lines.append(f'{row.number}. **{row.title}** (`{row.action}`, manual `{row.id}`) — {row.summary}')
        lines.append('')
    return '\n'.join(lines)
