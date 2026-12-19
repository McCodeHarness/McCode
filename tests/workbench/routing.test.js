'use strict';

const assert = require('node:assert/strict');

global.window = { McLab: { register: suite => { global.s = suite; } } };
require('../../web/lab/routing.js');

const suite = global.s;
const engine = suite.engine;

assert.equal(suite.id, 'routing');
assert.deepEqual(suite.tools.map(tool => tool.id), ['routing-1', 'routing-2', 'routing-3', 'routing-4', 'routing-5']);
assert.equal(typeof engine.rankBots, 'function');

function rosterFixture() {
  return {
    manager_id: 'manager',
    bots: [
      {
        id: 'ui', name: 'UI bot', role: 'frontend accessibility specialist',
        instructions: 'repair accessible vanilla javascript form validation with playwright evidence',
        model_profile_id: 'm1', allowed_builtin_tools: ['git', 'shell'], allowed_mcp_servers: ['playwright'], is_manager: false
      },
      {
        id: 'db', name: 'DB bot', role: 'backend database engineer',
        instructions: 'build postgres migration sql search api rollback runbook',
        model_profile_id: 'm2', allowed_builtin_tools: ['git', 'shell', 'postgres'], allowed_mcp_servers: [], is_manager: false
      },
      {
        id: 'tester', name: 'Test bot', role: 'test release engineer',
        instructions: 'stabilize shell release tests and debug flaky ci',
        model_profile_id: 'm3', allowed_builtin_tools: ['git', 'shell'], allowed_mcp_servers: [], is_manager: false
      },
      { id: 'manager', name: 'Manager', role: 'manager', instructions: 'coordinates', model_profile_id: 'm4', allowed_builtin_tools: [], allowed_mcp_servers: [], is_manager: true }
    ],
    assignments: [
      { id: 'done-1', bot_id: 'ui', bot_name: 'UI bot', chat_id: 'c1', status: 'completed', task: 'repair accessible form validation', result: 'completed validation repair with playwright evidence', created_at: '2026-01-01T00:00:00Z', updated_at: '2026-01-03T00:00:00Z' },
      { id: 'active-1', bot_id: 'db', bot_name: 'DB bot', chat_id: 'c1', status: 'active', task: 'sql index tuning', result: '', created_at: '2026-01-02T00:00:00Z', updated_at: '2026-01-02T00:00:00Z' }
    ]
  };
}

// routing-1: skill/tool/experience routing, exclusions, overrides, and failure cases.
{
  const roster = rosterFixture();
  const task = 'repair accessible vanilla javascript form validation and add playwright evidence';
  const ranked = engine.rankBots(roster, task, ['playwright', 'git'], {});
  assert.equal(ranked.selected.bot_id, 'ui');
  const ui = ranked.rows.find(row => row.bot_id === 'ui');
  assert.equal(ui.eligible, true);
  assert(ui.breakdown.skill > 0);
  assert.equal(ui.breakdown.tools, 12);
  assert(ui.breakdown.experience > 0);
  assert(ui.experience.evidence.length > 0);

  const databaseRoute = engine.rankBots(roster, 'build postgres migration', ['postgres'], {});
  assert.equal(databaseRoute.selected.bot_id, 'db');
  assert(databaseRoute.rows.find(row => row.bot_id === 'ui').missingTools.includes('postgres'));

  const excluded = engine.rankBots(roster, 'build postgres migration', ['postgres'], { excludeIds: ['db'] });
  assert.notEqual(excluded.selected && excluded.selected.bot_id, 'db');
  assert(excluded.warnings.length > 0);

  const override = engine.rankBots(roster, 'build postgres migration', ['postgres'], { excludeIds: ['db'], overrideBotId: 'db' });
  assert.equal(override.selected.bot_id, 'db');
  assert.equal(override.selected.eligible, false);
  assert(override.warnings.some(message => message.includes('Override')));

  const empty = engine.rankBots({ bots: [], assignments: [] }, task, [], {});
  assert.equal(empty.selected, null);
  assert(empty.warnings.length > 0);
}

// routing-2: team coverage, chaining, missing skills, and empty-roster failure.
{
  const roster = rosterFixture();
  const items = engine.parseWorkItems('repair accessible form validation | tools: playwright\nbuild postgres migration | tools: postgres');
  assert.equal(items.length, 2);
  assert.deepEqual(items[0].tools, ['playwright']);
  const optimized = engine.optimizeTeam(roster, items);
  assert.equal(optimized.assignments.length, 2);
  assert(optimized.team.some(member => member.id === 'ui'));
  assert(optimized.team.some(member => member.id === 'db'));
  assert.equal(optimized.plan.steps.length, 2);
  assert(optimized.plan.steps.every(step => step.id && step.task.includes('Deliverable:')));

  const byBot = new Map();
  for (const step of optimized.plan.steps) {
    const list = byBot.get(step.bot_id) || [];
    list.push(step); byBot.set(step.bot_id, list);
  }
  for (const steps of byBot.values()) {
    steps.forEach((step, index) => {
      if (index > 0) assert.equal(step.after.length, 1, 'same-bot work must be chained');
    });
  }

  const empty = engine.optimizeTeam({ bots: [], assignments: [] }, items);
  assert.equal(empty.team.length, 0);
  assert(empty.missingSkills.length > 0);
  assert(empty.plan.steps.every(step => step.bot_id === ''));
  const errors = engine.validatePlan(empty.plan, { bots: [], assignments: [] });
  assert(errors.some(message => message.includes('needs a bot choice')));
}

// routing-3: outage fallback, hard tool breakage, and no-outage baseline.
{
  const roster = rosterFixture();
  const items = engine.parseWorkItems('repair accessible form validation\nstabilize shell release tests');
  const baseline = engine.simulateOutage(roster, items, { botIds: [], tools: [], profiles: [] });
  assert.equal(baseline.counts.stable, 2);

  const botOutage = engine.simulateOutage(roster, items, { botIds: ['ui'], tools: [], profiles: [] });
  const affected = botOutage.rows.find(row => row.item.task.includes('accessible'));
  assert.equal(affected.before.bot_id, 'ui');
  assert.equal(affected.status, 'fallback');
  assert(affected.after.bot_id !== 'ui');

  const hardRequirement = engine.parseWorkItems('repair accessible form validation | tools: playwright');
  const toolOutage = engine.simulateOutage(roster, hardRequirement, { botIds: [], tools: ['playwright'], profiles: [] });
  assert.equal(toolOutage.rows[0].status, 'broken');
  assert.equal(toolOutage.rows[0].after, null);
  assert.equal(toolOutage.plan.steps[0].bot_id, '');
}

// routing-4: load balancing, lane serialization, concurrency cap, and invalid input.
{
  const roster = rosterFixture();
  const tasks = [
    { id: 'a', task: 'stabilize shell release tests', bot_id: 'ui', duration: 45, weight: 8 },
    { id: 'b', task: 'build postgres migration', bot_id: 'ui', duration: 60, weight: 7 },
    { id: 'c', task: 'repair accessible form validation', bot_id: 'ui', duration: 30, weight: 6 },
    { id: 'd', task: 'write rollback runbook', bot_id: 'ui', duration: 25, weight: 4 }
  ];
  const balanced = engine.balanceQueue(roster, tasks, 2);
  assert.equal(balanced.errors.length, 0);
  assert.equal(balanced.schedule.length, 4);
  assert(balanced.makespan > 0);
  assert(balanced.cap <= 2);
  assert(balanced.plan.steps.length <= 20);
  for (const job of balanced.schedule) {
    const concurrent = balanced.schedule.filter(other => other.start <= job.start && job.start < other.end).length;
    assert(concurrent <= balanced.cap, 'global concurrency cap exceeded');
  }
  const lanes = new Map();
  for (const job of balanced.schedule) {
    const list = lanes.get(job.lane) || [];
    list.push(job); lanes.set(job.lane, list);
  }
  for (const jobs of lanes.values()) {
    jobs.sort((a, b) => a.start - b.start);
    for (let index = 1; index < jobs.length; index++) assert(jobs[index].start >= jobs[index - 1].end, 'lane overlap');
  }
  const empty = engine.balanceQueue({ bots: [], assignments: [] }, tasks, 2);
  assert(empty.errors.some(message => message.includes('No non-manager bots')));
}

// routing-5: diverse teams, synthesis dependencies, manual review, and overlap detection.
{
  const models = [
    { id: 'm1', name: 'one', model: 'alpha/one' }, { id: 'm2', name: 'two', model: 'beta/two' },
    { id: 'm3', name: 'three', model: 'gamma/three' }, { id: 'm4', name: 'four', model: 'delta/four' },
    { id: 'm5', name: 'five', model: 'epsilon/five' }
  ];
  const roster = {
    bots: ['a', 'b', 'c', 'd', 'e'].map((id, index) => ({
      id, name: id.toUpperCase(), role: 'implementation specialist', instructions: 'migration rollback verification implementation',
      model_profile_id: 'm' + (index + 1), allowed_builtin_tools: [], allowed_mcp_servers: [], is_manager: false
    })), assignments: []
  };
  const result = engine.buildDiversityPlan(roster, models, 'implement migration rollback verification', 2, true);
  assert.equal(result.teams.length, 2);
  assert(result.teams.every(team => team.solver && team.challenger));
  assert(result.synthesis);
  assert.equal(result.overlaps.length, 0);
  assert.equal(result.plan.steps.length, 5);
  const synthesis = result.plan.steps.find(step => step.id === 'synthesis');
  assert.equal(synthesis.review, true);
  assert.equal(synthesis.after.length, 2);
  assert(result.plan.steps.filter(step => step.id.endsWith('-solve')).every(step => step.after.length === 0));
  assert.equal(engine.validatePlan(result.plan, roster).length, 0);

  const overlappingModels = models.map((model, index) => Object.assign({}, model, { model: index < 4 ? 'alpha/model-' + index : 'beta/model-4' }));
  const overlap = engine.buildDiversityPlan(roster, overlappingModels, 'implement migration rollback verification', 2, false);
  assert(overlap.overlaps.length > 0);
  assert(overlap.warnings.some(message => message.includes('overlap')));

  const empty = engine.buildDiversityPlan({ bots: [], assignments: [] }, [], 'anything', 2, false);
  assert(empty.warnings.length > 0);
  assert(empty.plan.steps.some(step => step.bot_id === ''));
  assert(engine.validatePlan(empty.plan, { bots: [], assignments: [] }).length > 0);
}

// Plan cleaning/validation rejects fake or malformed workers instead of substituting them.
{
  const roster = rosterFixture();
  const valid = { title: 'x', steps: [{ id: 'one', bot_id: 'ui', task: 'do work', after: [], checks: [], review: false }] };
  assert.deepEqual(engine.validatePlan(valid, roster), []);
  const invalid = { title: 'x', steps: [{ id: 'bad id', bot_id: 'fake', task: '', after: ['missing'], checks: [], review: false }] };
  const errors = engine.validatePlan(invalid, roster);
  assert(errors.some(message => message.includes('letters, numbers, and hyphens')));
  assert(errors.some(message => message.includes('not an actual non-manager')));
  assert(errors.some(message => message.includes('empty task')));
  assert(errors.some(message => message.includes('missing step')));
}

console.log('routing suite tests passed');

