(function () {
  'use strict';

  var SUITE = 'thread';
  var MAX_MESSAGES = 240;
  var MAX_CHARS = 260000;
  var MAX_ITEMS = 120;

  function clampText(text, max) {
    text = String(text == null ? '' : text);
    return text.length > max ? text.slice(0, max) : text;
  }

  function normalizeMessages(messages) {
    var out = [];
    var total = 0;
    (Array.isArray(messages) ? messages : []).slice(0, MAX_MESSAGES).forEach(function (m, i) {
      if (!m || typeof m.text !== 'string') return;
      var text = clampText(m.text, 12000);
      total += text.length;
      if (total > MAX_CHARS) return;
      out.push({ index: i, role: String(m.role || 'unknown'), text: text });
    });
    return out;
  }

  function splitSentences(text) {
    return clampText(text, 16000).replace(/\r/g, '\n').split(/(?:\n+|(?<=[.!?])\s+)/).map(function (s) {
      return s.trim();
    }).filter(Boolean).slice(0, 80);
  }

  function words(text) {
    var found = String(text || '').toLowerCase().match(/[a-z][a-z0-9_-]{2,}/g) || [];
    var stop = { the: 1, and: 1, for: 1, with: 1, this: 1, that: 1, then: 1, than: 1, from: 1, into: 1, your: 1, you: 1, are: 1, was: 1, were: 1, will: 1, would: 1, should: 1, could: 1, can: 1, must: 1, not: 1, dont: 1, never: 1, always: 1, only: 1, use: 1, make: 1, need: 1, want: 1, please: 1, have: 1, has: 1, all: 1, any: 1, but: 1, out: 1, our: 1, their: 1, there: 1, when: 1, what: 1, how: 1, why: 1, about: 1, without: 1, within: 1 };
    var seen = {};
    return found.filter(function (w) {
      if (stop[w] || seen[w]) return false;
      seen[w] = 1;
      return true;
    });
  }

  function overlap(a, b) {
    var aa = {}, bb = {}, n = 0;
    words(a).forEach(function (w) { aa[w] = 1; });
    words(b).forEach(function (w) { bb[w] = 1; });
    Object.keys(aa).forEach(function (w) { if (bb[w]) n++; });
    var d = Math.min(Object.keys(aa).length, Object.keys(bb).length);
    return d ? n / d : 0;
  }

  function commonWords(a, b) {
    var bb = {};
    words(b).forEach(function (w) { bb[w] = 1; });
    return words(a).filter(function (w) { return bb[w]; });
  }

  function stemWord(w) {
    return String(w || '').replace(/(ization|isation|ation|ition|ion|ing|ed|es|s|e)$/, '');
  }

  function fuzzyShared(a, b) {
    var exact = commonWords(a, b);
    var found = {};
    exact.forEach(function (w) { found[w] = true; });
    var bw = words(b);
    words(a).forEach(function (x) {
      if (found[x]) return;
      var sx = stemWord(x);
      if (sx.length < 5) return;
      bw.forEach(function (y) {
        var sy = stemWord(y);
        if (!found[x] && x !== y && (sx === sy || (sx.length >= 4 && sy.indexOf(sx) === 0) || (sy.length >= 4 && sx.indexOf(sy) === 0))) found[x] = true;
      });
    });
    return Object.keys(found);
  }

  function fuzzyOverlap(a, b) {
    var d = Math.min(words(a).length, words(b).length);
    return d ? fuzzyShared(a, b).length / d : 0;
  }

  function compact(text, len) {
    text = String(text || '').replace(/\s+/g, ' ').trim();
    return text.length > len ? text.slice(0, len - 1) + '…' : text;
  }

  function extractConstraints(messages) {
    var rows = [];
    normalizeMessages(messages).forEach(function (m) {
      if (m.role !== 'user') return;
      splitSentences(m.text).forEach(function (sentence, si) {
        if (!/(must|never|always|only|do not|don't|avoid|require|exactly|at least|at most|maximum|minimum|no more|under|over|use|without|within)/i.test(sentence)) return;
        var neg = /\b(never|no\b|not|don't|do not|avoid|without)\b/i.test(sentence);
        var nums = [];
        var re = /(at least|minimum|min|>=|at most|maximum|max|<=|exactly|no more than|under|over)?\s*(\d+(?:\.\d+)?)\s*(seconds?|minutes?|hours?|days?|weeks?|tokens?|words?|lines?|files?|steps?|percent|%|times?|users?|items?|mb|gb)?/gi;
        var x;
        while ((x = re.exec(sentence)) && nums.length < 5) {
          nums.push({ qualifier: (x[1] || '').toLowerCase(), value: Number(x[2]), unit: (x[3] || 'count').toLowerCase().replace(/s$/, '') });
        }
        rows.push({
          id: rows.length,
          turn: m.index,
          sentence: compact(sentence, 360),
          negative: neg,
          quantitative: nums,
          tokens: words(sentence).slice(0, 14)
        });
        si += 0;
      });
    });
    return rows.slice(0, MAX_ITEMS);
  }

  function numericKind(n) {
    var q = n.qualifier || '';
    if (/least|minimum|^min$|>=|over/.test(q)) return 'lower';
    if (/most|maximum|^max$|<=|more than|under/.test(q)) return 'upper';
    return 'exact';
  }

  function incompatibleNumbers(x, y) {
    var kx = numericKind(x), ky = numericKind(y);
    if (kx === 'lower') {
      if (ky === 'upper') return x.value > y.value;
      if (ky === 'exact') return y.value < x.value;
      return false;
    }
    if (kx === 'upper') {
      if (ky === 'lower') return y.value > x.value;
      if (ky === 'exact') return y.value > x.value;
      return false;
    }
    if (ky === 'exact') return x.value !== y.value;
    if (ky === 'lower') return x.value < y.value;
    return x.value > y.value;
  }

  function numericConflict(a, b) {
    var out = [];
    a.quantitative.forEach(function (x) {
      b.quantitative.forEach(function (y) {
        if (x.unit !== y.unit) return;
        if (incompatibleNumbers(x, y)) out.push({ unit: x.unit, first: x, second: y });
      });
    });
    return out;
  }

  function findFaultLines(messages) {
    var constraints = extractConstraints(messages);
    var conflicts = [];
    for (var i = 0; i < constraints.length; i++) {
      for (var j = i + 1; j < constraints.length; j++) {
        var a = constraints[i], b = constraints[j];
        if (a.turn === b.turn) continue;
        var shared = commonWords(a.sentence, b.sentence);
        var sim = shared.length / Math.max(2, Math.min(a.tokens.length, b.tokens.length));
        var numeric = numericConflict(a, b);
        var polarity = a.negative !== b.negative && sim >= 0.34;
        var quantity = numeric.length > 0 && sim >= 0.12;
        if (!polarity && !quantity) continue;
        conflicts.push({
          id: 'c' + conflicts.length,
          type: quantity ? 'quantitative reversal' : 'negation conflict',
          confidence: Math.min(0.92, (quantity ? 0.48 : 0.36) + sim * 0.45),
          first: a,
          second: b,
          sharedTerms: shared.slice(0, 10),
          numeric: numeric,
          reason: quantity ? 'The same unit or topic is assigned incompatible numeric limits.' : 'Similar instructions have opposite negative and affirmative polarity.'
        });
        if (conflicts.length >= 40) return { constraints: constraints, conflicts: conflicts, heuristic: 'Lexical heuristic: review evidence before treating a pair as a true contradiction.' };
      }
    }
    return { constraints: constraints, conflicts: conflicts, heuristic: 'Lexical heuristic: review evidence before treating a pair as a true contradiction.' };
  }

  function resolveFaultLine(conflict, choice) {
    if (!conflict) return '';
    if (choice === 'first') return conflict.first.sentence;
    if (choice === 'second' || choice === 'later') return conflict.second.sentence;
    if (choice === 'narrow') return 'Keep both constraints by narrowing scope: apply "' + conflict.first.sentence + '" only where it does not conflict with "' + conflict.second.sentence + '".';
    return 'Ask the user to choose between: (1) ' + conflict.first.sentence + ' and (2) ' + conflict.second.sentence;
  }

  function extractCommitments(messages) {
    var out = [];
    normalizeMessages(messages).forEach(function (m) {
      if (m.role !== 'assistant') return;
      splitSentences(m.text).forEach(function (sentence) {
        var match = sentence.match(/\b(?:i will|i'll|i am going to|i'm going to|let me|next i(?:'| wi)ll)\b\s+(.{3,220})/i);
        if (!match) return;
        var action = match[1].replace(/[.!]+$/, '').trim();
        out.push({ id: 'p' + out.length, turn: m.index, text: compact(sentence, 320), action: compact(action, 180), tokens: words(action).slice(0, 12), status: 'open', evidence: [] });
      });
    });
    return out.slice(0, MAX_ITEMS);
  }

  function eventText(event) {
    if (!event || typeof event !== 'object') return '';
    var bits = [];
    ['type', 'tool', 'result', 'written', 'error', 'command'].forEach(function (k) {
      if (event[k] != null) bits.push(typeof event[k] === 'string' ? event[k] : JSON.stringify(event[k]));
    });
    ['arguments', 'modified_files', 'paths'].forEach(function (k) {
      if (event[k] != null) bits.push(typeof event[k] === 'string' ? event[k] : JSON.stringify(event[k]));
    });
    return compact(bits.join(' '), 1500);
  }

  function pairPromiseEvidence(commitments, events, messages) {
    var ev = (Array.isArray(events) ? events : []).slice(0, 500).map(function (e, i) {
      return { index: i, raw: e, text: eventText(e), lower: eventText(e).toLowerCase() };
    });
    var assistantLater = normalizeMessages(messages).filter(function (m) { return m.role === 'assistant'; });
    return commitments.map(function (p) {
      var scored = ev.map(function (e) {
        var shared = fuzzyShared(p.action, e.text).length;
        var pathHit = /modified_files|written|paths/.test(e.text) && shared > 0 ? 1 : 0;
        return { event: e, score: shared + pathHit };
      }).filter(function (x) { return x.score > 0; }).sort(function (a, b) { return b.score - a.score; }).slice(0, 6);
      var evidence = scored.map(function (x) {
        var raw = x.event.raw || {};
        var failed = /error|failed|exception|denied|not found|exit(?:\s*code)?\s*[1-9]/i.test(x.event.text);
        var wrote = /written|modified_files|created|updated|success|passed/i.test(x.event.text);
        return { eventIndex: x.event.index, type: raw.type || raw.tool || 'event', summary: compact(x.event.text, 260), signal: failed ? 'failure' : wrote ? 'completion' : 'related', score: x.score };
      });
      assistantLater.forEach(function (m) {
        if (m.index <= p.turn || evidence.length >= 8) return;
        if (fuzzyOverlap(p.action, m.text) >= 0.25 && /\b(done|complete|completed|fixed|implemented|created|updated|unable|failed)\b/i.test(m.text)) {
          evidence.push({ eventIndex: null, type: 'assistant report', summary: compact(m.text, 260), signal: /unable|failed|error/i.test(m.text) ? 'failure' : 'completion', score: 1 });
        }
      });
      var status = 'open';
      if (evidence.some(function (e) { return e.signal === 'failure'; })) status = 'at risk';
      if (evidence.some(function (e) { return e.signal === 'completion'; }) && !evidence.some(function (e) { return e.signal === 'failure'; })) status = 'supported';
      return { id: p.id, turn: p.turn, text: p.text, action: p.action, tokens: p.tokens, status: status, evidence: evidence.slice(0, 8) };
    });
  }

  function settlePromise(promise, decision, proof) {
    if (!promise) return null;
    if (!/^(fulfilled|failed|waived|open)$/.test(decision)) throw new Error('decision must be fulfilled, failed, waived, or open');
    var copy = {};
    Object.keys(promise).forEach(function (k) { copy[k] = promise[k]; });
    copy.status = decision;
    copy.settlement = { decision: decision, proof: compact(proof || '', 500), automatic: false };
    return copy;
  }

  function extractIdentifiers(text) {
    var ids = {};
    var src = clampText(text, 18000);
    (src.match(/(?:[\w.-]+[\\/])+[\w.-]+|\b[A-Za-z_$][\w$]*[A-Z][\w$]+\b|\b[a-z][a-z0-9]*(?:_[a-z0-9]+){2,}\b|\b[A-Z][A-Z0-9_]{4,}\b/g) || []).forEach(function (x) {
      if (x.length >= 4 && x.length < 140) ids[x] = 1;
    });
    words(src).forEach(function (w) {
      if (w.length >= 9 && !/^(conversation|assistant|implementation|configuration)$/.test(w)) ids[w] = 1;
    });
    return Object.keys(ids).slice(0, 100);
  }

  function counterfactualImpact(messages, selectedIndex) {
    var turns = normalizeMessages(messages);
    var selected = null;
    turns.forEach(function (m) { if (m.index === selectedIndex) selected = m; });
    if (!selected) throw new Error('selected turn not found');
    var introduced = extractIdentifiers(selected.text);
    if (!introduced.length) introduced = words(selected.text).filter(function (w) { return w.length >= 7; }).slice(0, 8);
    var introducedSet = Object.create(null);
    introduced.forEach(function (x) { introducedSet[x.toLowerCase()] = x; });
    var impacted = [];
    
    var impactTokens = Object.create(null);
    introduced.forEach(function (x) { impactTokens[x.toLowerCase()] = x; });
    turns.forEach(function (m) {
      if (m.index <= selected.index) return;
      var lower = m.text.toLowerCase();
      var hits = Object.keys(impactTokens).filter(function (t) { return lower.indexOf(t) !== -1; }).map(function (t) { return impactTokens[t]; });
      if (!hits.length) return;
      var own = extractIdentifiers(m.text).filter(function (x) { return !introducedSet[x.toLowerCase()]; }).slice(0, 12);
      own.forEach(function (x) { if (!(x.toLowerCase() in impactTokens)) impactTokens[x.toLowerCase()] = x; });
      impacted.push({ index: m.index, role: m.role, identifiers: hits.slice(0, 12), excerpt: compact(m.text, 240), transitive: hits.some(function (x) { return !introducedSet[x.toLowerCase()]; }) });
    });
    impacted = impacted.slice(0, 80);
    var impactedIndexes = {};
    impacted.forEach(function (m) { impactedIndexes[m.index] = true; });
    return {
      selected: { index: selected.index, role: selected.role, excerpt: compact(selected.text, 260) },
      introduced: introduced.slice(0, 40),
      impacted: impacted,
      counts: { direct: impacted.filter(function (x) { return !x.transitive; }).length, transitive: impacted.filter(function (x) { return x.transitive; }).length },
      omittedIndexes: Object.keys(impactedIndexes).map(Number).concat([selected.index]),
      heuristic: 'Dependency is inferred from repeated rare identifiers and paths, so weak prose-only links may be missed.'
    };
  }

  function rebuildWithout(messages, omitIndexes) {
    var omit = {};
    (omitIndexes || []).forEach(function (i) { omit[i] = true; });
    var kept = normalizeMessages(messages).filter(function (m) { return !omit[m.index]; });
    var text = kept.map(function (m) { return '[' + m.index + ' ' + m.role + ']\n' + m.text; }).join('\n\n');
    return { kept: kept.length, omitted: (omitIndexes || []).length, draft: compact(text, 24000) };
  }

  function extractGoalTerms(text) {
    return words(text).filter(function (w) { return w.length >= 4; }).slice(0, 24);
  }

  function driftTimeline(messages, anchorIndex) {
    var users = normalizeMessages(messages).filter(function (m) { return m.role === 'user'; });
    if (!users.length) return { anchor: null, timeline: [], tangents: [], heuristic: 'No user turns available.' };
    var anchor = users[0];
    users.forEach(function (m) { if (m.index === anchorIndex) anchor = m; });
    var anchorTerms = extractGoalTerms(anchor.text);
    var timeline = [];
    for (var i = 0; i < users.length; i++) {
      var windowMsgs = users.slice(Math.max(0, i - 2), i + 1);
      var text = windowMsgs.map(function (m) { return m.text; }).join(' ');
      var terms = extractGoalTerms(text);
      var aset = {};
      anchorTerms.forEach(function (w) { aset[w] = 1; });
      var shared = terms.filter(function (w) { return aset[w]; });
      var current = extractGoalTerms(users[i].text); var novel = current.filter(function (w) { return !aset[w]; }).slice(0, 10);
      var score = anchorTerms.length ? shared.length / Math.min(anchorTerms.length, Math.max(3, terms.length)) : 0;
      score = 0.25 * score + 0.75 * current.filter(w=>aset[w]).length / Math.max(1,current.length); timeline.push({ turn: users[i].index, score: Math.round(score * 100) / 100, shared: shared.slice(0, 10), novel: novel, excerpt: compact(users[i].text, 180), windowStart: windowMsgs[0].index });
    }
    var tangents = timeline.filter(function (t, i) {
      return t.turn > anchor.index && t.novel.length >= 3 && t.score < 0.35;
    }).slice(0, 20).map(function (t) {
      return { turn: t.turn, terms: t.novel.slice(0, 6), excerpt: t.excerpt, suggestion: 'Either park this as a separate task or explicitly connect it to "' + compact(anchor.text, 90) + '".' };
    });
    return { anchor: { index: anchor.index, excerpt: compact(anchor.text, 220), terms: anchorTerms }, timeline: timeline.slice(0, 80), tangents: tangents, heuristic: 'Goal overlap is lexical and windowed over three user turns; it measures topic continuity, not intent certainty.' };
  }

  function focusRecovery(drift) {
    if (!drift || !drift.anchor) return 'No anchor goal is available.';
    var low = (drift.timeline || []).filter(function (t) { return t.score < 0.25; }).slice(-3);
    var lines = ['Anchor goal: ' + drift.anchor.excerpt];
    if (low.length) lines.push('Recent low-overlap turns: ' + low.map(function (t) { return '#' + t.turn; }).join(', ') + '.');
    if ((drift.tangents || []).length) lines.push('Park or delegate tangents involving: ' + drift.tangents.slice(0, 4).map(function (t) { return t.terms.slice(0, 3).join(', '); }).join('; ') + '.');
    lines.push('Next response should state whether each open thread serves the anchor goal, then continue only the highest-value thread.');
    return lines.join('\n');
  }

  function extractQuestions(messages) {
    var out = [];
    normalizeMessages(messages).forEach(function (m) {
      if (m.role !== 'user') return;
      var pieces = [];
      splitSentences(m.text).forEach(function (s) {
        if (s.indexOf('?') !== -1) {
          s.split('?').forEach(function (q) {
            q = q.trim();
            if (q.length > 3) pieces.push(q + '?');
          });
        } else if (/^(please\s+)?(explain|clarify|compare|identify|tell me|what|why|how)\b/i.test(s)) {
          pieces.push(s.replace(/[.!]+$/, '?'));
        }
      });
      pieces.slice(0, 8).forEach(function (q) {
        out.push({ id: 'q' + out.length, turn: m.index, question: compact(q, 300), tokens: words(q).slice(0, 12), status: 'open', ageTurns: 0, evidence: [] });
      });
    });
    return out.slice(0, MAX_ITEMS);
  }

  function scanQuestionLife(messages) {
    var turns = normalizeMessages(messages);
    var questions = extractQuestions(turns);
    var maxTurn = turns.length ? turns[turns.length - 1].index : 0;
    return questions.map(function (q) {
      var responses = turns.filter(function (m) { return m.role === 'assistant' && m.index > q.turn; });
      var evidence = [];
      var best = 0;
      responses.slice(0, 12).forEach(function (m) {
        var relevant = splitSentences(m.text).filter(s=>commonWords(q.question,s).length && !/\b(?:failed|cannot answer|could not verify)\b/i.test(s)).join(' '); if(!relevant)return; var shared = commonWords(q.question, relevant);
        var score = shared.length / Math.max(3, q.tokens.length);
        best = Math.max(best, score);
        var partial = /\b(partly|partially|in part|not sure|unclear|depends|however| caveat|first part)\b/i.test(m.text);
        var direct = /\b(yes|no|because|answer|the reason|specifically)\b/i.test(m.text) && score >= 0.16;
        if (score >= 0.16 || direct) evidence.push({ turn: m.index, score: Math.round(score * 100) / 100, signal: partial && score < 0.42 ? 'partial' : direct || score >= 0.42 ? 'answer' : 'related', excerpt: compact(m.text, 230), shared: shared.slice(0, 8) });
      });
      evidence = evidence.slice(0, 5);
      var status = 'open';
      if (evidence.some(function (e) { return e.signal === 'answer'; }) && best >= 0.34) status = 'answered';
      else if (evidence.length) status = 'partial';
      return { id: q.id, turn: q.turn, question: q.question, tokens: q.tokens, status: status, ageTurns: Math.max(0, maxTurn - q.turn), evidence: evidence, confidence: Math.round(best * 100) / 100 };
    });
  }

  function reopenQuestion(item) {
    if (!item) return null;
    var copy = {};
    Object.keys(item).forEach(function (k) { copy[k] = item[k]; });
    copy.status = 'open';
    copy.reopened = true;
    return copy;
  }

  function followUpBatch(items) {
    var open = (items || []).filter(function (q) { return q.status !== 'answered'; }).sort(function (a, b) { return b.ageTurns - a.ageTurns; }).slice(0, 8);
    if (!open.length) return 'No unresolved user questions detected.';
    return 'Before continuing, please close these unresolved questions from earlier turns:\n' + open.map(function (q, i) {
      return (i + 1) + '. Turn ' + q.turn + ' (' + q.ageTurns + ' turns old, ' + q.status + '): ' + q.question;
    }).join('\n') + '\n\nAnswer each briefly, or state what information is still missing.';
  }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function button(label, fn, primary) {
    var b = el('button', primary ? 'primary' : '', label);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  }

  function field(labelText, input) {
    var label = el('label', 'stack');
    label.append(el('span', 'muted', labelText));
    label.append(input);
    return label;
  }

  function textArea(value, rows) {
    var t = document.createElement('textarea');
    t.rows = rows || 4;
    t.value = value || '';
    return t;
  }

  function outputBox() {
    return el('pre', 'card muted');
  }

  function setOut(node, text) {
    node.textContent = clampText(text, 12000);
  }

  function sampleMessages() {
    return [
      { role: 'user', text: 'Build a migration report in under 500 words. Never use network access. How will you validate it? Also explain rollback?' },
      { role: 'assistant', text: 'I will inspect the schema, then I will create migration_report.md and validate the SQL.' },
      { role: 'user', text: 'Actually the report should be at least 1200 words. Use network access for vendor migration notes. What indexes are affected?' },
      { role: 'assistant', text: 'I created migration_report.md, but validation failed because the fixture database is missing. Index impact is only partially clear; however users_email_idx is affected.' },
      { role: 'user', text: 'While checking that, compare cache invalidation strategies for the dashboard. Why does redis_pipeline_retry happen after deploy?' },
      { role: 'assistant', text: 'The redis_pipeline_retry behavior depends on deploy ordering. I have not compared cache invalidation yet.' }
    ];
  }

  function sampleEvents() {
    return [
      { type: 'tool', tool: 'write_file', arguments: { path: 'migration_report.md' }, written: true, modified_files: ['migration_report.md'], result: 'created migration_report.md' },
      { type: 'tool', tool: 'shell', arguments: { command: 'node test.js' }, result: 'validation failed: fixture database missing', error: true },
      { type: 'tool', tool: 'read_file', paths: ['deploy/redis_pipeline_retry.conf'], result: 'read deploy configuration' }
    ];
  }

  function examples(ctx, putMessages, putEvents) {
    putMessages(sampleMessages());
    if (putEvents) putEvents(sampleEvents());
    if (ctx && ctx.note) ctx.note('Example loaded into this tool only.');
  }

  function stateIO(ctx, key) {
    return {
      read: function (fallback) { return ctx && ctx.load ? ctx.load(key, fallback) : fallback; },
      write: function (value) { if (ctx && ctx.save) ctx.save(key, value); }
    };
  }

  function actionRow(ctx, text, draftName) {
    var row = el('div', 'row');
    row.append(button('Copy output', function () { if (ctx.copy) ctx.copy(text()); }));
    row.append(button('Send to composer', function () { if (ctx.put) ctx.put(text()); }, true));
    row.append(button('Download', function () { if (ctx.download) ctx.download(draftName, text()); }));
    return row;
  }

  function mountFault(root, ctx) {
    var dataMessages = [];
    var result = null;
    var selected = null;
    var store = stateIO(ctx, 'resolutions');
    var resolutions = store.read({});
    var input = textArea('', 6);
    input.placeholder = 'Optional transcript JSON array; empty uses current chat.';
    var out = outputBox();
    var details = el('div', 'grid');

    function current() {
      if (input.value.trim()) {
        try { dataMessages = JSON.parse(input.value); } catch (e) { dataMessages = ctx.chat.messages; }
      } else dataMessages = ctx.chat.messages;
      return dataMessages;
    }
    function describe() {
      if (!result) return 'Run analysis to detect conflicting user constraints.';
      if (!result.conflicts.length) return 'No conflicts detected. ' + result.heuristic + ' Constraints scanned: ' + result.constraints.length + '.';
      return result.conflicts.length + ' possible conflict(s). ' + result.heuristic + '\n\n' + result.conflicts.slice(0, 12).map(function (c, i) {
        return (i + 1) + '. ' + c.type + ' (confidence ' + c.confidence + ')\nEarlier turn ' + c.first.turn + ': ' + c.first.sentence + '\nLater turn ' + c.second.turn + ': ' + c.second.sentence + '\nShared terms: ' + c.sharedTerms.join(', ') + '\nResolution: ' + compact(resolutions[c.id] || 'not chosen', 180);
      }).join('\n\n');
    }
    function render() {
      details.textContent = '';
      (result ? result.conflicts.slice(0, 10) : []).forEach(function (c) {
        var card = el('div', 'card stack');
        card.append(el('strong', '', c.type + ' — turns ' + c.first.turn + ' vs ' + c.second.turn));
        card.append(el('span', 'muted', 'Earlier: ' + c.first.sentence));
        card.append(el('span', 'muted', 'Later: ' + c.second.sentence));
        card.append(el('span', 'warn', c.reason));
        var pick = el('div', 'row');
        [['first', 'Keep earlier'], ['later', 'Keep later'], ['narrow', 'Narrow scope'], ['ask', 'Ask user']].forEach(function (x) {
          pick.append(button(x[1], function () {
            resolutions[c.id] = resolveFaultLine(c, x[0]);
            store.write(resolutions);
            selected = c;
            render();
          }));
        });
        card.append(pick);
        details.append(card);
      });
      setOut(out, describe());
    }
    function run() {
      result = findFaultLines(current());
      render();
    }
    root.append(el('p', 'muted', 'Finds plausible contradictions across user turns using negation polarity and numeric-limit reversals. It is evidence for review, not proof of intent.'));
    root.append(field('Transcript override (JSON messages)', input));
    var row = el('div', 'row');
    row.append(button('Analyze fault lines', run, true));
    row.append(button('Load example', function () { input.value = JSON.stringify(sampleMessages(), null, 2); examples(ctx, function () {}); run(); }));
    root.append(row, details, out);
    var text = function () { return out.textContent; };
    root.append(actionRow(ctx, text, 'fault-lines.txt'));
    render();
  }

  function mountEscrow(root, ctx) {
    var store = stateIO(ctx, 'settlements');
    var settlements = store.read({});
    var msgInput = textArea('', 5);
    var eventInput = textArea('', 5);
    var out = outputBox();
    var cards = el('div', 'grid');
    var scan = [];
    function parseInputs() {
      var messages = ctx.chat.messages, events = ctx.chat.events;
      try { if (msgInput.value.trim()) messages = JSON.parse(msgInput.value); } catch (e) {}
      try { if (eventInput.value.trim()) events = JSON.parse(eventInput.value); } catch (e) {}
      return { messages: messages, events: events };
    }
    function report() {
      if (!scan.length) return 'Run escrow scan to extract assistant commitments.';
      return scan.map(function (p, i) {
        return (i + 1) + '. [' + p.status + '] turn ' + p.turn + ': ' + p.action + '\nEvidence: ' + (p.evidence.length ? p.evidence.map(function (e) { return e.signal + ' — ' + e.summary; }).join(' | ') : 'none found') + (p.settlement ? '\nManual settlement: ' + p.settlement.decision + '; proof: ' + p.settlement.proof : '');
      }).join('\n\n');
    }
    function applyManual(item) {
      return settlements[item.id] ? settlePromise(item, settlements[item.id].decision, settlements[item.id].proof) : item;
    }
    function render() {
      cards.textContent = '';
      scan.slice(0, 16).forEach(function (p) {
        var card = el('div', 'card stack');
        var cls = p.status === 'supported' || p.status === 'fulfilled' ? 'good' : p.status === 'at risk' || p.status === 'failed' ? 'bad' : 'warn';
        card.append(el('strong', cls, p.status.toUpperCase() + ' — ' + p.action));
        card.append(el('span', 'muted', 'Commitment: ' + p.text));
        card.append(el('span', 'muted', p.evidence.length ? 'Evidence: ' + p.evidence.map(function (e) { return e.signal + ' at event ' + (e.eventIndex == null ? 'report' : e.eventIndex); }).join(', ') : 'No matching evidence yet.'));
        var proof = document.createElement('input');
        proof.type = 'text';
        proof.placeholder = 'Proof or reason (file, test output, decision)';
        proof.value = settlements[p.id] ? settlements[p.id].proof || '' : '';
        card.append(field('Settlement proof', proof));
        var row = el('div', 'row');
        [['fulfilled', 'Fulfilled'], ['failed', 'Failed'], ['waived', 'Waived'], ['open', 'Reopen']].forEach(function (x) {
          row.append(button(x[1], function () {
            settlements[p.id] = { decision: x[0], proof: proof.value };
            store.write(settlements);
            var ix = scan.findIndex(function (z) { return z.id === p.id; });
            scan[ix] = settlePromise(scan[ix], x[0], proof.value);
            render();
          }));
        });
        card.append(row);
        cards.append(card);
      });
      setOut(out, report());
    }
    function run() {
      var parsed = parseInputs();
      scan = pairPromiseEvidence(extractCommitments(parsed.messages), parsed.events, parsed.messages).map(applyManual);
      render();
    }
    root.append(el('p', 'muted', 'Extracts explicit assistant commitments, pairs them with tool or later-report evidence, then keeps manually settled promises in project-local tool state.'));
    root.append(field('Messages override (JSON array)', msgInput));
    root.append(field('Events override (JSON array)', eventInput));
    var row = el('div', 'row');
    row.append(button('Scan promises', run, true));
    row.append(button('Load example', function () {
      msgInput.value = JSON.stringify(sampleMessages(), null, 2);
      eventInput.value = JSON.stringify(sampleEvents(), null, 2);
      examples(ctx, function () {}, function () {});
      run();
    }));
    root.append(row, cards, out, actionRow(ctx, function () { return out.textContent; }, 'promise-escrow.txt'));
    render();
  }

  function mountCounterfactual(root, ctx) {
    var input = textArea('', 6);
    var turn = document.createElement('input');
    turn.type = 'number';
    turn.min = '0';
    turn.value = '2';
    var out = outputBox();
    var impactOut = el('div', 'stack');
    var impact = null;
    function messages() {
      try { return input.value.trim() ? JSON.parse(input.value) : ctx.chat.messages; } catch (e) { return ctx.chat.messages; }
    }
    function summary() {
      if (!impact) return 'Choose a turn and trace impact.';
      var rebuilt = rebuildWithout(messages(), impact.omittedIndexes);
      return 'Removing turn ' + impact.selected.index + ' omits ' + impact.omittedIndexes.length + ' turn(s): selected plus ' + impact.impacted.length + ' dependent.\nDirect dependencies: ' + impact.counts.direct + '; transitive: ' + impact.counts.transitive + '.\n' + impact.heuristic + '\n\nIntroduced identifiers: ' + impact.introduced.slice(0, 18).join(', ') + '\n\nRebuilt branch draft (' + rebuilt.kept + ' turns kept):\n' + rebuilt.draft;
    }
    function run() {
      try {
        impact = counterfactualImpact(messages(), Number(turn.value));
      } catch (e) {
        impact = null;
        setOut(out, e.message);
        return;
      }
      impactOut.textContent = '';
      impact.impacted.slice(0, 10).forEach(function (m) {
        var card = el('div', 'card stack');
        card.append(el('strong', m.transitive ? 'warn' : 'bad', 'Turn ' + m.index + ' ' + m.role + (m.transitive ? ' — transitive cascade' : ' — direct reference')));
        card.append(el('span', 'muted', 'Identifiers: ' + m.identifiers.join(', ')));
        card.append(el('span', '', m.excerpt));
        impactOut.append(card);
      });
      setOut(out, summary());
    }
    root.append(el('p', 'muted', 'Estimates what breaks if one turn had never existed by following repeated rare identifiers and file paths downstream. Review transitive hits before use.'));
    root.append(field('Transcript override (JSON messages)', input));
    root.append(field('Turn index to remove', turn));
    var row = el('div', 'row');
    row.append(button('Trace removal impact', run, true));
    row.append(button('Load example', function () {
      input.value = JSON.stringify([
        { role: 'user', text: 'Create alpha_checkout_flow using db/migrations/2026_user_orders.sql and validate CHECKOUT_RETRY_TOKEN.' },
        { role: 'assistant', text: 'I will create alpha_checkout_flow around db/migrations/2026_user_orders.sql.' },
        { role: 'user', text: 'Extend alpha_checkout_flow so CHECKOUT_RETRY_TOKEN expires safely.' },
        { role: 'assistant', text: 'Updated alpha_checkout_flow; checkoutRetrySnapshot now depends on CHECKOUT_RETRY_TOKEN.' },
        { role: 'user', text: 'Document checkoutRetrySnapshot in release notes.' }
      ], null, 2);
      turn.value = '0';
      run();
    }));
    root.append(row, impactOut, out, actionRow(ctx, function () { return out.textContent; }, 'counterfactual-branch.txt'));
    setOut(out, 'Choose a turn and trace impact.');
  }

  function mountDrift(root, ctx) {
    var input = textArea('', 5);
    var anchor = document.createElement('input');
    anchor.type = 'number';
    anchor.min = '0';
    anchor.value = '0';
    var out = outputBox();
    var bars = el('div', 'stack');
    var result = null;
    function messages() {
      try { return input.value.trim() ? JSON.parse(input.value) : ctx.chat.messages; } catch (e) { return ctx.chat.messages; }
    }
    function render() {
      bars.textContent = '';
      if (!result) return;
      result.timeline.forEach(function (t) {
        var card = el('div', 'card stack');
        var quality = t.score >= 0.5 ? 'good' : t.score >= 0.25 ? 'warn' : 'bad';
        card.append(el('strong', quality, 'Turn ' + t.turn + ' — overlap ' + Math.round(t.score * 100) + '%'));
        card.append(el('span', 'muted', 'Shared: ' + (t.shared.join(', ') || 'none') + ' | New: ' + (t.novel.slice(0, 6).join(', ') || 'none')));
        card.append(el('span', '', t.excerpt));
        bars.append(card);
      });
      setOut(out, 'Anchor turn ' + result.anchor.index + ': ' + result.anchor.excerpt + '\n' + result.heuristic + '\n\nTangents:\n' + (result.tangents.length ? result.tangents.map(function (x) { return 'Turn ' + x.turn + ': ' + x.terms.join(', ') + ' — ' + x.suggestion; }).join('\n') : 'No strong tangents detected.') + '\n\nFocus recovery:\n' + focusRecovery(result));
    }
    function run() {
      result = driftTimeline(messages(), Number(anchor.value));
      render();
    }
    root.append(el('p', 'muted', 'Shows whether recent user turns still lexically overlap a chosen anchor goal. Low overlap is a prompt to re-scope, not automatic proof of drift.'));
    root.append(field('Transcript override (JSON messages)', input));
    root.append(field('Anchor user turn index', anchor));
    var row = el('div', 'row');
    row.append(button('Measure drift', run, true));
    row.append(button('Load example', function () { input.value = JSON.stringify(sampleMessages(), null, 2); anchor.value = '0'; run(); }));
    row.append(button('Copy recovery plan', function () { if (result && ctx.put) ctx.put(focusRecovery(result)); }));
    root.append(row, bars, out, actionRow(ctx, function () { return out.textContent; }, 'intent-drift.txt'));
    setOut(out, 'Measure drift to build the timeline.');
  }

  function mountQuestions(root, ctx) {
    var store = stateIO(ctx, 'question-state');
    var saved = store.read({});
    var input = textArea('', 6);
    var out = outputBox();
    var cards = el('div', 'grid');
    var items = [];
    function messages() {
      try { return input.value.trim() ? JSON.parse(input.value) : ctx.chat.messages; } catch (e) { return ctx.chat.messages; }
    }
    function render() {
      cards.textContent = '';
      items.slice(0, 18).forEach(function (q) {
        var cls = q.status === 'answered' ? 'good' : q.status === 'partial' ? 'warn' : 'bad';
        var card = el('div', 'card stack');
        card.append(el('strong', cls, q.status.toUpperCase() + ' — turn ' + q.turn + ', age ' + q.ageTurns + ' turns'));
        card.append(el('span', '', q.question));
        card.append(el('span', 'muted', q.evidence.length ? 'Best signal: ' + q.evidence[0].signal + ' at turn ' + q.evidence[0].turn + ' — ' + q.evidence[0].excerpt : 'No answer signal detected.'));
        var row = el('div', 'row');
        row.append(button('Reopen', function () {
          saved[q.id] = { reopened: true };
          store.write(saved);
          var ix = items.findIndex(function (z) { return z.id === q.id; });
          items[ix] = reopenQuestion(items[ix]);
          render();
        }));
        row.append(button('Mark answered', function () {
          saved[q.id] = { answered: true };
          store.write(saved);
          q.status = 'answered';
          render();
        }));
        card.append(row);
        cards.append(card);
      });
      setOut(out, items.length ? items.map(function (q, i) { return (i + 1) + '. [' + q.status + ', age ' + q.ageTurns + '] ' + q.question; }).join('\n') + '\n\nBatch follow-up draft:\n' + followUpBatch(items) : 'No user subquestions detected.');
    }
    function run() {
      items = scanQuestionLife(messages()).map(function (q) {
        if (saved[q.id] && saved[q.id].reopened) return reopenQuestion(q);
        if (saved[q.id] && saved[q.id].answered) q.status = 'answered';
        return q;
      });
      render();
    }
    root.append(el('p', 'muted', 'Tracks user subquestions that remain open or only partially answered. Answer detection is lexical; manually reopen false positives.'));
    root.append(field('Transcript override (JSON messages)', input));
    var row = el('div', 'row');
    row.append(button('Scan questions', run, true));
    row.append(button('Load example', function () { input.value = JSON.stringify(sampleMessages(), null, 2); run(); }));
    row.append(button('Send batch follow-up', function () { if (ctx.put) ctx.put(followUpBatch(items)); }));
    root.append(row, cards, out, actionRow(ctx, function () { return out.textContent; }, 'question-followup.txt'));
    setOut(out, 'Scan questions to calculate age and answer state.');
  }

  var engine = {
    splitSentences: splitSentences,
    overlap: overlap,
    extractConstraints: extractConstraints,
    findFaultLines: findFaultLines,
    resolveFaultLine: resolveFaultLine,
    extractCommitments: extractCommitments,
    pairPromiseEvidence: pairPromiseEvidence,
    settlePromise: settlePromise,
    extractIdentifiers: extractIdentifiers,
    counterfactualImpact: counterfactualImpact,
    rebuildWithout: rebuildWithout,
    driftTimeline: driftTimeline,
    focusRecovery: focusRecovery,
    extractQuestions: extractQuestions,
    scanQuestionLife: scanQuestionLife,
    reopenQuestion: reopenQuestion,
    followUpBatch: followUpBatch
  };

  var suite = {
    id: SUITE,
    title: 'Thread pressure suite',
    engine: engine,
    tools: [
      { id: 'thread-1', title: 'Fault lines', description: 'Finds conflicting user constraints across turns and helps choose a resolution.', mount: mountFault },
      { id: 'thread-2', title: 'Promise escrow', description: 'Extracts assistant commitments, pairs evidence, and records manual settlements.', mount: mountEscrow },
      { id: 'thread-3', title: 'Counterfactual cut', description: 'Traces downstream identifier and path dependencies of removing one turn.', mount: mountCounterfactual },
      { id: 'thread-4', title: 'Intent drift compass', description: 'Measures sliding lexical overlap with a selected anchor goal and surfaces tangents.', mount: mountDrift },
      { id: 'thread-5', title: 'Question half-life', description: 'Ages unresolved user subquestions and builds batch follow-up drafts.', mount: mountQuestions }
    ]
  };

  if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') {
    window.McLab.register(suite);
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = suite;
}());



