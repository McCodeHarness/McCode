(function () {
'use strict';

var MAX_ITEMS = 30;

function text(v) { return v == null ? '' : String(v); }
function clip(s, n) { s = text(s); return s.length > n ? s.slice(0, n) + '\n…truncated…' : s; }
function parseJson(v) {
  if (v && typeof v === 'object') return v;
  try { return JSON.parse(text(v)); } catch (e) { return null; }
}
function timeOf(a) { return Date.parse(a && (a.updated_at || a.created_at)) || 0; }
function words(s) { return text(s).toLowerCase().match(/[a-z0-9_./-]{3,}/g) || []; }
function similarity(a, b) {
  var x = new Set(words(text(a).slice(0, 1200))), y = new Set(words(text(b).slice(0, 1200))), both = 0;
  x.forEach(function (w) { if (y.has(w)) both += 1; });
  return x.size && y.size ? both / Math.max(x.size, y.size) : 0;
}
function validStepId(s) { return /^[A-Za-z0-9-]+$/.test(s); }
function stepId(s) { return text(s).toLowerCase().replace(/[^a-z0-9-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 32) || 'step'; }
function nonManagerBots(roster) {
  return ((roster && roster.bots) || []).filter(function (b) { return b && b.id && !b.is_manager; });
}
function botExists(roster, id) { return nonManagerBots(roster).some(function (b) { return b.id === id; }); }
function exactPlan(title, steps) {
  if (!title || !Array.isArray(steps) || !steps.length || steps.length > 20) throw new Error('A mission needs 1-20 steps.');
  var seen = Object.create(null);
  steps.forEach(function (s) {
    if (seen[s.id]) throw new Error('Step ids must be unique.');
    seen[s.id] = true;
    if (!validStepId(s.id || '')) throw new Error('Step ids must be alphanumeric or hyphens.');
    if (!s.task) throw new Error('Every step needs a task.');
    if (!Array.isArray(s.after) || !Array.isArray(s.checks)) throw new Error('Step after/checks must be arrays.');
  });
  return { title: String(title).slice(0, 120), steps: steps.map(function (s) {
    return { id: s.id, bot_id: s.bot_id || '', task: clip(s.task, 6000), after: s.after.slice(), checks: s.checks.slice(), review: !!s.review };
  }) };
}
function causeOf(a) {
  var s = (text(a.result) + ' ' + text(a.task)).slice(0, 5000).toLowerCase(), cause = 'unknown failure';
  [['timeout|timed out|deadline', 'timeout'], ['permission denied|unauthorized|forbidden|authentication failed', 'permission or authentication'], ['enoent|no such file|not found|missing file', 'missing file or path'], ['test|assert|expect', 'test failure'], ['typeerror|syntaxerror|compile|lint|tsc', 'compile or type error'], ['network|econn|fetch|socket', 'network failure'], ['npm|dependency|module not found|package', 'dependency failure'], ['merge|conflict|rebase', 'merge conflict'], ['json|parse|schema|malformed', 'malformed structured output'], ['token|budget|context length|truncat', 'context or budget exhaustion']].some(function (p) {
    if (new RegExp(p[0]).test(s)) { cause = p[1]; return true; }
    return false;
  });
  return cause;
}
var MITIGATIONS = {
  timeout: 'Split the task, narrow the acceptance criteria, and require a concise completion report.',
  'permission or authentication': 'Verify credentials and repository permissions before retrying; do not embed secrets in the mission.',
  'missing file or path': 'Retry with exact paths from the workspace and ask the worker to confirm files before editing.',
  'test failure': 'Ask for a focused reproduction, the smallest fix, and the exact verification command output.',
  'compile or type error': 'Include the compiler diagnostic and require a clean typecheck or lint result.',
  'network failure': 'Prefer offline evidence; retry only after connectivity or service configuration is confirmed.',
  'dependency failure': 'Pin or install dependencies first, then rerun with the package manager output as a check.',
  'merge conflict': 'Refresh the workspace, isolate conflicting files, and retry one file group at a time.',
  'malformed structured output': 'Provide a strict output contract and require validation before completion.',
  'context or budget exhaustion': 'Use a shorter handoff containing only evidence, paths, and unresolved acceptance criteria.',
  'unknown failure': 'Retry with explicit evidence requirements and human review rather than repeating the same broad task.'
};
function clusterFailures(assignments, cap) {
  var groups = {};
  (assignments || []).filter(function (a) { return a && a.status === 'failed'; }).forEach(function (a) {
    var key = causeOf(a), label = key.split(':')[0];
    if (!groups[key]) groups[key] = { key: key, cause: label, count: 0, mitigation: MITIGATIONS[label] || MITIGATIONS['unknown failure'], items: [] };
    groups[key].count += 1;
    if (groups[key].items.length < 8) groups[key].items.push(a);
  });
  return Object.keys(groups).map(function (k) { return groups[k]; }).sort(function (a, b) { return b.count - a.count; }).slice(0, cap || MAX_ITEMS);
}
function retryPlan(cases, roster, overrideBot) {
  if (!cases.length) throw new Error('Select at least one failed assignment.');
  if (cases.length > 20) throw new Error('Select no more than 20 cases.');
  var steps = cases.map(function (a, i) {
    var bid = overrideBot || (botExists(roster, a.bot_id) ? a.bot_id : '');
    if (!bid) throw new Error('Choose a roster bot for assignment ' + (a.id || i + 1) + '; no substitute was invented.');
    return { id: 'retry-' + (i + 1), bot_id: bid, task: 'Recover failed assignment ' + a.id + '.\nOriginal task:\n' + clip(a.task, 900) + '\nObserved failure:\n' + clip(a.result, 900) + '\nDo not claim completion without concrete evidence and exact verification output.', after: [], checks: [], review: true };
  });
  return exactPlan('Recover ' + cases.length + ' failed assignments', steps);
}
function rescueAnalysis(assignments, threshold) {
  threshold = threshold == null ? 0.34 : threshold;
  var rows = [], all = (assignments || []).slice(0, 200).sort(function (a, b) { return timeOf(a) - timeOf(b); });
  all.filter(function (a) { return a && a.status === 'stopped'; }).forEach(function (a) {
    var newer = all.filter(function (b) { return b && b.status === 'completed' && timeOf(b) > timeOf(a); });
    var best = null, score = 0;
    newer.forEach(function (b) { var s = similarity(a.task, b.task); if (s > score) { score = s; best = b; } });
    rows.push({ assignment: a, coveredBy: score >= threshold ? best : null, overlap: score, outstanding: score < threshold });
  });
  return rows.slice(0, MAX_ITEMS);
}
function rescuePlan(rows, roster, overrideBot) {
  var open = rows.filter(function (r) { return r.selected && r.outstanding; });
  if (!open.length) throw new Error('Select at least one outstanding stopped assignment.');
  if (open.length > 20) throw new Error('Select no more than 20 cases.');
  return exactPlan('Rescue outstanding stopped work', open.map(function (r, i) {
    var a = r.assignment, bid = overrideBot || (botExists(roster, a.bot_id) ? a.bot_id : '');
    if (!bid) throw new Error('Choose a roster bot for ' + a.id + '.');
    return { id: 'rescue-' + (i + 1), bot_id: bid, task: 'Finish abandoned assignment ' + a.id + ' only where still outstanding.\nOriginal task:\n' + clip(a.task, 1000) + '\nPrior partial result:\n' + clip(a.result, 900) + '\nFirst inspect current workspace state; do not redo completed work.', after: [], checks: [], review: true };
  }));
}
function extractPaths(s) {
  var out = {}, re = /(?:[\w.-]+\/)+[\w.-]{1,80}|\b[\w.-]+\.(?:js|ts|tsx|jsx|py|json|css|html|md|yml|yaml|txt)\b/g, m;
  while ((m = re.exec(text(s))) && Object.keys(out).length < 20) out[m[0]] = 1;
  return Object.keys(out);
}
function redact(s) {
  return text(s).replace(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g, '[redacted-email]')
    .replace(/(api[_-]?key|token|secret|password)(\s*[:=]\s*)[^\s,;]+/gi, '$1$2[redacted]')
    .replace(/\b(?:sk|ghp|xox[baprs])-[A-Za-z0-9_-]{10,}\b/g, '[redacted-token]');
}
function evidenceLines(s) {
  return text(s).split(/\r?\n/).filter(function (l) { return /error|fail|pass|fixed|path|file|test|verify|result|modified/i.test(l); }).slice(0, 12);
}
function makeHandoff(items, budget, doRedact) {
  budget = Math.max(400, Math.min(20000, +budget || 3000));
  var selected = items.filter(function (x) { return x.selected; }).slice(0, 10);
  if (!selected.length) throw new Error('Select at least one prior result.');
  var each = Math.floor(budget / selected.length), sections = [], used = 0;
  selected.forEach(function (x, i) {
    var raw = clip(x.result, each), body = doRedact ? redact(raw) : raw;
    var paths = extractPaths(body), evidence = evidenceLines(body);
    var part = 'SOURCE ' + (i + 1) + ' assignment ' + x.id + ' (' + x.status + ')\nTASK: ' + clip(x.task, 260) + '\nPATHS: ' + (paths.join(', ') || 'none detected') + '\nEVIDENCE:\n' + (evidence.join('\n') || clip(body, each - 160));
    part = clip(part, each);
    used += part.length;
    sections.push({ id: x.id, text: part, paths: paths, omitted: raw.length > part.length });
  });
  return { text: 'SUCCESSOR HANDOFF (heuristic extraction; review before use)\n\n' + sections.map(function (s) { return s.text; }).join('\n\n'), sections: sections, budget: budget, used: used };
}
function outcome(a) { return a.status === 'completed' ? 1 : (a.status === 'failed' || a.status === 'stopped' ? 0 : null); }
function regressionReport(assignments) {
  var groups = {};
  (assignments || []).forEach(function (a) {
    if (!a || outcome(a) == null) return;
    var key = a.bot_id + '|' + words(a.task).slice(0, 8).join(' ');
    if (!groups[key]) groups[key] = { bot_id: a.bot_id, bot_name: a.bot_name || a.bot_id, taskKey: key.split('|')[1] || '(unlabeled task)', runs: [] };
    groups[key].runs.push(a);
  });
  return Object.keys(groups).map(function (k) {
    var g = groups[k]; g.runs.sort(function (a, b) { return timeOf(a) - timeOf(b); });
    if (g.runs.length < 2) return null;
    var vals = g.runs.map(outcome), half = Math.max(1, Math.floor(vals.length / 2));
    var avg = function (xs) { return xs.reduce(function (n, x) { return n + x; }, 0) / xs.length; };
    var early = avg(vals.slice(0, half)), late = avg(vals.slice(-half)), delta = late - early;
    return { bot_id: g.bot_id, bot_name: g.bot_name, taskKey: g.taskKey, runs: g.runs.length, successRate: avg(vals), delta: delta, direction: delta > 0.15 ? 'improving' : delta < -0.15 ? 'declining' : 'flat', alert: delta < -0.15 || vals[vals.length - 1] === 0, lastStatus: g.runs[g.runs.length - 1].status };
  }).filter(Boolean).sort(function (a, b) { return (b.alert - a.alert) || a.delta - b.delta; }).slice(0, MAX_ITEMS);
}
function rerunPlan(rows, roster, oldBot, newBot) {
  var chosen = rows.filter(function (r) { return r.selected; }).slice(0, 10);
  if (!chosen.length) throw new Error('Select at least one repeated task.');
  if (!botExists(roster, oldBot) || !botExists(roster, newBot)) throw new Error('Choose real non-manager roster bots for both rerun workers.');
  var steps = [];
  chosen.forEach(function (r, i) {
    [['old', oldBot], ['new', newBot]].forEach(function (p) {
      steps.push({ id: 'rr-' + (i + 1) + '-' + p[0], bot_id: p[1], task: 'Controlled regression rerun for repeated task pattern: ' + r.taskKey + '\nRun the smallest safe verification and report status, evidence, changed files, and duration. Do not broaden scope.', after: [], checks: [], review: true });
    });
  });
  return exactPlan('Controlled regression reruns', steps);
}
function getPath(obj, path) {
  return path.split('.').reduce(function (o, p) { return o == null ? undefined : o[p]; }, obj);
}
function validateResult(result, schema) {
  var spec = typeof schema === 'string' ? parseJson(schema) : schema;
  if (!spec || !spec.paths || typeof spec.paths !== 'object') return [{ path: '(schema)', expected: 'JSON object with paths', actual: 'invalid schema' }];
  var obj = parseJson(result);
  if (!obj) return [{ path: '(result)', expected: 'parseable JSON', actual: typeof result }];
  var failures = [];
  Object.keys(spec.paths).slice(0, 100).forEach(function (path) {
    var rule = spec.paths[path] || {}, v = getPath(obj, path), type = Array.isArray(v) ? 'array' : v === null ? 'null' : typeof v;
    function bad(expected, actual) { failures.push({ path: path, expected: clip(expected, 160), actual: clip(actual, 160) }); }
    if (v === undefined) return bad('required path', 'missing');
    if (rule.type && type !== rule.type) return bad(rule.type, type);
    if (rule.equals !== undefined && v !== rule.equals) bad('equal ' + JSON.stringify(rule.equals), JSON.stringify(v));
    if (rule.enum && rule.enum.indexOf(v) < 0) bad('one of ' + rule.enum.join('|'), JSON.stringify(v));
    if (type === 'string') {
      if (rule.minLength != null && v.length < rule.minLength) bad('length >= ' + rule.minLength, 'length ' + v.length);
      if (rule.maxLength != null && v.length > rule.maxLength) bad('length <= ' + rule.maxLength, 'length ' + v.length);
      if (rule.pattern) {
        try { if (!(new RegExp(rule.pattern).test(v))) bad('match ' + rule.pattern, clip(v, 80)); }
        catch (e) { bad('valid regular expression', 'invalid pattern'); }
      }
    }
    if (type === 'number') {
      if (rule.min != null && v < rule.min) bad('>= ' + rule.min, String(v));
      if (rule.max != null && v > rule.max) bad('<= ' + rule.max, String(v));
    }
    if (type === 'array') {
      if (rule.minItems != null && v.length < rule.minItems) bad('items >= ' + rule.minItems, String(v.length));
      if (rule.maxItems != null && v.length > rule.maxItems) bad('items <= ' + rule.maxItems, String(v.length));
    }
  });
  return failures.slice(0, 100);
}
function correctionPlan(failures, roster, worker, reviewer) {
  var bad = failures.filter(function (f) { return f.selected && f.failures.length; }).slice(0, 10);
  if (!bad.length) throw new Error('Select at least one failing result.');
  if (!botExists(roster, worker) || !botExists(roster, reviewer)) throw new Error('Choose real non-manager worker and reviewer bots.');
  return exactPlan('Correct invalid assignment results', [
    { id: 'correct-results', bot_id: worker, task: 'Correct these historically invalid results and produce schema-valid JSON.\n' + bad.map(function (f) { return 'Assignment ' + f.assignment.id + ' failures: ' + f.failures.map(function (x) { return x.path + ' expected ' + x.expected + ' got ' + x.actual; }).join('; '); }).join('\n'), after: [], checks: [], review: false },
    { id: 'review-correction', bot_id: reviewer, task: 'Independently review the corrected JSON against every required path and constraint. Report remaining failures or explicit approval.', after: ['correct-results'], checks: [], review: true }
  ]);
}
function sampleAssignments() {
  var now = Date.now();
  function a(id, bot, st, task, result, mins) { return { id: id, bot_id: bot, bot_name: bot, chat_id: 'sample', status: st, task: task, result: result, created_at: new Date(now - mins * 60000).toISOString(), updated_at: new Date(now - (mins - 3) * 60000).toISOString() }; }
  return [
    a('s1', 'builder', 'failed', 'Fix login tests in src/auth.js', 'Test failure in src/auth.js: expected redirect', 500),
    a('s2', 'builder', 'failed', 'Fix login tests in src/auth.js', 'Test failure in src/auth.js: expected redirect', 450),
    a('s3', 'writer', 'stopped', 'Document API routes in docs/api.md', 'Drafted docs/api.md partially', 400),
    a('s4', 'writer', 'completed', 'Document API routes in docs/api.md', '{"summary":"Completed API documentation","files":["docs/api.md"],"metrics":{"passed":true}}', 100),
    a('s5', 'builder', 'completed', 'Fix login tests in src/auth.js', '{"summary":"Fixed redirect test","files":["src/auth.js","test/auth.test.js"],"metrics":{"passed":true}}', 90),
    a('s6', 'builder', 'failed', 'Validate checkout output schema', 'Malformed structured output: token abcdefghsecretvalue', 70),
    a('s7', 'builder', 'completed', 'Validate checkout output schema', '{"summary":"x","files":[],"metrics":{"passed":false}}', 40)
  ];
}
function sampleRoster() {
  return { manager_id: 'manager', bots: [{ id: 'builder', name: 'Builder', role: 'implementation', instructions: '', model_profile_id: 'p', allowed_builtin_tools: [], allowed_mcp_servers: [], is_manager: false }, { id: 'reviewer', name: 'Reviewer', role: 'review', instructions: '', model_profile_id: 'p', allowed_builtin_tools: [], allowed_mcp_servers: [], is_manager: false }, { id: 'writer', name: 'Writer', role: 'docs', instructions: '', model_profile_id: 'p', allowed_builtin_tools: [], allowed_mcp_servers: [], is_manager: false }, { id: 'manager', name: 'Manager', role: 'manager', instructions: '', model_profile_id: 'p', allowed_builtin_tools: [], allowed_mcp_servers: [], is_manager: true }], assignments: sampleAssignments() };
}

function el(tag, cls, value) {
  var n = document.createElement(tag);
  if (cls) n.className = cls;
  if (value != null) n.textContent = value;
  return n;
}
function button(label, fn, primary) {
  var b = el('button', primary ? 'primary' : '', label); b.type = 'button';
  b.addEventListener('click', fn); return b;
}
function labeled(label, control) {
  var l = el('label', 'stack', label); l.append(control); return l;
}
function input(value, placeholder) { var n = document.createElement('input'); n.value = value || ''; n.placeholder = placeholder || ''; return n; }
function area(value, rows) { var n = document.createElement('textarea'); n.value = value || ''; n.rows = rows || 5; return n; }
function botPicker(roster, value) {
  var s = document.createElement('select'), first = el('option', '', 'Choose bot…');
  first.value = ''; s.append(first);
  nonManagerBots(roster).forEach(function (b) { var o = el('option', '', b.name + ' (' + b.id + ')'); o.value = b.id; s.append(o); });
  s.value = value || ''; return s;
}
function note(ctx, msg) { if (ctx && ctx.note) ctx.note(msg); }
function sourceButtons(state, render) {
  return el('span', 'row');
}
function missionButton(ctx, label, make) {
  return button(label, function () {
    try { ctx.fleet(make()); note(ctx, 'Mission opened for review. Nothing launched automatically.'); }
    catch (e) { note(ctx, e.message); }
  }, true);
}
function copyPutDownload(ctx, textValue, filename) {
  var row = el('div', 'row');
  row.append(button('Send to composer', function () { ctx.put(textValue()); }), button('Copy', function () { ctx.copy(textValue()); }), button('Download', function () { ctx.download(filename, textValue()); }));
  return row;
}
function assignmentData(state, live) { return state.sample ? sampleAssignments() : live; }
function provenance(root, state, liveCount, render) {
  var p = el('div', 'row');
  p.append(el('span', state.sample ? 'warn' : 'good', state.sample ? 'Simulated sample data; cannot authorize work' : 'Live ctx.roster provenance: ' + liveCount + ' assignments'));
  p.append(button('Load sample', function () { state.sample = true; render(); }));
  if (state.sample) p.append(button('Use live roster', function () { state.sample = false; state.picked = {}; render(); }));
  root.append(p);
}
function pickerList(rows, state, render, describe) {
  var grid = el('div', 'grid');
  rows.forEach(function (r) {
    var id = (r.assignment || r).id, c = el('div', 'card stack'), line = el('label', 'row');
    var cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !!state.picked[id];
    cb.addEventListener('change', function () { state.picked[id] = cb.checked; render(); });
    line.append(cb, el('strong', '', describe(r))); c.append(line);
    grid.append(c);
  });
  return grid;
}

var engine = { text: text, clip: clip, parseJson: parseJson, similarity: similarity, exactPlan: exactPlan, causeOf: causeOf, clusterFailures: clusterFailures, retryPlan: retryPlan, rescueAnalysis: rescueAnalysis, rescuePlan: rescuePlan, extractPaths: extractPaths, redact: redact, evidenceLines: evidenceLines, makeHandoff: makeHandoff, regressionReport: regressionReport, rerunPlan: rerunPlan, validateResult: validateResult, correctionPlan: correctionPlan, nonManagerBots: nonManagerBots, sampleAssignments: sampleAssignments, sampleRoster: sampleRoster };

var tools = [
{ id: 'recovery-1', title: 'Failure clusters', description: 'Cluster failed assignments by normalized cause and retry selected cases with targeted mitigations.', mount: function (root, ctx) {
  var live = ((ctx.roster || {}).assignments) || [], st = { sample: false, picked: {}, query: '', bot: '' };
  function render() {
    root.replaceChildren(); root.append(el('h3', '', 'Failure cluster recovery'));
    provenance(root, st, live.length, render);
    var roster = st.sample ? sampleRoster() : (ctx.roster || {});
    var q = input(st.query, 'Filter task or result…'); q.addEventListener('change', function () { st.query = q.value; render(); });
    root.append(labeled('Filter', q));
    var rows = assignmentData(st, live).filter(function (a) { return !st.query || (text(a.task) + ' ' + text(a.result)).toLowerCase().indexOf(st.query.toLowerCase()) >= 0; });
    var clusters = clusterFailures(rows), grid = el('div', 'grid');
    if (!clusters.length) grid.append(el('div', 'card muted', 'No failed assignments match. Try clearing the filter.'));
    clusters.forEach(function (g) {
      var c = el('div', 'card stack'); c.append(el('strong', '', g.cause + ' — ' + g.count + ' failure' + (g.count === 1 ? '' : 's')), el('p', 'muted', g.mitigation));
      g.items.slice(0, 4).forEach(function (a) {
        var lab = el('label', 'row'), cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !!st.picked[a.id];
        cb.addEventListener('change', function () { st.picked[a.id] = cb.checked; render(); });
        lab.append(cb, el('span', '', a.id + ' · ' + clip(a.task, 90))); c.append(lab, el('small', 'bad', clip(a.result, 140)));
      });
      grid.append(c);
    });
    root.append(grid);
    var pick = botPicker(roster, st.bot); pick.addEventListener('change', function () { st.bot = pick.value; });
    var actions = el('div', 'row',); actions.append(labeled('Recovery worker override (optional)', pick));
    actions.append(missionButton(ctx, 'Review recovery mission', function () {
      if (st.sample) throw new Error('Sample data is simulated; switch to the live roster before opening a mission.');
      var cases = rows.filter(function (a) { return st.picked[a.id] && a.status === 'failed'; });
      return retryPlan(cases, roster, st.bot);
    }));
    actions.append(button('Clear selection', function () { st.picked = {}; render(); }));
    root.append(actions, el('p', 'muted', 'Retries include original task, observed failure, evidence requirements, and human review. Heuristic causes are intentionally broad.'));
  }
  render();
} },
{ id: 'recovery-2', title: 'Abandoned rescue', description: 'Compare stopped attempts with newer completions and rebuild only the outstanding queue.', mount: function (root, ctx) {
  var live = ((ctx.roster || {}).assignments) || [], st = { sample: false, picked: {}, threshold: 0.34, bot: '' };
  function render() {
    root.replaceChildren(); root.append(el('h3', '', 'Abandoned assignment rescue'));
    provenance(root, st, live.length, render);
    var roster = st.sample ? sampleRoster() : (ctx.roster || {});
    var t = input(String(st.threshold), '0.34'); t.type = 'number'; t.min = '0'; t.max = '1'; t.step = '0.01';
    t.addEventListener('change', function () { st.threshold = Math.max(0, Math.min(1, +t.value || 0.34)); render(); });
    root.append(labeled('Topic overlap treated as already covered (heuristic)', t));
    var rows = rescueAnalysis(assignmentData(st, live), st.threshold).map(function (r) { r.selected = !!st.picked[r.assignment.id]; return r; });
    if (!rows.length) root.append(el('p', 'muted', 'No stopped assignments found.'));
    var grid = el('div', 'grid');
    rows.forEach(function (r) {
      var a = r.assignment, c = el('div', 'card stack'), lab = el('label', 'row'), cb = document.createElement('input');
      cb.type = 'checkbox'; cb.checked = r.selected && r.outstanding; cb.disabled = !r.outstanding;
      cb.addEventListener('change', function () { st.picked[a.id] = cb.checked; render(); });
      lab.append(cb, el('strong', '', a.id + ' · ' + clip(a.task, 95))); c.append(lab);
      c.append(el('span', r.outstanding ? 'warn' : 'good', r.outstanding ? 'Outstanding: no sufficiently similar newer completion.' : 'Likely covered by ' + r.coveredBy.id + ' (overlap ' + r.overlap.toFixed(2) + ').'));
      c.append(el('small', 'muted', 'Partial result: ' + clip(a.result, 150)));
      grid.append(c);
    });
    root.append(grid);
    var pick = botPicker(roster, st.bot); pick.addEventListener('change', function () { st.bot = pick.value; });
    var row = el('div', 'row'); row.append(labeled('Rescue worker override (optional)', pick), missionButton(ctx, 'Review outstanding rescue mission', function () {
      if (st.sample) throw new Error('Sample data is simulated; switch to the live roster before opening a mission.');
      return rescuePlan(rows, roster, st.bot);
    }));
    root.append(row, el('p', 'muted', 'Overlap uses token similarity, so review borderline cases rather than trusting the threshold as fact.'));
  }
  render();
} },
{ id: 'recovery-3', title: 'Handoff surgeon', description: 'Extract evidence and paths from selected results, redact secrets, and allocate a successor text budget.', mount: function (root, ctx) {
  var live = ((ctx.roster || {}).assignments) || [], st = { sample: false, picked: {}, budget: 3000, redact: true, out: '', bot: '' };
  function selectedItems(rows) { return rows.filter(function (a) { return st.picked[a.id]; }).map(function (a) { a.selected = true; return a; }); }
  function rebuild(rows) {
    try { st.out = makeHandoff(selectedItems(rows), st.budget, st.redact).text; } catch (e) { st.out = ''; }
  }
  function render() {
    root.replaceChildren(); root.append(el('h3', '', 'Handoff surgeon'));
    provenance(root, st, live.length, render);
    var roster = st.sample ? sampleRoster() : (ctx.roster || {});
    var rows = assignmentData(st, live).filter(function (a) { return a.status === 'completed' && text(a.result); }).slice(0, MAX_ITEMS);
    var grid = el('div', 'grid');
    rows.forEach(function (a) {
      var c = el('div', 'card stack'), lab = el('label', 'row'), cb = document.createElement('input'); cb.type = 'checkbox'; cb.checked = !!st.picked[a.id];
      cb.addEventListener('change', function () { st.picked[a.id] = cb.checked; rebuild(rows); render(); });
      lab.append(cb, el('strong', '', a.id + ' · ' + clip(a.task, 85))); c.append(lab, el('small', 'muted', 'Paths: ' + (extractPaths(a.result).join(', ') || 'none detected')));
      grid.append(c);
    });
    root.append(grid);
    var b = input(String(st.budget)); b.type = 'number'; b.min = '400'; b.max = '20000'; b.step = '100';
    b.addEventListener('change', function () { st.budget = +b.value || 3000; rebuild(rows); render(); });
    var rr = document.createElement('input'); rr.type = 'checkbox'; rr.checked = st.redact; rr.addEventListener('change', function () { st.redact = rr.checked; rebuild(rows); render(); });
    var redLab = el('label', 'row'); redLab.append(rr, el('span', '', 'Redact emails and common token patterns'));
    var budgetRow = el('div', 'row'); budgetRow.append(labeled('Total character budget', b), redLab); root.append(budgetRow);
    if (!st.out && rows.some(function (a) { return st.picked[a.id]; })) rebuild(rows);
    var out = area(st.out, 12); out.addEventListener('input', function () { st.out = out.value; });
    root.append(labeled('Editable successor handoff', out), copyPutDownload(ctx, function () { return out.value; }, 'successor-handoff.txt'));
    var pick = botPicker(roster, st.bot); pick.addEventListener('change', function () { st.bot = pick.value; });
    var row = el('div', 'row'); row.append(labeled('Successor worker', pick), missionButton(ctx, 'Review successor mission', function () {
      if (st.sample) throw new Error('Sample data is simulated; switch to the live roster before opening a mission.');
      if (!out.value.trim()) throw new Error('Build or write a handoff first.');
      if (!botExists(roster, st.bot)) throw new Error('Choose a real non-manager successor bot.');
      return exactPlan('Successor handoff mission', [{ id: 'successor', bot_id: st.bot, task: 'Continue work using this curated handoff. Verify current state before editing.\n\n' + out.value, after: [], checks: [], review: true }]);
    }));
    root.append(row, el('p', 'muted', 'Extraction is heuristic: paths and evidence lines are hints, not proof. Edit the handoff before review.'));
  }
  render();
} },
{ id: 'recovery-4', title: 'Regression watch', description: 'Track repeated task outcomes per bot over time and launch controlled old/new worker reruns.', mount: function (root, ctx) {
  var live = ((ctx.roster || {}).assignments) || [], st = { sample: false, picked: {}, alertsOnly: false, oldBot: '', newBot: '' };
  function render() {
    root.replaceChildren(); root.append(el('h3', '', 'Regression watch'));
    provenance(root, st, live.length, render);
    var roster = st.sample ? sampleRoster() : (ctx.roster || {});
    var rows = regressionReport(assignmentData(st, live)).map(function (r) { r.selected = !!st.picked[r.bot_id + '|' + r.taskKey]; return r; });
    var af = document.createElement('input'); af.type = 'checkbox'; af.checked = st.alertsOnly; af.addEventListener('change', function () { st.alertsOnly = af.checked; render(); });
    var al = el('label', 'row'); al.append(af, el('span', '', 'Alerts only')); root.append(al);
    var shown = rows.filter(function (r) { return !st.alertsOnly || r.alert; }), grid = el('div', 'grid');
    if (!shown.length) grid.append(el('div', 'card muted', 'No repeated terminal outcomes found. Regression trends need at least two runs of a similar task.'));
    shown.forEach(function (r) {
      var key = r.bot_id + '|' + r.taskKey, c = el('div', 'card stack'), lab = el('label', 'row'), cb = document.createElement('input');
      cb.type = 'checkbox'; cb.checked = !!st.picked[key]; cb.addEventListener('change', function () { st.picked[key] = cb.checked; render(); });
      lab.append(cb, el('strong', '', r.bot_name + ' · ' + clip(r.taskKey, 80)));
      c.append(lab, el('span', r.alert ? 'bad' : 'good', r.direction + ' · ' + r.runs + ' runs · success ' + Math.round(r.successRate * 100) + '% · last ' + r.lastStatus), el('small', 'muted', 'Trend compares earlier and later halves; small samples are weak evidence.'));
      grid.append(c);
    });
    root.append(grid);
    var oldP = botPicker(roster, st.oldBot), newP = botPicker(roster, st.newBot);
    oldP.addEventListener('change', function () { st.oldBot = oldP.value; }); newP.addEventListener('change', function () { st.newBot = newP.value; });
    var row = el('div', 'row'); row.append(labeled('Old worker', oldP), labeled('New worker', newP), missionButton(ctx, 'Review controlled reruns', function () {
      if (st.sample) throw new Error('Sample data is simulated; switch to the live roster before opening a mission.');
      return rerunPlan(rows, roster, st.oldBot, st.newBot);
    }));
    root.append(row);
  }
  render();
} },
{ id: 'recovery-5', title: 'Result verification', description: 'Validate historical JSON results against nested required paths, types, and constraints, then build a reviewed correction mission.', mount: function (root, ctx) {
  var defaultSchema = '{\n  "paths": {\n    "summary": {"type":"string", "minLength": 10},\n    "files": {"type":"array", "minItems": 1},\n    "metrics.passed": {"type":"boolean", "equals": true}\n  }\n}';
  var live = ((ctx.roster || {}).assignments) || [], st = { sample: false, picked: {}, schema: defaultSchema, worker: '', reviewer: '' };
  function render() {
    root.replaceChildren(); root.append(el('h3', '', 'Result verification inspector'));
    provenance(root, st, live.length, render);
    var roster = st.sample ? sampleRoster() : (ctx.roster || {});
    var schemaBox = area(st.schema, 9); schemaBox.addEventListener('input', function () { st.schema = schemaBox.value; });
    root.append(labeled('Expected output schema (JSON; dotted paths supported)', schemaBox), button('Validate now', function () { render(); }, true));
    var rows = assignmentData(st, live).filter(function (a) { return a.status === 'completed'; }).slice(0, MAX_ITEMS).map(function (a) {
      return { assignment: a, failures: validateResult(a.result, st.schema), selected: !!st.picked[a.id] };
    });
    var grid = el('div', 'grid'), invalidSchema = !parseJson(st.schema);
    rows.forEach(function (r) {
      var a = r.assignment, c = el('div', 'card stack'), lab = el('label', 'row'), cb = document.createElement('input');
      cb.type = 'checkbox'; cb.checked = r.selected; cb.disabled = !r.failures.length || invalidSchema;
      cb.addEventListener('change', function () { st.picked[a.id] = cb.checked; render(); });
      lab.append(cb, el('strong', '', a.id + ' · ' + clip(a.task, 80))); c.append(lab);
      c.append(el('span', r.failures.length ? 'bad' : 'good', r.failures.length ? r.failures.length + ' validation failure' + (r.failures.length === 1 ? '' : 's') : 'Passes schema'));
      r.failures.slice(0, 5).forEach(function (f) { c.append(el('small', 'bad', f.path + ': expected ' + f.expected + '; actual ' + f.actual)); });
      grid.append(c);
    });
    root.append(grid);
    var wp = botPicker(roster, st.worker), rp = botPicker(roster, st.reviewer);
    wp.addEventListener('change', function () { st.worker = wp.value; }); rp.addEventListener('change', function () { st.reviewer = rp.value; });
    var row = el('div', 'row'); row.append(labeled('Correction worker', wp), labeled('Reviewer', rp), missionButton(ctx, 'Review correction mission', function () {
      if (st.sample) throw new Error('Sample data is simulated; switch to the live roster before opening a mission.');
      return correctionPlan(rows, roster, st.worker, st.reviewer);
    }));
    root.append(row, el('p', 'muted', 'Results must be parseable JSON. Dotted schema paths address nested object properties; no arbitrary code is executed.'));
  }
  render();
} }
];

var suite = { id: 'recovery', title: 'Bot recovery console', tools: tools, engine: engine };
if (typeof window !== 'undefined' && window.McLab && window.McLab.register) window.McLab.register(suite);
if (typeof module !== 'undefined' && module.exports) module.exports = engine;
})();

