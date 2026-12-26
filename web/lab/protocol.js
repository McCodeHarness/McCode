(function () {
'use strict';

var PLAN_ID = /^[A-Za-z0-9-]+$/;
var INPUT_CAP = 12000;
var TASK_CAP = 5000;

function clean(value, cap) {
  return String(value == null ? '' : value).replace(/\r\n?/g, '\n').slice(0, cap || INPUT_CAP);
}
function lines(value) {
  return clean(value).split('\n').map(function (x) { return x.trim(); }).filter(Boolean);
}
function clampInt(value, fallback, min, max) {
  var n = parseInt(value, 10);
  if (!isFinite(n)) n = fallback;
  return Math.max(min, Math.min(max, n));
}
function unique(items) {
  var seen = Object.create(null), out = [];
  items.forEach(function (x) {
    x = String(x == null ? '' : x).trim();
    if (x && !seen[x]) { seen[x] = 1; out.push(x); }
  });
  return out;
}
function pool(value) {
  return unique(Array.isArray(value) ? value : lines(value));
}
function boundedLines(value, max, warnings, label) {
  var all = unique(lines(value));
  if (all.length > max) warnings.push(label + ' capped at ' + max + ' entries.');
  return all.slice(0, max);
}
function brief(value, max) {
  value = clean(value, 1000).replace(/\s+/g, ' ').trim();
  return value.length > max ? value.slice(0, max - 1) + '…' : value;
}
function needRole(id, label, errors) {
  if (!String(id || '').trim()) errors.push(label + ' bot is required.');
}
function makeStep(id, bot, task, after, checks, review) {
  return {
    id: id,
    bot_id: String(bot || ''),
    task: clean(task, TASK_CAP),
    after: unique(after || []),
    checks: unique(checks || []),
    review: !!review
  };
}
function validatePlan(plan) {
  var errors = [];
  if (!plan || typeof plan !== 'object') return ['Plan must be an object.'];
  var planKeys = Object.keys(plan).sort().join(',');
  if (planKeys !== 'steps,title') errors.push('Plan must contain exactly title and steps.');
  if (typeof plan.title !== 'string' || !plan.title.trim()) errors.push('Plan title is required.');
  if (!Array.isArray(plan.steps) || !plan.steps.length || plan.steps.length > 20) {
    errors.push('Plan must contain 1 to 20 steps.');
    return errors;
  }
  var byId = Object.create(null);
  plan.steps.forEach(function (st, index) {
    var where = 'Step ' + (index + 1);
    if (!st || typeof st !== 'object') { errors.push(where + ' must be an object.'); return; }
    if (Object.keys(st).sort().join(',') !== 'after,bot_id,checks,id,review,task') errors.push(where + ' has an invalid shape.');
    if (!PLAN_ID.test(st.id || '')) errors.push(where + ' id must be alphanumeric or hyphens.');
    if (byId[st.id]) errors.push('Duplicate step id ' + st.id + '.');
    byId[st.id] = st;
    if (typeof st.bot_id !== 'string') errors.push(where + ' bot_id must be a string.');
    if (typeof st.task !== 'string' || !st.task.trim()) errors.push(where + ' task is required.');
    if (!Array.isArray(st.after) || st.after.some(function (x) { return typeof x !== 'string'; })) errors.push(where + ' after must be string array.');
    if (!Array.isArray(st.checks) || st.checks.some(function (x) { return typeof x !== 'string'; })) errors.push(where + ' checks must be string array.');
    if (typeof st.review !== 'boolean') errors.push(where + ' review must be boolean.');
  });
  plan.steps.forEach(function (st) {
    (st.after || []).forEach(function (dep) {
      if (!byId[dep]) errors.push(st.id + ' depends on missing step ' + dep + '.');
    });
  });
  var state = Object.create(null);
  function visit(id, trail) {
    if (state[id] === 2) return;
    if (state[id] === 1) { errors.push('Dependency cycle: ' + trail.concat(id).join(' -> ') + '.'); return; }
    var st = byId[id];
    if (!st) return;
    state[id] = 1;
    (st.after || []).forEach(function (dep) { visit(dep, trail.concat(id)); });
    state[id] = 2;
  }
  plan.steps.forEach(function (st) { visit(st.id, []); });
  return unique(errors);
}
function outcome(plan, inputErrors, warnings, meta) {
  var shapeErrors = validatePlan(plan);
  var errors = unique((inputErrors || []).concat(shapeErrors));
  return {
    ok: errors.length === 0,
    plan: plan,
    errors: errors,
    inputErrors: unique(inputErrors || []),
    shapeErrors: shapeErrors,
    warnings: unique(warnings || []),
    meta: meta || {}
  };
}

function normalizeGlob(pattern) {
  var p = clean(pattern, 500).trim().replace(/\\/g, '/').replace(/^\.?\//, '').replace(/\/+/g, '/');
  if (p.slice(-1) === '/') p += '**';
  return p;
}
function globParts(pattern) {
  return normalizeGlob(pattern).split('/').filter(Boolean);
}
function compatibleSegment(a, b) {
  if (a === b) return true;
  if (/[*?[]/.test(a) || /[*?[]/.test(b)) return true;
  return false;
}
function globOverlap(a, b) {
  var A = globParts(a), B = globParts(b);
  if (!A.length || !B.length) return false;
  var memo = Object.create(null);
  function scan(i, j) {
    if (i === A.length && j === B.length) return true;
    var key = i + ':' + j;
    if (key in memo) return memo[key];
    var yes = false;
    if (A[i] === '**') yes = scan(i + 1, j) || (j < B.length && scan(i, j + 1));
    else if (B[j] === '**') yes = scan(i, j + 1) || (i < A.length && scan(i + 1, j));
    else if (i < A.length && j < B.length && compatibleSegment(A[i], B[j])) yes = scan(i + 1, j + 1);
    memo[key] = yes;
    return yes;
  }
  return scan(0, 0);
}
function findConflicts(claims) {
  var conflicts = [];
  for (var a = 0; a < claims.length; a++) {
    for (var b = a + 1; b < claims.length; b++) {
      if (globOverlap(claims[a], claims[b])) conflicts.push({ a: claims[a], b: claims[b], aIndex: a, bIndex: b });
    }
  }
  return conflicts;
}

function compileFileSplit(input) {
  input = input || {};
  var errors = [], warnings = [];
  var feature = clean(input.feature, 5000).trim();
  var maxClaims = clampInt(input.maxClaims, 6, 2, 12);
  var claims = boundedLines(input.claims, maxClaims, warnings, 'Claims');
  var architect = String(input.architect || ''), integrator = String(input.integrator || '');
  var writers = pool(input.writers);
  if (!feature) errors.push('Feature description is required.');
  if (claims.length < 2) errors.push('At least two file or glob ownership claims are required.');
  needRole(architect, 'Architect', errors);
  needRole(integrator, 'Integrator', errors);
  if (!writers.length) errors.push('At least one writer bot is required.');
  warnings.push('Glob overlap is conservative: wildcard intersections may be over-reported because no file system is inspected.');
  var conflicts = findConflicts(claims);
  var claimText = claims.map(function (c, i) { return (i + 1) + '. ' + c; }).join('\n');
  var steps = [makeStep('scope', architect,
    'Feature: ' + feature + '\n\nOwnership claims:\n' + claimText +
    '\n\nProduce a concrete ownership map, identify ambiguity, and define narrow interfaces before implementation. Do not implement yet. End with the exact token OWNERSHIP-MAP.',
    [], ['OWNERSHIP-MAP'], true)];
  claims.forEach(function (claim, i) {
    var id = 'write-' + (i + 1), deps = ['scope'];
    conflicts.forEach(function (c) { if (c.bIndex === i) deps.push('write-' + (c.aIndex + 1)); });
    steps.push(makeStep(id, writers[i % writers.length] || '',
      'Implement the feature slice owned by this claim only: ' + claim +
      '\nFeature: ' + brief(feature, 700) +
      '\nStay inside the claim. If an outside edit appears necessary, stop and report the dependency instead. End with exact token CLAIM-' + (i + 1) + '-DONE plus files changed and verification run.',
      deps, ['CLAIM-' + (i + 1) + '-DONE'], false));
  });
  var writerIds = claims.map(function (_, i) { return 'write-' + (i + 1); });
  steps.push(makeStep('integrate', integrator,
    'Integrate all accepted writer outputs for: ' + brief(feature, 700) +
    '\nResolve boundary mismatches, inspect overlapping claims, run focused verification, and report remaining risk. End with exact token INTEGRATION-REPORT.',
    writerIds, ['INTEGRATION-REPORT'], true));
  return outcome({ title: 'File ownership split: ' + brief(feature, 70), steps: steps }, errors, warnings, {
    conflicts: conflicts,
    claimCount: claims.length,
    serialization: 'Every overlapping writer depends on all earlier overlapping writers; non-overlapping writers can run concurrently.'
  });
}

function compileContractBuild(input) {
  input = input || {};
  var errors = [], warnings = [];
  var contract = clean(input.contract, 6000).trim();
  var providerScope = clean(input.providerScope, 2500).trim();
  var maxConsumers = clampInt(input.maxConsumers, 4, 1, 8);
  var consumers = boundedLines(input.consumers, maxConsumers, warnings, 'Consumers');
  var architect = String(input.architect || ''), provider = String(input.provider || ''), integrator = String(input.integrator || '');
  var consumerBots = pool(input.consumerBots);
  if (!contract) errors.push('API or interface contract is required.');
  if (!providerScope) errors.push('Provider scope is required.');
  if (!consumers.length) errors.push('At least one consumer surface is required.');
  needRole(architect, 'API architect', errors);
  needRole(provider, 'Provider', errors);
  needRole(integrator, 'Integration', errors);
  if (!consumerBots.length) errors.push('At least one consumer bot is required.');
  var steps = [makeStep('contract', architect,
    'Publish the implementation-ready contract first.\n\nContract source:\n' + contract +
    '\n\nDefine exact inputs, outputs, errors, versioning, and examples. No implementation in this step. End with exact token CONTRACT-PUBLISHED.',
    [], ['CONTRACT-PUBLISHED'], true)];
  steps.push(makeStep('provider', provider,
    'Implement the provider strictly against the approved contract.\nScope: ' + providerScope +
    '\nDo not change the contract; report any defect instead. End with exact token PROVIDER-READY, verification evidence, and known gaps.',
    ['contract'], ['PROVIDER-READY'], false));
  var consumerIds = [];
  consumers.forEach(function (surface, i) {
    var id = 'consumer-' + (i + 1);
    consumerIds.push(id);
    steps.push(makeStep(id, consumerBots[i % consumerBots.length] || '',
      'Implement this consumer strictly against the approved contract: ' + surface +
      '\nUse mocked or contract examples until the provider output is integrated. Do not alter provider behavior. End with exact token CONSUMER-' + (i + 1) + '-READY and verification evidence.',
      ['contract'], ['CONSUMER-' + (i + 1) + '-READY'], false));
  });
  steps.push(makeStep('integrate', integrator,
    'Integrate provider and consumer outputs. Exercise contract examples and failure cases end to end, resolve only integration mismatches, and list any contract defects requiring a new revision. End with exact token INTEGRATION-REPORT.',
    ['provider'].concat(consumerIds), ['INTEGRATION-REPORT'], true));
  return outcome({ title: 'Contract-first parallel build', steps: steps }, errors, warnings, {
    consumerCount: consumers.length,
    parallelism: 'Provider and all consumers depend only on the approved contract, then converge at integration.'
  });
}

function compileBugHunt(input) {
  input = input || {};
  var errors = [], warnings = [];
  var bug = clean(input.bug, 5000).trim();
  var repro = clean(input.repro, 4000).trim();
  var areas = clean(input.areas, 2500).trim();
  var seeds = boundedLines(input.seeds, 6, warnings, 'Hypothesis seeds');
  var investigators = pool(input.investigators);
  var maxHyp = clampInt(input.maxHypotheses, 3, 2, 4);
  var reproducer = String(input.reproducer || ''), minimizer = String(input.minimizer || '');
  var fixer = String(input.fixer || ''), regression = String(input.regression || ''), proof = String(input.proof || '');
  if (!bug) errors.push('Bug report is required.');
  if (!repro) errors.push('Reproduction notes are required.');
  ['Reproducer|reproducer', 'Minimizer|minimizer', 'Fixer|fixer', 'Regression|regression', 'Proof|proof'].forEach(function (pair) {
    var p = pair.split('|'); needRole(input[p[1]], p[0], errors);
  });
  investigators = investigators.slice(0, maxHyp);
  if (unique(investigators).length < 2) errors.push('At least two distinct hypothesis bots are required.');
  if (minimizer && minimizer === reproducer) errors.push('Minimizer must be independent from the reproducer.');
  if (proof && proof === fixer) errors.push('Proof reviewer must be independent from the fixer.');
  var lenses = ['state or lifecycle ordering', 'input boundary and validation', 'environment or regression drift', 'data shape or integration contract'];
  var count = Math.min(maxHyp, investigators.length);
  var steps = [makeStep('reproduce', reproducer,
    'Reproduce this bug before attempting diagnosis.\nBug: ' + bug + '\nReproduction notes:\n' + repro +
    '\nRecord exact trigger, expected/actual behavior, environment, and reliability. If not reproducible, stop there. End with exact token REPRODUCTION-STATUS.',
    [], ['REPRODUCTION-STATUS'], true)];
  steps.push(makeStep('minimize', minimizer,
    'Independently minimize the approved reproduction. Remove irrelevant state, data, and steps while preserving failure. Produce the smallest reproducer and exact token MINIMIZED-CASE.',
    ['reproduce'], ['MINIMIZED-CASE'], false));
  var hypIds = [];
  for (var i = 0; i < count; i++) {
    var seed = seeds[i] ? '\nUser seed to test: ' + seeds[i] : '';
    var id = 'hypothesis-' + (i + 1);
    hypIds.push(id);
    steps.push(makeStep(id, investigators[i] || '',
      'Competing independent hypothesis ' + (i + 1) + ', lens: ' + lenses[i % lenses.length] + '.' + seed +
      '\nUse only the approved reproduction and evidence you gather yourself. Do not adopt another specialist\'s conclusion. State prediction, experiment, evidence, confidence limits, and exact token HYPOTHESIS-' + (i + 1) + '.',
      ['reproduce'], ['HYPOTHESIS-' + (i + 1)], false));
  }
  steps.push(makeStep('diagnose', minimizer,
    'Compare the minimized case with every competing hypothesis. Name the evidence that discriminates them, choose the best-supported root cause or state what remains unknown. End with exact token ROOT-CAUSE-DECISION.',
    ['minimize'].concat(hypIds), ['ROOT-CAUSE-DECISION'], false));
  steps.push(makeStep('regression', regression,
    'Before the fix, encode the minimized failure as a durable regression test. Show it fails for the diagnosed reason, or stop and report why. End with exact token REGRESSION-TEST.',
    ['diagnose'], ['REGRESSION-TEST'], true));
  steps.push(makeStep('fix', fixer,
    'Implement the smallest corrective fix for the approved root cause. Relevant areas: ' + (areas || 'not supplied') +
    '\nDo not broaden scope. Run the regression and focused checks. End with exact token FIX-COMPLETE and verification evidence.',
    ['regression'], ['FIX-COMPLETE'], false));
  steps.push(makeStep('proof', proof,
    'Independently prove or reject the fix. Re-run the minimized case, regression, relevant edge cases, and inspect for workaround-only treatment. End with exact token PROOF-OF-FIX or PROOF-FAILED plus evidence.',
    ['fix'], ['PROOF-OF-FIX'], true));
  return outcome({ title: 'Reproduce-first bug hunt', steps: steps }, errors, warnings, {
    hypothesisCount: count,
    gates: ['reproduction review', 'regression review', 'independent proof review']
  });
}

function parseEstimates(text) {
  return lines(text).map(function (line, i) {
    var m = line.match(/^(.+?)\s*[:=]\s*(\d+(?:\.\d+)?)$/) || line.match(/^(\d+(?:\.\d+)?)$/);
    if (!m) return null;
    var value = parseFloat(m[2] || m[1]);
    return isFinite(value) && value > 0 ? { label: m[2] ? m[1].trim() : 'estimate-' + (i + 1), value: value } : null;
  }).filter(Boolean).slice(0, 30);
}
function estimateStats(estimates, thresholdPct) {
  if (estimates.length < 2) return null;
  var values = estimates.map(function (x) { return x.value; }).sort(function (a, b) { return a - b; });
  var mid = Math.floor(values.length / 2);
  var median = values.length % 2 ? values[mid] : (values[mid - 1] + values[mid]) / 2;
  var outliers = estimates.filter(function (x) { return Math.abs(x.value - median) / median * 100 >= thresholdPct; });
  return {
    median: median,
    spreadPct: median ? Math.round((values[values.length - 1] - values[0]) / median * 100) : 0,
    thresholdPct: thresholdPct,
    outliers: outliers,
    caveat: 'Heuristic only; these are relative deviations from the median, not effort predictions.'
  };
}
function compileBlindEstimation(input) {
  input = input || {};
  var errors = [], warnings = [];
  var scope = clean(input.scope, 5000).trim();
  var items = boundedLines(input.items, 12, warnings, 'Work items');
  var threshold = clampInt(input.threshold, 30, 10, 100);
  var estimates = parseEstimates(input.estimates);
  var estimators = pool(input.estimators).slice(0, 5);
  var reconciler = String(input.reconciler || ''), decider = String(input.decider || ''), implementer = String(input.implementer || '');
  if (!scope) errors.push('Scope is required.');
  if (!items.length) errors.push('At least one work item is required.');
  if (unique(estimators).length < 3) errors.push('At least three distinct estimator bots are required.');
  needRole(reconciler, 'Reconciler', errors);
  needRole(decider, 'Decision lead', errors);
  needRole(implementer, 'Implementer', errors);
  if (estimators.indexOf(reconciler) !== -1) warnings.push('Reconciler is also an estimator; independence is reduced.');
  var stats = estimateStats(estimates, threshold);
  var itemText = items.map(function (x, i) { return (i + 1) + '. ' + x; }).join('\n');
  var lenses = ['delivery risk', 'implementation complexity', 'dependency and integration cost', 'operational and testing cost', 'unknowns and rollback cost'];
  var steps = estimators.map(function (bot, i) {
    return makeStep('estimate-' + (i + 1), bot,
      'Blind independent estimate. Do not inspect or infer another specialist\'s estimate. Lens emphasis: ' + lenses[i % lenses.length] +
      '.\nScope: ' + scope + '\nWork items:\n' + itemText +
      '\nEstimate each item with a range, dominant assumptions, and unknowns. Avoid false precision. End with exact token ESTIMATE-' + (i + 1) + '.',
      [], ['ESTIMATE-' + (i + 1)], false);
  });
  var estimateIds = steps.map(function (st) { return st.id; });
  var baseline = stats ? '\nOptional baseline statistics supplied by user: median ' + stats.median + ', spread about ' + stats.spreadPct + '%, outliers: ' + (stats.outliers.map(function (x) { return x.label; }).join(', ') || 'none') + '. Treat as context, not truth.' : '';
  steps.push(makeStep('reconcile', reconciler,
    'Reconcile the blind estimates only after all are complete. Compare assumptions rather than averaging blindly, isolate outliers, ask one focused reconciliation question per material disagreement, and produce a consensus range with uncertainty.' + baseline +
    '\nEnd with exact token RECONCILED-ESTIMATE.',
    estimateIds, ['RECONCILED-ESTIMATE'], false));
  steps.push(makeStep('decision', decider,
    'Make the planning decision from the reconciled range: choose scope, sequencing, and explicit stop/go criteria. Preserve uncertainty; do not convert ranges into fake exact dates. End with exact token DECISION-GATE.',
    ['reconcile'], ['DECISION-GATE'], true));
  steps.push(makeStep('implement', implementer,
    'Implement only the scope approved at the human decision gate. If approval is absent or conditional, stop and ask. Maintain the stated stop/go criteria. End with exact token IMPLEMENTATION-STARTED and initial verification.',
    ['decision'], ['IMPLEMENTATION-STARTED'], false));
  return outcome({ title: 'Blind estimation and gated implementation', steps: steps }, errors, warnings, {
    stats: stats,
    estimatorCount: estimators.length,
    userCheck: 'The decision step requires human approval before implementation can begin.'
  });
}

function normalizeLocale(raw) {
  var s = String(raw || '').trim();
  if (!/^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$/.test(s)) return null;
  return s.split('-').map(function (part, i) {
    if (i === 0) return part.toLowerCase();
    if (part.length === 2) return part.toUpperCase();
    return part.charAt(0).toUpperCase() + part.slice(1).toLowerCase();
  }).join('-');
}
function parseLocales(text, max, warnings) {
  var invalid = [], out = [];
  clean(text, 2000).split(/[\n,]+/).map(function (x) { return x.trim(); }).filter(Boolean).forEach(function (raw) {
    var loc = normalizeLocale(raw);
    if (loc && out.indexOf(loc) === -1) out.push(loc);
    else if (!loc) invalid.push(raw);
  });
  if (out.length > max) { warnings.push('Locales capped at ' + max + '.'); out = out.slice(0, max); }
  return { locales: out, invalid: invalid };
}
function parseGlossary(text, locales, warnings) {
  var entries = [], conflicts = [];
  lines(text).slice(0, 100).forEach(function (line) {
    var parts = line.split('|').map(function (x) { return x.trim(); }).filter(Boolean);
    if (parts.length < 2) { warnings.push('Ignored malformed glossary line: ' + brief(line, 80)); return; }
    var entry = { term: parts[0], translations: {} };
    parts.slice(1).forEach(function (part) {
      var eq = part.indexOf('=');
      if (eq < 1) { warnings.push('Ignored malformed glossary translation: ' + brief(part, 80)); return; }
      var loc = normalizeLocale(part.slice(0, eq)), val = part.slice(eq + 1).trim();
      if (!loc || !val) warnings.push('Ignored malformed glossary translation: ' + brief(part, 80));
      else if (entry.translations[loc] && entry.translations[loc] !== val) conflicts.push({ term: entry.term, locale: loc, first: entry.translations[loc], second: val });
      else entry.translations[loc] = val;
    });
    entries.push(entry);
  });
  var gaps = [];
  entries.forEach(function (entry) {
    locales.forEach(function (loc) {
      if (!entry.translations[loc]) gaps.push({ term: entry.term, locale: loc });
    });
  });
  return { entries: entries, gaps: gaps.slice(0, 100), conflicts: conflicts.slice(0, 100) };
}
function localeId(locale) {
  return locale.toLowerCase().replace(/[^a-z0-9-]/g, '-');
}
function compileLocaleFactory(input) {
  input = input || {};
  var errors = [], warnings = [];
  var source = clean(input.source, 6000).trim();
  var maxLocales = clampInt(input.maxLocales, 4, 2, 8);
  var parsed = parseLocales(input.locales, maxLocales, warnings);
  var glossaryLead = String(input.glossaryLead || ''), releaseLead = String(input.releaseLead || '');
  var translators = pool(input.translators), qaBots = pool(input.qaBots);
  if (!source) errors.push('Source content or build context is required.');
  if (parsed.invalid.length) errors.push('Invalid locale tags: ' + parsed.invalid.join(', ') + '.');
  if (parsed.locales.length < 2) errors.push('At least two valid target locales are required.');
  needRole(glossaryLead, 'Glossary lead', errors);
  needRole(releaseLead, 'Release lead', errors);
  if (!translators.length) errors.push('At least one translation bot is required.');
  if (!qaBots.length) errors.push('At least one round-trip QA bot is required.');
  var glossary = parseGlossary(input.glossary, parsed.locales, warnings);
  var glossaryText = glossary.entries.map(function (entry) {
    var translations = Object.keys(entry.translations).map(function (loc) { return loc + '=' + entry.translations[loc]; }).join(', ');
    return entry.term + ': ' + translations;
  }).join('\n') || 'No starter glossary supplied.';
  var gapText = glossary.gaps.slice(0, 15).map(function (g) { return g.term + ' missing ' + g.locale; }).join('; ') || 'none detected';
  var steps = [makeStep('glossary', glossaryLead,
    'Create the shared terminology base before translation.\nLocales: ' + parsed.locales.join(', ') + '\nStarter glossary:\n' + glossaryText +
    '\nDetected gaps: ' + gapText + '\nResolve conflicts, fill critical gaps, mark uncertain terms, and end with exact token GLOSSARY-LOCKED.',
    [], ['GLOSSARY-LOCKED'], true)];
  var qaIds = [];
  parsed.locales.forEach(function (locale, i) {
    var sid = localeId(locale), trId = 'translate-' + sid, qaId = 'roundtrip-' + sid;
    var translator = translators[i % translators.length] || '';
    var qa = qaBots[i % qaBots.length] || '';
    if (qa === translator && qaBots.length > 1) qa = qaBots[(i + 1) % qaBots.length];
    else if (qa === translator) warnings.push('Round-trip QA for ' + locale + ' is not independent because only one QA bot was selected.');
    steps.push(makeStep(trId, translator,
      'Translate or adapt the source for ' + locale + ' using the locked glossary exactly.\nSource/context:\n' + source +
      '\nPreserve placeholders, markup, tone, and product terminology. Report untranslatable ambiguity. End with exact token TRANSLATE-' + locale + '.',
      ['glossary'], ['TRANSLATE-' + locale], false));
    steps.push(makeStep(qaId, qa,
      'Independent round-trip QA for ' + locale + '. Translate the target back without looking at the source intent, compare meaning, terminology, placeholders, formatting, and locale conventions. Correct only proven defects and list residual risk. End with exact token ROUNDTRIP-' + locale + '.',
      [trId], ['ROUNDTRIP-' + locale], false));
    qaIds.push(qaId);
  });
  steps.push(makeStep('consistency', glossaryLead,
    'Audit all round-trip QA outputs across locales for inconsistent terminology, divergent meaning, placeholder corruption, and locale-specific omissions. Produce a corrective action list. End with exact token CONSISTENCY-AUDIT.',
    qaIds, ['CONSISTENCY-AUDIT'], false));
  steps.push(makeStep('release-gate', releaseLead,
    'Prepare the release decision package: accepted locales, blocked locales, unresolved terminology, verification evidence, and rollback notes. Do not release in this step. End with exact token RELEASE-DECISION-READY.',
    ['consistency'], ['RELEASE-DECISION-READY'], true));
  if (input.includeRelease === true) {
    steps.push(makeStep('release', releaseLead,
      'Only after explicit human approval of the release gate, apply the approved locale artifacts. Do not include blocked or unapproved locales. End with exact token RELEASED and a concise manifest.',
      ['release-gate'], ['RELEASED'], false));
  }
  return outcome({ title: 'Multi-locale consistency factory', steps: steps }, errors, warnings, {
    locales: parsed.locales,
    glossaryGaps: glossary.gaps,
    glossaryConflicts: glossary.conflicts,
    releaseIncluded: input.includeRelease === true,
    approval: 'Release is a separate opt-in step gated by human review.'
  });
}

function el(tag, cls, text) {
  var node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text != null) node.textContent = text;
  return node;
}
function makeButton(label, handler, primary) {
  var b = el('button', primary ? 'primary' : '', label);
  b.type = 'button';
  b.addEventListener('click', handler);
  return b;
}
function rosterBots(ctx) {
  var roster = ctx && ctx.roster || {};
  var bots = Array.isArray(roster.bots) ? roster.bots : [];
  return bots.filter(function (bot) {
    return bot && typeof bot.id === 'string' && bot.id && !bot.is_manager && bot.id !== roster.manager_id;
  });
}
function say(ctx, message) {
  if (!ctx || typeof ctx.note !== 'function') return;
  if (typeof ctx.alive === 'function' && !ctx.alive()) return;
  ctx.note(message);
}
function addOptions(select, bots, selected, multiple) {
  var empty = document.createElement('option');
  empty.value = '';
  empty.textContent = multiple ? '' : 'Choose bot';
  if (!multiple) select.appendChild(empty);
  bots.forEach(function (bot) {
    var opt = document.createElement('option');
    opt.value = bot.id;
    opt.textContent = (bot.name || bot.id) + (bot.role ? ' — ' + bot.role : '');
    if (multiple ? (selected || []).indexOf(bot.id) !== -1 : selected === bot.id) opt.selected = true;
    select.appendChild(opt);
  });
}
function fieldControl(def, ctx, initial) {
  var input;
  if (def.type === 'textarea') {
    input = document.createElement('textarea');
    input.rows = def.rows || 4;
    input.value = initial == null ? '' : String(initial);
    if (def.placeholder) input.placeholder = def.placeholder;
  } else if (def.type === 'roster' || def.type === 'multiroster') {
    input = document.createElement('select');
    if (def.type === 'multiroster') { input.multiple = true; input.size = 4; }
    addOptions(input, rosterBots(ctx), initial, def.type === 'multiroster');
  } else {
    input = document.createElement('input');
    input.type = def.type === 'number' ? 'number' : def.type === 'checkbox' ? 'checkbox' : 'text';
    if (def.type === 'number') {
      if (def.min != null) input.min = String(def.min);
      if (def.max != null) input.max = String(def.max);
      input.value = String(initial == null ? def.value : initial);
    } else if (def.type === 'checkbox') input.checked = initial === true;
    else input.value = initial == null ? '' : String(initial);
  }
  function read() {
    if (def.type === 'checkbox') return input.checked;
    if (def.type === 'multiroster') return Array.prototype.filter.call(input.options, function (o) { return o.selected; }).map(function (o) { return o.value; });
    return input.value;
  }
  function write(value) {
    if (def.type === 'checkbox') input.checked = value === true;
    else if (def.type === 'multiroster') Array.prototype.forEach.call(input.options, function (o) { o.selected = (value || []).indexOf(o.value) !== -1; });
    else input.value = value == null ? '' : String(value);
  }
  var label = el('label', 'card stack');
  label.appendChild(el('span', 'muted', def.label));
  if (def.help) label.appendChild(el('span', 'muted', def.help));
  label.appendChild(input);
  return { label: label, input: input, read: read, write: write };
}
function parseCommaList(value) {
  return unique(String(value || '').split(',').map(function (x) { return x.trim(); }));
}
function planSummary(result) {
  var linesOut = [result.plan.title, result.plan.steps.length + ' steps'];
  if (result.meta.conflicts && result.meta.conflicts.length) linesOut.push('serialized conflicts: ' + result.meta.conflicts.length);
  if (result.meta.stats) linesOut.push('baseline spread: about ' + result.meta.stats.spreadPct + '% (heuristic)');
  if (result.meta.locales) linesOut.push('locales: ' + result.meta.locales.join(', '));
  linesOut.push('Open Review mission to edit and authorize execution.');
  return linesOut.join('\n');
}
function renderMissionResult(out, ctx, cfg, result) {
  out.textContent = '';
  var statusClass = result.ok ? 'good' : 'bad';
  out.appendChild(el('div', statusClass, result.ok ? 'Compiled plan is structurally valid.' : 'Compiled plan needs attention before review.'));
  if (result.errors.length) {
    var errCard = el('div', 'card stack');
    errCard.appendChild(el('strong', 'bad', 'Blocking issues'));
    result.errors.slice(0, 12).forEach(function (msg) { errCard.appendChild(el('div', 'bad', msg)); });
    out.appendChild(errCard);
  }
  if (result.warnings.length) {
    var warnCard = el('div', 'card stack');
    warnCard.appendChild(el('strong', 'warn', 'Heuristic limits and warnings'));
    result.warnings.slice(0, 12).forEach(function (msg) { warnCard.appendChild(el('div', 'warn', msg)); });
    out.appendChild(warnCard);
  }
  var metaLine = el('div', 'muted', planSummary(result).split('\n').slice(1, -1).join(' · ') || 'Review dependencies and gates below.');
  out.appendChild(metaLine);
  var grid = el('div', 'grid');
  var validIds = rosterBots(ctx).map(function (b) { return b.id; });
  var live = el('div', 'muted', '');
  var reviewBtn;
  function audit() {
    var errors = validatePlan(result.plan);
    result.plan.steps.forEach(function (st) {
      if (!st.bot_id) errors.push(st.id + ': choose a bot before review.');
      else if (validIds.indexOf(st.bot_id) === -1) errors.push(st.id + ': bot is not an available non-manager roster bot.');
    });
    errors = unique(errors);
    var usable = errors.length === 0 && result.inputErrors.length === 0;
    live.className = usable ? 'good' : 'warn';
    live.textContent = usable ? 'Ready for editable fleet review.' : unique(result.inputErrors.concat(errors)).slice(0, 3).join(' ');
    if (reviewBtn) reviewBtn.disabled = !usable;
    return usable;
  }
  result.plan.steps.forEach(function (st) {
    var card = el('div', 'card stack');
    var head = el('div', 'row');
    head.appendChild(el('strong', '', st.id));
    head.appendChild(el('span', 'muted', st.review ? 'human review gate' : 'automatic continuation'));
    card.appendChild(head);
    var botLabel = el('label', 'stack');
    botLabel.appendChild(el('span', 'muted', 'Bot'));
    var botSelect = document.createElement('select');
    addOptions(botSelect, rosterBots(ctx), validIds.indexOf(st.bot_id) !== -1 ? st.bot_id : '', false);
    botSelect.addEventListener('change', function () { st.bot_id = botSelect.value; audit(); });
    botLabel.appendChild(botSelect);
    card.appendChild(botLabel);
    var taskLabel = el('label', 'stack');
    taskLabel.appendChild(el('span', 'muted', 'Task'));
    var task = document.createElement('textarea');
    task.rows = 5;
    task.value = st.task;
    task.addEventListener('input', function () { st.task = clean(task.value, TASK_CAP); audit(); });
    taskLabel.appendChild(task);
    card.appendChild(taskLabel);
    var depsLabel = el('label', 'stack');
    depsLabel.appendChild(el('span', 'muted', 'Depends on step ids, comma separated'));
    var deps = document.createElement('input');
    deps.type = 'text';
    deps.value = st.after.join(', ');
    deps.addEventListener('input', function () { st.after = parseCommaList(deps.value); audit(); });
    depsLabel.appendChild(deps);
    card.appendChild(depsLabel);
    var checksLabel = el('label', 'stack');
    checksLabel.appendChild(el('span', 'muted', 'Required result substrings, comma separated'));
    var checks = document.createElement('input');
    checks.type = 'text';
    checks.value = st.checks.join(', ');
    checks.addEventListener('input', function () { st.checks = parseCommaList(checks.value); audit(); });
    checksLabel.appendChild(checks);
    card.appendChild(checksLabel);
    var reviewLabel = el('label', 'row');
    var review = document.createElement('input');
    review.type = 'checkbox';
    review.checked = st.review;
    review.addEventListener('change', function () { st.review = review.checked; audit(); });
    reviewLabel.appendChild(review);
    reviewLabel.appendChild(el('span', '', 'Require human approval after this step'));
    card.appendChild(reviewLabel);
    grid.appendChild(card);
  });
  out.appendChild(grid);
  out.appendChild(live);
  var actions = el('div', 'row');
  reviewBtn = makeButton('Review mission', function () {
    if (!audit()) return;
    try {
      var copy = JSON.parse(JSON.stringify(result.plan));
      var maybe = ctx.fleet(copy);
      if (maybe && typeof maybe.catch === 'function') maybe.catch(function (err) { say(ctx, 'Fleet review failed: ' + err.message); });
      say(ctx, 'Mission opened for editable review; no work is authorized until you approve it there.');
    } catch (err) {
      say(ctx, 'Fleet review failed: ' + err.message);
    }
  }, true);
  actions.appendChild(reviewBtn);
  actions.appendChild(makeButton('Copy plan JSON', function () {
    ctx.copy(JSON.stringify(result.plan, null, 2));
    say(ctx, 'Plan JSON copied.');
  }));
  actions.appendChild(makeButton('Download plan', function () {
    ctx.download(cfg.id + '-plan.json', JSON.stringify(result.plan, null, 2));
  }));
  actions.appendChild(makeButton('Put summary in composer', function () {
    ctx.put(planSummary(result));
    say(ctx, 'Summary added to composer for review.');
  }));
  out.appendChild(actions);
  audit();
}
function mountMission(root, ctx, cfg) {
  root.textContent = '';
  var wrap = el('div', 'stack');
  wrap.appendChild(el('div', 'muted', cfg.description));
  if (!rosterBots(ctx).length) wrap.appendChild(el('div', 'warn', 'No non-manager bots are available in the roster. Plans cannot be reviewed until real bots are configured; none are substituted.'));
  var saved = {};
  try { saved = ctx.load(cfg.id + '-setup', {}) || {}; } catch (err) { saved = {}; }
  var controls = {}, form = el('div', 'grid');
  cfg.fields.forEach(function (def) {
    var initial = saved.hasOwnProperty(def.key) ? saved[def.key] : def.value;
    var ctl = fieldControl(def, ctx, initial);
    controls[def.key] = ctl;
    form.appendChild(ctl.label);
  });
  wrap.appendChild(form);
  var sampleNote = el('div', 'warn', '');
  wrap.appendChild(sampleNote);
  var actions = el('div', 'row');
  var output = el('div', 'stack');
  function values() {
    var v = {};
    cfg.fields.forEach(function (def) { v[def.key] = controls[def.key].read(); });
    return v;
  }
  actions.appendChild(makeButton('Load simulated sample', function () {
    cfg.fields.forEach(function (def) {
      if (cfg.sample.hasOwnProperty(def.key)) controls[def.key].write(cfg.sample[def.key]);
    });
    sampleNote.textContent = 'SIMULATED SAMPLE loaded for editing only. It does not authorize any mission or represent real repository state.';
    say(ctx, 'Simulated sample loaded; nothing was authorized.');
  }));
  actions.appendChild(makeButton('Compile mission', function () {
    sampleNote.textContent = '';
    var result;
    try { result = cfg.compile(values()); }
    catch (err) { result = outcome({ title: cfg.title, steps: [makeStep('invalid', '', 'Compilation failed.', [], [], false)] }, ['Compilation failed: ' + err.message], [], {}); }
    renderMissionResult(output, ctx, cfg, result);
  }, true));
  actions.appendChild(makeButton('Save setup', function () {
    ctx.save(cfg.id + '-setup', values());
    say(ctx, 'Setup saved only because you clicked Save setup.');
  }));
  wrap.appendChild(actions);
  wrap.appendChild(output);
  root.appendChild(wrap);
}

var engine = {
  validatePlan: validatePlan,
  globOverlap: globOverlap,
  findConflicts: findConflicts,
  compileFileSplit: compileFileSplit,
  compileContractBuild: compileContractBuild,
  compileBugHunt: compileBugHunt,
  compileBlindEstimation: compileBlindEstimation,
  compileLocaleFactory: compileLocaleFactory,
  parseGlossary: parseGlossary,
  parseLocales: parseLocales,
  estimateStats: estimateStats
};

var tools = [
  {
    key: 'file',
    id: 'protocol-1',
    title: 'File ownership split',
    description: 'Compile a feature implementation into owned file or glob lanes, detect overlap, and serialize only conflicting writers.',
    compile: compileFileSplit,
    fields: [
      { key: 'feature', label: 'Feature to implement', type: 'textarea', rows: 4 },
      { key: 'claims', label: 'Owned file/glob claims, one per line', type: 'textarea', rows: 6, help: 'Examples: src/api/** or src/ui/editor.ts. Overlap detection is conservative.' },
      { key: 'maxClaims', label: 'Maximum claims', type: 'number', min: 2, max: 12, value: 6 },
      { key: 'architect', label: 'Architect bot', type: 'roster' },
      { key: 'writers', label: 'Writer bot pool', type: 'multiroster', help: 'Claims are assigned round-robin across selected real bots.' },
      { key: 'integrator', label: 'Integration bot', type: 'roster' }
    ],
    sample: {
      feature: 'Add project-scoped search with saved filters, keyboard navigation, and result preview.',
      claims: 'src/search/**\nsrc/ui/**\nsrc/ui/search/**\ntests/search/**',
      maxClaims: 6
    }
  },
  {
    key: 'contract',
    id: 'protocol-2',
    title: 'Contract-first build',
    description: 'Publish an interface first, implement provider and consumers in parallel, then integrate their outputs.',
    compile: compileContractBuild,
    fields: [
      { key: 'contract', label: 'API/interface contract source', type: 'textarea', rows: 5 },
      { key: 'providerScope', label: 'Provider implementation scope', type: 'textarea', rows: 3 },
      { key: 'consumers', label: 'Consumer surfaces, one per line', type: 'textarea', rows: 4 },
      { key: 'maxConsumers', label: 'Maximum consumers', type: 'number', min: 1, max: 8, value: 4 },
      { key: 'architect', label: 'API architect bot', type: 'roster' },
      { key: 'provider', label: 'Provider bot', type: 'roster' },
      { key: 'consumerBots', label: 'Consumer bot pool', type: 'multiroster' },
      { key: 'integrator', label: 'Integration bot', type: 'roster' }
    ],
    sample: {
      contract: 'POST /v1/index/query\nRequest: {query:string, filters?:SavedFilter[]}\nResponse: {hits:Hit[], cursor?:string}\nErrors: INVALID_FILTER, INDEX_BUSY',
      providerScope: 'Implement the index query provider, validation, cursor paging, and focused tests in src/search/server/**.',
      consumers: 'Command palette search UI\nSaved filter editor\nCLI query command',
      maxConsumers: 4
    }
  },
  {
    key: 'bug',
    id: 'protocol-3',
    title: 'Reproduce-first bug hunt',
    description: 'Gate diagnosis on reproduction, minimize independently, compete hypotheses, then require regression and proof.',
    compile: compileBugHunt,
    fields: [
      { key: 'bug', label: 'Bug report', type: 'textarea', rows: 4 },
      { key: 'repro', label: 'Reproduction notes and environment', type: 'textarea', rows: 4 },
      { key: 'areas', label: 'Suspected code areas', type: 'textarea', rows: 2 },
      { key: 'seeds', label: 'Optional hypothesis seeds, one per line', type: 'textarea', rows: 3 },
      { key: 'maxHypotheses', label: 'Maximum competing hypotheses', type: 'number', min: 2, max: 4, value: 3 },
      { key: 'reproducer', label: 'Reproducer bot', type: 'roster' },
      { key: 'minimizer', label: 'Independent minimizer/diagnosis bot', type: 'roster' },
      { key: 'investigators', label: 'Hypothesis specialist pool', type: 'multiroster', help: 'Select at least two distinct real bots.' },
      { key: 'regression', label: 'Regression test bot', type: 'roster' },
      { key: 'fixer', label: 'Fixer bot', type: 'roster' },
      { key: 'proof', label: 'Independent proof reviewer bot', type: 'roster' }
    ],
    sample: {
      bug: 'Saved filters intermittently disappear after reload when two browser tabs are open.',
      repro: 'Open two tabs, save a filter in tab A, reload tab B within five seconds. About half the time the filter list is stale.',
      areas: 'src/search/filters.ts\nsrc/state/project-store.ts',
      seeds: 'last-write-wins race\nstorage event ordering',
      maxHypotheses: 3
    }
  },
  {
    key: 'estimate',
    id: 'protocol-4',
    title: 'Blind estimation gate',
    description: 'Collect independent specialist estimates, reconcile outliers, require a human decision, then gate implementation.',
    compile: compileBlindEstimation,
    fields: [
      { key: 'scope', label: 'Scope and constraints', type: 'textarea', rows: 4 },
      { key: 'items', label: 'Work items, one per line', type: 'textarea', rows: 5 },
      { key: 'estimates', label: 'Optional baseline estimates, label:number per line', type: 'textarea', rows: 3, help: 'Used only to flag relative outliers; not treated as predictions.' },
      { key: 'threshold', label: 'Outlier threshold percent', type: 'number', min: 10, max: 100, value: 30 },
      { key: 'estimators', label: 'Independent estimator pool', type: 'multiroster', help: 'Select at least three distinct real bots.' },
      { key: 'reconciler', label: 'Reconciler bot', type: 'roster' },
      { key: 'decider', label: 'Decision lead bot', type: 'roster' },
      { key: 'implementer', label: 'Implementation bot', type: 'roster' }
    ],
    sample: {
      scope: 'Implement project-scoped semantic search without disrupting existing indexing. Fixed two-week evaluation window.',
      items: 'Index schema migration\nQuery API and paging\nSearch UI\nReindex rollback tooling\nPerformance validation',
      estimates: 'optimistic: 8\nprior-project: 13\noperations: 18',
      threshold: 30
    }
  },
  {
    key: 'locale',
    id: 'protocol-5',
    title: 'Locale consistency factory',
    description: 'Run per-locale specialist lanes from a shared glossary, independently round-trip QA them, and gate optional release.',
    compile: compileLocaleFactory,
    fields: [
      { key: 'source', label: 'Source content or localization build context', type: 'textarea', rows: 5 },
      { key: 'locales', label: 'Target locales, comma or newline separated', type: 'textarea', rows: 2 },
      { key: 'glossary', label: 'Starter glossary, term | locale=translation per line', type: 'textarea', rows: 4 },
      { key: 'maxLocales', label: 'Maximum locales', type: 'number', min: 2, max: 8, value: 4 },
      { key: 'includeRelease', label: 'Include release step after approval', type: 'checkbox', value: false },
      { key: 'glossaryLead', label: 'Glossary/consistency lead bot', type: 'roster' },
      { key: 'translators', label: 'Translation specialist pool', type: 'multiroster' },
      { key: 'qaBots', label: 'Round-trip QA specialist pool', type: 'multiroster' },
      { key: 'releaseLead', label: 'Release lead bot', type: 'roster' }
    ],
    sample: {
      source: 'New saved-search settings panel: filter name, shared visibility, reindex warning, rollback action, and keyboard help text.',
      locales: 'fr-FR\nde-DE\nes-ES\nja-JP',
      glossary: 'saved filter | fr-FR=filtre enregistré | de-DE=gespeicherter Filter\nrollback | fr-FR=restauration | de-DE=Rollback',
      maxLocales: 4,
      includeRelease: false
    }
  }
];

if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') {
  window.McLab.register({
    id: 'protocol',
    title: 'Bot collaboration protocols',
    tools: tools.map(function (cfg) {
      return {
        id: cfg.id,
        title: cfg.title,
        description: cfg.description,
        mount: function (root, ctx) { mountMission(root, ctx, cfg); }
      };
    }),
    engine: engine
  });
}
}());
