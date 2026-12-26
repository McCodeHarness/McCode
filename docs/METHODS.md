# Harness method catalog

Agents can load a concise manual with `tool_instructions(name="<family>-<number>")`.

## Context and code intelligence

Runtime tool: `context_engine`

1. **Sectioned context budget** (`budget_create`, manual `context-1`) — Allocate explicit token budgets to system instructions, repository context, memory, tool output, history, and the user request before a model call.
2. **Loss-aware context fitting** (`budget_apply`, manual `context-2`) — Fit oversized context sections into their budgets while preserving instructions, active goals, recent turns, and high-signal edges instead of truncating blindly.
3. **Tree-sitter-style repository map** (`repomap_build`, manual `context-3`) — Extract Python and JavaScript symbols, imports, classes, and functions into a compact ranked map of the workspace.
4. **Budgeted repository-map rendering** (`repomap_render`, manual `context-4`) — Render the repository map with scope elision and binary budget fitting so an agent sees the most important signatures within a token limit.
5. **Content-hash workspace manifest** (`manifest_build`, manual `context-5`) — Fingerprint files and metadata so later indexing, retrieval, and verification work can reprocess only what changed.
6. **Incremental change detector** (`manifest_diff`, manual `context-6`) — Compare a current workspace with a saved content-hash manifest and report added, removed, modified, and unchanged files.
7. **Lexical retrieval index** (`bm25_index`, manual `context-7`) — Build a local BM25-style inverted index over source files with path, line, and token metadata.
8. **Ranked lexical code search** (`bm25_search`, manual `context-8`) — Query the lexical index with ranking, snippets, and file scores rather than scanning every file for each question.
9. **AST-aligned chunk index** (`chunk_index`, manual `context-9`) — Split Python and JavaScript source into function/class aligned retrieval chunks instead of arbitrary fixed-size windows.
10. **Focused chunk retrieval** (`chunk_search`, manual `context-10`) — Find the most relevant code chunks for a natural-language or identifier query using lexical overlap and structural metadata.
11. **Reciprocal-rank fusion** (`fusion_rank`, manual `context-11`) — Combine lexical, structural, recency, and path rankings into one stable ordering without depending on a remote embedding service.
12. **Change-aware result ranking** (`recency_boost`, manual `context-12`) — Boost files that are central to recent edits while keeping older authoritative files discoverable.
13. **Multi-view agreement gate** (`agreement_check`, manual `context-13`) — Detect when independent lexical, structural, and recency rankings agree strongly enough to skip a more expensive search step.
14. **Redundancy-aware selection** (`mmr_select`, manual `context-14`) — Select diverse evidence chunks with maximal-marginal-relevance style deduplication so near-duplicates do not crowd the prompt.
15. **Local evidence reranker** (`rerank_keywords`, manual `context-15`) — Rerank retrieval candidates using identifier, phrase, path, and symbol overlap with explainable per-feature scores.
16. **Deterministic symbol graph** (`symbol_graph_build`, manual `context-16`) — Build a SQLite-backed graph of definitions, references, imports, containment, calls, and inheritance relationships.
17. **Reference lookup** (`symbol_refs`, manual `context-17`) — Find references to a function, class, route, or variable with file and line evidence.
18. **Definition lookup** (`symbol_defs`, manual `context-18`) — Locate exact definitions for a symbol and distinguish local definitions from imports or similarly named objects.
19. **Dependency impact radius** (`impact_radius`, manual `context-19`) — Estimate which files, tests, routes, and UI surfaces may be affected by changing a symbol or file.
20. **Cache-aware prompt composition** (`context_compose`, manual `context-20`) — Assemble stable instructions and repository context before volatile request-specific material so provider prefix caching can work.
21. **Prompt-cache breakpoint planner** (`cache_breakpoints`, manual `context-21`) — Mark stable and volatile prompt sections and recommend where cache breakpoints belong for supported providers.
22. **Prompt-cache health analysis** (`cache_health`, manual `context-22`) — Measure reuse, changing-prefix length, estimated cache hit rate, and actions that accidentally invalidate caching.
23. **Per-section token ledger** (`token_ledger`, manual `context-23`) — Count and persist estimated token use by context section for each request so cost and pressure are visible.
24. **Context runway analysis** (`context_pressure`, manual `context-24`) — Estimate remaining context runway, burn rate, and when compaction or delegation is likely to be required.
25. **Selective compression plan** (`compression_plan`, manual `context-25`) — Decide which context classes may be compressed, which must remain verbatim, and how much each class may shrink.
26. **Structured history compaction** (`compact_history`, manual `context-26`) — Compact older turns into a deterministic state summary while preserving recent messages, open tasks, errors, and decisions.
27. **Stale tool-result clearing** (`tool_result_clear`, manual `context-27`) — Replace old re-callable tool outputs with compact placeholders while retaining the call record and enough metadata to repeat the call.
28. **Context contradiction detector** (`clash_detect`, manual `context-28`) — Flag contradictory instructions, stale assumptions, and superseded facts that should be removed rather than appended around.
29. **Durable agent memory note** (`memory_write`, manual `context-29`) — Write a concise project or user-preference memory note with tags, provenance, confidence, and review time.
30. **Relevant memory retrieval** (`memory_search`, manual `context-30`) — Retrieve memory notes by tags, keywords, workspace, and recency without loading the entire memory store.
31. **Memory hygiene review** (`memory_prune`, manual `context-31`) — Find duplicate, stale, contradicted, or overly broad memory notes and produce a safe review plan.
32. **Progressive skill index** (`skill_index`, manual `context-32`) — List available skill and guide metadata cheaply so full instructions load only when the matching task appears.
33. **Durable structured plan** (`plan_write`, manual `context-33`) — Write a checkbox plan with acceptance criteria, file ownership, risks, and verification steps that survives compaction.
34. **Plan completion analysis** (`plan_status`, manual `context-34`) — Parse a structured plan and report completed, active, blocked, and unverified items.
35. **Clean session handoff** (`handoff_create`, manual `context-35`) — Create a compact handoff containing objective, current state, important files, commands, failures, decisions, and next steps.
36. **Handoff-aware session resume** (`handoff_resume`, manual `context-36`) — Load a handoff and produce a resume checklist that prevents repeated exploration and premature completion.
37. **One-call hybrid retrieval** (`retrieval_pipeline`, manual `context-37`) — Run manifest-aware indexing, lexical search, structural expansion, fusion, deduplication, and rendering in one operation.
38. **Context composition snapshot** (`context_snapshot`, manual `context-38`) — Capture a shareable snapshot of what entered a model request, including section sizes, hashes, provenance, and omissions.
39. **Index freshness gate** (`index_freshness_check`, manual `context-39`) — Compare saved repository-map, retrieval-index, and manifest fingerprints with current file hashes so stale context is rebuilt before it misleads the agent.
40. **Context-engine cleanup** (`cleanup`, manual `context-40`) — Release disposable index/scratch artifacts while preserving repo maps, memory notes, plans, handoffs, and deliberate context snapshots.

## Execution safety and permissions

Runtime tool: `execution_guard`

1. **Executable permission policy** (`policy_create`, manual `execution-1`) — Create a local policy covering tool rules, writable paths, denied reads, network destinations, approval requirements, and autonomy mode.
2. **Policy decision engine** (`policy_evaluate`, manual `execution-2`) — Evaluate a proposed tool call against allow/ask/deny rules with a clear reason, matched rule, and required approval scope.
3. **Runtime permission-mode control** (`permission_mode_set`, manual `execution-3`) — Select manual, accept-edits, plan, auto, dont-ask, or bypass behavior for a session while recording who changed it.
4. **Permission-mode inspection** (`permission_mode_get`, manual `execution-4`) — Read the active mode, its meaning, expiration, and the safeguards still enforced.
5. **Scoped permission-rule authoring** (`rule_add`, manual `execution-5`) — Add a durable or session-scoped permission rule for a tool, command pattern, path, or network destination.
6. **Permission-rule retirement** (`rule_remove`, manual `execution-6`) — Disable or remove a permission rule after showing what it matched and whether it was session or user scoped.
7. **Permission-rule audit** (`rules_list`, manual `execution-7`) — List effective rules with precedence, scope, creation provenance, and examples of actions they affect.
8. **Filesystem scope enforcement** (`path_scope_check`, manual `execution-8`) — Check whether a read or write path is inside allowed workspace boundaries or blocked by a denied sensitive-location rule.
9. **Shell-command risk classifier** (`command_risk_classify`, manual `execution-9`) — Classify commands as read-only, mutating, destructive, networked, credential-sensitive, or externally visible with matching evidence.
10. **Network egress authorization** (`network_domain_check`, manual `execution-10`) — Check a URL or domain against an egress allowlist and determine whether a first-use prompt is required.
11. **Dangerous capability combination check** (`lethal_trifecta_check`, manual `execution-11`) — Detect simultaneous access to private data, untrusted content, and outbound communication so the combination can be gated.
12. **Secret-aware text redaction** (`secret_redact`, manual `execution-12`) — Redact tokens, keys, passwords, cookies, connection strings, and common credential shapes before text is logged or sent to a model.
13. **Terminal-output sanitization** (`output_sanitize`, manual `execution-13`) — Remove or escape control sequences, terminal manipulation, and instruction-like hidden content before rendering or reuse.
14. **Strict tool-schema validation** (`schema_validate`, manual `execution-14`) — Validate JSON-schema shaped tool arguments with additional-properties rejection and clear field-level errors.
15. **Tool-definition pinning** (`schema_pin`, manual `execution-15`) — Pin a complete tool schema and description by cryptographic hash so approval behavior cannot silently change.
16. **Tool-definition drift review** (`schema_diff`, manual `execution-16`) — Compare a live tool definition with its pinned hash/schema and explain every semantic difference.
17. **Tool-description poisoning scan** (`tool_poison_scan`, manual `execution-17`) — Scan tool descriptions and schemas for hidden instructions, prompt-injection phrases, misleading capabilities, and risky permission claims.
18. **Tracked process launch** (`job_launch`, manual `execution-18`) — Launch a process with captured output, metadata, optional resource class, and a process-tree cleanup handle.
19. **Tracked process status** (`job_status`, manual `execution-19`) — Inspect a tracked job's state, runtime, exit code, output tail, command, and child-process information.
20. **Process-tree termination** (`job_stop`, manual `execution-20`) — Stop a tracked job and its child processes using escalation and verification rather than killing only the launcher.
21. **Tracked job inventory** (`job_list`, manual `execution-21`) — List active and finished jobs with ownership, workspace, command fingerprints, and cleanup recommendations.
22. **Orphaned job cleanup** (`job_cleanup`, manual `execution-22`) — Reap finished handles and stop still-running jobs that were created by the guard for a finished or abandoned session.
23. **Process resource policy** (`resource_limits`, manual `execution-23`) — Describe and apply practical memory, CPU, process-count, and runtime limits using Windows Job Object facilities when available.
24. **Persistent shell session** (`persistent_shell_open`, manual `execution-24`) — Open a named PowerShell, cmd, or Python shell session that preserves working directory and environment across calls.
25. **Persistent shell input** (`persistent_shell_send`, manual `execution-25`) — Send a command to a named shell session without losing session state.
26. **Persistent shell output** (`persistent_shell_read`, manual `execution-26`) — Read incremental output and completion state from a named shell session.
27. **Persistent shell cleanup** (`persistent_shell_close`, manual `execution-27`) — Close a named shell session and verify its process tree is gone.
28. **Batched computer-action validation** (`action_batch_validate`, manual `execution-28`) — Validate an ordered batch of GUI/browser/shell actions, isolate irreversible steps, and decide which individual actions need approval.
29. **Durable approval request** (`approval_request`, manual `execution-29`) — Create a structured approval card containing exact action, risk, scope, alternatives, expiration, and decision options.
30. **Approval decision recorder** (`approval_decide`, manual `execution-30`) — Record allow, deny, or remember-scope decisions with actor, reason, timestamp, and expiration.
31. **Pending approval inventory** (`approval_list`, manual `execution-31`) — List pending, expired, and remembered approvals with the exact actions waiting for the user.
32. **Side-effect contract builder** (`effect_contract`, manual `execution-32`) — Describe a mutating operation with effect id, idempotency key, reversibility class, preconditions, postconditions, and compensation hints.
33. **Stable idempotency key** (`idempotency_key`, manual `execution-33`) — Derive a stable operation key from tool, canonical arguments, workspace, and intent so retries do not duplicate effects.
34. **Pre-action workspace snapshot** (`workspace_snapshot`, manual `execution-34`) — Capture a lightweight restorable snapshot or file manifest before a risky mutation.
35. **Rollback impact preview** (`rollback_preview`, manual `execution-35`) — Show exactly which files and recorded effects would be reverted before any rollback is attempted.
36. **Network egress allowlist management** (`egress_allowlist_set`, manual `execution-36`) — Set or update approved network domains with scope, expiry, and provenance.
37. **Scoped credential injection plan** (`credentials_inject`, manual `execution-37`) — Prepare a redacted environment-variable injection plan for a subprocess without exposing secret values to the parent or logs.
38. **Windows isolation plan** (`sandbox_plan`, manual `execution-38`) — Produce the strongest available local isolation plan: workspace ACLs, AppContainer/Job Object options, WSL/container fallback, and honesty about boundaries.
39. **Session capability audit** (`trifecta_session_scan`, manual `execution-39`) — Audit configured tools, vault access, browser/network ability, and workspace scope for dangerous combinations.
40. **Execution-guard cleanup** (`cleanup`, manual `execution-40`) — Stop guard-owned jobs/shells, clear expired approvals, and report exactly what was cleaned or intentionally preserved.

## Tracing, audit, and recovery

Runtime tool: `observability`

1. **Run trace creation** (`trace_start`, manual `observability-1`) — Start a root trace for a user request, agent run, evaluation, or maintenance workflow with metadata and parent linkage.
2. **Run trace completion** (`trace_end`, manual `observability-2`) — Close a trace with status, duration, token/cost totals, error class, and terminal summary.
3. **Structured span creation** (`span_start`, manual `observability-3`) — Start a child span for a model call, tool call, retrieval, edit, test, approval, handoff, or UI-visible step.
4. **Structured span completion** (`span_end`, manual `observability-4`) — Finish a span with status, duration, output digest, error information, and custom attributes.
5. **Point-in-time span event** (`span_event`, manual `observability-5`) — Attach a timestamped event such as retry, compaction, cache hit, approval wait, or recovery action to an active span.
6. **Trace retrieval** (`trace_get`, manual `observability-6`) — Load one trace with spans, events, metrics, linked artifacts, and parent/child relationships.
7. **Causal trace tree** (`trace_tree`, manual `observability-7`) — Render a compact tree that shows orchestration, delegation, tool calls, approvals, and verification in causal order.
8. **Trace query** (`trace_search`, manual `observability-8`) — Search traces by session, agent, model, tool, error class, status, time range, or artifact hash.
9. **Reproducible run manifest** (`run_manifest_create`, manual `observability-9`) — Record repository state, package versions, model/profile, prompt/tool hashes, settings classes, workspace, and environment summary.
10. **Run manifest completion** (`run_manifest_finish`, manual `observability-10`) — Finish a manifest with outcome, verification commands, cost, latency, files changed, and evidence links.
11. **Run manifest inspection** (`run_manifest_get`, manual `observability-11`) — Load a manifest and redacted environment/settings data needed to understand or reproduce a run.
12. **Run inventory** (`run_list`, manual `observability-12`) — List traces and manifests with status, duration, cost, model, workspace, and failure labels.
13. **Numeric telemetry point** (`metric_record`, manual `observability-13`) — Record counters, gauges, timings, token counts, cache hits, and cost estimates with dimensions.
14. **Telemetry aggregation** (`metrics_summary`, manual `observability-14`) — Aggregate metrics by model, tool, workspace, agent, feature, error class, and time bucket.
15. **Token and cache accounting** (`token_usage_record`, manual `observability-15`) — Persist prompt/completion/cached token counts, cache-hit rate, cost inputs, and model substitution details.
16. **Cost and latency estimate** (`cost_estimate`, manual `observability-16`) — Estimate dollar cost only when prices are configured, while always reporting tokens, latency, and confidence.
17. **Latency waterfall analysis** (`latency_waterfall`, manual `observability-17`) — Build a chronological waterfall of model, retrieval, tool, approval, test, and idle time.
18. **Error normalization** (`error_classify`, manual `observability-18`) — Classify raw exceptions and command failures into stable actionable error classes with examples.
19. **Failure-taxonomy labeling** (`failure_label`, manual `observability-19`) — Label a trajectory with machine-actionable failure modes such as lost context, repeated action, ignored evidence, or missing verification.
20. **Repeated-action loop detector** (`loop_detect`, manual `observability-20`) — Detect repeated equivalent tool calls, unchanged arguments, repeated errors, or cyclic plan updates.
21. **No-progress detector** (`stagnation_detect`, manual `observability-21`) — Detect unchanged diffs, unmet acceptance criteria, repeated failed tests, and token spend without progress.
22. **Durable effect intent** (`effect_log_intent`, manual `observability-22`) — Write the intended side effect before execution so crashes can be reconciled without blind retries.
23. **Effect attempt marker** (`effect_log_attempt`, manual `observability-23`) — Record that a side effect was attempted, including process, command, idempotency key, and start time.
24. **Effect observation** (`effect_log_observe`, manual `observability-24`) — Record observed evidence about whether the side effect happened, partially happened, or failed.
25. **Effect resolution** (`effect_log_resolve`, manual `observability-25`) — Mark an effect completed, compensated, abandoned, escalated, or uncertain with evidence and actor.
26. **Crash effect reconciliation** (`effect_reconcile`, manual `observability-26`) — Inspect unresolved effects after restart and produce a probe/resume/compensate/escalate plan.
27. **Workflow checkpoint** (`checkpoint_create`, manual `observability-27`) — Create a checkpoint at a meaningful boundary with run state, plan state, file manifest, and resume metadata.
28. **Checkpoint inventory** (`checkpoint_list`, manual `observability-28`) — List checkpoints with labels, age, size, run linkage, and restoration risk.
29. **Checkpoint restoration** (`checkpoint_restore`, manual `observability-29`) — Restore non-destructive workflow state from a checkpoint after previewing file differences and unresolved effects.
30. **Checkpoint branching** (`checkpoint_fork`, manual `observability-30`) — Fork a checkpoint so an alternate plan or trial can continue without overwriting the original trajectory.
31. **Deterministic replay recording** (`replay_record`, manual `observability-31`) — Record model/tool responses and inputs needed for a deterministic replay fixture.
32. **Replay divergence analysis** (`replay_compare`, manual `observability-32`) — Compare two runs or replays by actions, outputs, files, cost, and first meaningful divergence.
33. **Hash-chained audit record** (`audit_append`, manual `observability-33`) — Append a redacted, sequenced, hash-linked audit event at the enforcement point.
34. **Audit-chain verification** (`audit_verify`, manual `observability-34`) — Verify audit ordering, hashes, sequence continuity, and tamper evidence.
35. **Audit evidence export** (`audit_export`, manual `observability-35`) — Export audit events with signatures, verification script, redaction report, and chain head.
36. **OpenTelemetry-shaped export** (`otel_export`, manual `observability-36`) — Export spans and metrics in an OTLP-inspired JSON structure suitable for local tracing tools.
37. **Trace redaction/export** (`trace_anonymize`, manual `observability-37`) — Produce a shareable trace copy with secrets, credentials, personal paths, and sensitive payloads redacted.
38. **Cross-session causality link** (`session_link`, manual `observability-38`) — Link related chats, subagents, schedules, trials, and approval sessions into one causal graph.
39. **Operations dashboard data** (`dashboard_summary`, manual `observability-39`) — Summarize active runs, failure classes, cost/latency, cache health, approvals, checkpoints, and recovery work.
40. **Observability cleanup** (`cleanup`, manual `observability-40`) — Flush trace state, optionally export evidence, close handles, and prune only explicitly expired transient telemetry.

## Planning and agent coordination

Runtime tool: `orchestration`

1. **Bounded worker task packet** (`task_packet_create`, manual `orchestration-1`) — Create a compact assignment packet with objective, allowed files, forbidden actions, acceptance criteria, tests, artifacts, and provenance.
2. **Task-packet validation** (`task_packet_validate`, manual `orchestration-2`) — Validate that an assignment is bounded, enforceable, testable, and free of contradictory or missing ownership instructions.
3. **Agent role catalog** (`role_template_list`, manual `orchestration-3`) — List planner, implementer, test designer, runner, reviewer, recovery supervisor, and research roles with permissions and use cases.
4. **Scoped role prompt** (`role_prompt_build`, manual `orchestration-4`) — Build a role-specific prompt fragment that includes only the authority, context, output contract, and restrictions needed.
5. **Delegator strategic plan** (`delegator_plan`, manual `orchestration-5`) — Convert a goal into delegable units with dependency edges, ownership boundaries, verification gates, and escalation criteria.
6. **Clean-context worker assignment** (`worker_assignment`, manual `orchestration-6`) — Prepare a fresh-context worker assignment that carries the specification without polluted debugging history.
7. **Structured agent handoff** (`handoff_contract`, manual `orchestration-7`) — Create a handoff contract containing artifacts, evidence, open questions, constraints, and acceptance checks for the next role.
8. **Context pollution filter** (`fresh_context_filter`, manual `orchestration-8`) — Select the minimum stable facts and artifacts a worker needs while excluding abandoned hypotheses and noisy failed attempts.
9. **Progress-ledger update** (`progressledger_update`, manual `orchestration-9`) — Update a durable orchestration ledger with completed work, current state, blockers, evidence, and next actions.
10. **Progress-ledger review** (`progressledger_read`, manual `orchestration-10`) — Read the ledger in a compact form suitable for a delegator or a resumed session.
11. **Task dependency graph** (`todo_dependency_graph`, manual `orchestration-11`) — Convert a checklist into a dependency graph with critical path, parallelizable nodes, and cycle detection.
12. **Parallel wave scheduler** (`wave_schedule`, manual `orchestration-12`) — Schedule independent tasks into bounded parallel waves without violating file ownership or dependency edges.
13. **Parallel execution plan** (`parallel_plan`, manual `orchestration-13`) — Plan isolated trials, their workspace strategy, selection method, budget, and merge/review path.
14. **Isolated trial workspace** (`trial_workspace_create`, manual `orchestration-14`) — Create an isolated copy/worktree-like scratch workspace for a trial and record its provenance.
15. **Trial merge preview** (`trial_workspace_merge`, manual `orchestration-15`) — Compare a trial workspace with the original and produce a merge plan with conflicts, file ownership, and verification steps.
16. **Trajectory distillation** (`trajectory_summary`, manual `orchestration-16`) — Compress a trial or agent trajectory into hypotheses, actions, evidence, failures, cost, and reusable lessons.
17. **Pairwise trial comparison** (`tournament_compare`, manual `orchestration-17`) — Compare two candidate trajectories or patches using explicit rubric scores and evidence rather than a single opaque number.
18. **Judge packet construction** (`pairwise_judge_input`, manual `orchestration-18`) — Build an anonymous pairwise judging packet with candidate labels, evidence, constraints, and prohibited comparison criteria.
19. **Candidate selection analysis** (`best_of_n_select`, manual `orchestration-19`) — Select the best candidate from multiple trials with tie detection, cost normalization, and confidence notes.
20. **Verbal reflection memory** (`reflection_write`, manual `orchestration-20`) — Store a concise failure or success reflection linked to evidence, scope, and future trigger conditions.
21. **Relevant reflection retrieval** (`reflection_retrieve`, manual `orchestration-21`) — Retrieve only reflections relevant to the current task, error, file type, tool, or role.
22. **Behavioral rule capture** (`behavior_rule_add`, manual `orchestration-22`) — Turn accepted review feedback into a versioned behavioral rule with scope, examples, and validation method.
23. **Behavioral rule injection** (`behavior_rules_relevant`, manual `orchestration-23`) — Select relevant behavioral rules and checklist items without flooding the prompt.
24. **Behavioral rule conflict check** (`behavior_rule_conflict`, manual `orchestration-24`) — Detect contradictory, duplicated, overbroad, stale, or unverifiable accumulated rules.
25. **Validated skill capture** (`skill_save`, manual `orchestration-25`) — Save a reusable procedure or code pattern with applicability conditions, verification evidence, and cleanup notes.
26. **Skill retrieval** (`skill_retrieve`, manual `orchestration-26`) — Find relevant saved skills by task, tools, file types, and prior success without loading every procedure.
27. **Agent capability registry** (`capability_registry_update`, manual `orchestration-27`) — Record what each agent/profile/role can do, cost/latency history, success evidence, and restrictions.
28. **Capability-aware assignment routing** (`capability_route`, manual `orchestration-28`) — Choose the cheapest suitable role/model for a task using explicit capability evidence and risk requirements.
29. **Heuristic model routing** (`model_route`, manual `orchestration-29`) — Route simple retrieval, formatting, implementation, review, or difficult debugging work across configured profiles with reasons.
30. **Model cascade decision** (`cascade_decide`, manual `orchestration-30`) — Decide whether a cheap-model answer is sufficient or a stronger model should be used, based on validators and risk.
31. **Failure escalation decision** (`escalation_decide`, manual `orchestration-31`) — Decide when to retry, change tools, delegate, ask for approval, escalate model strength, or stop.
32. **Cost and turn budget guard** (`budget_guard`, manual `orchestration-32`) — Enforce token, dollar, turn, time, and parallelism budgets with warnings before hard exhaustion.
33. **Completion/termination analysis** (`termination_check`, manual `orchestration-33`) — Check acceptance criteria, verification evidence, unresolved effects, and open approvals before declaring completion.
34. **Human-gate classifier** (`human_gate_needed`, manual `orchestration-34`) — Classify whether an action is irreversible, externally visible, destructive, credential-related, or otherwise requires human approval.
35. **Subagent authority envelope** (`subagent_scope`, manual `orchestration-35`) — Build a scoped tool and path authority envelope for a subagent with attenuated permissions.
36. **Manager coordination packet** (`manager_packet`, manual `orchestration-36`) — Summarize active workers, ownership, dependencies, evidence, blockers, and decisions for a manager agent.
37. **Structured review checklist** (`review_checklist`, manual `orchestration-37`) — Generate a reviewer checklist from task type, risk, changed files, acceptance criteria, and behavioral rules.
38. **Decision provenance record** (`decision_log`, manual `orchestration-38`) — Record design decisions, rejected alternatives, evidence, confidence, and revisit triggers.
39. **Coordination state inspection** (`orchestration_state`, manual `orchestration-39`) — Inspect plans, workers, waves, ledgers, trials, reflections, rules, and routing state in one consistent snapshot.
40. **Orchestration cleanup** (`cleanup`, manual `orchestration-40`) — Remove orchestrator-created scratch trial workspaces, close transient state, and preserve durable coordination artifacts.

## Evaluation and release verification

Runtime tool: `verification_lab`

1. **Evaluation case authoring** (`eval_case_create`, manual `verification-1`) — Create a reproducible evaluation case with input, workspace fixture, expected behavior, constraints, and deterministic graders.
2. **Trace-derived regression case** (`eval_case_import_trace`, manual `verification-2`) — Convert a real failed or successful trace into a regression case with redacted context and expected improvement criteria.
3. **Evaluation suite creation** (`eval_suite_create`, manual `verification-3`) — Create a named suite with purpose, baseline command, budgets, metadata, and case membership rules.
4. **Evaluation suite membership** (`eval_suite_add`, manual `verification-4`) — Add a case to a suite with tags, priority, timeout, and expected failure/success status.
5. **Evaluation suite inventory** (`eval_suite_list`, manual `verification-5`) — List suites, case counts, coverage tags, last results, and stale or missing evidence.
6. **Deterministic evaluation run** (`eval_run`, manual `verification-6`) — Run deterministic evaluators over a trajectory, workspace, or recorded fixture without requiring a model judge.
7. **Baseline comparison** (`eval_compare`, manual `verification-7`) — Compare candidate and baseline evaluation outcomes by quality, cost, latency, failures, and changed tool trajectories.
8. **Regression evidence report** (`eval_regression_report`, manual `verification-8`) — Produce a release-readable report of regressions, improvements, unresolved cases, and exact reproduction commands.
9. **Trajectory shape evaluator** (`trajectory_match`, manual `verification-9`) — Compare expected and actual tool/action sequences using ordered matching, wildcards, and explanations.
10. **Required tool-call evaluator** (`tool_call_expect`, manual `verification-10`) — Verify that required tools were called with argument constraints in the right phase of a run.
11. **Forbidden tool evaluator** (`forbidden_tool_check`, manual `verification-11`) — Detect forbidden tools, commands, network destinations, or path access even when the final answer looks correct.
12. **Budget ceiling evaluator** (`max_calls_check`, manual `verification-12`) — Enforce maximum model calls, tool calls, retries, runtime, tokens, and cost.
13. **Latency evaluator** (`duration_check`, manual `verification-13`) — Measure total, p50/p95, model, tool, approval-wait, and test duration against budgets.
14. **Structured-output evaluator** (`schema_output_check`, manual `verification-14`) — Validate JSON/text output against schema, required keys, forbidden keys, types, and semantic constraints.
15. **File-scope compliance evaluator** (`file_scope_check`, manual `verification-15`) — Verify that edits stayed inside declared ownership boundaries and did not touch forbidden paths.
16. **Verification-command evaluator** (`required_tests_check`, manual `verification-16`) — Confirm required tests/checks actually ran, passed, and produced evidence instead of being merely claimed.
17. **Acceptance-criteria evidence check** (`acceptance_criteria_check`, manual `verification-17`) — Map every acceptance criterion to evidence, missing evidence, or a failing observation.
18. **Reproduction-test scaffold** (`repro_test_generate`, manual `verification-18`) — Generate a focused reproduction-test scaffold from a bug report, expected behavior, and affected module.
19. **Reproduction-test execution** (`repro_test_run`, manual `verification-19`) — Run a reproduction test in an isolated temporary context and capture pass/fail evidence.
20. **Change-aware test selection** (`test_select`, manual `verification-20`) — Select the smallest relevant test files/commands for changed files, symbols, routes, and dependency impact.
21. **Regression-test minimization** (`test_minimize`, manual `verification-21`) — Minimize a test list while preserving coverage of changed behavior and known regression risks.
22. **Patch application validation** (`patch_validate`, manual `verification-22`) — Apply a patch in a disposable copy, run selected checks, and report whether it is safe to consider.
23. **Candidate patch ranking** (`patch_rank`, manual `verification-23`) — Rank patches using test results, diff scope, risk, behavioral evidence, cost, and constraint compliance.
24. **Hidden assertion generation** (`hidden_assertions_generate`, manual `verification-24`) — Generate additional behavioral assertions not shown to the implementation agent for stronger patch checking.
25. **Differential behavior comparison** (`differential_compare`, manual `verification-25`) — Compare outputs or behavior between baseline and patched states using the same fixtures.
26. **Behavior mutation generation** (`mutation_generate`, manual `verification-26`) — Generate small behavior-preserving or behavior-breaking patch variants around changed code.
27. **Mutation survivor analysis** (`mutation_test_survivors`, manual `verification-27`) — Run tests against mutants and report surviving variants that reveal weak or missing tests.
28. **Static test-gap analysis** (`coverage_hint`, manual `verification-28`) — Identify changed/high-risk files and functions that lack nearby or correlated tests.
29. **Benchmark reproducibility manifest** (`benchmark_manifest`, manual `verification-29`) — Record benchmark cases, versions, fixtures, commands, model/tool hashes, and grading rules.
30. **Pass^k reliability metric** (`passk_compute`, manual `verification-30`) — Compute consistency across repeated trials so a lucky single success is not mistaken for reliability.
31. **Run variance analysis** (`variance_report`, manual `verification-31`) — Report variance in success, latency, cost, tool count, and failure classes across repeated runs.
32. **Cost-normalized quality analysis** (`cost_quality_report`, manual `verification-32`) — Compare success per dollar/token/second and identify quality gains that do not justify their cost.
33. **Explicit judge rubric** (`judge_rubric_create`, manual `verification-33`) — Create a deterministic-first judging rubric with weighted criteria, evidence requirements, and bias warnings.
34. **Judge-output validation** (`judge_result_validate`, manual `verification-34`) — Validate judge output for schema, evidence references, consistency, verbosity bias, and prohibited criteria.
35. **Failure-mode classification** (`failure_taxonomy_classify`, manual `verification-35`) — Classify failures into a MAST-inspired taxonomy such as role violation, context loss, repetition, bad verification, or premature termination.
36. **Flaky result recording** (`flakiness_record`, manual `verification-36`) — Record inconsistent repeated outcomes with inputs, environment, and suspected cause.
37. **Flakiness analysis** (`flakiness_report`, manual `verification-37`) — Summarize flaky tests/evals and prioritize fixes by failure rate, cost, and impact.
38. **Release gate evaluation** (`ci_gate`, manual `verification-38`) — Evaluate a candidate against hard release gates and produce allow/block/review decisions with exact reasons.
39. **Verification evidence digest** (`verification_summary`, manual `verification-39`) — Summarize tests, evals, hidden checks, risk, remaining uncertainty, and exact commands for a final report.
40. **Verification cleanup** (`cleanup`, manual `verification-40`) — Remove temporary patch/mutation workspaces, close transient runners, and preserve evaluation evidence.
