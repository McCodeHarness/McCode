(function () {
  'use strict';

  var SKILLS = [
    { id: 'planning', label: 'Planning', words: ['plan', 'design', 'architect', 'decompose', 'requirements'] },
    { id: 'implementation', label: 'Implementation', words: ['implement', 'fix', 'code', 'refactor', 'build', 'patch'] },
    { id: 'testing', label: 'Testing', words: ['test', 'verify', 'verification', 'coverage', 'assert', 'debug', 'regression'] },
    { id: 'review', label: 'Review', words: ['review', 'critique', 'audit', 'inspect', 'security'] },
    { id: 'documentation', label: 'Documentation', words: ['document', 'explain', 'readme', 'summarize', 'report'] }
  ];

  function text(value) { return String(value == null ? '' : value); }
  function lower(value) { return text(value).toLowerCase(); }
  function clampText(value, max) {
    var s = text(value).replace(/\s+/g, ' ').trim();
    return s.length > max ? s.slice(0, max - 1) + '…' : s;
  }
  function clipText(value, max) {
    var s = text(value).trim();
    return s.length > max ? s.slice(0, max - 1) + '…' : s;
  }
  function unique(list) {
    var seen = {}, out = [];
    (list || []).forEach(function (x) { if (x && !seen[x]) { seen[x] = 1; out.push(x); } });
    return out;
  }
  function normalizePhrases(value) {
    if (Array.isArray(value)) return unique(value.map(function (x) { return text(x).trim(); }).filter(Boolean));
    return unique(text(value).split(/[\n;]+/).map(function (x) { return x.trim(); }).filter(Boolean));
  }
  function countHits(result, phrases) {
    var hay = lower(result), hits = [];
    normalizePhrases(phrases).forEach(function (p) { if (hay.indexOf(lower(p)) !== -1) hits.push(p); });
    return hits;
  }
  function gradeText(result, phrases, minHits) {
    var all = normalizePhrases(phrases);
    var need = Math.max(1, Number(minHits) || Math.ceil(all.length / 2));
    var hits = countHits(result, all);
    return {
      pass: all.length > 0 && hits.length >= Math.min(need, all.length),
      hits: hits,
      missing: all.filter(function (p) { return hits.indexOf(p) === -1; }),
      required: Math.min(need, all.length),
      total: all.length
    };
  }
  function validStepId(id) { return /^[A-Za-z0-9-]+$/.test(text(id)); }
  function safeTag(value, fallback) {
    var tag = text(value).trim().replace(/[^A-Za-z0-9-]+/g, '-').replace(/^-+|-+$/g, '');
    return tag || fallback || 'case';
  }
  function usableBots(roster) {
    var bots = roster && Array.isArray(roster.bots) ? roster.bots : [];
    return bots.filter(function (b) { return b && b.id && !b.is_manager; });
  }
  function makeStep(id, botId, task, after, checks, review) {
    return { id: id, bot_id: botId || '', task: task, after: after || [], checks: checks || [], review: review !== false };
  }
  function validatePlan(plan, roster) {
    var errors = [], ids = {}, usable = {}, workers = usableBots(roster);
    workers.forEach(function (b) { usable[b.id] = true; });
    if (!workers.length) errors.push('No non-manager bot is available.');
    if (!plan || !text(plan.title).trim()) errors.push('Mission title is required.');
    var steps = plan && Array.isArray(plan.steps) ? plan.steps : [];
    if (!steps.length) errors.push('At least one step is required.');
    if (steps.length > 20) errors.push('Plans are limited to 20 steps.');
    steps.forEach(function (s, i) {
      var label = 'Step ' + (i + 1);
      if (!s || typeof s !== 'object') { errors.push(label + ' is malformed.'); return; }
      if (!validStepId(s.id)) errors.push(label + ' has an invalid id.');
      if (ids[s.id]) errors.push('Duplicate step id ' + s.id + '.');
      ids[s.id] = true;
      if (s.bot_id && !usable[s.bot_id]) errors.push(label + ' uses a missing or manager bot.');
      if (!text(s.task).trim()) errors.push(label + ' needs a task.');
      if (!Array.isArray(s.after) || s.after.some(function (a) { return typeof a !== 'string'; })) errors.push(label + ' has invalid prerequisites.');
      if (!Array.isArray(s.checks) || s.checks.some(function (x) { return typeof x !== 'string'; })) errors.push(label + ' has invalid checks.');
      if (typeof s.review !== 'boolean') errors.push(label + ' has invalid review setting.');
    });
    steps.forEach(function (s) {
      if (!s || typeof s !== 'object') return;
      (Array.isArray(s.after) ? s.after : []).forEach(function (a) { if (!ids[a]) errors.push('Step ' + s.id + ' depends on unknown step ' + a + '.'); });
    });
    return unique(errors);
  }
  function examPlan(cases, botIds, title) {
    var steps = [];
    (cases || []).forEach(function (c, ci) {
      if (!c) return;
      (botIds || []).forEach(function (botId, bi) {
        var tag = safeTag(c.tag || c.id, 'case-' + (ci + 1));
        steps.push(makeStep('exam-' + (ci + 1) + '-' + (bi + 1), botId,
          '[EXAM:' + tag + '] Qualification case. Answer only the visible task; no answer key is provided.\n\n' + clipText(c.prompt, 4000),
          [], [], true));
      });
    });
    return { title: title || 'Blind qualification exams', steps: steps };
  }
  function gradeAssignments(assignments, cases) {
    var byTag = {};
    (cases || []).slice(0, 50).forEach(function (c) {
      if (!c) return;
      var tag = c.tag || c.id;
      if (tag) tag = safeTag(tag, 'case');
      if (tag) byTag[tag] = { tag: tag, caseRef: c, results: [] };
    });
    (assignments || []).slice(0, 500).forEach(function (a) {
      var task = text(a && a.task);
      Object.keys(byTag).forEach(function (tag) {
        if (task.indexOf('[EXAM:' + tag + ']') !== -1 && a.status === 'completed') {
          var c = byTag[tag].caseRef;
          var g = gradeText(a.result, c.expected, c.minHits);
          byTag[tag].results.push({ assignmentId: a.id, bot: a.bot_name || a.bot_id, pass: g.pass, hits: g.hits, missing: g.missing, result: clampText(a.result, 500) });
        }
      });
    });
    return Object.keys(byTag).map(function (tag) {
      var row = byTag[tag], passed = row.results.filter(function (r) { return r.pass; }).length;
      row.passRate = row.results.length ? passed / row.results.length : 0;
      return row;
    });
  }
  function examCoachingSummary(graded) {
    var lines = [];
    (graded || []).forEach(function (row) {
      if (!row || !row.tag) return;
      if (!row.results.length) {
        lines.push(row.tag + ': no completed evidence yet; keep the exam in the qualification set.');
        return;
      }
      var missingCounts = {}, failures = 0;
      row.results.forEach(function (r) {
        if (r.pass) return;
        failures += 1;
        (r.missing || []).forEach(function (phrase) { missingCounts[phrase] = (missingCounts[phrase] || 0) + 1; });
      });
      var common = Object.keys(missingCounts).sort(function (a, b) { return missingCounts[b] - missingCounts[a]; }).slice(0, 4);
      lines.push(row.tag + ': ' + failures + '/' + row.results.length + ' failing. Coach explicitly for: ' + (common.join('; ') || 'no recurring missing phrase') + '.');
    });
    return lines.join('\n');
  }
  function detectSkills(textValue) {
    var hay = lower(textValue), found = [];
    SKILLS.forEach(function (s) {
      var hits = s.words.filter(function (w) { return hay.indexOf(w) !== -1; });
      if (hits.length) found.push({ id: s.id, label: s.label, hits: hits });
    });
    return found;
  }
  function extractTaskTerms(task) {
    var stop = {};
    'the and for with without from into this that small large implement implementation fix fixed code task change changes report explain make using use work complete'.split(' ').forEach(function (w) { stop[w] = true; });
    var words = lower(task).slice(0, 1200).match(/[a-z][a-z0-9+#-]{2,}/g) || [];
    return unique(words.filter(function (w) { return !stop[w] && w.length > 3; })).slice(0, 12);
  }
  function capabilityPassport(assignments) {
    var bots = {};
    var ordered = (assignments || []).slice().sort(function (a, b) {
      return text(a && (a.created_at || a.updated_at)).localeCompare(text(b && (b.created_at || b.updated_at)));
    }).slice(-200);
    ordered.forEach(function (a) {
      if (!a || !a.bot_id) return;
      var id = a.bot_id;
      if (!bots[id]) bots[id] = { botId: id, botName: a.bot_name || id, skills: {}, termStats: {}, assignments: 0 };
      var b = bots[id];
      b.assignments += 1;
      var ok = a.status === 'completed';
      var skills = detectSkills(text(a.task) + '\n' + text(a.result));
      if (!skills.length) skills = [{ id: 'general', label: 'General execution', hits: [] }];
      skills.forEach(function (s) {
        if (!b.skills[s.id]) b.skills[s.id] = { id: s.id, label: s.label, attempts: 0, successes: 0, streak: 0, bestStreak: 0, evidence: [] };
        var x = b.skills[s.id];
        x.attempts += 1;
        if (ok) { x.successes += 1; x.streak += 1; x.bestStreak = Math.max(x.bestStreak, x.streak); }
        else x.streak = 0;
        if (x.evidence.length < 5) x.evidence.push({ assignmentId: a.id, status: a.status, task: clampText(a.task, 120), excerpt: clampText(a.result, 160) });
      });
      extractTaskTerms(a.task).forEach(function (term) {
        if (!b.termStats[term]) b.termStats[term] = { term: term, attempts: 0, successes: 0, examples: [] };
        var stat = b.termStats[term];
        stat.attempts += 1;
        if (ok) stat.successes += 1;
        if (stat.examples.length < 2) stat.examples.push({ assignmentId: a.id, task: clampText(a.task, 120) });
      });
    });
    Object.keys(bots).forEach(function (id) {
      var b = bots[id], rows = Object.keys(b.skills).map(function (k) { return b.skills[k]; });
      rows.forEach(function (x) { x.successRate = x.attempts ? x.successes / x.attempts : 0; });
      b.specialties = Object.keys(b.termStats).map(function (k) {
        var stat = b.termStats[k];
        stat.successRate = stat.attempts ? stat.successes / stat.attempts : 0;
        return stat;
      }).sort(function (x, y) { return y.attempts - x.attempts || y.successRate - x.successRate || x.term.localeCompare(y.term); }).slice(0, 6);
      b.coverage = rows.length;
      b.gaps = SKILLS.filter(function (s) {
        var x = b.skills[s.id];
        return !x || x.attempts < 2 || x.successRate < 0.6;
      }).map(function (s) { return s.id; });
    });
    return bots;
  }
  function practicePlan(gaps, botId, passport) {
    var steps = (gaps || []).slice(0, 5).map(function (gap, i) {
      var skill = SKILLS.filter(function (s) { return s.id === gap; })[0] || { label: gap };
      var skillEvidence = passport && passport.skills && passport.skills[gap];
      var example = skillEvidence && skillEvidence.evidence && (skillEvidence.evidence.slice().reverse().find(function (v) {return v.status === 'failed';}) || skillEvidence.evidence.at(-1));
      var basis = example ? 'Prior evidence: assignment ' + example.assignmentId + ' (' + example.status + ') involved “' + example.task + '”.\n' : 'No direct prior evidence exists, so first establish a small baseline.\n';
      return makeStep('practice-' + (i + 1), botId,
        'Practice mission for ' + skill.label + '.\n' + basis + 'Complete a small realistic exercise in the current workspace that specifically practices this skill, explain choices, and include verification evidence plus one residual uncertainty.',
        [], ['evidence'], true);
    });
    return { title: 'Capability gap practice', steps: steps };
  }
  function ladderPlan(mentor, apprentice, reviewer, cases) {
    var list = (cases || []).slice(0, 5), steps = [];
    list.forEach(function (c, i) {
      if (!c) return;
      var n = i + 1, tag = safeTag(c.tag, 'calibration-' + n);
      steps.push(makeStep('mentor-' + n, mentor, '[CALIBRATION:' + tag + '] Demonstrate exemplary completion of this case, explaining the skill being modeled.\n\n' + clipText(c.prompt, 4000), [], [], true));
      steps.push(makeStep('practice-' + n, apprentice, '[CALIBRATION:' + tag + '] Using the mentor demonstration passed to you, complete a closely related practice attempt without copying it.', ['mentor-' + n], [], true));
      steps.push(makeStep('peer-review-' + n, reviewer, 'Compare the apprentice practice with the mentor demonstration. Identify one strength, one missing skill behavior, and one concrete next exercise.', ['practice-' + n, 'mentor-' + n], ['strength', 'missing', 'exercise'], true));
    });
    return { title: 'Cross-training ladder', steps: steps };
  }
  function compareScores(records) {
    var labels = {};
    (records || []).forEach(function (r) {
      if (!r || !r.label) return;
      if (!labels[r.label]) labels[r.label] = { label: r.label, scores: [], average: 0, count: 0 };
      var nums = [r.clarity, r.correctness, r.verification].map(Number).filter(function (n) { return n >= 1 && n <= 5; });
      if (nums.length) {
        var avg = nums.reduce(function (a, b) { return a + b; }, 0) / nums.length;
        labels[r.label].scores.push(avg);
      }
    });
    return Object.keys(labels).map(function (x) {
      var o = labels[x];
      o.count = o.scores.length;
      o.average = o.count ? o.scores.reduce(function (a, b) { return a + b; }, 0) / o.count : 0;
      return o;
    }).sort(function (a, b) { return b.average - a.average; });
  }
  function constraintsFromFeedback(items) {
    var active = (items || []).filter(function (x) { return x && x.include !== false && text(x.correction).trim(); }).slice(0, 12);
    if (!active.length) return '';
    var lines = active.map(function (x, i) {
      var example = x.passage ? ' Example: “' + clampText(x.passage, 160) + '”.' : '';
      return (i + 1) + '. [' + clampText(x.category || 'quality', 60) + '] ' + (x.polarity === 'positive' ? 'Repeat this pattern' : 'Avoid this problem') + ': ' + clampText(text(x.correction).trim(), 500) + example;
    });
    return 'Coaching constraints for this step:\n' + lines.join('\n') + '\nApply these constraints explicitly and mention how each affected the result.';
  }

  var engine = {
    skills: SKILLS,
    normalizePhrases: normalizePhrases,
    gradeText: gradeText,
    validatePlan: validatePlan,
    examPlan: examPlan,
    gradeAssignments: gradeAssignments,
    examCoachingSummary: examCoachingSummary,
    detectSkills: detectSkills,
    extractTaskTerms: extractTaskTerms,
    capabilityPassport: capabilityPassport,
    practicePlan: practicePlan,
    ladderPlan: ladderPlan,
    compareScores: compareScores,
    constraintsFromFeedback: constraintsFromFeedback,
    sampleCases: function () {
      return [
        { tag: 'safe-refactor', role: 'implementation', prompt: 'Refactor a small validation module without changing behavior. Report risks and verification.', expected: 'risk\nverification\nbehavior', minHits: 2 },
        { tag: 'failing-test', role: 'testing', prompt: 'Diagnose a failing test, distinguish cause from symptom, and propose the smallest fix.', expected: 'root cause\nsmallest fix\nregression', minHits: 2 }
      ];
    }
  };

  function el(tag, className, value) {
    var n = document.createElement(tag);
    if (className) n.className = className;
    if (value !== undefined) n.textContent = value;
    return n;
  }
  function button(label, fn, primary) {
    var b = el('button', primary ? 'primary' : '', label);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  }
  function field(label, value, oninput, multiline) {
    var wrap = el('label', 'stack');
    wrap.append(el('span', 'muted', label));
    var input = el(multiline ? 'textarea' : 'input');
    input.value = value || '';
    if (multiline) input.rows = multiline === true ? 4 : multiline;
    input.addEventListener('input', function () { oninput(input.value); });
    wrap.append(input);
    return wrap;
  }
  function selectField(label, options, value, onchange, allowEmpty) {
    var wrap = el('label', 'stack');
    wrap.append(el('span', 'muted', label));
    var s = el('select');
    function addOption(label, id) {
      var option = document.createElement('option');
      option.textContent = label;
      option.value = id;
      s.append(option);
    }
    if (allowEmpty) addOption('Choose…', '');
    options.forEach(function (o) { addOption(o.name || o.label || o.id, o.id); });
    s.value = value || '';
    s.addEventListener('change', function () { onchange(s.value); });
    wrap.append(s);
    return wrap;
  }
  function clear(root) { while (root.firstChild) root.removeChild(root.firstChild); }
  function note(ctx, msg) { if (ctx && ctx.note) ctx.note(msg); }
  function copyButton(ctx, value, label) { return button(label || 'Copy', function () { ctx.copy(typeof value === 'function' ? value() : value); note(ctx, 'Copied.'); }); }
  function downloadButton(ctx, filename, value) { return button('Download', function () { ctx.download(filename, value); }); }
  function putButton(ctx, value, label) {
    return button(label || 'Put in composer', function () {
      var output = typeof value === 'function' ? value() : value;
      if (!output) { note(ctx, 'Nothing actionable is available yet.'); return; }
      ctx.put(output);
      note(ctx, 'Added to the composer for review; nothing was sent.');
    });
  }
  function saveControl(ctx, key, state) {
    return button('Save setup', function () { ctx.save(key, state); note(ctx, 'Saved for this project.'); }, true);
  }
  function loadState(ctx, key, fallback) {
    var loaded = ctx.load ? ctx.load(key, null) : null;
    return loaded && typeof loaded === 'object' ? loaded : fallback;
  }
  function card(title, description) {
    var c = el('section', 'card stack');
    c.append(el('h3', '', title));
    if (description) c.append(el('p', 'muted', description));
    return c;
  }
  function planReview(ctx, plan, roster, output) {
    var errors = validatePlan(plan, roster);
    if (errors.length) {
      output.textContent = errors.join('\n');
      output.className = 'bad';
      return;
    }
    try {
      ctx.fleet(plan);
      output.textContent = 'Opening editable mission review. Nothing launches automatically.';
      output.className = 'good';
    } catch (err) {
      output.textContent = 'Could not open mission review: ' + (err && err.message ? err.message : text(err));
      output.className = 'bad';
    }
  }
  function botOptions(ctx) { return usableBots(ctx.roster); }
  function assignmentRows(assignments) { return (assignments || []).slice().sort(function (a, b) { return text(b.updated_at).localeCompare(text(a.updated_at)); }).slice(0, 100); }

  function mountExam(root, ctx) {
    var state = loadState(ctx, 'exam-state', { cases: engine.sampleCases(), selected: {}, title: 'Blind qualification exams' });
    state.cases = Array.isArray(state.cases) ? state.cases.filter(function (x) { return x && typeof x === 'object'; }) : [];
    state.selected = state.selected && typeof state.selected === 'object' ? state.selected : {};
    var status = el('p', 'muted');
    function render() {
      clear(root);
      var c = card('Qualification exams', 'Edit cases, run them blind through an editable fleet review, then grade completed assignment evidence by case tag.');
      root.append(c);
      c.append(field('Mission title', state.title, function (v) { state.title = v; }));
      var bots = botOptions(ctx), picker = el('div', 'row');
      if (!bots.length) picker.append(el('span', 'warn', 'No non-manager bots are available.'));
      bots.forEach(function (b) {
        var l = el('label', 'row'), box = el('input');
        box.type = 'checkbox'; box.checked = !!state.selected[b.id];
        box.addEventListener('change', function () { state.selected[b.id] = box.checked; });
        l.append(box, el('span', '', b.name + ' (' + (b.role || 'bot') + ')'));
        picker.append(l);
      });
      c.append(picker);
      var list = el('div', 'grid');
      state.cases.forEach(function (testCase, i) {
        var cc = el('div', 'card stack');
        cc.append(el('strong', '', 'Case ' + (i + 1) + ' · ' + (testCase.role || 'general')));
        cc.append(field('Tag', testCase.tag, function (v) { testCase.tag = v.trim(); }));
        cc.append(field('Role', testCase.role || 'general', function (v) { testCase.role = v.trim() || 'general'; }));
        cc.append(field('Role-specific pass rule: minimum expected phrase hits', String(testCase.minHits || 2), function (v) { testCase.minHits = Number(v) || 1; }));
        cc.append(field('Visible exam prompt', testCase.prompt, function (v) { testCase.prompt = v; }, 4));
        cc.append(field('Hidden expected phrases (one per line)', Array.isArray(testCase.expected) ? testCase.expected.join('\n') : testCase.expected, function (v) { testCase.expected = normalizePhrases(v); }, 3));
        cc.append(button('Remove case', function () { state.cases.splice(i, 1); render(); }));
        list.append(cc);
      });
      c.append(list);
      var actions = el('div', 'row');
      actions.append(button('Add case', function () {
        if (state.cases.length >= 20) { note(ctx, 'Case editing is capped at 20 to keep missions within host limits.'); return; }
        state.cases.push({ tag: 'case-' + (state.cases.length + 1), role: 'general', prompt: '', expected: [], minHits: 1 });
        render();
      }));
      actions.append(button('Example cases', function () { state.cases = engine.sampleCases(); render(); note(ctx, 'Simulated examples loaded; edit before use.'); }));
      actions.append(saveControl(ctx, 'exam-state', state));
      actions.append(button('Review mission', function () {
        var ids = bots.filter(function (b) { return state.selected[b.id]; }).map(function (b) { return b.id; });
        var usableCases = state.cases.filter(function (x) { return x.prompt && x.tag; });
        var seen = {}, duplicate = false;
        usableCases.forEach(function (x) {
          var tag = safeTag(x.tag || x.id, 'case');
          if (seen[tag]) duplicate = true;
          seen[tag] = true;
        });
        if (!ids.length || !usableCases.length || duplicate) {
          status.textContent = !ids.length ? 'Choose at least one non-manager bot.' : (!usableCases.length ? 'Add at least one complete case.' : 'Case tags must be unique after punctuation is normalized.');
          status.className = 'warn';
          return;
        }
        planReview(ctx, examPlan(usableCases, ids, state.title), ctx.roster, status);
      }, true));
      c.append(actions, status);
      var graded = engine.gradeAssignments(ctx.roster && ctx.roster.assignments, state.cases);
      var out = card('Completed assignment comparison', 'Heuristic exact-phrase grading. Missing phrases may be paraphrased, so inspect evidence before drawing conclusions.');
      var outActions = el('div', 'row');
      outActions.append(button('Refresh results', render));
      outActions.append(putButton(ctx, function () {
        var summary = engine.examCoachingSummary(engine.gradeAssignments(ctx.roster && ctx.roster.assignments, state.cases));
        return summary ? 'Coaching actions from qualification evidence:\n' + summary : '';
      }, 'Draft coaching actions'));
      outActions.append(copyButton(ctx, function () {
        return engine.examCoachingSummary(engine.gradeAssignments(ctx.roster && ctx.roster.assignments, state.cases));
      }, 'Copy summary'));
      out.append(outActions);
      graded.forEach(function (g) {
        var box = el('div', 'card stack');
        box.append(el('strong', '', g.tag + ' — pass rate ' + Math.round(g.passRate * 100) + '% (' + g.results.length + ' completed)'));
        if (!g.results.length) box.append(el('p', 'muted', 'No completed tagged assignments yet.'));
        g.results.slice(0, 20).forEach(function (r) {
          var line = el('details', 'stack');
          line.append(el('summary', r.pass ? 'good' : 'bad', (r.pass ? 'PASS' : 'FAIL') + ' · ' + r.bot + ' · hits ' + r.hits.length));
          line.append(el('p', '', 'Missing: ' + (r.missing.join('; ') || 'none')));
          line.append(el('p', 'muted', r.result));
          box.append(line);
        });
        out.append(box);
      });
      root.append(out);
    }
    render();
  }

  function mountAB(root, ctx) {
    var state = loadState(ctx, 'ab-state', {
      task: 'Improve error handling in a small parser and prove behavior with tests.',
      briefs: [
        { label: 'A', brief: 'Prioritize minimal, safe changes and concise reporting.' },
        { label: 'B', brief: 'Prioritize diagnosis, edge cases, and explicit verification evidence.' }
      ],
      scores: [], revealed: false
    });
    state.scores = Array.isArray(state.scores) ? state.scores : [];
    state.briefs = Array.isArray(state.briefs) && state.briefs.length >= 2 ? state.briefs.slice(0, 2) : [
      { label: 'A', brief: '' }, { label: 'B', brief: '' }
    ];
    var status = el('p', 'muted');
    var current = { assignmentId: '', clarity: 3, correctness: 3, verification: 3 };
    function plan() {
      return {
        title: 'Blinded instruction A/B test',
        steps: state.briefs.slice(0, 2).map(function (v, i) {
          return makeStep('variant-' + v.label, '', '[AB:' + v.label + '] Complete this shared task.\n\nTask: ' + clipText(state.task, 3000) + '\nAdditional assignment brief: ' + clipText(v.brief, 1200) + '\nDo not mention which instruction variant you are in.', [], [], true);
        })
      };
    }
    function render() {
      clear(root);
      var c = card('Instruction A/B tests', 'Compare extra assignment briefs on the same task using opaque labels, then manually score blinded outputs before revealing the brief.');
      root.append(c);
      c.append(field('Shared task', state.task, function (v) { state.task = v; }, 4));
      var grid = el('div', 'grid');
      state.briefs.forEach(function (v) {
        var x = el('div', 'card stack');
        x.append(el('strong', '', 'Opaque label ' + v.label));
        x.append(field('Variant brief', v.brief, function (val) { v.brief = val; }, 3));
        x.append(el('p', 'muted', 'The bot mapping stays hidden during scoring and is derived from tagged assignments on reveal.'));
        grid.append(x);
      });
      c.append(grid);
      var actions = el('div', 'row');
      actions.append(button('Example briefs', function () {
        state.briefs[0].brief = 'Optimize for speed and concise implementation.';
        state.briefs[1].brief = 'Optimize for careful edge-case analysis and verification.';
        note(ctx, 'Simulated examples loaded; no work is authorized.');
      }));
      actions.append(saveControl(ctx, 'ab-state', state));
      actions.append(button('Review mission', function () { planReview(ctx, plan(), ctx.roster, status); }, true));
      c.append(actions, status, el('p', 'warn', 'Both variant steps start with empty bot ids so the operator deliberately assigns comparable non-manager bots in the fleet review.'));
      var assessment = card('Blinded rubric assessment', 'Choose a completed assignment, inspect its output, and record scores under the opaque label inferred from its task tag. Rubric is 1–5; missing or ambiguous tags are rejected.');
      var assignments = assignmentRows(ctx.roster && ctx.roster.assignments).filter(function (a) { return /\[AB:(A|B)\]/.test(text(a.task)) && a.status === 'completed'; });
      var outputBox = el('details', 'stack'), outputText = el('p', 'muted', 'Choose a tagged output to inspect it here.');
      outputBox.open = true;
      outputBox.append(el('summary', '', 'Output evidence'), outputText);
      function updateOutput() {
        var chosen = assignments.filter(function (x) { return x.id === current.assignmentId; })[0];
        outputText.textContent = chosen ? clipText(chosen.result, 3000) : 'Choose a tagged output to inspect it here.';
      }
      assessment.append(selectField('Completed tagged output', assignments.map(function (a, i) {
        return { id: a.id, name: 'Tagged output ' + (i + 1) + ' · ' + clampText(a.updated_at || a.created_at || a.id, 40) };
      }), current.assignmentId, function (v) { current.assignmentId = v; updateOutput(); }, true));
      assessment.append(outputBox);
      ['clarity', 'correctness', 'verification'].forEach(function (k) {
        assessment.append(field(k[0].toUpperCase() + k.slice(1) + ' score (1–5)', '3', function (v) { current[k] = Number(v); }));
      });
      assessment.append(button('Refresh tagged outputs', render));
      assessment.append(button('Record blind score', function () {
        var a = assignments.filter(function (x) { return x.id === current.assignmentId; })[0];
        if (!a) { note(ctx, 'Choose a completed tagged assignment first.'); return; }
        var nums = [current.clarity, current.correctness, current.verification];
        if (nums.some(function (n) { return !(n >= 1 && n <= 5); })) { note(ctx, 'All rubric scores must be numbers from 1 to 5.'); return; }
        var m = text(a.task).match(/\[AB:(A|B)\]/);
        var record = { assignmentId: a.id, label: m[1], clarity: current.clarity, correctness: current.correctness, verification: current.verification, at: new Date().toISOString() };
        var replaced = false;
        state.scores = state.scores.map(function (old) {
          if (old.assignmentId === a.id) { replaced = true; return record; }
          return old;
        });
        if (!replaced) state.scores.push(record);
        note(ctx, (replaced ? 'Updated score' : 'Score recorded') + ' under opaque label ' + m[1] + '.');
        render();
      }, true));
      root.append(assessment);
      var results = card('Comparison and reveal', 'Manual scores are directional only because tasks, bots, and judges can confound results. Repeat with shuffled assignments before changing instructions.');
      compareScores(state.scores).forEach(function (r) {
        var brief = (state.briefs.filter(function (v) { return v.label === r.label; })[0] || {}).brief || '';
        var row = el('div', 'card stack');
        row.append(el('strong', '', 'Label ' + r.label + ': average ' + r.average.toFixed(2) + ' across ' + r.count + ' assessments'));
        var names = unique(assignments.filter(function (a) { return text(a.task).indexOf('[AB:' + r.label + ']') !== -1; }).map(function (a) { return a.bot_name || a.bot_id; })).join(', ');
        row.append(el('p', '', state.revealed ? 'Revealed brief: ' + brief : 'Brief mapping hidden until reveal.'));
        row.append(el('p', 'muted', state.revealed ? 'Bot evidence: ' + (names || 'not available') : 'Bot mapping hidden until reveal.'));
        results.append(row);
      });
      if (!state.scores.length) results.append(el('p', 'muted', 'No manual assessments yet.'));
      var util = el('div', 'row');
      util.append(button(state.revealed ? 'Hide reveal' : 'Reveal mapping', function () { state.revealed = !state.revealed; render(); }));
      util.append(putButton(ctx, function () {
        var rows = compareScores(state.scores);
        if (rows.length < 2) return '';
        var winner = rows[0], tied = rows[1].average === winner.average;
        var winningBrief = (state.briefs.filter(function (v) { return v.label === winner.label; })[0] || {}).brief || '';
        if (tied) return 'Instruction A/B result is tied on current manual evidence. Repeat with additional shuffled assignments before changing either brief.';
        return 'Instruction A/B result: label ' + winner.label + ' leads with average ' + winner.average.toFixed(2) + '. Consider adopting this brief pattern after repeating the experiment:\n' + winningBrief + '\nTreat this as directional because bots, tasks, and judging can confound the comparison.';
      }, 'Draft decision'));
      util.append(copyButton(ctx, JSON.stringify(state.scores, null, 2), 'Copy score data'));
      util.append(downloadButton(ctx, 'ab-scores.json', JSON.stringify(state.scores, null, 2)));
      results.append(util);
      root.append(results);
    }
    render();
  }

  function mountPassport(root, ctx) {
    var state = loadState(ctx, 'passport-state', { botId: '', selectedGaps: {} });
    state.selectedGaps = state.selectedGaps && typeof state.selectedGaps === 'object' ? state.selectedGaps : {};
    var detail = el('div', 'stack');
    function render() {
      clear(root);
      detail.textContent = '';
      detail.className = 'stack';
      var c = card('Capability passport', 'Derive traceable, heuristic skill evidence from historic assignments; convert weak coverage into practice missions.');
      root.append(c);
      var bots = botOptions(ctx);
      c.append(selectField('Bot', bots, state.botId, function (v) { state.botId = v; render(); }, true));
      var passport = capabilityPassport(ctx.roster && ctx.roster.assignments);
      var p = passport[state.botId];
      if (!state.botId) { c.append(el('p', 'muted', 'Choose a bot to inspect evidence.')); return; }
      if (!p) { c.append(el('p', 'warn', 'No assignment history is available for this bot. A passport cannot be inferred yet.')); return; }
      c.append(el('p', '', p.botName + ': ' + p.assignments + ' assignments, ' + p.coverage + ' observed skill areas.'));
      if (p.specialties && p.specialties.length) {
        var spec = el('div', 'card stack');
        spec.append(el('strong', '', 'Task-specific evidence'));
        p.specialties.forEach(function (term) {
          var d = el('details');
          d.append(el('summary', '', term.term + ' — ' + Math.round(term.successRate * 100) + '% success across ' + term.attempts + ' matching task' + (term.attempts === 1 ? '' : 's')));
          term.examples.forEach(function (ex) { d.append(el('p', 'muted', 'Assignment ' + ex.assignmentId + ': ' + ex.task)); });
          spec.append(d);
        });
        c.append(spec);
      }
      var grid = el('div', 'grid');
      Object.keys(p.skills).forEach(function (id) {
        var s = p.skills[id], box = el('div', 'card stack');
        box.append(el('strong', '', s.label));
        box.append(el('span', s.successRate >= 0.6 ? 'good' : 'warn', 'Success ' + Math.round(s.successRate * 100) + '% · current streak ' + s.streak + ' · best ' + s.bestStreak));
        box.append(el('span', 'muted', 'Attempts: ' + s.attempts + '. Evidence is keyword-derived and approximate.'));
        s.evidence.slice(0, 3).forEach(function (e) {
          var d = el('details');
          d.append(el('summary', '', (e.status || 'unknown') + ' · ' + e.task));
          d.append(el('p', 'muted', e.excerpt || 'No result excerpt.'));
          box.append(d);
        });
        grid.append(box);
      });
      c.append(grid);
      var gaps = el('div', 'card stack');
      gaps.append(el('strong', '', 'Coverage gaps'));
      if (!p.gaps.length) gaps.append(el('p', 'good', 'No major gaps under the current threshold: at least two attempts and 60% success.'));
      p.gaps.forEach(function (g) {
        var l = el('label', 'row'), box = el('input');
        box.type = 'checkbox'; box.checked = state.selectedGaps[g] !== false;
        box.addEventListener('change', function () { state.selectedGaps[g] = box.checked; });
        var skill = SKILLS.filter(function (x) { return x.id === g; })[0];
        l.append(box, el('span', '', (skill ? skill.label : g) + ' — insufficient or inconsistent evidence'));
        gaps.append(l);
      });
      var actions = el('div', 'row');
      actions.append(button('Refresh evidence', render));
      actions.append(button('Example interpretation', function () {
        detail.textContent = 'Simulated guidance: weak testing evidence usually means the bot reports changes without executable verification. Practice missions should require visible commands, expected outcomes, and regression notes.';
        note(ctx, 'Simulated guidance displayed.');
      }));
      actions.append(saveControl(ctx, 'passport-state', state));
      actions.append(button('Review practice mission', function () {
        var chosen = p.gaps.filter(function (g) { return state.selectedGaps[g] !== false; });
        planReview(ctx, practicePlan(chosen, state.botId, p), ctx.roster, detail);
      }, true));
      gaps.append(actions, detail);
      c.append(gaps);
    }
    render();
  }

  function mountLadder(root, ctx) {
    var state = loadState(ctx, 'ladder-state', {
      mentor: '', apprentice: '', reviewer: '',
      cases: [{ tag: 'verify-fix', prompt: 'Fix a small defect and demonstrate verification.' }]
    });
    state.cases = Array.isArray(state.cases) ? state.cases.filter(function (x) { return x && typeof x === 'object'; }).slice(0, 5) : [];
    var status = el('p', 'muted');
    function skillMap() {
      var pp = capabilityPassport(ctx.roster && ctx.roster.assignments);
      var a = pp[state.apprentice], m = pp[state.mentor];
      return SKILLS.map(function (s) {
        var ax = a && a.skills[s.id], mx = m && m.skills[s.id];
        return { skill: s.label, apprentice: ax ? Math.round(ax.successRate * 100) + '%/' + ax.attempts : 'no evidence', mentor: mx ? Math.round(mx.successRate * 100) + '%/' + mx.attempts : 'no evidence', missing: !ax || ax.successRate < 0.6 };
      });
    }
    function render() {
      clear(root);
      var c = card('Cross-training ladder', 'A mentor demonstrates calibration cases, an apprentice practices from that evidence, and a peer reviewer identifies the next missing skill behavior.');
      root.append(c);
      var bots = botOptions(ctx), row = el('div', 'row');
      row.append(selectField('Mentor', bots, state.mentor, function (v) { state.mentor = v; render(); }, true));
      row.append(selectField('Apprentice', bots, state.apprentice, function (v) { state.apprentice = v; render(); }, true));
      row.append(selectField('Peer reviewer', bots, state.reviewer, function (v) { state.reviewer = v; render(); }, true));
      c.append(row);
      var list = el('div', 'grid');
      state.cases.forEach(function (testCase, i) {
        var x = el('div', 'card stack');
        x.append(el('strong', '', 'Calibration case ' + (i + 1)));
        x.append(field('Tag', testCase.tag, function (v) { testCase.tag = v; }));
        x.append(field('Prompt', testCase.prompt, function (v) { testCase.prompt = v; }, 3));
        x.append(button('Remove', function () { state.cases.splice(i, 1); render(); }));
        list.append(x);
      });
      c.append(list);
      var actions = el('div', 'row');
      actions.append(button('Refresh skill map', render));
      actions.append(button('Add calibration case', function () {
        if (state.cases.length >= 5) { note(ctx, 'Calibration is capped at five cases because each creates three mission steps.'); return; }
        state.cases.push({ tag: 'case-' + (state.cases.length + 1), prompt: '' });
        render();
      }));
      actions.append(button('Example case', function () {
        state.cases = [{ tag: 'regression-demo', prompt: 'Investigate a regression, implement the smallest correction, and show exactly how it was verified.' }];
        note(ctx, 'Simulated calibration case loaded.');
        render();
      }));
      actions.append(saveControl(ctx, 'ladder-state', state));
      actions.append(button('Review ladder mission', function () {
        if (!state.mentor || !state.apprentice || !state.reviewer) {
          status.textContent = 'Choose a mentor, apprentice, and peer reviewer.';
          status.className = 'warn';
          return;
        }
        if (state.mentor === state.apprentice || state.apprentice === state.reviewer || state.mentor === state.reviewer) {
          status.textContent = 'Choose three distinct bots so demonstration, practice, and peer review remain independent.';
          status.className = 'warn';
          return;
        }
        var usable = state.cases.filter(function (x) { return x.prompt && x.tag; });
        planReview(ctx, ladderPlan(state.mentor, state.apprentice, state.reviewer, usable), ctx.roster, status);
      }, true));
      c.append(actions, status);
      var map = card('Missing skill map', 'Mentor and apprentice capability evidence side by side. Missing means absent or below 60% success in available history.');
      if (state.mentor && state.apprentice) {
        skillMap().forEach(function (r) {
          map.append(el('p', r.missing ? 'warn' : 'good', r.skill + ' — apprentice ' + r.apprentice + '; mentor ' + r.mentor + (r.missing ? '; practice needed' : '')));
        });
      } else map.append(el('p', 'muted', 'Choose both mentor and apprentice to compare evidence.'));
      root.append(map);
    }
    render();
  }

  function mountFeedback(root, ctx) {
    var state = loadState(ctx, 'feedback-state', { items: [], task: 'Implement the next assigned coding change.', botId: '' });
    state.items = Array.isArray(state.items) ? state.items.filter(function (x) { return x && typeof x === 'object'; }).slice(0, 50) : [];
    state.draftPassage = text(state.draftPassage);
    var status = el('p', 'muted'), selectedMessage = 0;
    function addItem(passage) {
      if (state.items.length >= 50) return false;
      state.items.push({ passage: passage, category: 'correctness', polarity: 'negative', correction: '', include: true });
      return true;
    }
    function render() {
      clear(root);
      var c = card('Review feedback loop', 'Tag passages from prior outputs, categorize corrections and positive patterns, then apply the resulting constraints to future mission steps.');
      root.append(c);
      var messages = (ctx.chat && ctx.chat.messages || []).filter(function (m) { return m && text(m.text).trim(); }).slice(-30);
      var opts = messages.map(function (m, i) { return { id: String(i), name: m.role + ' · ' + clampText(m.text, 90) }; });
      c.append(selectField('Prior output source', opts, String(selectedMessage), function (v) { selectedMessage = Number(v) || 0; }, true));
      var passageField = field('Passage to coach on (edit before tagging)', state.draftPassage, function (v) { state.draftPassage = v; }, 3);
      var passageInput = passageField.querySelector('textarea');
      c.append(passageField);
      var row = el('div', 'row');
      row.append(button('Refresh prior outputs', render));
      row.append(button('Use selected passage', function () {
        var m = messages[selectedMessage];
        if (!m) { note(ctx, 'No prior message is available.'); return; }
        passageInput.value = clampText(m.text, 1200);
        state.draftPassage = passageInput.value;
        note(ctx, 'Passage copied into the editable field.');
      }));
      row.append(button('Example correction', function () {
        if (addItem('claimed tests passed without naming the command or result')) {
          state.items[state.items.length - 1].category = 'verification';
          state.items[state.items.length - 1].correction = 'Do not claim verification unless the exact command and observed result are reported.';
          note(ctx, 'Simulated feedback example added.');
        } else note(ctx, 'Feedback items are capped at 50.');
        render();
      }));
      row.append(button('Tag passage', function () {
        if (!passageInput.value.trim()) { note(ctx, 'Enter or select a passage first.'); return; }
        if (!addItem(clampText(passageInput.value, 1200))) { note(ctx, 'Feedback items are capped at 50.'); return; }
        render();
      }, true));
      c.append(row);
      var constraints = '', pre;
      function refreshConstraints() {
        constraints = constraintsFromFeedback(state.items);
        if (pre) {
          pre.textContent = constraints || 'No usable corrections yet.';
          pre.className = constraints ? '' : 'muted';
        }
      }
      var list = el('div', 'grid');
      state.items.forEach(function (item, i) {
        var x = el('div', 'card stack');
        x.append(el('strong', '', 'Feedback ' + (i + 1)));
        x.append(el('p', 'muted', item.passage));
        x.append(field('Category', item.category, function (v) { item.category = v; refreshConstraints(); }));
        var pol = el('label', 'row'), cb = el('input');
        cb.type = 'checkbox'; cb.checked = item.polarity === 'positive';
        cb.addEventListener('change', function () { item.polarity = cb.checked ? 'positive' : 'negative'; refreshConstraints(); });
        pol.append(cb, el('span', '', 'Positive example to repeat (unchecked means avoid)'));
        x.append(pol);
        var inc = el('label', 'row'), incBox = el('input');
        incBox.type = 'checkbox';
        incBox.checked = item.include !== false;
        incBox.addEventListener('change', function () { item.include = incBox.checked; refreshConstraints(); });
        inc.append(incBox, el('span', '', 'Include in coaching constraints'));
        x.append(inc);
        x.append(field('Correction / desired behavior', item.correction, function (v) { item.correction = v; refreshConstraints(); }, 3));
        x.append(button('Remove', function () { state.items.splice(i, 1); render(); }));
        list.append(x);
      });
      c.append(list);
      var preview = card('Constraint preview', 'These are coaching instructions only. They never mutate roster bot definitions or hidden system instructions.');
      pre = el('pre');
      refreshConstraints();
      preview.append(pre);
      var previewRow = el('div', 'row');
      previewRow.append(copyButton(ctx, function () { return constraints; }, 'Copy constraints'));
      previewRow.append(saveControl(ctx, 'feedback-state', state));
      preview.append(previewRow);
      root.append(preview);
      var apply = card('Apply to a future mission step', 'The constraints are prepended to the editable task. Review the generated mission before launch.');
      apply.append(selectField('Bot for coached step', botOptions(ctx), state.botId, function (v) { state.botId = v; }, true));
      apply.append(field('Future step task', state.task, function (v) { state.task = v; }, 4));
      apply.append(button('Review coached mission', function () {
        var task = constraints ? constraints + '\n\nTask:\n' + clipText(state.task, 4000) : clipText(state.task, 4000);
        planReview(ctx, { title: 'Coached practice step', steps: [makeStep('coached-1', state.botId, task, [], [], true)] }, ctx.roster, status);
      }, true));
      apply.append(status);
      root.append(apply);
    }
    render();
  }

  var suite = {
    id: 'training',
    title: 'Bot coaching studio',
    tools: [
      { id: 'training-1', title: 'Qualification exams', description: 'Run editable blind exam cases and grade completed evidence by tag.', mount: mountExam },
      { id: 'training-2', title: 'Instruction A/B tests', description: 'Compare assignment briefs using blinded labels and manual rubric scores.', mount: mountAB },
      { id: 'training-3', title: 'Capability passport', description: 'Infer traceable skill evidence and turn coverage gaps into practice missions.', mount: mountPassport },
      { id: 'training-4', title: 'Cross-training ladder', description: 'Chain mentor demonstrations, apprentice practice, and peer review.', mount: mountLadder },
      { id: 'training-5', title: 'Feedback loop', description: 'Convert tagged output feedback into constraints for future coached steps.', mount: mountFeedback }
    ],
    engine: engine
  };

  var hostWindow = typeof window !== 'undefined' ? window : (typeof globalThis !== 'undefined' ? globalThis.window : null);
  if (hostWindow && hostWindow.McLab && hostWindow.McLab.register) hostWindow.McLab.register(suite);
  if (typeof module !== 'undefined' && module.exports) module.exports = engine;
})();
