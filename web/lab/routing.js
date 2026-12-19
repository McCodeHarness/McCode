(function () {
'use strict';

const STOP = new Set(('a an and are as at be by can for from has have in into is it of on or please that the to use using with without task work create build make').split(' '));
const MAX_ITEMS = 20;

function text(value) { return String(value == null ? '' : value); }
function clamp(number, min, max) { return Math.max(min, Math.min(max, number)); }
function unique(values) { return Array.from(new Set(values.filter(Boolean))); }
function words(value) {
  const output = [], seen = new Set();
  const parts = text(value).toLowerCase().match(/[a-z0-9][a-z0-9_+.-]{1,}/g) || [];
  for (const part of parts) {
    if (part.length < 3 || STOP.has(part) || seen.has(part)) continue;
    seen.add(part); output.push(part);
    if (output.length >= 24) break;
  }
  return output;
}
function botsOf(roster) {
  return ((roster && roster.bots) || []).filter(bot => bot && bot.id && !bot.is_manager);
}
function assignmentsOf(roster) {
  return ((roster && roster.assignments) || []).filter(Boolean);
}
function normalizeTools(input) {
  const raw = Array.isArray(input) ? input : text(input).split(/[,;\n]/);
  return unique(raw.map(item => text(item).trim().toLowerCase()).filter(Boolean)).slice(0, 8);
}
function normTool(value) { return text(value).trim().toLowerCase(); }
function toolHit(available, required) {
  const have = normTool(available), need = normTool(required);
  return !!need && (have === need || (need.length > 2 && have.includes(need)));
}
function allTools(bot) {
  return normalizeTools((bot.allowed_builtin_tools || []).concat(bot.allowed_mcp_servers || []));
}
function botWords(bot) {
  return new Set(words([bot.name, bot.role, bot.instructions].join(' ')));
}
function activeLoad(roster, botId) {
  return assignmentsOf(roster).filter(a => a.bot_id === botId && a.status === 'active').length;
}
function experienceFor(roster, botId, task) {
  const wanted = new Set(words(task));
  const rows = assignmentsOf(roster).filter(a => a.bot_id === botId).slice(-6).reverse();
  let score = 0, failures = 0;
  const evidence = [];
  rows.forEach((assignment, index) => {
    const overlap = unique(words([assignment.task, assignment.result].join(' ')).filter(word => wanted.has(word)));
    if (!overlap.length) return;
    if (assignment.status === 'completed' && text(assignment.result).trim()) {
      const points = Math.min(2, overlap.length) * Math.max(1, 4 - index);
      score += points;
      if (evidence.length < 2) evidence.push(text(assignment.task).slice(0, 80));
    } else if (assignment.status === 'failed') failures += 1;
  });
  return { score: clamp(score - failures * 3, 0, 9), evidence, failures };
}
function rankBots(roster, task, requiredTools, options) {
  const opts = options || {};
  const required = normalizeTools(requiredTools);
  const excluded = new Set(opts.excludeIds || []);
  const taskWords = words(task);
  const rows = botsOf(roster).map(bot => {
    const overlap = taskWords.filter(word => botWords(bot).has(word));
    const tools = allTools(bot);
    const missingTools = required.filter(tool => !tools.some(available => toolHit(available, tool)));
    const experience = experienceFor(roster, bot.id, task);
    const load = activeLoad(roster, bot.id);
    const breakdown = {
      skill: Math.min(12, overlap.length * 3),
      tools: (required.length - missingTools.length) * 6,
      experience: experience.score,
      loadPenalty: load * 2,
      missingPenalty: missingTools.length * 10,
      overrideBonus: opts.overrideBotId === bot.id ? 8 : 0
    };
    const score = breakdown.skill + breakdown.tools + breakdown.experience + breakdown.overrideBonus - breakdown.loadPenalty - breakdown.missingPenalty;
    const isExcluded = excluded.has(bot.id);
    return {
      bot_id: bot.id, name: bot.name || bot.id, role: bot.role || '', score, overlap, missingTools,
      load, experience, breakdown, excluded: isExcluded,
      eligible: !isExcluded && missingTools.length === 0,
      reasons: [
        overlap.length ? 'skills: ' + overlap.slice(0, 5).join(', ') : 'no direct skill words',
        missingTools.length ? 'missing tools: ' + missingTools.join(', ') : 'required tools covered',
        load ? load + ' active assignment(s)' : 'no active load'
      ]
    };
  });
  rows.sort((a, b) => b.score - a.score || Number(b.eligible) - Number(a.eligible) || a.name.localeCompare(b.name));
  const warnings = [];
  let selected = rows.find(row => row.eligible) || null;
  if (opts.overrideBotId) {
    const override = rows.find(row => row.bot_id === opts.overrideBotId);
    if (override) {
      selected = override;
      if (!override.eligible) warnings.push('Override selected a bot that is excluded or missing hard requirements.');
    } else warnings.push('Override bot is not in the non-manager roster.');
  }
  if (!selected) warnings.push('No eligible non-manager bot can cover the hard requirements.');
  return { task: text(task), requiredTools: required, rows, selected, warnings };
}
function parseWorkItems(input) {
  return text(input).split(/\r?\n/).map(line => line.trim()).filter(Boolean).slice(0, MAX_ITEMS).map((line, index) => {
    const parts = line.split('|').map(part => part.trim()).filter(Boolean);
    const task = parts.shift() || 'untitled work';
    let tools = [];
    for (const part of parts) {
      const match = part.match(/^tools\s*[:=]\s*(.+)$/i);
      if (match) tools = tools.concat(normalizeTools(match[1]));
    }
    return { id: 'work-' + (index + 1), task, tools: unique(tools).slice(0, 6), skills: words(task).slice(0, 8) };
  });
}
function coversCapability(bot, capability) {
  return botWords(bot).has(capability) || allTools(bot).some(tool => toolHit(tool, capability));
}
function capabilitiesOf(item) { return unique((item.skills || []).slice(0, 6).concat(item.tools || [])); }
function optimizeTeam(roster, items) {
  const work = (items || []).slice(0, MAX_ITEMS);
  const bots = botsOf(roster);
  const capabilities = unique(work.flatMap(capabilitiesOf));
  const uncovered = new Set(capabilities);
  const team = [];
  while (uncovered.size && team.length < bots.length) {
    let best = null, bestCover = [], bestValue = -Infinity;
    for (const bot of bots) {
      if (team.some(member => member.id === bot.id)) continue;
      const cover = Array.from(uncovered).filter(capability => coversCapability(bot, capability));
      if (!cover.length) continue;
      const value = cover.length * 10 - activeLoad(roster, bot.id) * 2;
      if (value > bestValue || (value === bestValue && best && bot.id < best.id)) {
        best = bot; bestCover = cover; bestValue = value;
      }
    }
    if (!best) break;
    team.push({ id: best.id, name: best.name || best.id, role: best.role || '', covers: bestCover, activeLoad: activeLoad(roster, best.id) });
    bestCover.forEach(capability => uncovered.delete(capability));
  }
  const teamBots = team.map(member => bots.find(bot => bot.id === member.id)).filter(Boolean);
  const counts = Object.create(null);
  const assignments = work.map((item, index) => {
    let best = null, bestValue = -Infinity;
    for (const bot of teamBots) {
      const hits = capabilitiesOf(item).filter(capability => coversCapability(bot, capability)).length;
      const value = hits * 8 - activeLoad(roster, bot.id) * 2 - (counts[bot.id] || 0) * 5;
      if (value > bestValue || (value === bestValue && best && bot.id < best.id)) { best = bot; bestValue = value; }
    }
    const botId = best ? best.id : '';
    if (botId) counts[botId] = (counts[botId] || 0) + 1;
    return { index, item, bot_id: botId, bot_name: best ? best.name || best.id : '', chainIndex: botId ? counts[botId] : 0 };
  });
  const lastByBot = Object.create(null);
  const steps = assignments.map((assignment, index) => {
    const id = 'deliverable-' + (index + 1);
    const after = assignment.bot_id && lastByBot[assignment.bot_id] ? [lastByBot[assignment.bot_id]] : [];
    if (assignment.bot_id) lastByBot[assignment.bot_id] = id;
    return {
      id, bot_id: assignment.bot_id, after, checks: [], review: false,
      task: 'Deliverable: ' + assignment.item.task + '\nReport concrete changes, verification, and remaining risk.'
    };
  });
  const missingSkills = Array.from(uncovered);
  return {
    team, assignments, missingSkills, unassigned: assignments.filter(a => !a.bot_id).length,
    plan: { title: 'Specialist deliverable coverage', steps },
    note: 'Greedy small-team cover; exact skill matching is heuristic and capabilities may need human adjustment.'
  };
}
function filteredRoster(roster, outages) {
  const botOut = new Set(outages.botIds || []);
  const profileOut = new Set((outages.profiles || []).map(normTool));
  const toolOut = normalizeTools(outages.tools || []);
  const bots = ((roster && roster.bots) || []).filter(bot => bot && !botOut.has(bot.id) && !profileOut.has(normTool(bot.model_profile_id))).map(bot => Object.assign({}, bot, {
    allowed_builtin_tools: (bot.allowed_builtin_tools || []).filter(tool => !toolOut.some(out => toolHit(tool, out))),
    allowed_mcp_servers: (bot.allowed_mcp_servers || []).filter(tool => !toolOut.some(out => toolHit(tool, out)))
  }));
  return Object.assign({}, roster, { bots });
}
function pickRoute(roster, item) {
  const ranked = rankBots(roster, item.task, item.tools, {});
  return { pick: ranked.rows.find(row => row.eligible) || null, ranked };
}
function simulateOutage(roster, workItems, outages) {
  const items = (workItems || []).slice(0, MAX_ITEMS);
  const out = {
    botIds: unique(outages && outages.botIds || []),
    tools: normalizeTools(outages && outages.tools || []),
    profiles: normalizeTools(outages && outages.profiles || [])
  };
  const degraded = filteredRoster(roster, out);
  const rows = items.map(item => {
    const before = pickRoute(roster, item), after = pickRoute(degraded, item);
    let status = 'unroutable';
    if (before.pick && after.pick && before.pick.bot_id === after.pick.bot_id) status = 'stable';
    else if (after.pick) status = before.pick ? 'fallback' : 'newly-routable';
    else if (before.pick) status = 'broken';
    return { item, before: before.pick, after: after.pick, status };
  });
  const lastByBot = Object.create(null);
  const steps = rows.map((row, index) => {
    const id = 'recovery-' + (index + 1), botId = row.after ? row.after.bot_id : '';
    const after = botId && lastByBot[botId] ? [lastByBot[botId]] : [];
    if (botId) lastByBot[botId] = id;
    return { id, bot_id: botId, after, checks: [], review: false, task: 'Recovery work: ' + row.item.task + '\nState what changed because of the outage and verify the fallback path.' };
  });
  const counts = rows.reduce((acc, row) => { acc[row.status] = (acc[row.status] || 0) + 1; return acc; }, {});
  return { rows, counts, degradedBotCount: botsOf(degraded).length, originalBotCount: botsOf(roster).length, outages: out, plan: { title: 'Outage recovery routing', steps } };
}
function finiteNumber(value, fallback, min, max) {
  const number = Number(value);
  return clamp(Math.round(Number.isFinite(number) ? number : fallback), min, max);
}
function scheduleLanes(lanes, cap) {
  const states = lanes.map(lane => ({ lane, index: 0, running: false }));
  const running = [], jobs = [];
  let time = 0;
  function startAvailable() {
    while (running.length < cap) {
      const available = states.filter(state => !state.running && state.index < state.lane.tasks.length);
      if (!available.length) break;
      available.sort((a, b) => {
        const ta = a.lane.tasks[a.index], tb = b.lane.tasks[b.index];
        return tb.weight - ta.weight || tb.duration - ta.duration || a.lane.bot_id.localeCompare(b.lane.bot_id);
      });
      const state = available[0], task = state.lane.tasks[state.index++];
      const job = Object.assign({}, task, { lane: state.lane.bot_id, start: time, end: time + task.duration });
      state.running = true; running.push({ state, job }); jobs.push(job);
    }
  }
  startAvailable();
  let guard = 0;
  while (running.length && guard++ < 500) {
    time = Math.min.apply(null, running.map(entry => entry.job.end));
    for (let index = running.length - 1; index >= 0; index--) {
      if (running[index].job.end <= time) { running[index].state.running = false; running.splice(index, 1); }
    }
    startAvailable();
  }
  return jobs.sort((a, b) => a.start - b.start || a.lane.localeCompare(b.lane) || a.end - b.end);
}
function balanceQueue(roster, rawTasks, requestedCap) {
  const bots = botsOf(roster);
  const tasks = (rawTasks || []).slice(0, MAX_ITEMS).map((task, index) => ({
    id: text(task.id || 'task-' + (index + 1)), task: text(task.task || task.title || 'untitled task'),
    bot_id: text(task.bot_id || ''), duration: finiteNumber(task.duration, 30, 1, 480), weight: finiteNumber(task.weight, 5, 1, 10)
  })).filter(task => task.task.trim());
  const errors = [];
  if (!bots.length) errors.push('No non-manager bots are available.');
  if (!tasks.length) errors.push('No queue items were supplied.');
  if (errors.length) return { errors, assignments: [], lanes: [], schedule: [], makespan: 0, moved: 0, cap: 0, plan: { title: 'Balanced queue', steps: [] } };
  const cap = clamp(finiteNumber(requestedCap, bots.length, 1, 4), 1, bots.length);
  const loads = Object.create(null); bots.forEach(bot => { loads[bot.id] = 0; });
  const ordered = tasks.slice().sort((a, b) => b.weight - a.weight || b.duration - a.duration || a.id.localeCompare(b.id));
  const assignments = ordered.map(task => {
    let best = bots[0], bestValue = Infinity;
    for (const bot of bots) {
      const affinity = words(task.task).filter(word => botWords(bot).has(word)).length;
      const value = loads[bot.id] + task.duration - affinity * 3 - (bot.id === task.bot_id ? 8 : 0);
      if (value < bestValue || (value === bestValue && bot.id < best.id)) { best = bot; bestValue = value; }
    }
    loads[best.id] += task.duration;
    return Object.assign({}, task, { assigned_bot_id: best.id, assigned_bot_name: best.name || best.id, moved: best.id !== task.bot_id });
  });
  const lanes = bots.map(bot => ({ bot_id: bot.id, bot_name: bot.name || bot.id, tasks: assignments.filter(a => a.assigned_bot_id === bot.id) })).filter(lane => lane.tasks.length);
  const schedule = scheduleLanes(lanes, cap);
  const makespan = schedule.reduce((max, job) => Math.max(max, job.end), 0);
  const steps = [];
  lanes.forEach((lane, laneIndex) => {
    let previous = '';
    lane.tasks.forEach((task, taskIndex) => {
      const id = 'lane-' + (laneIndex + 1) + '-' + (taskIndex + 1);
      steps.push({
        id, bot_id: lane.bot_id, after: previous ? [previous] : [], checks: [], review: false,
        task: 'Queued work (' + task.duration + ' min, weight ' + task.weight + ', target global concurrency ' + cap + '): ' + task.task
      });
      previous = id;
    });
  });
  return { errors, assignments, lanes, schedule, makespan, moved: assignments.filter(a => a.moved).length, cap, plan: { title: 'Balanced queue with lane chains', parallel:Math.min(4,cap), steps } };
}
function modelInfo(models, bot) {
  const model = (models || []).find(entry => entry && entry.id === bot.model_profile_id);
  const raw = text(model && (model.model || model.name) || bot.model_profile_id || 'unknown').toLowerCase();
  return { key: raw || 'unknown', backend: (raw.split(/[/:.\s]/)[0] || 'unknown'), label: model && model.name || raw || 'unknown', known: !!model };
}
function buildDiversityPlan(roster, models, mission, teamCount, manualReview) {
  const bots = botsOf(roster);
  const ranked = rankBots(roster, mission, [], {}).rows;
  const rank = new Map(ranked.map((row, index) => [row.bot_id, index]));
  const ordered = bots.slice().sort((a, b) => (rank.has(a.id) ? rank.get(a.id) : 999) - (rank.has(b.id) ? rank.get(b.id) : 999) || a.id.localeCompare(b.id));
  const infos = new Map(bots.map(bot => [bot.id, modelInfo(models, bot)]));
  const count = clamp(finiteNumber(teamCount, 2, 2, 4), 2, 4);
  const used = new Set(), warnings = [], overlaps = [];
  const usedModels = new Map(), usedBackends = new Map();
  function remember(bot, label) {
    if (!bot) return;
    const info = infos.get(bot.id);
    if (!info.known) warnings.push(label + ' has no matching model profile; overlap detection is incomplete.');
    if (usedModels.has(info.key)) {
      overlaps.push({ type: 'model', key: info.key, first: usedModels.get(info.key), second: label });
      warnings.push('Model overlap: ' + label + ' reuses ' + info.key + '.');
    } else usedModels.set(info.key, label);
    if (usedBackends.has(info.backend)) {
      overlaps.push({ type: 'backend', key: info.backend, first: usedBackends.get(info.backend), second: label });
      warnings.push('Backend overlap: ' + label + ' reuses ' + info.backend + '.');
    } else usedBackends.set(info.backend, label);
  }
  function pick(predicate) {
    return ordered.find(bot => !used.has(bot.id) && (!predicate || predicate(infos.get(bot.id)))) || null;
  }
  const teams = [];
  for (let index = 0; index < count; index++) {
    const label = 'team ' + (index + 1) + ' solver';
    let solver = pick(info => !usedModels.has(info.key) && !usedBackends.has(info.backend)) || pick(info => !usedModels.has(info.key)) || pick(null);
    if (solver) { used.add(solver.id); remember(solver, label); }
    const solverInfo = solver && infos.get(solver.id);
    let challenger = solver ? (pick(info => info.key !== solverInfo.key && info.backend !== solverInfo.backend) || pick(info => info.key !== solverInfo.key)) : null;
    if (challenger) { used.add(challenger.id); remember(challenger, 'team ' + (index + 1) + ' challenger'); }
    teams.push({ solver, challenger });
  }
  const synthesis = pick(info => !usedModels.has(info.key) && !usedBackends.has(info.backend)) || pick(null);
  if (synthesis) remember(synthesis, 'synthesis');
  if (!bots.length) warnings.push('No non-manager bots are available. Every bot choice must be made manually before review.');
  if (!synthesis) warnings.push('No unused non-manager bot remains for synthesis; choose one explicitly.');
  function blindTask(index) {
    return 'Independent team ' + (index + 1) + ' assignment. Work only from this prompt; do not inspect, wait for, or use output from any other team.\n\nMission:\n' + text(mission).trim() + '\n\nReturn sections labeled exactly: assumptions, approach, implementation, risks.';
  }
  const steps = [], finals = [];
  teams.forEach((team, index) => {
    const solveId = 'team-' + (index + 1) + '-solve';
    steps.push({ id: solveId, bot_id: team.solver ? team.solver.id : '', after: [], checks: ['assumptions', 'risks'], review: false, task: blindTask(index) });
    let finalId = solveId;
    if (team.challenger) {
      finalId = 'team-' + (index + 1) + '-challenge';
      steps.push({
        id: finalId, bot_id: team.challenger.id, after: [solveId], checks: ['challenges', 'risks'], review: false,
        task: 'Challenge the solver output passed to you within independent team ' + (index + 1) + '. Stay blind to every other team. Return sections labeled exactly: assumptions, challenges, risks.'
      });
    }
    finals.push(finalId);
  });
  steps.push({
    id: 'synthesis', bot_id: synthesis ? synthesis.id : '', after: finals, checks: ['recommendation', 'risks'], review: !!manualReview,
    task: 'Synthesize the independent competing team outputs passed to you. Compare evidence, resolve conflicts, and return sections labeled exactly: recommendation, tradeoffs, risks, next steps.'
  });
  return {
    teams: teams.map((team, index) => ({
      index: index + 1,
      solver: team.solver ? { id: team.solver.id, name: team.solver.name || team.solver.id, model: infos.get(team.solver.id) } : null,
      challenger: team.challenger ? { id: team.challenger.id, name: team.challenger.name || team.challenger.id, model: infos.get(team.challenger.id) } : null
    })),
    synthesis: synthesis ? { id: synthesis.id, name: synthesis.name || synthesis.id, model: infos.get(synthesis.id) } : null,
    warnings: unique(warnings), overlaps, plan: { title: 'Diverse independent implementation mission', steps }
  };
}
function listValue(value) {
  const raw = Array.isArray(value) ? value : text(value).split(/[,;\n]/);
  return unique(raw.map(item => text(item).trim()).filter(Boolean)).slice(0, MAX_ITEMS);
}
function cleanPlan(plan) {
  return {
    parallel: Math.min(4,plan?.parallel||2), title: text(plan && plan.title || 'Untitled mission').slice(0, 120),
    steps: ((plan && plan.steps) || []).slice(0, MAX_ITEMS).map((step, index) => ({
      id: text(step && step.id || 'step-' + (index + 1)), bot_id: text(step && step.bot_id || ''),
      task: text(step && step.task || ''), after: listValue(step && step.after), checks: listValue(step && step.checks), review: !!(step && step.review)
    }))
  };
}
function validatePlan(plan, roster) {
  const cleaned = cleanPlan(plan), errors = [], validBots = new Set(botsOf(roster).map(bot => bot.id));
  if (!cleaned.title.trim()) errors.push('Mission title is empty.');
  if (!cleaned.steps.length) errors.push('Mission has no steps.');
  if (cleaned.steps.length > MAX_ITEMS) errors.push('Mission exceeds 20 steps.');
  const ids = new Set();
  cleaned.steps.forEach((step, index) => {
    if (!/^[A-Za-z0-9-]+$/.test(step.id)) errors.push('Step ' + (index + 1) + ' id must use only letters, numbers, and hyphens.');
    if (ids.has(step.id)) errors.push('Duplicate step id ' + step.id + '.');
    ids.add(step.id);
    if (!step.bot_id) errors.push('Step ' + step.id + ' needs a bot choice.');
    else if (!validBots.has(step.bot_id)) errors.push('Step ' + step.id + ' uses a bot that is not an actual non-manager roster bot.');
    if (!step.task.trim()) errors.push('Step ' + step.id + ' has an empty task.');
  });
  cleaned.steps.forEach(step => step.after.forEach(parent => {
    if (parent === step.id) errors.push('Step ' + step.id + ' depends on itself.');
    else if (!ids.has(parent)) errors.push('Step ' + step.id + ' depends on missing step ' + parent + '.');
  }));
  return unique(errors);
}

const SAMPLE_ROSTER = {
  manager_id: 'manager',
  bots: [
    { id: 'ada', name: 'Ada', role: 'Frontend accessibility specialist', instructions: 'Builds and repairs accessible vanilla JavaScript forms, CSS, browser UI, and Playwright checks.', model_profile_id: 'ui-fast', allowed_builtin_tools: ['git', 'shell'], allowed_mcp_servers: ['playwright'], is_manager: false },
    { id: 'grace', name: 'Grace', role: 'Backend database engineer', instructions: 'Designs postgres schema, migrations, search APIs, rollback runbooks, and SQL performance work.', model_profile_id: 'deep-reasoner', allowed_builtin_tools: ['git', 'shell', 'postgres'], allowed_mcp_servers: [], is_manager: false },
    { id: 'linus', name: 'Linus', role: 'Test and release engineer', instructions: 'Debugs flaky shell tests, CI release failures, git history, and build tooling.', model_profile_id: 'small-fast', allowed_builtin_tools: ['git', 'shell'], allowed_mcp_servers: [], is_manager: false },
    { id: 'synth', name: 'Synthesis', role: 'Architecture synthesizer', instructions: 'Compares independent implementation proposals, resolves tradeoffs, and writes concise recommendations.', model_profile_id: 'deep-reasoner-2', allowed_builtin_tools: [], allowed_mcp_servers: [], is_manager: false }
  ],
  assignments: [
    { id: 'sample-a1', bot_id: 'ada', bot_name: 'Ada', chat_id: 'sample-chat', status: 'completed', task: 'fix accessible form validation', result: 'Completed accessible validation repair with Playwright evidence.', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-02T00:00:00Z' },
    { id: 'sample-a2', bot_id: 'linus', bot_name: 'Linus', chat_id: 'sample-chat', status: 'active', task: 'stabilize shell release tests', result: '', created_at: '2026-01-03T00:00:00Z', updated_at: '2026-01-03T00:00:00Z' },
    { id: 'sample-a3', bot_id: 'grace', bot_name: 'Grace', chat_id: 'sample-chat', status: 'completed', task: 'postgres search migration', result: 'Completed postgres search migration and rollback notes.', created_at: '2026-01-02T00:00:00Z', updated_at: '2026-01-04T00:00:00Z' },
    { id: 'sample-a4', bot_id: 'grace', bot_name: 'Grace', chat_id: 'sample-chat', status: 'active', task: 'optimize sql indexes', result: '', created_at: '2026-01-04T00:00:00Z', updated_at: '2026-01-04T00:00:00Z' }
  ]
};
const SAMPLE_MODELS = [
  { id: 'ui-fast', name: 'UI fast', model: 'alpha/ui-fast', context: 128000, max_tokens: 8192, selected: false },
  { id: 'deep-reasoner', name: 'Deep reasoner', model: 'beta/deep-reasoner', context: 200000, max_tokens: 16384, selected: true },
  { id: 'small-fast', name: 'Small fast', model: 'gamma/small-fast', context: 64000, max_tokens: 4096, selected: false },
  { id: 'deep-reasoner-2', name: 'Diverse reasoner', model: 'delta/deep-reasoner', context: 200000, max_tokens: 16384, selected: false }
];
function clone(value) { return JSON.parse(JSON.stringify(value)); }

const engine = {
  words, normalizeTools, parseWorkItems, rankBots, optimizeTeam, simulateOutage, balanceQueue,
  buildDiversityPlan, validatePlan, cleanPlan, modelInfo,
  sampleRoster: () => clone(SAMPLE_ROSTER), sampleModels: () => clone(SAMPLE_MODELS)
};

function el(tag, className, content) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (content != null) node.textContent = content;
  return node;
}
function add(parent, tag, className, content) { const node = el(tag, className, content); parent.appendChild(node); return node; }
function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
function button(labelText, onClick, primary) {
  const control = el('button', primary ? 'primary' : '', labelText);
  control.type = 'button'; control.addEventListener('click', onClick); return control;
}
function input(value, placeholder, type) {
  const control = el('input'); control.type = type || 'text'; control.value = value || ''; control.placeholder = placeholder || ''; return control;
}
function area(value, placeholder, rows) {
  const control = el('textarea'); control.value = value || ''; control.placeholder = placeholder || ''; control.rows = rows || 4; return control;
}
function labeled(labelText, control) {
  const label = el('label', 'stack'); add(label, 'span', 'muted', labelText); label.appendChild(control); return label;
}
function liveRoster(ctx) { return ctx && ctx.roster && Array.isArray(ctx.roster.bots) ? ctx.roster : { bots: [], assignments: [] }; }
function botSelect(roster, current, emptyLabel) {
  const select = el('select');
  const empty = el('option', '', emptyLabel || 'Choose bot'); empty.value = ''; select.appendChild(empty);
  botsOf(roster).forEach(bot => {
    const option = el('option', '', (bot.name || bot.id) + ' (' + bot.id + ')'); option.value = bot.id; select.appendChild(option);
  });
  select.value = current || ''; return select;
}
function sampleBanner(parent) {
  add(parent, 'div', 'warn', 'Simulated sample data. It demonstrates the workflow only and cannot be submitted as a mission.');
}
function outputActions(parent, ctx, summary, filename) {
  const row = add(parent, 'div', 'row');
  row.appendChild(button('Copy summary', () => ctx.copy(summary)));
  row.appendChild(button('Put in composer', () => ctx.put(summary)));
  row.appendChild(button('Download summary', () => ctx.download(filename || 'routing-summary.txt', summary)));
}
function planEditor(parent, ctx, sourcePlan, roster, blocked) {
  const plan = cleanPlan(sourcePlan), box = add(parent, 'div', 'card');
  add(box, 'h4', null, 'Editable mission plan');
  if (blocked) add(box, 'div', 'warn', 'Sample-derived plans are reviewable as structure only. Rebuild with the live roster before opening a mission review.');
  const list = add(box, 'div', 'stack');
  plan.steps.forEach((step, index) => {
    const card = add(list, 'div', 'card');
    add(card, 'div', 'muted', 'Step ' + (index + 1) + ': ' + step.id);
    const row = add(card, 'div', 'row');
    const select = botSelect(roster, step.bot_id, 'Choose bot');
    select.addEventListener('change', () => { step.bot_id = select.value; });
    row.appendChild(labeled('Bot', select));
    const afterInput = input(step.after.join(','), 'prerequisite step ids');
    afterInput.addEventListener('input', () => { step.after = listValue(afterInput.value); });
    row.appendChild(labeled('After', afterInput));
    const checksInput = input(step.checks.join(','), 'required result substrings');
    checksInput.addEventListener('input', () => { step.checks = listValue(checksInput.value); });
    row.appendChild(labeled('Checks', checksInput));
    const reviewLabel = el('label', 'row');
    const reviewBox = el('input'); reviewBox.type = 'checkbox'; reviewBox.checked = step.review;
    reviewBox.addEventListener('change', () => { step.review = reviewBox.checked; });
    reviewLabel.appendChild(reviewBox); reviewLabel.appendChild(el('span', null, 'human review'));
    row.appendChild(reviewLabel);
    const taskInput = area(step.task, 'worker task', 4);
    taskInput.addEventListener('input', () => { step.task = taskInput.value; });
    card.appendChild(labeled('Task', taskInput));
  });
  const errorsBox = add(box, 'div', 'bad');
  const actions = add(box, 'div', 'row');
  const review = button('Review mission', () => {
    const errors = validatePlan(plan, roster);
    errorsBox.textContent = errors.join(' ');
    if (errors.length) { ctx.note('Mission plan needs attention before review.'); return; }
    errorsBox.textContent = '';
    ctx.note('Opening editable mission review. Nothing launches automatically.');
    try { ctx.fleet(cleanPlan(plan)); } catch (error) { ctx.note('Mission review failed: ' + (error && error.message || error)); }
  }, true);
  if (blocked) review.disabled = true;
  actions.appendChild(review);
  actions.appendChild(button('Copy plan JSON', () => ctx.copy(JSON.stringify(cleanPlan(plan), null, 2))));
  actions.appendChild(button('Download plan JSON', () => ctx.download('routing-plan.json', JSON.stringify(cleanPlan(plan), null, 2))));
  return { plan };
}
function short(textValue, length) { const value = text(textValue).replace(/\s+/g, ' ').trim(); return value.length > length ? value.slice(0, length - 1) + '…' : value; }
function statusClass(status) { return status === 'stable' ? 'good' : status === 'fallback' || status === 'newly-routable' ? 'warn' : 'bad'; }

function mountRouter(root, ctx) {
  clear(root);
  const live = liveRoster(ctx), state = { exclude: new Set(), override: '', sample: false };
  add(root, 'p', 'muted', 'Rank non-manager bots for one task using role and instruction overlap, hard tool requirements, validated recent completions, active load, exclusions, and explicit override.');
  const taskInput = area('', 'Describe the task. You can paste a patch or file excerpts here.', 7);
  root.appendChild(labeled('Task', taskInput));
  const toolsInput = input('', 'hard required tools, comma separated');
  root.appendChild(labeled('Required tools', toolsInput));
  const controls = add(root, 'div', 'card');
  const actions = add(root, 'div', 'row');
  const out = add(root, 'div', 'stack');
  function renderControls(roster) {
    clear(controls);
    const row = add(controls, 'div', 'row');
    const select = botSelect(roster, state.override, 'No override');
    select.addEventListener('change', () => { state.override = select.value; });
    row.appendChild(labeled('Override', select));
    botsOf(roster).slice(0, 12).forEach(bot => {
      const label = el('label', 'row'), box = el('input');
      box.type = 'checkbox'; box.checked = state.exclude.has(bot.id);
      box.addEventListener('change', () => { box.checked ? state.exclude.add(bot.id) : state.exclude.delete(bot.id); });
      label.appendChild(box); label.appendChild(el('span', null, 'exclude ' + (bot.name || bot.id))); row.appendChild(label);
    });
    add(controls, 'div', 'muted', 'Tool matching is exact or short-name containment; treat borderline matches as a heuristic.');
  }
  function render() {
    const roster = state.sample ? engine.sampleRoster() : live;
    renderControls(roster); clear(out);
    if (state.sample) sampleBanner(out);
    if (!taskInput.value.trim()) { add(out, 'div', 'muted', 'Enter a task or use the sample.'); return; }
    const result = engine.rankBots(roster, taskInput.value, toolsInput.value, { excludeIds: Array.from(state.exclude), overrideBotId: state.override });
    result.warnings.forEach(message => add(out, 'div', 'warn', message));
    const selected = result.selected;
    const summary = add(out, 'div', 'card');
    add(summary, 'h4', null, selected ? 'Recommended: ' + selected.name + ' — score ' + selected.score : 'No eligible recommendation');
    add(summary, 'div', selected && selected.eligible ? 'good' : 'warn', selected ? selected.reasons.join('; ') : 'Adjust hard requirements, exclusions, or override explicitly.');
    const grid = add(out, 'div', 'grid');
    result.rows.slice(0, 10).forEach(row => {
      const card = add(grid, 'div', 'card');
      add(card, 'h4', null, row.name + ' — score ' + row.score + (selected && selected.bot_id === row.bot_id ? ' (selected)' : ''));
      add(card, 'div', row.eligible ? 'good' : 'bad', row.eligible ? 'eligible' : row.excluded ? 'excluded' : 'not eligible');
      add(card, 'div', 'muted', 'skill ' + row.breakdown.skill + ', tools ' + row.breakdown.tools + ', experience ' + row.breakdown.experience + ', load penalty ' + row.breakdown.loadPenalty + ', missing penalty ' + row.breakdown.missingPenalty);
      add(card, 'div', null, row.reasons.join('; '));
      if (row.experience.evidence.length) add(card, 'div', 'muted', 'validated recent work: ' + row.experience.evidence.join(' | '));
      card.appendChild(button('Use as override', () => { state.override = row.bot_id; render(); }));
    });
    const plan = {
      title: 'Route: ' + short(taskInput.value, 70),
      steps: [{ id: 'routed-task', bot_id: selected ? selected.bot_id : '', after: [], checks: [], review: true, task: taskInput.value.trim() + '\n\nReport implementation details, verification, and remaining risk.' }]
    };
    planEditor(out, ctx, plan, live, state.sample);
    const lines = ['Routing recommendation', 'Task: ' + short(taskInput.value, 160), 'Selected: ' + (selected ? selected.name + ' score ' + selected.score : 'none'), 'Hard tools: ' + (result.requiredTools.join(', ') || 'none')];
    outputActions(out, ctx, lines.join('\n'), 'routing-recommendation.txt');
  }
  actions.appendChild(button('Rank bots', render, true));
  actions.appendChild(button('Sample task', () => {
    taskInput.value = 'Repair accessible vanilla JavaScript form validation and add Playwright evidence.';
    toolsInput.value = 'playwright,git'; state.sample = true; render();
  }));
  actions.appendChild(button('Use live roster', () => { state.sample = false; render(); }));
  if (typeof ctx.files === 'function') actions.appendChild(button('Add selected files', () => {
    ctx.files().then(files => {
      if (!files.length) { ctx.note('File selection cancelled.'); return; }
      const excerpt = files.slice(0, 5).map(file => file.path + '\n' + text(file.content).slice(0, 1200)).join('\n\n');
      taskInput.value = (taskInput.value.trim() + '\n\nRelevant files:\n' + excerpt).trim();
      ctx.note('Added selected file excerpts to the task draft.');
    }).catch(error => ctx.note('File selection failed: ' + (error && error.message || error)));
  }));
  if (typeof ctx.git === 'function') actions.appendChild(button('Add workspace patch', () => {
    ctx.git().then(patch => {
      if (!text(patch).trim()) { ctx.note('No tracked unstaged patch is available; paste context manually if needed.'); return; }
      const truncated = text(patch).length > 6000;
      taskInput.value = (taskInput.value.trim() + '\n\nWorkspace patch:\n' + text(patch).slice(0, 6000)).trim();
      ctx.note(truncated ? 'Workspace patch added, truncated to 6000 characters.' : 'Workspace patch added.');
    }).catch(error => ctx.note('Could not read workspace patch; paste it manually. ' + (error && error.message || error)));
  }));
  renderControls(live);
}

function mountOptimizer(root, ctx) {
  clear(root);
  const live = liveRoster(ctx), state = { sample: false };
  add(root, 'p', 'muted', 'Cover editable deliverables with a small specialist team. Repeated use of one bot is chained, so nobody is double-booked concurrently.');
  const deliverables = area('', 'One deliverable per line. Optional suffix: | tools: postgres,git', 8);
  root.appendChild(labeled('Deliverables', deliverables));
  const actions = add(root, 'div', 'row'), out = add(root, 'div', 'stack');
  function render() {
    const roster = state.sample ? engine.sampleRoster() : live;
    clear(out); if (state.sample) sampleBanner(out);
    const items = engine.parseWorkItems(deliverables.value);
    if (!items.length) { add(out, 'div', 'muted', 'Enter at least one deliverable.'); return; }
    const result = engine.optimizeTeam(roster, items);
    const summary = add(out, 'div', 'card');
    add(summary, 'h4', null, 'Team size ' + result.team.length + ' across ' + items.length + ' deliverable(s)');
    add(summary, 'div', result.missingSkills.length ? 'warn' : 'good', result.missingSkills.length ? 'Missing skills: ' + result.missingSkills.join(', ') : 'All extracted capabilities have some roster coverage.');
    add(summary, 'div', 'muted', result.note);
    const grid = add(out, 'div', 'grid');
    result.team.forEach(member => {
      const card = add(grid, 'div', 'card');
      add(card, 'h4', null, member.name);
      add(card, 'div', 'muted', member.role || 'no role supplied');
      add(card, 'div', null, 'covers: ' + member.covers.slice(0, 10).join(', '));
      if (member.activeLoad) add(card, 'div', 'warn', member.activeLoad + ' active assignment(s) already present');
    });
    result.assignments.forEach(assignment => {
      const card = add(out, 'div', 'card');
      add(card, 'h4', null, short(assignment.item.task, 90));
      add(card, 'div', assignment.bot_id ? 'good' : 'bad', assignment.bot_id ? 'Assigned to ' + assignment.bot_name + '; chain position ' + assignment.chainIndex : 'No covering specialist; choose a bot in the plan.');
    });
    planEditor(out, ctx, result.plan, live, state.sample);
    outputActions(out, ctx, 'Team optimizer\nTeam: ' + result.team.map(m => m.name).join(', ') + '\nMissing skills: ' + (result.missingSkills.join(', ') || 'none'), 'team-optimizer.txt');
  }
  actions.appendChild(button('Optimize team', render, true));
  actions.appendChild(button('Sample deliverables', () => {
    deliverables.value = 'Build accessible vanilla JavaScript form validation | tools: playwright,git\nAdd postgres-backed project search API | tools: postgres,git\nRepair flaky shell release tests | tools: shell,git\nWrite postgres rollback runbook | tools: postgres';
    state.sample = true; render();
  }));
  actions.appendChild(button('Use live roster', () => { state.sample = false; render(); }));
}

function mountBusFactor(root, ctx) {
  clear(root);
  const live = liveRoster(ctx), state = { sample: false };
  add(root, 'p', 'muted', 'Remove selected bots, tools, or model profiles, compare original routes with fallback routes, and turn survivable work into a recovery plan.');
  const workInput = area('', 'One work item per line. Optional suffix: | tools: postgres', 7);
  root.appendChild(labeled('Work to protect', workInput));
  const row = add(root, 'div', 'row');
  const botInput = input('', 'bot ids, comma separated'); row.appendChild(labeled('Outage bots', botInput));
  const toolInput = input('', 'tools, comma separated'); row.appendChild(labeled('Outage tools', toolInput));
  const profileInput = input('', 'model profile ids'); row.appendChild(labeled('Outage profiles', profileInput));
  add(root, 'div', 'muted', 'Live non-manager bots: ' + (botsOf(live).map(bot => bot.id).join(', ') || 'none'));
  const actions = add(root, 'div', 'row'), out = add(root, 'div', 'stack');
  function render() {
    const roster = state.sample ? engine.sampleRoster() : live;
    clear(out); if (state.sample) sampleBanner(out);
    const items = engine.parseWorkItems(workInput.value);
    if (!items.length) { add(out, 'div', 'muted', 'Enter work items to simulate.'); return; }
    const result = engine.simulateOutage(roster, items, { botIds: normalizeTools(botInput.value), tools: toolInput.value, profiles: profileInput.value });
    const summary = add(out, 'div', 'card');
    add(summary, 'h4', null, 'Before: ' + result.originalBotCount + ' bots; after outage: ' + result.degradedBotCount + ' bots');
    add(summary, 'div', null, 'stable ' + (result.counts.stable || 0) + ', fallback ' + (result.counts.fallback || 0) + ', broken ' + (result.counts.broken || 0) + ', unroutable ' + (result.counts.unroutable || 0));
    result.rows.forEach(rowData => {
      const card = add(out, 'div', 'card');
      add(card, 'h4', null, short(rowData.item.task, 90));
      add(card, 'div', statusClass(rowData.status), rowData.status);
      const before = rowData.before ? rowData.before.name + ' score ' + rowData.before.score : 'none';
      const after = rowData.after ? rowData.after.name + ' score ' + rowData.after.score : 'none';
      add(card, 'div', null, 'before: ' + before + ' → after: ' + after);
      if (rowData.after && rowData.after.missingTools.length) add(card, 'div', 'bad', 'missing after outage: ' + rowData.after.missingTools.join(', '));
    });
    planEditor(out, ctx, result.plan, live, state.sample);
    outputActions(out, ctx, 'Bus factor simulation\n' + result.rows.map(rowData => rowData.status + ': ' + rowData.item.task + ' — ' + (rowData.before ? rowData.before.name : 'none') + ' -> ' + (rowData.after ? rowData.after.name : 'none')).join('\n'), 'bus-factor.txt');
  }
  actions.appendChild(button('Simulate outage', render, true));
  actions.appendChild(button('Sample outage', () => {
    workInput.value = 'Repair accessible form validation | tools: playwright\nShip postgres search migration | tools: postgres\nStabilize shell release tests | tools: shell';
    botInput.value = 'grace'; toolInput.value = ''; profileInput.value = ''; state.sample = true; render();
  }));
  actions.appendChild(button('Use live roster', () => { state.sample = false; render(); }));
}

function activeTasks(roster) {
  return assignmentsOf(roster).filter(a => a.status === 'active').slice(0, MAX_ITEMS).map(a => ({ id: a.id, task: a.task || 'untitled active task', bot_id: a.bot_id || '', duration: 30, weight: 5 }));
}
function mountQueue(root, ctx) {
  clear(root);
  const live = liveRoster(ctx), state = { sample: false, rows: activeTasks(live) };
  add(root, 'p', 'muted', 'Rebalance active work into bot lanes. Durations are editable estimates; lane order is enforceable, while global concurrency remains a review constraint.');
  const capInput = input('2', 'maximum concurrent tasks', 'number'); capInput.min = '1'; capInput.max = '8';
  root.appendChild(labeled('Global concurrency cap', capInput));
  const rowsBox = add(root, 'div', 'stack'), actions = add(root, 'div', 'row'), out = add(root, 'div', 'stack');
  function renderRows() {
    const roster = state.sample ? engine.sampleRoster() : live;
    clear(rowsBox);
    if (!state.rows.length) add(rowsBox, 'div', 'muted', 'No active queue items. Add one manually or load live active work.');
    state.rows.forEach(rowData => {
      const card = add(rowsBox, 'div', 'card'), row = add(card, 'div', 'row');
      add(row, 'span', 'muted', short(rowData.id, 24));
      const taskEdit = input(rowData.task, 'task'); taskEdit.addEventListener('input', () => { rowData.task = taskEdit.value; });
      row.appendChild(labeled('Task', taskEdit));
      const botEdit = botSelect(roster, rowData.bot_id, 'unassigned'); botEdit.addEventListener('change', () => { rowData.bot_id = botEdit.value; });
      row.appendChild(labeled('Current bot', botEdit));
      const duration = input(rowData.duration, 'minutes', 'number'); duration.min = '1'; duration.max = '480';
      duration.addEventListener('input', () => { rowData.duration = duration.value; }); row.appendChild(labeled('Minutes', duration));
      const weight = input(rowData.weight, '1-10', 'number'); weight.min = '1'; weight.max = '10';
      weight.addEventListener('input', () => { rowData.weight = weight.value; }); row.appendChild(labeled('Weight', weight));
    });
  }
  function render() {
    const roster = state.sample ? engine.sampleRoster() : live;
    clear(out); if (state.sample) sampleBanner(out);
    const result = engine.balanceQueue(roster, state.rows, capInput.value);
    result.errors.forEach(message => add(out, 'div', 'bad', message));
    if (!result.errors.length) {
      const summary = add(out, 'div', 'card');
      add(summary, 'h4', null, 'Makespan ' + result.makespan + ' minutes with cap ' + result.cap);
      add(summary, 'div', result.moved ? 'warn' : 'good', result.moved + ' task(s) would move lanes.');
      add(summary, 'div', 'muted', 'Heuristic: heavier work is placed first, with preference for the current lane and matching skills.');
      result.schedule.forEach(job => {
        const card = add(out, 'div', 'card');
        add(card, 'h4', null, job.start + '–' + job.end + ' min: ' + short(job.task, 80));
        add(card, 'div', job.moved ? 'warn' : 'good', 'lane ' + job.lane + (job.moved ? ' (moved)' : ' (unchanged)') + ', weight ' + job.weight);
      });
      planEditor(out, ctx, result.plan, live, state.sample);
      outputActions(out, ctx, 'Queue balance\nMakespan: ' + result.makespan + ' minutes\n' + result.schedule.map(job => job.start + '-' + job.end + ' ' + job.lane + ': ' + job.task).join('\n'), 'queue-balance.txt');
    }
  }
  actions.appendChild(button('Load live active tasks', () => { state.sample = false; state.rows = activeTasks(live); renderRows(); ctx.note('Loaded ' + state.rows.length + ' live active task(s).'); }));
  actions.appendChild(button('Add manual item', () => { state.rows.push({ id: 'manual-' + (state.rows.length + 1), task: '', bot_id: '', duration: 30, weight: 5 }); renderRows(); }));
  actions.appendChild(button('Sample queue', () => {
    state.sample = true;
    state.rows = [
      { id: 'sample-q1', task: 'stabilize shell release tests', bot_id: 'linus', duration: 45, weight: 8 },
      { id: 'sample-q2', task: 'postgres search migration', bot_id: 'grace', duration: 60, weight: 7 },
      { id: 'sample-q3', task: 'accessible form validation repair', bot_id: 'ada', duration: 30, weight: 6 },
      { id: 'sample-q4', task: 'write rollback runbook', bot_id: 'grace', duration: 25, weight: 4 }
    ];
    renderRows(); render();
  }));
  actions.appendChild(button('Balance queue', render, true));
  renderRows();
}

function mountDiversity(root, ctx) {
  clear(root);
  const live = liveRoster(ctx), liveModels = (ctx && ctx.models) || [], state = { sample: false };
  add(root, 'p', 'muted', 'Construct blind independent teams and a synthesis step. Model and backend reuse is flagged rather than hidden.');
  const mission = area('', 'Describe the implementation or design mission.', 6);
  root.appendChild(labeled('Mission', mission));
  const row = add(root, 'div', 'row');
  const count = input('2', '2-4', 'number'); count.min = '2'; count.max = '4'; row.appendChild(labeled('Competing teams', count));
  const reviewLabel = el('label', 'row'), reviewBox = el('input'); reviewBox.type = 'checkbox'; reviewBox.checked = true;
  reviewLabel.appendChild(reviewBox); reviewLabel.appendChild(el('span', null, 'manual review after synthesis')); row.appendChild(reviewLabel);
  const actions = add(root, 'div', 'row'), out = add(root, 'div', 'stack');
  function render() {
    const roster = state.sample ? engine.sampleRoster() : live;
    const models = state.sample ? engine.sampleModels() : liveModels;
    clear(out); if (state.sample) sampleBanner(out);
    if (!mission.value.trim()) { add(out, 'div', 'muted', 'Enter a mission first.'); return; }
    const result = engine.buildDiversityPlan(roster, models, mission.value, count.value, reviewBox.checked);
    result.warnings.forEach(message => add(out, 'div', 'warn', message));
    const grid = add(out, 'div', 'grid');
    result.teams.forEach(team => {
      const card = add(grid, 'div', 'card');
      add(card, 'h4', null, 'Independent team ' + team.index);
      add(card, 'div', null, 'solver: ' + (team.solver ? team.solver.name + ' — ' + team.solver.model.label + ' / ' + team.solver.model.backend : 'choose manually'));
      add(card, 'div', 'muted', 'challenger: ' + (team.challenger ? team.challenger.name + ' — ' + team.challenger.model.label + ' / ' + team.challenger.model.backend : 'none available'));
    });
    const synth = add(out, 'div', 'card');
    add(synth, 'h4', null, 'Synthesis');
    add(synth, 'div', result.synthesis ? 'good' : 'warn', result.synthesis ? result.synthesis.name + ' — ' + result.synthesis.model.label + ' / ' + result.synthesis.model.backend : 'No unused synthesis bot; choose one in the plan.');
    planEditor(out, ctx, result.plan, live, state.sample);
    outputActions(out, ctx, 'Model diversity\nTeams: ' + result.teams.map(team => 'team ' + team.index + ' solver ' + (team.solver ? team.solver.name : 'unassigned')).join('; ') + '\nWarnings: ' + (result.warnings.join('; ') || 'none'), 'model-diversity.txt');
  }
  actions.appendChild(button('Construct teams', render, true));
  actions.appendChild(button('Sample mission', () => {
    mission.value = 'Design a safe incremental migration for the local AI coding harness routing layer, including rollback and verification.';
    state.sample = true; render();
  }));
  actions.appendChild(button('Use live roster', () => { state.sample = false; render(); }));
}

const suite = {
  id: 'routing',
  title: 'Bot routing and mission planning',
  tools: [
    { id: 'routing-1', title: 'Task router', description: 'Rank bots by skills, hard tools, validated experience, load, exclusions, and override.', mount: mountRouter },
    { id: 'routing-2', title: 'Team optimizer', description: 'Cover deliverables with a small specialist team without concurrent double booking.', mount: mountOptimizer },
    { id: 'routing-3', title: 'Bus factor simulator', description: 'Compare routes before and after bot, tool, or model-profile outages.', mount: mountBusFactor },
    { id: 'routing-4', title: 'Queue balancer', description: 'Rebalance active tasks with editable durations, weights, concurrency, and lane chains.', mount: mountQueue },
    { id: 'routing-5', title: 'Model diversity', description: 'Build blind competing teams, detect model overlap, and synthesize the results.', mount: mountDiversity }
  ],
  engine
};

if (typeof window !== 'undefined' && window.McLab && typeof window.McLab.register === 'function') window.McLab.register(suite);
if (typeof module !== 'undefined' && module.exports) module.exports = suite;

})();

