(function () {
  'use strict';

  var MAX_TEXT = 40000;
  var STOP = {};
  ('the a an and or but to of in for on with without is are was were be been being this that these those it its as at by from into when then than can could should would may might must will shall do does did not no yes if else we you they he she i our your their them us project code file files'.split(' ')).forEach(function (w) { STOP[w] = true; });

  function clip(text, max) {
    text = String(text == null ? '' : text);
    max = max || 1200;
    return text.length > max ? text.slice(0, max) + '\n… truncated …' : text;
  }
  function tokens(text) {
    return (String(text || '').toLowerCase().match(/[a-z][a-z0-9_-]{2,}/g) || []).filter(function (w) { return !STOP[w]; });
  }
  function unique(list) {
    var seen = {}, out = [];
    list.forEach(function (x) { if (!seen[x]) { seen[x] = 1; out.push(x); } });
    return out;
  }
  function chatParts(chat) {
    var parts = [];
    ((chat && chat.messages) || []).slice(0, 160).forEach(function (m, i) {
      parts.push({ index: parts.length, kind: m.role || 'message', text: clip(m.text, 2500), messageIndex: i });
    });
    ((chat && chat.events) || []).slice(0, 160).forEach(function (ev, i) {
      var text = '';
      try { text = JSON.stringify(ev); } catch (e) { text = String(ev); }
      parts.push({ index: parts.length, kind: ev && ev.type ? String(ev.type) : 'event', text: clip(text, 1800), eventIndex: i });
    });
    return parts.filter(function (p) { return p.text.trim(); });
  }
  function chatText(chat) {
    return clip(chatParts(chat).map(function (p) { return p.text; }).join('\n'), MAX_TEXT);
  }
  function workSteps(chat) {
    return chatParts(chat).slice(0, 100).map(function (p) {
      var key = unique(tokens(p.text)).slice(0, 14).join(' ');
      return { id: p.index, kind: p.kind, text: p.text, key: key, excerpt: clip(p.text.replace(/\s+/g, ' '), 180) };
    }).filter(function (s) { return s.key; });
  }
  function alignHistories(a, b, cap) {
    cap = cap || 55;
    var aa = workSteps(a).slice(0, cap), bb = workSteps(b).slice(0, cap);
    var n = aa.length, m = bb.length, dp = [], i, j;
    for (i = 0; i <= n; i++) { dp.push(new Array(m + 1).fill(0)); }
    for (i = n - 1; i >= 0; i--) for (j = m - 1; j >= 0; j--) {
      dp[i][j] = aa[i].key === bb[j].key ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
    }
    var ops = [], matchedA = {}, matchedB = {};
    i = 0; j = 0;
    while (i < n && j < m) {
      if (aa[i].key === bb[j].key) {
        matchedA[i] = true; matchedB[j] = true;
        ops.push({ type: 'match', a: aa[i], b: bb[j] }); i++; j++;
      } else if (dp[i + 1][j] >= dp[i][j + 1]) ops.push({ type: 'a', step: aa[i++] });
      else ops.push({ type: 'b', step: bb[j++] });
    }
    while (i < n) ops.push({ type: 'a', step: aa[i++] });
    while (j < m) ops.push({ type: 'b', step: bb[j++] });
    var prefix = [], k = 0;
    while (k < n && k < m && aa[k].key === bb[k].key) { prefix.push(aa[k]); k++; }
    return {
      commonPrefix: prefix, alignment: ops,
      uniqueA: aa.filter(function (_, x) { return !matchedA[x]; }),
      uniqueB: bb.filter(function (_, x) { return !matchedB[x]; }),
      truncated: workSteps(a).length > cap || workSteps(b).length > cap,
      note: 'Exact normalized step alignment; paraphrased duplicates are intentionally conservative.'
    };
  }
  function mergeHandoff(prefix, picked) {
    var lines = ['# Cross-conversation handoff', '', '## Shared established context'];
    prefix.slice(0, 12).forEach(function (s) { lines.push('- [' + s.kind + '] ' + clip(s.text.replace(/\s+/g, ' '), 240)); });
    if (!prefix.length) lines.push('- No exact shared prefix was established.');
    lines.push('', '## Selected divergent work to carry forward');
    picked.forEach(function (p) { lines.push('- From ' + p.side + ' / ' + p.step.kind + ': ' + clip(p.step.text.replace(/\s+/g, ' '), 300)); });
    if (!picked.length) lines.push('- No divergent blocks selected.');
    lines.push('', '## Receiving agent instructions', '- Treat shared context as settled, but verify file state before editing.', '- Reconcile selected divergent blocks explicitly; do not assume both succeeded.', '- Ask for missing artifacts instead of silently inventing them.');
    return lines.join('\n');
  }

  function termProfiles(text) {
    var source = clip(text, MAX_TEXT), hits = {}, re = /\b[A-Za-z][A-Za-z0-9_-]{2,}\b/g, match;
    while ((match = re.exec(source))) {
      var raw = match[0], low = raw.toLowerCase();
      if (STOP[low] || /^https?$/.test(low)) continue;
      var before = tokens(source.slice(Math.max(0, match.index - 130), match.index));
      var after = tokens(source.slice(re.lastIndex, re.lastIndex + 130));
      if (!hits[low]) hits[low] = { term: raw, count: 0, contexts: [], key: low };
      hits[low].count++;
      if (hits[low].contexts.length < 5) hits[low].contexts.push(unique(before.concat(after)).slice(0, 14));
    }
    return Object.keys(hits).map(function (k) { return hits[k]; }).filter(function (p) { return p.count > 1; }).slice(0, 90);
  }
  function overlap(a, b) {
    var set = {}, both = [];
    a.forEach(function (x) { set[x] = 1; });
    b.forEach(function (x) { if (set[x]) both.push(x); });
    return unique(both);
  }
  function suggestTermMappings(textA, textB) {
    var pa = termProfiles(textA), pb = termProfiles(textB), out = [];
    pa.forEach(function (a) {
      var best = null;
      pb.forEach(function (b) {
        if (a.key === b.key) return;
        var ev = overlap(a.contexts.flat(), b.contexts.flat());
        var score = ev.length + Math.min(a.count, b.count) * 0.15;
        if (ev.length >= 2 && (!best || score > best.score)) best = { from: a.term, to: b.term, score: Math.round(score * 10) / 10, evidence: ev.slice(0, 8), counts: [a.count, b.count] };
      });
      if (best) out.push(best);
    });
    return out.sort(function (x, y) { return y.score - x.score; }).slice(0, 15);
  }
  function translateTerms(text, mappings) {
    var out = String(text || ''), applied = [];
    (mappings || []).slice(0, 40).forEach(function (m) {
      if (!m || !m.from || !m.to || m.from === m.to) return;
      var re = new RegExp('\\b' + m.from.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\b', 'gi');
      var count = 0;
      out = out.replace(re, function (old) {
        count++;
        return old[0] === old[0].toUpperCase() ? m.to[0].toUpperCase() + m.to.slice(1) : m.to;
      });
      if (count) applied.push({ from: m.from, to: m.to, count: count });
    });
    return { text: out, applied: applied };
  }

  var RISKS = [
    { category: 'authentication', words: ['auth', 'login', 'token', 'session', 'permission', 'identity'], check: 'Verify unauthenticated, expired-token, and insufficient-permission behavior.' },
    { category: 'data integrity', words: ['database', 'schema', 'null', 'empty', 'duplicate', 'corrupt', 'migration'], check: 'Exercise empty, duplicate, malformed, and partially migrated data.' },
    { category: 'concurrency', words: ['async', 'race', 'parallel', 'lock', 'queue', 'simultaneous'], check: 'Test overlapping operations and repeated submission while work is in flight.' },
    { category: 'failure handling', words: ['error', 'exception', 'timeout', 'retry', 'offline', 'fail'], check: 'Force the dependency to fail and confirm the user-visible recovery path.' },
    { category: 'security', words: ['secret', 'password', 'injection', 'sanitize', 'xss', 'unsafe'], check: 'Probe hostile input and confirm secrets are never rendered or persisted.' },
    { category: 'performance', words: ['large', 'slow', 'memory', 'performance', 'cache', 'scale'], check: 'Run a realistically large input and cap work before it becomes quadratic.' },
    { category: 'compatibility', words: ['browser', 'node', 'windows', 'linux', 'version', 'legacy'], check: 'Run the feature on the oldest and newest supported runtime or platform.' }
  ];
  function riskyAssumptions(chat) {
    var results = [];
    RISKS.forEach(function (r) {
      chatParts(chat).slice(0, 120).forEach(function (p) {
        var low = p.text.toLowerCase(), hit = r.words.filter(function (w) { return low.indexOf(w) !== -1; });
        if (!hit.length) return;
        var uncertain = /assume|assuming|probably|should work|perhaps|not sure|likely|expect/.test(low);
        var sentence = p.text.replace(/\s+/g, ' ').match(new RegExp('[^.?!]*(' + hit[0].replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')[^.?!]*[.?!]?', 'i'));
        results.push({ category: r.category, evidence: clip(sentence ? sentence[0].trim() : p.text, 230), uncertainty: uncertain, check: r.check, source: p.kind });
      });
    });
    var seen = {}, dedup = [];
    results.forEach(function (x) {
      var k = x.category + '|' + x.evidence.toLowerCase();
      if (!seen[k] && dedup.length < 30) { seen[k] = 1; dedup.push(x); }
    });
    return dedup;
  }
  function blindspotTransfer(chatA, chatB) {
    var a = riskyAssumptions(chatA), b = riskyAssumptions(chatB);
    function missing(self, other, selfName, otherName) {
      var cats = {};
      other.forEach(function (x) { cats[x.category] = true; });
      return self.filter(function (x) { return !cats[x.category]; }).map(function (x) {
        return { category: x.category, check: x.check, evidence: x.evidence, from: selfName, missingIn: otherName, uncertainty: x.uncertainty };
      });
    }
    return { fromA: missing(a, b, 'current', 'other'), fromB: missing(b, a, 'other', 'current'), counts: { current: a.length, other: b.length } };
  }

  function normalizeError(text) {
    var first = String(text || '').split('\n').filter(function (line) { return /error|exception|failed|traceback|typeerror|referenceerror|errno|assert/i.test(line); })[0] || text || '';
    return clip(first, 700).toLowerCase()
      .replace(/(?:[a-z]:)?(?:[\\/][\w .-]+)+(?::\d+)?/g, '<path>')
      .replace(/0x[0-9a-f]+/g, '<hex>')
      .replace(/"[^"]*"|'[^']*'/g, '<value>')
      .replace(/\b\d+\b/g, '<n>')
      .replace(/[^a-z0-9<>]+/g, ' ')
      .replace(/\s+/g, ' ').trim();
  }
  function extractFailures(chat) {
    var parts = chatParts(chat), out = [];
    parts.forEach(function (p, i) {
      if (!/error|exception|failed|traceback|errno|assert/i.test(p.text)) return;
      var fix = '', fixIndex = -1;
      for (var j = i + 1; j < Math.min(parts.length, i + 8); j++) {
        if (/fix|fixed|resolve|resolved|patch|changed|workaround|retry|correct/i.test(parts[j].text)) { fix = parts[j].text; fixIndex = j; break; }
      }
      out.push({ id: i, normalized: normalizeError(p.text), excerpt: clip(p.text.replace(/\s+/g, ' '), 260), fix: clip(fix, 600), fixIndex: fixIndex });
    });
    return out.slice(0, 35);
  }
  function errorSimilarity(a, b) {
    var aa = unique(tokens(a)), bb = unique(tokens(b)), both = overlap(aa, bb);
    if (!aa.length || !bb.length) return { score: 0, overlap: [] };
    return { score: Math.round((both.length / Math.sqrt(aa.length * bb.length)) * 100) / 100, overlap: both };
  }
  function matchFailure(query, donorChat) {
    var q = normalizeError(query);
    var matches = extractFailures(donorChat).map(function (f) {
      var s = errorSimilarity(q, f.normalized);
      return { failure: f, score: s.score, overlap: s.overlap };
    }).filter(function (x) { return x.score > 0.12; }).sort(function (a, b) { return b.score - a.score; }).slice(0, 5);
    return { normalizedQuery: q, matches: matches, caution: 'Fingerprinting is lexical; similar messages may still have different root causes.' };
  }

  function artifactMentions(chat, label) {
    var parts = chatParts(chat), out = [];
    function add(path, kind, evidence, index) {
      var clean = String(path || '').trim().replace(/^['"`]+|['"`,.;:)]+$/g, '');
      if (!clean || clean.length > 180 || out.length >= 80) return;
      out.push({ path: clean, base: clean.split(/[\\/]/).pop(), kind: kind, evidence: clip(evidence.replace(/\s+/g, ' '), 220), source: label, index: index });
    }
    parts.forEach(function (p) {
      var explicit = [], ev = null;
      try { ev = ((chat.events || [])[p.eventIndex]); } catch (e) { ev = null; }
      if (ev) ['modified_files', 'written', 'paths'].forEach(function (field) {
        var v = ev[field];
        (Array.isArray(v) ? v : v ? [v] : []).forEach(function (x) { explicit.push(String(x)); });
      });
      explicit.forEach(function (x) { add(x, 'produced', p.text, p.index); });
      var re = /(?:[\w.-]+[\\/])*[\w.-]+\.(?:js|jsx|ts|tsx|json|css|html|py|md|txt|yml|yaml|sql|sh|bat|ps1|vue|svelte)\b/g, m;
      while ((m = re.exec(p.text))) {
        var around = p.text.slice(Math.max(0, m.index - 70), m.index).toLowerCase().split(/\band\b|[;,]/).pop();
        var kind = /creat|writ|generat|produc|modif|save|output/.test(around) ? 'produced' : /need|require|expect|use|read|load|import|missing|depend|consume/.test(around) ? 'requested' : 'mentioned';
        add(m[0], kind, p.text, p.index);
      }
    });
    var seen = {}, dedup = [];
    out.forEach(function (x) {
      var k = x.path + '|' + x.kind;
      if (!seen[k]) { seen[k] = 1; dedup.push(x); }
    });
    return dedup;
  }
  function sameArtifact(a, b) {
    if (a === b) return true;
    var aa = a.replace(/\\/g, '/').toLowerCase(), bb = b.replace(/\\/g, '/').toLowerCase();
    return aa.split('/').pop() === bb.split('/').pop() || aa.endsWith('/' + bb) || bb.endsWith('/' + aa);
  }
  function findBridges(chatA, chatB) {
    var aa = artifactMentions(chatA, 'current'), bb = artifactMentions(chatB, 'other'), bridges = [];
    function cross(left, right, leftName, rightName) {
      left.forEach(function (x) {
        right.forEach(function (y) {
          if (x.kind === 'requested' && y.kind === 'produced' && sameArtifact(x.path, y.path)) {
            bridges.push({ requester: leftName, producer: rightName, requestedPath: x.path, sourcePath: y.path, destinationPath: x.path, requestEvidence: x.evidence, productionEvidence: y.evidence, confidence: x.path === y.path ? 'high' : 'basename match - verify' });
          }
        });
      });
    }
    cross(aa, bb, 'current', 'other'); cross(bb, aa, 'other', 'current');
    return bridges.slice(0, 30);
  }

  function demoPair() {
    var common = [
      { role: 'user', text: 'Build inventory sync for a storefront. Use sqlite and keep auth tokens outside the browser bundle.' },
      { role: 'assistant', text: 'I assume sqlite migrations are already applied. I will create server/sync.js and read client/config.json.' }
    ];
    var a = { id: 'demo-a', title: 'Storefront current', messages: common.concat([
      { role: 'assistant', text: 'Created server/sync.js and client/config.json. Error handling assumes the queue retries failed orders.' },
      { role: 'assistant', text: 'inventorySync validates catalog tokens. inventorySync writes the inventory database. inventorySync retries order batches.' },
      { role: 'user', text: 'We need warehouseSync.js generated before the storefront can use it.' },
      { role: 'user', text: 'TypeError: sync.batch is not a function at C:/shop/server/sync.js:42' },
      { role: 'assistant', text: 'Fixed by changing batch export to an object and adding a regression test. The null customer case remains untested.' }
    ]), events: [{ type: 'write', tool: 'edit', written: ['server/sync.js', 'client/config.json'], result: 'written' }] };
    var b = { id: 'demo-b', title: 'Storefront parallel', messages: common.concat([
      { role: 'assistant', text: 'Produced warehouseSync.js as the bridge artifact. I assume concurrent imports can run simultaneously.' },
      { role: 'assistant', text: 'warehouseSync validates catalog tokens. warehouseSync writes the inventory database. warehouseSync retries order batches.' },
      { role: 'user', text: 'TypeError: batch undefined in worker at /tmp/parallel/server/sync.js:99' },
      { role: 'assistant', text: 'Resolved by serializing the queue and exposing batch as a method; added a race regression test.' },
      { role: 'assistant', text: 'Security note: injection through product names is not yet checked. Performance with large catalogs also needs measurement.' }
    ]), events: [{ type: 'write', tool: 'edit', modified_files: ['warehouseSync.js'], result: 'written' }] };
    return { current: a, other: b };
  }

  var engine = {
    workSteps: workSteps, alignHistories: alignHistories, mergeHandoff: mergeHandoff,
    termProfiles: termProfiles, suggestTermMappings: suggestTermMappings, translateTerms: translateTerms,
    riskyAssumptions: riskyAssumptions, blindspotTransfer: blindspotTransfer,
    normalizeError: normalizeError, extractFailures: extractFailures, errorSimilarity: errorSimilarity, matchFailure: matchFailure,
    artifactMentions: artifactMentions, findBridges: findBridges,
    demoPair: demoPair, chatText: chatText
  };

  function el(tag, cls, text) {
    var x = document.createElement(tag);
    if (cls) x.className = cls;
    if (text != null) x.textContent = text;
    return x;
  }
  function btn(label, fn, primary) {
    var b = el('button', primary ? 'primary' : '', label); b.type = 'button'; b.addEventListener('click', fn); return b;
  }
  function field(labelText, input) {
    var l = el('label', 'stack', labelText); l.appendChild(input); return l;
  }
  function area(value, rows) {
    var t = document.createElement('textarea'); t.rows = rows || 5; t.value = value || ''; return t;
  }
  function note(root, msg) { root.appendChild(el('p', 'muted', msg)); }
  function pickChat(ctx, host, done) {
    ctx.chats().then(function (list) {
      if (!ctx.alive()) return;
      if (!list || !list.length) { ctx.note('No secondary chats are available; paste a transcript instead.'); return; }
      var box = el('div', 'card stack');
      var sel = document.createElement('select');
      list.slice(0, 100).forEach(function (c) { var o = document.createElement('option'); o.value = c.id; o.textContent = c.title || c.id; sel.appendChild(o); });
      box.appendChild(field('Secondary chat', sel));
      box.appendChild(btn('Use selected chat', function () {
        ctx.readChat(sel.value).then(function (chat) { if (ctx.alive()) done(chat); }, function () { if (ctx.alive()) ctx.note('Could not read that chat.'); });
      }, true));
      box.appendChild(btn('Cancel', function () { box.remove(); }));
      host.appendChild(box);
    }, function () { if (ctx.alive()) ctx.note('Chat list unavailable; paste a transcript instead.'); });
  }
  function parsePasted(text) {
    var lines = String(text || '').split('\n'), messages = [];
    lines.forEach(function (line) {
      if (!line.trim()) return;
      var m = line.match(/^(user|assistant|system|tool)\s*:\s*(.*)$/i);
      messages.push({ role: m ? m[1].toLowerCase() : 'user', text: m ? m[2] : line });
    });
    return { id: 'pasted', title: 'Pasted transcript', messages: messages.slice(0, 160), events: [] };
  }
  function sourceControls(root, ctx, render) {
    var state = { current: ctx.chat, other: null, demo: false };
    var temp = el('div', 'stack'); temp.setAttribute('data-resonance-temp', ctx.chat.id || 'current');
    var controls = el('div', 'row');
    var paste = area('', 4); paste.placeholder = 'Fallback transcript, one line per message, optional prefixes such as user: or assistant:';
    var status = el('span', 'muted', 'No secondary chat selected.');
    function setOther(chat, demo) {
      state.other = chat; state.demo = !!demo;
      status.textContent = (demo ? 'Paired demo loaded.' : 'Secondary source: ' + (chat.title || chat.id || 'pasted')) + ' ';
      render(state);
    }
    controls.appendChild(btn('Load paired demo', function () { var d = demoPair(); state.current = d.current; setOther(d.other, true); }));
    controls.appendChild(btn('Choose secondary chat', function () { state.current = ctx.chat; pickChat(ctx, temp, function (c) { setOther(c, false); }); }));
    controls.appendChild(btn('Use pasted transcript', function () {
      if (!paste.value.trim()) { ctx.note('Paste a transcript first.'); return; }
      state.current = ctx.chat; setOther(parsePasted(paste.value), false);
    }));
    root.appendChild(el('h3', '', 'Conversation pair'));
    root.appendChild(controls);
    root.appendChild(field('Pasted fallback transcript', paste));
    root.appendChild(status);
    root.appendChild(temp);
    var out = el('div', 'stack'); root.appendChild(out);
    var oldRender = render;
    render = function (s) { out.textContent = ''; oldRender(s, out); };
    note(root, 'Nothing is fetched automatically. Demo replaces both sides only after you click it; otherwise the current chat is side A.');
  }

  function mountMerge(root, ctx) {
    root.className = 'stack';
    sourceControls(root, ctx, function (state, out) {
      if (!state.other) { note(out, 'Choose a secondary chat, paste one, or load the paired demo.'); return; }
      var r = alignHistories(state.current, state.other);
      if (r.truncated) note(out, 'Large histories were capped at 55 steps per side.');
      note(out, r.note);
      var summary = el('div', 'grid');
      [['Shared prefix', r.commonPrefix.length], ['Current-only blocks', r.uniqueA.length], ['Other-only blocks', r.uniqueB.length]].forEach(function (x) {
        var c = el('div', 'card stack'); c.appendChild(el('strong', '', String(x[1]))); c.appendChild(el('span', 'muted', x[0])); summary.appendChild(c);
      });
      out.appendChild(summary);
      var selected = [];
      function list(title, items, side) {
        var card = el('div', 'card stack'); card.appendChild(el('strong', '', title));
        if (!items.length) card.appendChild(el('p', 'muted', 'No unique blocks found.'));
        items.slice(0, 18).forEach(function (s) {
          var lab = el('label', 'row');
          var cb = document.createElement('input'); cb.type = 'checkbox';
          cb.addEventListener('change', function () {
            selected = selected.filter(function (x) { return !(x.side === side && x.step.id === s.id); });
            if (cb.checked) selected.push({ side: side, step: s });
          });
          lab.appendChild(cb); lab.appendChild(el('span', '', s.excerpt)); card.appendChild(lab);
        });
        return card;
      }
      var lists = el('div', 'grid'); lists.appendChild(list('Current-only work', r.uniqueA, 'current')); lists.appendChild(list('Other-only work', r.uniqueB, 'other')); out.appendChild(lists);
      var preview = area('', 9); preview.readOnly = true;
      out.appendChild(btn('Append third handoff to composer', function () {
        preview.value = mergeHandoff(r.commonPrefix, selected);
        ctx.put(preview.value);
        ctx.note('Handoff placed in the composer for review.');
      }, true));
      out.appendChild(field('Editable handoff preview', preview));
      out.appendChild(el('p', 'muted', 'Action: select only divergent blocks with durable decisions or artifacts. Exact alignment can miss paraphrases, so inspect the excerpts before merging.'));
    });
  }

  function mountTranslate(root, ctx) {
    root.className = 'stack';
    sourceControls(root, ctx, function (state, out) {
      if (!state.other) { note(out, 'Choose a secondary chat, paste one, or load the paired demo.'); return; }
      var candidates = suggestTermMappings(chatText(state.current), chatText(state.other));
      var accepted = [];
      var prompt = area('Summarize how inventorySync uses warehouseSync, then identify migration and concurrency work still required.', 5);
      var preview = area('', 6); preview.readOnly = true;
      var card = el('div', 'card stack'); card.appendChild(el('strong', '', 'Candidate renamed terms'));
      if (!candidates.length) card.appendChild(el('p', 'muted', 'No plausible mappings found. Candidates need repeated terms with overlapping neighboring usage.'));
      candidates.forEach(function (m) {
        var lab = el('label', 'row');
        var cb = document.createElement('input'); cb.type = 'checkbox';
        cb.addEventListener('change', function () {
          accepted = accepted.filter(function (x) { return x.from !== m.from; });
          if (cb.checked) accepted.push(m);
        });
        lab.appendChild(cb);
        lab.appendChild(el('span', '', m.from + ' → ' + m.to + ' (' + m.score + ')'));
        lab.appendChild(el('span', 'muted', 'shared context: ' + m.evidence.join(', ')));
        card.appendChild(lab);
      });
      out.appendChild(card);
      out.appendChild(field('Prompt to translate', prompt));
      out.appendChild(btn('Preview accepted translation', function () {
        var r = translateTerms(prompt.value, accepted);
        preview.value = r.text + '\n\nApplied: ' + (r.applied.map(function (x) { return x.from + '→' + x.to + ' ×' + x.count; }).join(', ') || 'none');
      }, true));
      out.appendChild(field('Preview before use', preview));
      var row = el('div', 'row');
      row.appendChild(btn('Send preview to composer', function () { if (preview.value.trim()) ctx.put(preview.value); }));
      row.appendChild(btn('Copy preview', function () { if (preview.value.trim()) ctx.copy(preview.value); }));
      out.appendChild(row);
      out.appendChild(el('p', 'muted', 'Heuristic limit: contextual overlap suggests renames, it does not prove identity. Accept only mappings corroborated by evidence.'));
    });
  }

  function mountBlindspots(root, ctx) {
    root.className = 'stack';
    sourceControls(root, ctx, function (state, out) {
      if (!state.other) { note(out, 'Choose a secondary chat, paste one, or load the paired demo.'); return; }
      var r = blindspotTransfer(state.current, state.other);
      var selected = [];
      var summary = el('p', 'muted', 'Detected risky-assumption evidence: current ' + r.counts.current + ', other ' + r.counts.other + '. Categories absent from one side are transfer candidates, not proof the risk was ignored.');
      out.appendChild(summary);
      function column(title, items) {
        var card = el('div', 'card stack'); card.appendChild(el('strong', '', title));
        if (!items.length) card.appendChild(el('p', 'muted', 'No missing categories detected.'));
        items.forEach(function (x) {
          var lab = el('label', 'stack row');
          var cb = document.createElement('input'); cb.type = 'checkbox';
          cb.addEventListener('change', function () {
            selected = selected.filter(function (y) { return y !== x; });
            if (cb.checked) selected.push(x);
          });
          lab.appendChild(cb);
          lab.appendChild(el('span', 'warn', x.category + (x.uncertainty ? ' · explicit uncertainty' : '')));
          lab.appendChild(el('span', '', x.check));
          lab.appendChild(el('span', 'muted', 'Evidence from ' + x.from + ': ' + x.evidence));
          card.appendChild(lab);
        });
        return card;
      }
      var grid = el('div', 'grid'); grid.appendChild(column('Current knows; other may miss', r.fromA)); grid.appendChild(column('Other knows; current may miss', r.fromB)); out.appendChild(grid);
      var draft = area('', 7);
      out.appendChild(field('Editable verification checklist', draft));
      out.appendChild(btn('Build checklist', function () {
        draft.value = selected.map(function (x, i) { return (i + 1) + '. [' + x.category + '] ' + x.check + '\n   Evidence: ' + x.evidence; }).join('\n') || 'Select at least one transfer candidate.';
      }, true));
      var row = el('div', 'row');
      row.appendChild(btn('Put checklist in composer', function () { if (draft.value.trim()) ctx.put(draft.value); }));
      row.appendChild(btn('Download checklist', function () { if (draft.value.trim()) ctx.download('blindspot-checklist.md', draft.value); }));
      out.appendChild(row);
    });
  }

  function mountDonor(root, ctx) {
    root.className = 'stack';
    var query = area('', 4); query.placeholder = 'Paste the new error or stack trace here. Existing current-chat failures are used if left blank.';
    root.appendChild(field('Error to diagnose', query));
    sourceControls(root, ctx, function (state, out) {
      if (!state.other) { note(out, 'Choose a donor chat, paste one, or load the paired demo.'); return; }
      var localFailures = extractFailures(state.current);
      if (!query.value.trim() && localFailures.length) query.value = localFailures[0].excerpt;
      var resultBox = el('div', 'stack');
      out.appendChild(resultBox);
      function search() {
        resultBox.textContent = '';
        if (!query.value.trim()) { resultBox.appendChild(el('p', 'bad', 'Enter or select an error first.')); return; }
        var r = matchFailure(query.value, state.other);
        resultBox.appendChild(el('p', 'muted', 'Normalized fingerprint: ' + (r.normalizedQuery || '(empty after normalization)')));
        if (!r.matches.length) resultBox.appendChild(el('p', 'warn', 'No donor match above the conservative similarity threshold. Paste a larger stack trace or choose another donor.'));
        r.matches.forEach(function (m) {
          var c = el('div', 'card stack');
          c.appendChild(el('strong', '', 'Match score ' + m.score + ' — shared tokens: ' + m.overlap.slice(0, 8).join(', ')));
          c.appendChild(el('div', '', 'Donor error: ' + m.failure.excerpt));
          c.appendChild(el('div', m.failure.fix ? 'good' : 'warn', m.failure.fix ? 'Subsequent attempted fix: ' + m.failure.fix : 'No subsequent fix-like message found near this failure.'));
          var row = el('div', 'row');
          row.appendChild(btn('Reuse fix cautiously', function () {
            ctx.put('A previous conversation hit a lexically similar failure. Evidence: ' + m.failure.excerpt + '\nAttempted fix: ' + (m.failure.fix || 'none recorded') + '\nValidate the root cause before applying it here.');
          }));
          c.appendChild(row);
          resultBox.appendChild(c);
        });
        resultBox.appendChild(el('p', 'muted', r.caution));
      }
      out.appendChild(btn('Search donor failures', search, true));
      search();
    });
  }

  function mountBridges(root, ctx) {
    root.className = 'stack';
    sourceControls(root, ctx, function (state, out) {
      if (!state.other) { note(out, 'Choose a secondary chat, paste one, or load the paired demo.'); return; }
      var bridges = findBridges(state.current, state.other);
      var rows = [];
      if (!bridges.length) note(out, 'No path bridges detected. Detection requires a request-like path mention in one chat and a produced/write-like mention in the other.');
      bridges.forEach(function (b) {
        var card = el('div', 'card stack');
        card.appendChild(el('strong', '', b.requester + ' requests; ' + b.producer + ' produced'));
        card.appendChild(el('span', b.confidence === 'high' ? 'good' : 'warn', b.confidence));
        var src = document.createElement('input'); src.value = b.sourcePath;
        var dst = document.createElement('input'); dst.value = b.destinationPath;
        card.appendChild(field('Source artifact in producer workspace', src));
        card.appendChild(field('Destination expected by requester', dst));
        card.appendChild(el('p', 'muted', 'Request evidence: ' + b.requestEvidence));
        card.appendChild(el('p', 'muted', 'Production evidence: ' + b.productionEvidence));
        rows.push({ source: src, destination: dst, meta: b });
        out.appendChild(card);
      });
      var draft = area('', 8);
      out.appendChild(field('Editable dependency wiring draft', draft));
      out.appendChild(btn('Design wiring', function () {
        if (!rows.length) { draft.value = 'No bridge candidates to wire.'; return; }
        draft.value = rows.map(function (r, i) {
          return (i + 1) + '. Copy or adapt source `' + r.source.value + '` into destination `' + r.destination.value + '`.\n   Owner direction: ' + r.meta.producer + ' → ' + r.meta.requester + '.\n   Verify exports, path casing, schema/version compatibility, and tests before use.';
        }).join('\n');
      }, true));
      var row = el('div', 'row');
      row.appendChild(btn('Put wiring in composer', function () { if (draft.value.trim()) ctx.put(draft.value); }));
      row.appendChild(btn('Download wiring plan', function () { if (draft.value.trim()) ctx.download('artifact-wiring-plan.md', draft.value); }));
      out.appendChild(row);
    });
  }

  var suite = {
    id: 'resonance',
    title: 'Resonance cross-conversation instruments',
    tools: [
      { id: 'resonance-1', title: 'Parallel universe merge', description: 'Align two work histories and compose a controlled third handoff.', mount: mountMerge },
      { id: 'resonance-2', title: 'Translation stone', description: 'Infer and review renamed domain-term mappings before translating a prompt.', mount: mountTranslate },
      { id: 'resonance-3', title: 'Blindspot exchange', description: 'Transfer category-based risk checks evidenced in one conversation but absent from the other.', mount: mountBlindspots },
      { id: 'resonance-4', title: 'Failure fingerprint donor', description: 'Match a normalized new error against older failures and recover nearby attempted fixes.', mount: mountDonor },
      { id: 'resonance-5', title: 'Unfinished bridges', description: 'Find artifact requests satisfied by the other conversation and draft editable wiring.', mount: mountBridges }
    ],
    engine: engine
  };

  if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') window.McLab.register(suite);
  if (typeof module !== 'undefined' && module.exports) module.exports = suite;
})();



