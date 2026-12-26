'use strict';

const assert = require('node:assert/strict');

global.window = { McLab: { register: s => { global.s = s; } } };
const engine = require('../../web/lab/recovery.js');

function finishShape(plan) {
  assert.equal(typeof plan.title, 'string');
  assert.ok(plan.steps.length >= 1 && plan.steps.length <= 20);
  for (const step of plan.steps) {
    assert.deepEqual(Object.keys(step), ['id', 'bot_id', 'task', 'after', 'checks', 'review']);
    assert.match(step.id, /^[A-Za-z0-9-]+$/);
    assert.ok(Array.isArray(step.after));
    assert.ok(Array.isArray(step.checks));
    assert.equal(typeof step.review, 'boolean');
  }
}

assert.equal(global.s.id, 'recovery');
assert.deepEqual(global.s.tools.map(t => t.id), ['recovery-1', 'recovery-2', 'recovery-3', 'recovery-4', 'recovery-5']);
assert.equal(typeof engine.clusterFailures, 'function');

// 1. Failure clustering and retry missions.
{
  const rows = engine.sampleAssignments();
  const clusters = engine.clusterFailures(rows);
  const tests = clusters.find(c => c.cause === 'test failure');
  assert.ok(tests, 'expected test failure cluster');
  assert.equal(tests.count, 2);
  assert.ok(tests.mitigation.includes('focused reproduction'));
  const failed = rows.filter(a => a.status === 'failed' && /login/.test(a.task));
  const plan = engine.retryPlan(failed, engine.sampleRoster());
  finishShape(plan);
  assert.equal(plan.steps.length, 2);
  assert.equal(plan.steps[0].bot_id, 'builder');
  assert.ok(plan.steps[0].task.includes('Observed failure'));
  assert.equal(plan.steps[0].review, true);
  assert.throws(() => engine.retryPlan([], engine.sampleRoster()), /Select at least one/);
  assert.throws(() => engine.retryPlan(failed, { bots: [] }), /no substitute|Choose a roster bot/);
  const many = Array.from({ length: 21 }, (_, i) => ({ ...failed[0], id: 'f' + i }));
  assert.throws(() => engine.retryPlan(many, engine.sampleRoster()), /no more than 20/);
}

// 2. Abandoned assignment rescue.
{
  const rows = engine.sampleAssignments();
  const analysis = engine.rescueAnalysis(rows, 0.34);
  const stopped = analysis.find(r => r.assignment.id === 's3');
  assert.ok(stopped);
  assert.equal(stopped.outstanding, false);
  assert.equal(stopped.coveredBy.id, 's4');
  const orphan = {
    assignment: { id: 'orphan', bot_id: 'builder', status: 'stopped', task: 'Migrate unique billing ledger', result: 'half done', updated_at: '2024-01-01T00:00:00Z' },
    outstanding: true,
    selected: true,
    overlap: 0
  };
  const plan = engine.rescuePlan([orphan], engine.sampleRoster());
  finishShape(plan);
  assert.equal(plan.steps.length, 1);
  assert.ok(plan.steps[0].task.includes('do not redo completed work'));
  assert.throws(() => engine.rescuePlan([{ ...orphan, selected: false }], engine.sampleRoster()), /Select at least one/);
  assert.throws(() => engine.rescuePlan([orphan], { bots: [] }), /Choose a roster bot/);
}

// 3. Handoff extraction, path evidence, budget, and redaction.
{
  const items = [
    { id: 'h1', selected: true, status: 'completed', task: 'Fix auth', result: 'Fixed src/auth.js\nPassed test/auth.test.js\nContact admin@example.com api_key=abcdef123456' },
    { id: 'h2', selected: true, status: 'completed', task: 'Docs', result: 'Updated docs/api.md\nResult verified' },
    { id: 'h3', selected: false, status: 'completed', task: 'Ignored', result: 'Ignored src/ignored.js' }
  ];
  const handoff = engine.makeHandoff(items, 900, true);
  assert.ok(handoff.text.includes('src/auth.js'));
  assert.ok(handoff.text.includes('docs/api.md'));
  assert.ok(!handoff.text.includes('src/ignored.js'));
  assert.ok(!handoff.text.includes('admin@example.com'));
  assert.ok(!handoff.text.includes('abcdef123456'));
  assert.ok(handoff.used <= handoff.budget + 120, 'header may add small bounded overhead');
  assert.equal(handoff.sections.length, 2);
  assert.throws(() => engine.makeHandoff([{ ...items[0], selected: false }], 900, true), /Select at least one/);
  assert.deepEqual(engine.extractPaths('x src/a/b.js y README.md'), ['src/a/b.js', 'README.md']);
  assert.equal(engine.redact('password: abc123'), 'password: [redacted]');
}

// 4. Regression trends and controlled rerun mission.
{
  const mk = (id, status, minute) => ({
    id, bot_id: 'builder', bot_name: 'Builder', chat_id: 'c', status,
    task: 'Verify billing webhook retry behavior', result: status,
    created_at: new Date(Date.UTC(2024, 0, 1, 0, minute)).toISOString(),
    updated_at: new Date(Date.UTC(2024, 0, 1, 0, minute)).toISOString()
  });
  const report = engine.regressionReport([mk('r1', 'completed', 1), mk('r2', 'completed', 2), mk('r3', 'completed', 3), mk('r4', 'failed', 4), mk('r5', 'stopped', 5)]);
  assert.equal(report.length, 1);
  assert.equal(report[0].direction, 'declining');
  assert.equal(report[0].alert, true);
  assert.equal(report[0].runs, 5);
  assert.equal(report[0].lastStatus, 'stopped');
  assert.equal(engine.regressionReport([mk('x1', 'completed', 1)]).length, 0, 'single runs are not trends');
  const plan = engine.rerunPlan([{ ...report[0], selected: true }], engine.sampleRoster(), 'builder', 'reviewer');
  finishShape(plan);
  assert.equal(plan.steps.length, 2);
  assert.deepEqual(plan.steps.map(s => s.bot_id), ['builder', 'reviewer']);
  assert.throws(() => engine.rerunPlan([], engine.sampleRoster(), 'builder', 'reviewer'), /Select at least one/);
  assert.throws(() => engine.rerunPlan([{ ...report[0], selected: true }], engine.sampleRoster(), 'builder', 'fake'), /real non-manager/);
}

// 5. Nested schema verification and reviewed correction mission.
{
  const schema = JSON.stringify({ paths: {
    summary: { type: 'string', minLength: 10 },
    files: { type: 'array', minItems: 1, maxItems: 5 },
    'metrics.passed': { type: 'boolean', equals: true },
    'metrics.score': { type: 'number', min: 0, max: 10 }
  } });
  const good = JSON.stringify({ summary: 'Completed safely', files: ['a.js'], metrics: { passed: true, score: 8 } });
  assert.deepEqual(engine.validateResult(good, schema), []);
  const bad = JSON.stringify({ summary: 'short', files: [], metrics: { passed: false, score: 99 } });
  const failures = engine.validateResult(bad, schema);
  assert.ok(failures.some(f => f.path === 'summary' && f.expected.includes('length')));
  assert.ok(failures.some(f => f.path === 'files' && f.expected.includes('items')));
  assert.ok(failures.some(f => f.path === 'metrics.passed'));
  assert.ok(failures.some(f => f.path === 'metrics.score'));
  assert.ok(engine.validateResult('{bad json', schema).some(f => f.expected === 'parseable JSON'));
  assert.ok(engine.validateResult(good, 'not json').some(f => f.path === '(schema)'));
  const rows = [{ assignment: { id: 'bad-result' }, failures, selected: true }];
  const plan = engine.correctionPlan(rows, engine.sampleRoster(), 'builder', 'reviewer');
  finishShape(plan);
  assert.equal(plan.steps.length, 2);
  assert.deepEqual(plan.steps[1].after, ['correct-results']);
  assert.equal(plan.steps[1].review, true);
  assert.ok(plan.steps[0].task.includes('metrics.passed'));
  assert.throws(() => engine.correctionPlan(rows, engine.sampleRoster(), 'builder', 'missing'), /real non-manager/);
  assert.throws(() => engine.correctionPlan([{ ...rows[0], selected: false }], engine.sampleRoster(), 'builder', 'reviewer'), /Select at least one/);
}

// Shared mission validation edge cases.
{
  assert.throws(() => engine.exactPlan('x', []), /1-20/);
  assert.throws(() => engine.exactPlan('x', [{ id: 'bad id!', bot_id: 'b', task: 't', after: [], checks: [], review: false }]), /alphanumeric or hyphens/);
  assert.throws(() => engine.exactPlan('x', [{ id: 'ok', bot_id: 'b', task: '', after: [], checks: [], review: false }]), /needs a task/);
}

console.log('recovery suite tests passed');
