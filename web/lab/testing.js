/* suite.js */
(function () {
'use strict';

const E = {};

/* ---------- shared pure helpers ---------- */
function lines(text) {
  return String(text || '').split(/\r?\n/).map(x => x.trim()).filter(x => x && !x.startsWith('#'));
}
function csvCell(v) {
  v = String(v == null ? '' : v);
  return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
}
function csv(rows) {
  return rows.map(r => r.map(csvCell).join(',')).join('\n');
}
function clampList(a, n) {
  return a.length > n ? a.slice(0, n) : a;
}

/* ---------- 1. pairwise combinatorial designer ---------- */
E.parseFactors = function (text) {
  const fs = lines(text).map((line, i) => {
    const m = line.match(/^([^:]+):\s*(.+)$/);
    if (!m) throw new Error('Factor line ' + (i + 1) + ' must be "name: value, value".');
    const name = m[1].trim(), values = [...new Set(m[2].split(',').map(x => x.trim()).filter(Boolean))];
    if (!name || values.length < 2) throw new Error('Factor "' + name + '" needs at least two values.');
    return { name, values };
  });
  if (fs.length < 2) throw new Error('Enter at least two factors.');
  if (new Set(fs.map(f => f.name)).size !== fs.length) throw new Error('Factor names must be unique.');
  if (fs.length > 12) throw new Error('At most 12 factors are supported.');
  return fs;
};
E.parseConstraints = function (text) {
  return lines(text).map((line, i) => {
    const c = {};
    line.split(',').forEach(part => {
      const m = part.trim().match(/^([^=]+)=(.+)$/);
      if (!m) throw new Error('Constraint line ' + (i + 1) + ' must use factor=value entries.');
      c[m[1].trim()] = m[2].trim();
    });
    return c;
  });
};
function violates(row, constraints) {
  return constraints.some(c => Object.keys(c).every(k => row[k] === c[k]));
}
function enumerateRows(factors, constraints, cap) {
  const rows = [];
  (function walk(i, row) {
    if (rows.length >= cap) throw new Error('Factor space exceeds ' + cap + ' combinations; reduce values.');
    if (i === factors.length) {
      if (!violates(row, constraints)) rows.push(Object.assign({}, row));
      return;
    }
    factors[i].values.forEach(v => { row[factors[i].name] = v; walk(i + 1, row); });
    delete row[factors[i].name];
  })(0, {});
  if (!rows.length) throw new Error('Constraints exclude every combination.');
  return rows;
}
E.pairwiseDesign = function (factorText, constraintText) {
  const factors = E.parseFactors(factorText), constraints = E.parseConstraints(constraintText || '');
  constraints.forEach(c => Object.keys(c).forEach(k => {
    const f = factors.find(x => x.name === k);
    if (!f) throw new Error('Constraint uses unknown factor "' + k + '".');
    if (!f.values.includes(c[k])) throw new Error('Constraint uses unknown value "' + c[k] + '" for ' + k + '.');
  }));
  if(factors.reduce((n,f)=>n*f.values.length,1)>6000)throw Error('Reduce the factor space to 6000 combinations.');const combos = enumerateRows(factors, constraints, 6000);
  const pairs = [];
  for (let a = 0; a < factors.length; a++) for (let b = a + 1; b < factors.length; b++)
    factors[a].values.forEach(va => factors[b].values.forEach(vb =>
      pairs.push({ a: factors[a].name, va, b: factors[b].name, vb, key: factors[a].name + '=' + va + '|' + factors[b].name + '=' + vb })));
  const possible=new Set(), rowKeys=combos.map(r=>{
 const keys=[];
 factors.forEach((f,i)=>factors.slice(i+1).forEach(g=>{const k=f.name+'='+r[f.name]+'|'+g.name+'='+r[g.name];possible.add(k);keys.push(k)}));
 return keys
});
const excluded=pairs.filter(p=>!possible.has(p.key)).map(p=>p.key);
const uncovered = new Set(possible), chosen = [], used = new Set();
  while (uncovered.size && chosen.length < 300) {
    let best = -1, bestRow = null, bestCover = null;
    for (let i = 0; i < combos.length; i++) {
      if (used.has(i)) continue;
      const cover = rowKeys[i].filter(k=>uncovered.has(k));
      
      if (cover.length > best) { best = cover.length; bestRow = combos[i]; bestCover = cover; }
    }
    if (!bestCover || !bestCover.length) break;
    chosen.push(bestRow); used.add(combos.indexOf(bestRow)); bestCover.forEach(k => uncovered.delete(k));
  }
  const proof = pairs.map(p => {
    const n = chosen.findIndex(r => r[p.a] === p.va && r[p.b] === p.vb);
    return { factorA: p.a, valueA: p.va, factorB: p.b, valueB: p.vb, row: n >= 0 ? n + 1 : '' };
  });
  const names = factors.map(f => f.name);
  return {
    rows: chosen, pairs, excluded, uncovered: [...uncovered],
    csv: csv([names].concat(chosen.map(r => names.map(n => r[n])))),
    proofCsv: csv([['factorA', 'valueA', 'factorB', 'valueB', 'coveringRow']].concat(proof.map(p => [p.factorA, p.valueA, p.factorB, p.valueB, p.row]))),
    stats: { combinations: combos.length, pairCount: possible.size, coverage: possible.size ? Math.round((possible.size - uncovered.size) / possible.size * 1000) / 10 : 100 }
  };
};

/* ---------- 2. finite-state graph planner ---------- */
E.parseTransitions = function (text) {
  const ts = lines(text).map((line, i) => {
    let m = line.match(/^([^-,\s][^-,]*?)\s*->\s*([^:]+?)\s*:\s*(.+)$/), a;
    if (m) a = [m[1], m[2], m[3]];
    else {
      a = line.split(',').map(x => x.trim());
      if (a.length < 3) throw new Error('Transition line ' + (i + 1) + ' must be "from -> to : event" or from,to,event.');
    }
    return { id: i + 1, from: a[0].trim(), to: a[1].trim(), event: a.slice(2).join(',').trim() };
  });
  if (!ts.length) throw new Error('Enter at least one transition.');
  ts.forEach(t => { if (!t.from || !t.to || !t.event) throw new Error('Transition ' + t.id + ' has an empty state or event.'); });
  return ts;
};
function adjacency(ts) {
  const g = new Map();
  ts.forEach(t => {
    if (!g.has(t.from)) g.set(t.from, []);
    if (!g.has(t.to)) g.set(t.to, []);
    g.get(t.from).push(t);
  });
  return g;
}
function shortest(g, start, accept) {
  const q = [start], prev = new Map([[start, null]]);
  for (let qi = 0; qi < q.length; qi++) {
    const s = q[qi];
    if (qi && accept(s)) {
      const edges = [];
      for (let x = s; prev.get(x); x = prev.get(x).from) edges.unshift(prev.get(x));
      return { state: s, edges };
    }
    (g.get(s) || []).forEach(t => {
      if (!prev.has(t.to)) { prev.set(t.to, t); q.push(t.to); }
    });
  }
  return null;
}
E.fsmPlan = function (text, start) {
  const ts = E.parseTransitions(text);
  if (!start) throw new Error('Start state is required.');
  const g = adjacency(ts), states = [...g.keys()];
  if (!g.has(start)) throw new Error('Start state "' + start + '" is not present in the graph.');
  const first = shortest(g, start, () => false);
  const reach = new Set([start]);
  (function scan(s) { (g.get(s) || []).forEach(t => { if (!reach.has(t.to)) { reach.add(t.to); scan(t.to); } }); })(start);
  const unreachable = states.filter(s => !reach.has(s));
  const perEdge = ts.map(t => {
    if (!reach.has(t.from)) return { transition: t, reachable: false, steps: [] };
    const p = t.from === start ? { edges: [] } : shortest(g, start, s => s === t.from);
    return { transition: t, reachable: !!p, steps: p ? p.edges.concat(t) : [] };
  });
  const uncovered = new Set(perEdge.filter(x => x.reachable).map(x => x.transition.id));
  const route = []; let cur = start; const missing = [];
  while (uncovered.size && route.length < 1000) {
    const target = perEdge.find(x => uncovered.has(x.transition.id) && shortest(g, cur, s => s === x.transition.from));
    if (!target) { missing.push(...uncovered); break; }
    const nav = target.transition.from === cur ? [] : shortest(g, cur, s => s === target.transition.from).edges;
    nav.concat(target.transition).forEach(t => { route.push(t); uncovered.delete(t.id); cur = t.to; });
  }
  const total = ts.length, covered = total - unreachable.length ? perEdge.filter(x => x.reachable && x.steps.length).length : 0;
  return {
    states, start, unreachable, perEdge, route, missing: [...missing],
    coverage: total ? Math.round((ts.length - perEdge.filter(x => !x.reachable).length) / total * 1000) / 10 : 0,
    exportCsv: csv([['order', 'from', 'event', 'to']].concat(route.map((t, i) => [i + 1, t.from, t.event, t.to]))),
    activationCsv: csv([['transition', 'shortestActivationPath']].concat(perEdge.map(x => [x.transition.id + ':' + x.transition.from + '->' + x.transition.to, x.reachable ? x.steps.map(t => t.event).join(' ; ') : 'UNREACHABLE'])))
  };
};

/* ---------- 3. JUnit explorer ---------- */
function decodeXml(s) {
  return String(s || '').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&');
}
function attrs(s) {
  const o = {}, re = /([\w:.-]+)\s*=\s*"([^"]*)"/g; let m;
  while ((m = re.exec(s))) o[m[1]] = decodeXml(m[2]);
  return o;
}
function parseXml(text) {
  const root = { tag: '#root', children: [] }, stack = [root], re = /<!--[\s\S]*?-->|<!\[CDATA\[([\s\S]*?)\]\]>|<\/?[A-Za-z_][\w:.-]*(?:\s[^<>]*?)?\/?>|[^<]+/g;
  let m;
  while ((m = re.exec(String(text || '')))) {
    const tok = m[0];
    if (tok.startsWith('<!--')) continue;
    if (tok.startsWith('<![CDATA[') || !tok.startsWith('<')) {
      const cur = stack[stack.length - 1];
      if (cur) cur.text = (cur.text || '') + decodeXml(m[1] || tok);
      continue;
    }
    if (tok.startsWith('</')) {
      if (stack.length < 2) throw new Error('Malformed XML: unexpected closing tag.');
      if(stack.pop().tag!==tok.slice(2,-1).trim())throw Error('Malformed XML: mismatched tags.');
    } else {
      const mm = tok.match(/^<([\w:.-]+)((?:\s[^<>]*?)?)(\/?)>$/);
      if (!mm) continue;
      const n = { tag: mm[1], attrs: attrs(mm[2] || ''), children: [], text: '' };
      stack[stack.length - 1].children.push(n);
      if (mm[3] !== '/') stack.push(n);
    }
  }
  if (stack.length !== 1) throw new Error('Malformed XML: unclosed tags.');
  return root;
}
E.parseJUnit = function (text) {
  if (!String(text || '').trim()) throw new Error('JUnit XML is empty.');
  const root = parseXml(text), cases = [];
  function suiteNodes(n, out) {
    if (n.tag === 'testsuite') out.push(n);
    n.children.forEach(c => suiteNodes(c, out));
    return out;
  }
  suiteNodes(root, []).forEach(suite => {
    function lineage(n) {
      const names = [];
      (function up(x) {
        if (!x) return;
        if (x.tag === 'testsuite') names.unshift(x.attrs.name || 'suite');
        up(x.parent);
      })(n);
      return names.join(' / ');
    }
    (function markParents(n, p) { n.parent = p; n.children.forEach(c => markParents(c, n)); })(root, null);
    suite.children.filter(n => n.tag === 'testcase').slice(0, 5000).forEach(tc => {
      const bad = tc.children.find(n => n.tag === 'failure' || n.tag === 'error'), skip = tc.children.find(n => n.tag === 'skipped');
      cases.push({
        suite: lineage(suite), className: tc.attrs.classname || '', name: tc.attrs.name || '(unnamed)',
        time: Number(tc.attrs.time || 0), status: bad ? bad.tag : skip ? 'skipped' : 'passed',
        detail: bad ? ((bad.attrs.message || '') + '\n' + (bad.text || '')).trim().slice(0, 3000) : ''
      });
    });
  });
  if (!cases.length) throw new Error('No testcase elements found.');
  const counts = {};
  cases.forEach(c => counts[c.status] = (counts[c.status] || 0) + 1);
  return { cases, counts, total: cases.length };
};
E.compareJUnit = function (a, b) {
  const key = c => c.className + '::' + c.name, A = new Map(a.cases.map(c => [key(c), c])), B = new Map(b.cases.map(c => [key(c), c]));
  const changed = [];
  A.forEach((x, k) => {
    const y = B.get(k);
    if (y && x.status !== y.status) changed.push({ key: k, name: x.name, before: x.status, after: y.status, flaky: x.status === 'passed' || y.status === 'passed' });
  });
  return { changed, missingInSecond: [...A.keys()].filter(k => !B.has(k)), addedInSecond: [...B.keys()].filter(k => !A.has(k)) };
};

/* ---------- 4. LCOV explorer ---------- */
E.parseLcov = function (text) {
  if (!String(text || '').trim()) throw new Error('LCOV input is empty.');
  const files = []; let f = null;
  String(text).split(/\r?\n/).forEach(line => {
    if (line.startsWith('SF:')) { f = { file: line.slice(3), lines: new Map(), branches: new Map() }; files.push(f); }
    else if (f && line.startsWith('DA:')) {
      const p = line.slice(3).split(','); f.lines.set(Number(p[0]), Number(p[1]));
    } else if (f && line.startsWith('BRDA:')) {
      const p = line.slice(5).split(','), n = Number(p[0]);
      if (!f.branches.has(n)) f.branches.set(n, []);
      f.branches.get(n).push(p[3] === '-' ? 0 : Number(p[3]));
    }
  });
  if (!files.length) throw new Error('No SF records found.');
  return files.map(f => {
    const lv = [...f.lines.values()], bv = [...f.branches.values()].flat();
    return {
      file: f.file, lines: f.lines, branches: f.branches,
      lineTotal: lv.length, lineHit: lv.filter(x => x > 0).length,
      branchTotal: bv.length, branchHit: bv.filter(x => x > 0).length,
      linePct: lv.length ? Math.round(lv.filter(x => x > 0).length / lv.length * 1000) / 10 : 100,
      branchPct: bv.length ? Math.round(bv.filter(x => x > 0).length / bv.length * 1000) / 10 : null
    };
  });
};
E.compareLcov = function (before, after) {
  const A = new Map(before.map(f => [f.file, f])), rows = after.map(b => {
    const a = A.get(b.file);
    return a ? { file: b.file, lineDelta: Math.round((b.linePct - a.linePct) * 10) / 10, branchDelta: b.branchPct == null || a.branchPct == null ? null : Math.round((b.branchPct - a.branchPct) * 10) / 10, before: a, after: b } : null;
  }).filter(Boolean);
  return { regressions: rows.filter(r => r.lineDelta < 0 || (r.branchDelta || 0) < 0), rows };
};

/* ---------- 5. snapshot scrubber ---------- */
E.defaultScrubRules = [
  '/\\b\\d{4}-\\d\\d-\\d\\d[T ][\\d:.]+(?:Z|[+-]\\d\\d:?\\d\\d)?\\b/g => <TIMESTAMP>',
  '/\\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[1-5][0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}\\b/g => <GUID>',
  '/(?:[A-Za-z]:\\\\[^\\s"\']+|\\/(?:home|Users|tmp|var|private)\\/[^\\s"\']+)/g => <PATH>'
].join('\n');
E.parseScrubRules = function (text) {
  return lines(text).map((line, i) => {
    const ix = line.indexOf('=>');
    if (ix < 0) throw new Error('Rule line ' + (i + 1) + ' must contain =>.');
    let pat = line.slice(0, ix).trim(), rep = line.slice(ix + 2).trim(), rx;
    if (pat.startsWith('/')) {
      const end = pat.lastIndexOf('/');
      if (end < 1) throw new Error('Rule line ' + (i + 1) + ' has an unterminated regex.');
      try { rx = new RegExp(pat.slice(1, end), pat.slice(end + 1).includes('g') ? pat.slice(end + 1) : pat.slice(end + 1) + 'g'); }
      catch (e) { throw new Error('Rule line ' + (i + 1) + ' has invalid regex: ' + e.message); }
    } else {
      if (!pat) throw new Error('Rule line ' + (i + 1) + ' has an empty pattern.');
      rx = new RegExp(pat.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'g');
    }
    return { source: pat, replacement: rep || '<REDACTED>', rx };
  });
};
E.scrubSnapshot = function (text, ruleText) {
  const rules = E.parseScrubRules(ruleText);
  let out = String(text || '');
  const counts = rules.map(r => {
    let n = 0;
    out = out.replace(r.rx, () => { n++; return r.replacement; });
    return { rule: r.source, replacement: r.replacement, count: n };
  });
  return { text: out.slice(0, 200000), truncated: out.length > 200000, counts };
};
E.diffLines = function (a, b) {
  a = String(a || '').split(/\r?\n/).slice(0, 150); b = String(b || '').split(/\r?\n/).slice(0, 150);
  const dp = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) for (let j = b.length - 1; j >= 0; j--)
    dp[i][j] = a[i] === b[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  const ops = []; let i = 0, j = 0;
  while (i < a.length && j < b.length && ops.length < 400) {
    if (a[i] === b[j]) ops.push({ type: 'same', text: a[i++] , j: j++ });
    else if (dp[i + 1][j] >= dp[i][j + 1]) ops.push({ type: 'remove', text: a[i++] });
    else ops.push({ type: 'add', text: b[j++] });
  }
  while (i < a.length && ops.length < 400) ops.push({ type: 'remove', text: a[i++] });
  while (j < b.length && ops.length < 400) ops.push({ type: 'add', text: b[j++] });
  return { equal: a.join('\n') === b.join('\n'), ops, truncated: ops.length >= 400 };
};

/* ---------- shared DOM helpers ---------- */
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}
function btn(text, fn, primary) {
  const b = el('button', primary ? 'primary' : '', text);
  b.type = 'button'; b.addEventListener('click', fn); return b;
}
function ta(value, rows) {
  const x = el('textarea'); x.value = value || ''; x.rows = rows || 7; x.spellcheck = false; return x;
}
function inp(value, labelText) {
  const x = el('input'); x.value = value || ''; if (labelText) x.setAttribute('aria-label', labelText); return x;
}
function card(root, title, desc) {
  const c = el('section', 'card'), h = el('h3', '', title);
  c.append(h); if (desc) c.append(el('p', 'muted', desc)); root.append(c); return c;
}
function field(label, control) {
  const l = el('label', 'stack'); l.append(el('span', 'muted', label), control); return l;
}
function showErr(ctx, pre, e) { pre.textContent = 'Error: ' + e.message; if (ctx && ctx.note) ctx.note(e.message); }
function preBox() { return el('pre', 'muted'); }

/* ---------- tool mounts ---------- */
function mountPairwise(root, ctx) {
  const c = card(root, 'Pairwise test designer', 'Generates a compact greedy pairwise matrix. Constraints are exclusion conjunctions: factor=value, other=value.');
  const f = ta('', 8), con = ta('', 4), out = preBox(), proof = preBox();
  const sample = 'browser: chrome,firefox,safari\nos: windows,mac,linux\nauth: password,sso\nnetwork: fast,slow,offline';
  f.value = ctx.load('factors', sample); con.value = ctx.load('constraints', 'browser=safari,os=windows\nauth=sso,network=offline');
  function run() {
    try {
      const r = E.pairwiseDesign(f.value, con.value);
      ctx.save('factors', f.value); ctx.save('constraints', con.value);
      out.textContent = r.csv + '\n\nCoverage: ' + r.stats.coverage + '% of ' + r.stats.pairCount + ' feasible pairs (' + r.excluded.length + ' excluded); ' + r.rows.length + ' rows from ' + r.stats.combinations + ' valid combinations.' + (r.uncovered.length ? '\nUncovered pairs: ' + r.uncovered.length + ' (constraints may make them impossible).' : '');
      proof.textContent = r.proofCsv;
    } catch (e) { showErr(ctx, out, e); proof.textContent = ''; }
  }
  const r = el('div', 'row');
  r.append(btn('Sample', () => { f.value = sample; con.value = 'browser=safari,os=windows'; run(); }), btn('Design tests', run, true), btn('Copy CSV', () => ctx.copy(out.textContent)), btn('Download CSV', () => ctx.download('pairwise-tests.csv', out.textContent)), btn('Copy coverage proof', () => ctx.copy(proof.textContent)), btn('Send CSV to composer', () => ctx.put(out.textContent)));
  c.append(field('Factors: name followed by comma-separated values', f), field('Exclusion constraints, one per line', con), r, el('h4', '', 'Test rows'), out, el('h4', '', 'Coverage proof'), proof);
  run();
}

function mountFsm(root, ctx) {
  const c = card(root, 'State graph test planner', 'Builds shortest per-transition activation paths and a continuous greedy edge-covering route.');
  const t = ta('', 9), start = inp('idle', 'Start state'), out = preBox(), csvOut = preBox();
  const sample = 'idle -> loading : start\nloading -> ready : loaded\nloading -> error : failed\nerror -> loading : retry\nready -> saving : save\nsaving -> ready : saved\nsaving -> error : failed\nready -> idle : reset\noffline -> dead : impossible';
  t.value = ctx.load('graph', sample);
  function run() {
    try {
      const r = E.fsmPlan(t.value, start.value.trim());
      ctx.save('graph', t.value);
      out.textContent = 'States: ' + r.states.length + '\nReachability: ' + (r.unreachable.length ? 'unreachable: ' + r.unreachable.join(', ') : 'all states reachable') + '\nTransition coverage possible: ' + r.coverage + '%\n\nContinuous greedy route (' + r.route.length + ' transitions):\n' + r.route.map((x, i) => (i + 1) + '. ' + x.from + ' --' + x.event + '--> ' + x.to).join('\n') + '\n\nHeuristic limit: the continuous route is greedy, not guaranteed globally shortest. Individual activation paths below are shortest by edge count.';
      csvOut.textContent = r.exportCsv + '\n\n' + r.activationCsv;
    } catch (e) { showErr(ctx, out, e); csvOut.textContent = ''; }
  }
  const r = el('div', 'row');
  r.append(btn('Sample graph', () => { t.value = sample; start.value = 'idle'; run(); }), btn('Plan coverage', run, true), btn('Copy export', () => ctx.copy(csvOut.textContent)), btn('Download export', () => ctx.download('state-test-plan.csv', csvOut.textContent)), btn('Send plan to composer', () => ctx.put(out.textContent)));
  c.append(field('Transitions: from -> to : event', t), field('Start state', start), r, out, csvOut);
  run();
}

function mountJunit(root, ctx) {
  const c = card(root, 'JUnit XML explorer', 'Parses nested suites, inspects failures, compares two runs, and builds a selective rerun list.');
  const a = ta('', 8), b = ta('', 5), filter = inp('', 'Filter tests'), out = el('div', 'stack'), summary = preBox();
  const sample = '<testsuite name="ui" tests="3"><testsuite name="login"><testcase classname="Login" name="valid" time="0.2"/><testcase classname="Login" name="locked" time="1.1"><failure message="bad status">expected 403 got 200</failure></testcase></testsuite><testcase classname="Home" name="loads" time="0.4"/></testsuite>';
  a.value = sample;
  let parsed = null;
  function render() {
    out.textContent = '';
    try {
      parsed = E.parseJUnit(a.value);
      let cmp = '';
      if (b.value.trim()) {
        try {
          const r = E.compareJUnit(parsed, E.parseJUnit(b.value));
          cmp = '\nComparison: ' + r.changed.length + ' status changes (' + r.changed.filter(x => x.flaky).length + ' pass/fail flips), ' + r.missingInSecond.length + ' missing, ' + r.addedInSecond.length + ' added.\n' + r.changed.slice(0, 20).map(x => x.key + ': ' + x.before + ' -> ' + x.after).join('\n');
        } catch (e) { cmp = '\nComparison XML error: ' + e.message; }
      }
      summary.textContent = 'Total ' + parsed.total + '; ' + Object.keys(parsed.counts).map(k => k + ': ' + parsed.counts[k]).join(', ') + cmp + '\nSelect tests below, then copy or send the rerun list.';
      const q = filter.value.toLowerCase(), chosen = [];
      parsed.cases.filter(x => !q || (x.suite + x.className + x.name).toLowerCase().includes(q)).slice(0, 200).forEach(x => {
        const row = el('div', 'row card'), cb = el('input');
        cb.type = 'checkbox'; cb.checked = x.status === 'failure' || x.status === 'error';
        cb.addEventListener('change', () => { x.selected = cb.checked; });
        x.selected = cb.checked;
        row.append(cb, el('strong', x.status === 'passed' ? 'good' : x.status === 'skipped' ? 'muted' : 'bad', x.status), el('span', '', x.suite + ' / ' + x.className + '.' + x.name), el('span', 'muted', x.time + 's'));
        if (x.detail) row.append(el('pre', 'warn', x.detail.slice(0, 600)));
        out.append(row);
      });
      c.appendChild(rerunBar);
    } catch (e) { showErr(ctx, summary, e); }
  }
  const rerunBar = el('div', 'row');
  function rerunList() {
    return parsed ? parsed.cases.filter(x => x.selected).map(x => x.className + '.' + x.name).join('\n') : '';
  }
  rerunBar.append(btn('Copy rerun list', () => ctx.copy(rerunList())), btn('Send rerun list to composer', () => ctx.put(rerunList())), btn('Download rerun list', () => ctx.download('rerun-tests.txt', rerunList())));
  const r = el('div', 'row');
  r.append(btn('Sample XML', () => { a.value = sample; b.value = sample.replace('passed', 'failure'); render(); }), btn('Choose XML files', async () => {
    const fs = await ctx.files(); if (fs[0]) a.value = fs[0].content; if (fs[1]) b.value = fs[1].content; render();
  }), btn('Parse / refresh', render, true));
  filter.addEventListener('input', render);
  c.append(field('Primary JUnit XML', a), field('Optional comparison run XML', b), r, field('Filter', filter), summary, out);
  render();
}

function mountLcov(root, ctx) {
  const c = card(root, 'LCOV coverage explorer', 'Explores line and branch coverage, compares regressions, and can map uploaded source lines.');
  const cur = ta('', 8), base = ta('', 5), out = el('div', 'stack'), sum = preBox();
  const sample = 'TN:\nSF:src/app.js\nDA:1,4\nDA:2,4\nDA:3,0\nBRDA:2,0,0,4\nBRDA:2,0,1,0\nend_of_record\nSF:src/util.js\nDA:1,2\nDA:2,2\nend_of_record';
  cur.value = sample;
  let files = [], source = null;
  function render() {
    out.textContent = '';
    try {
      files = E.parseLcov(cur.value);
      let regressionText = '';
      if (base.value.trim()) {
        const cmp = E.compareLcov(E.parseLcov(base.value), files);
        regressionText = '\nRegression files: ' + cmp.regressions.length + '\n' + cmp.regressions.map(r => r.file + ' line ' + r.lineDelta + '% branch ' + (r.branchDelta == null ? 'n/a' : r.branchDelta + '%')).join('\n');
      }
      const allL = files.reduce((n, f) => n + f.lineTotal, 0), hitL = files.reduce((n, f) => n + f.lineHit, 0);
      const allB = files.reduce((n, f) => n + f.branchTotal, 0), hitB = files.reduce((n, f) => n + f.branchHit, 0);
      sum.textContent = 'Overall line coverage: ' + (allL ? Math.round(hitL / allL * 1000) / 10 : 100) + '% (' + hitL + '/' + allL + ')\nOverall branch coverage: ' + (allB ? Math.round(hitB / allB * 1000) / 10 + '% (' + hitB + '/' + allB + ')' : 'no branch data') + regressionText + '\nClick a file for uncovered executable lines.';
      files.slice(0, 200).forEach(f => {
        const b = btn(f.file + ' — lines ' + f.linePct + '%, branches ' + (f.branchPct == null ? 'n/a' : f.branchPct + '%'), () => detail(f));
        b.className = f.linePct < 60 ? 'bad' : f.linePct < 85 ? 'warn' : 'good';
        out.append(b);
      });
    } catch (e) { showErr(ctx, sum, e); }
  }
  function detail(f) {
    const uncovered = [...f.lines.entries()].filter(x => x[1] === 0).map(x => x[0]).slice(0, 300);
    const branches = [...f.branches.entries()].map(x => x[0]).slice(0, 200);
    let text = f.file + '\nUncovered lines: ' + (uncovered.join(', ') || 'none') + '\nLines with branch data: ' + (branches.join(', ') || 'none');
    if (source) {
      const sl = source.content.split(/\r?\n/);
      text += '\n\nSource context for first uncovered lines:\n' + uncovered.slice(0, 30).map(n => n + ': ' + (sl[n - 1] || '')).join('\n');
    } else text += '\nUpload the matching source file to see source text beside line numbers.';
    sum.textContent = text;
  }
  const r = el('div', 'row');
  r.append(btn('Sample LCOV', () => { cur.value = sample; base.value = ''; source = null; render(); }), btn('Choose LCOV files', async () => {
    const fs = await ctx.files(); if (fs[0]) cur.value = fs[0].content; if (fs[1]) base.value = fs[1].content; render();
  }), btn('Choose source file', async () => { const fs = await ctx.files(); if (fs[0]) { source = fs[0]; ctx.note('Loaded source ' + fs[0].path); render(); } }), btn('Analyze', render, true), btn('Copy summary', () => ctx.copy(sum.textContent)));
  c.append(field('Current LCOV', cur), field('Optional baseline LCOV', base), r, sum, out);
  render();
}

function mountSnapshot(root, ctx) {
  const c = card(root, 'Snapshot scrubber', 'Normalizes volatile values with editable rules, inspects sanitized output, and compares two golden runs.');
  const original = ta('', 7), golden = ta('', 5), rules = ta(E.defaultScrubRules, 6), before = preBox(), after = preBox(), diff = preBox();
  const sample = '{"createdAt":"2026-12-18T10:15:30.001Z","id":"6f1d2f4d-9d82-4f66-a831-bf6ee7dc5410","file":"C:\\work\\repo\\build\\out.txt","message":"ok"}';
  original.value = sample;
  function render() {
    try {
      const r = E.scrubSnapshot(original.value, rules.value);
      before.textContent = original.value.slice(0, 20000);
      after.textContent = r.text.slice(0, 20000) + '\n\nReplacement counts:\n' + r.counts.map(x => x.rule + ' -> ' + x.replacement + ': ' + x.count).join('\n') + (r.truncated ? '\nOutput truncated at 200k characters.' : '');
      if (golden.value.trim()) {
        const g = E.scrubSnapshot(golden.value, rules.value).text, d = E.diffLines(r.text, g);
        diff.textContent = (d.equal ? 'Sanitized snapshots match.' : 'Sanitized snapshots differ (first 150 lines, compact diff):\n' + d.ops.filter(x => x.type !== 'same').map(x => (x.type === 'add' ? '+ ' : '- ') + x.text).join('\n')) + (d.truncated ? '\nDiff output truncated.' : '');
      } else diff.textContent = 'Paste or choose a second golden run to compare.';
    } catch (e) { showErr(ctx, after, e); diff.textContent = ''; }
  }
  const r = el('div', 'row');
  r.append(btn('Sample snapshot', () => { original.value = sample; golden.value = sample.replace('30.001', '31.998'); render(); }), btn('Choose snapshots', async () => {
    const fs = await ctx.files(); if (fs[0]) original.value = fs[0].content; if (fs[1]) golden.value = fs[1].content; render();
  }), btn('Scrub and compare', render, true), btn('Copy sanitized', () => ctx.copy(after.textContent)), btn('Download sanitized', () => ctx.download('sanitized-snapshot.txt', E.scrubSnapshot(original.value, rules.value).text)), btn('Send diff to composer', () => ctx.put(diff.textContent)));
  [original, golden, rules].forEach(x => x.addEventListener('input', render));
  c.append(field('Original snapshot', original), field('Optional second golden run', golden), field('Rules: /regex/flags => replacement, or literal => replacement', rules), r, el('h4', '', 'Original'), before, el('h4', '', 'Sanitized'), after, el('h4', '', 'Comparison'), diff);
  render();
}

window.McLab.register({
  id: 'testing',
  title: 'Testing studio',
  tools: [
    { id: 'testing-1', title: 'Pairwise designer', description: 'Designs constrained pairwise test matrices with coverage proofs.', mount: mountPairwise },
    { id: 'testing-2', title: 'State planner', description: 'Plans reachability and transition coverage paths for finite state graphs.', mount: mountFsm },
    { id: 'testing-3', title: 'JUnit explorer', description: 'Explores nested JUnit results, failures, flaky changes, and rerun selections.', mount: mountJunit },
    { id: 'testing-4', title: 'LCOV explorer', description: 'Explores line and branch coverage and regression deltas.', mount: mountLcov },
    { id: 'testing-5', title: 'Snapshot scrubber', description: 'Scrubs volatile snapshot values and compares golden runs.', mount: mountSnapshot }
  ],
  engine: E
});
})();


