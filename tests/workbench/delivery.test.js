'use strict';

const assert = require('node:assert/strict');

global.window = {
  McLab: {
    register: function (suite) {
      global.s = suite;
    }
  }
};

const engine = require('../../web/lab/delivery.js');

assert.equal(global.s.id, 'delivery');
assert.equal(global.s.tools.length, 5);
assert.deepEqual(global.s.tools.map((tool) => tool.id), [
  'delivery-1',
  'delivery-2',
  'delivery-3',
  'delivery-4',
  'delivery-5'
]);
assert.equal(global.s.engine, engine);

function testDag() {
  const result = engine.planDag([
    { id: 'a', title: 'A', duration: 2, deps: '' },
    { id: 'b', title: 'B', duration: 4, deps: 'a' },
    { id: 'c', title: 'C', duration: 1, deps: 'b' },
    { id: 'd', title: 'D', duration: 1, deps: 'a' }
  ]);
  assert.equal(result.ok, true);
  assert.equal(result.duration, 7);
  assert.deepEqual(result.criticalPath, ['a', 'b', 'c']);
  const byId = Object.fromEntries(result.tasks.map((task) => [task.id, task]));
  assert.equal(byId.c.critical, true);
  assert.equal(byId.d.critical, false);
  assert.equal(byId.d.slack, 4);
  assert.equal(byId.a.directDependents, 2);
  assert.ok(result.blockers.some((task) => task.id === 'a'));

  const cycle = engine.planDag([
    { id: 'a', duration: 1, deps: 'b' },
    { id: 'b', duration: 1, deps: 'a' }
  ]);
  assert.equal(cycle.ok, false);
  assert.match(cycle.errors[0], /cycle/i);
  assert.ok(cycle.cycle.includes('a'));
  assert.ok(cycle.cycle.includes('b'));

  const missing = engine.planDag([{ id: 'a', duration: 1, deps: 'missing' }]);
  assert.equal(missing.ok, false);
  assert.match(missing.errors.join('\n'), /missing task/i);

  const duplicate = engine.planDag([
    { id: 'a', duration: 1 },
    { id: 'a', duration: 2 }
  ]);
  assert.equal(duplicate.ok, false);
  assert.match(duplicate.errors.join('\n'), /duplicate/i);

  const negative = engine.planDag([{ id: 'a', duration: -1 }]);
  assert.equal(negative.ok, false);
}

function testMonteCarlo() {
  const input = {
    tasks: [
      { id: 'a', optimistic: 1, mostLikely: 2, pessimistic: 3, deps: '' },
      { id: 'b', optimistic: 2, mostLikely: 3, pessimistic: 5, deps: 'a' }
    ]
  };
  const options = { startDate: '2026-01-05', iterations: 300, seed: 7 };
  const result = engine.simulateSchedule(input, options);
  assert.equal(result.ok, true);
  assert.equal(result.iterations, 300);
  assert.ok(result.duration.p10 <= result.duration.p50);
  assert.ok(result.duration.p50 <= result.duration.p80);
  assert.ok(result.duration.p80 <= result.duration.p90);
  assert.match(result.dates.p50, /^\d{4}-\d{2}-\d{2}$/);
  assert.ok(result.dates.p10 <= result.dates.p50);
  assert.ok(result.dates.p50 <= result.dates.p90);
  assert.equal(result.criticality.find((task) => task.id === 'a').frequency, 1);
  assert.equal(result.criticality.find((task) => task.id === 'b').frequency, 1);

  const repeat = engine.simulateSchedule(input, options);
  assert.deepEqual(repeat.duration, result.duration);
  assert.deepEqual(repeat.dates, result.dates);

  const badOrder = engine.simulateSchedule({
    tasks: [{ id: 'bad', optimistic: 5, mostLikely: 2, pessimistic: 8 }]
  }, options);
  assert.equal(badOrder.ok, false);
  assert.match(badOrder.errors.join('\n'), /optimistic <= most likely <= pessimistic/);

  const cycle = engine.simulateSchedule({
    tasks: [
      { id: 'a', optimistic: 1, mostLikely: 1, pessimistic: 1, deps: 'b' },
      { id: 'b', optimistic: 1, mostLikely: 1, pessimistic: 1, deps: 'a' }
    ]
  }, options);
  assert.equal(cycle.ok, false);
  assert.match(cycle.errors.join('\n'), /cycle/i);

  assert.equal(engine.addWorkdays('2026-01-02', 2), '2026-01-05');
  assert.equal(engine.addWorkdays('2026-01-03', 1), '2026-01-05');
}

function testSprint() {
  const base = {
    startDate: '2026-01-05',
    sprintDays: 5,
    people: [
      { id: 'alice', name: 'Alice', skills: 'backend, api', hoursPerDay: 5, availability: 100, vacations: '' },
      { id: 'bob', name: 'Bob', skills: 'frontend', hoursPerDay: 5, availability: 100, vacations: '2026-01-06' }
    ],
    tasks: [
      { id: 'api', title: 'API', estimate: 10, skills: 'backend, api', priority: 5 },
      { id: 'ui', title: 'UI', estimate: 8, skills: 'frontend', priority: 5 }
    ]
  };
  const result = engine.planSprint(base);
  assert.equal(result.ok, true);
  assert.equal(result.totals.capacity, 45);
  assert.equal(result.totals.assigned, 18);
  assert.equal(result.unassigned.length, 0);
  assert.equal(result.conflicts.length, 0);
  assert.equal(result.assignments.find((row) => row.task === 'api').assignee, 'alice');
  assert.equal(result.assignments.find((row) => row.task === 'ui').assignee, 'bob');
  assert.equal(result.people.find((person) => person.id === 'bob').vacationWorkdays, 1);

  const overloaded = engine.planSprint({
    startDate: base.startDate,
    sprintDays: base.sprintDays,
    people: base.people,
    tasks: [{ id: 'large', estimate: 30, skills: 'backend', priority: 5 }]
  });
  assert.equal(overloaded.ok, true);
  assert.equal(overloaded.conflicts.length, 1);
  assert.match(overloaded.conflicts[0].message, /over capacity/i);

  const gap = engine.planSprint({
    startDate: base.startDate,
    sprintDays: base.sprintDays,
    people: base.people,
    tasks: [{ id: 'market', estimate: 4, skills: 'marketing', priority: 5 }]
  });
  assert.equal(gap.ok, true);
  assert.equal(gap.unassigned.length, 1);
  assert.match(gap.unassigned[0].reason, /skill coverage/i);

  const duplicate = engine.planSprint({
    startDate: base.startDate,
    sprintDays: base.sprintDays,
    people: [
      { id: 'alice', skills: 'backend', hoursPerDay: 5 },
      { id: 'alice', skills: 'backend', hoursPerDay: 5 }
    ],
    tasks: [{ id: 'x', estimate: 1, skills: 'backend' }]
  });
  assert.equal(duplicate.ok, false);
  assert.match(duplicate.errors.join('\n'), /duplicate person/i);

  const invalidTask = engine.planSprint({
    startDate: base.startDate,
    sprintDays: base.sprintDays,
    people: base.people,
    tasks: [{ id: 'bad', estimate: -2, skills: 'backend' }]
  });
  assert.equal(invalidTask.ok, false);
}

function testPriority() {
  const input = {
    weights: { value: 100, confidence: 0, strategic: 0, risk: 0, effort: 0 },
    features: [
      { id: 'rocket', name: 'Rocket', value: 10, confidence: 4, strategic: 4, risk: 4, effort: 8 },
      { id: 'cheap', name: 'Cheap', value: 3, confidence: 8, strategic: 8, risk: 8, effort: 1 },
      { id: 'middle', name: 'Middle', value: 6, confidence: 6, strategic: 6, risk: 6, effort: 4 }
    ]
  };
  const result = engine.prioritizeFeatures(input);
  assert.equal(result.ok, true);
  assert.equal(result.features[0].id, 'rocket');
  assert.equal(result.features[0].rank, 1);
  assert.equal(result.features.length, 3);
  assert.equal(result.sensitivity.length, 3);
  assert.ok(result.pareto.includes('rocket'));
  assert.ok(result.pareto.includes('cheap'));
  assert.ok(result.sensitivity.every((row) => row.bestRank <= row.worstRank));

  const zeroWeights = engine.prioritizeFeatures({
    weights: { value: 0, confidence: 0, strategic: 0, risk: 0, effort: 0 },
    features: input.features
  });
  assert.equal(zeroWeights.ok, false);
  assert.match(zeroWeights.errors.join('\n'), /weight/i);

  const invalidScore = engine.prioritizeFeatures({
    weights: input.weights,
    features: [{ id: 'bad', value: 11, confidence: 5, strategic: 5, risk: 5, effort: 2 }]
  });
  assert.equal(invalidScore.ok, false);
  assert.match(invalidScore.errors.join('\n'), /between 0 and 10/i);

  const invalidEffort = engine.prioritizeFeatures({
    weights: input.weights,
    features: [{ id: 'bad', value: 5, confidence: 5, strategic: 5, risk: 5, effort: 0 }]
  });
  assert.equal(invalidEffort.ok, false);
}

function testRisks() {
  const result = engine.analyzeRisks({
    asOf: '2026-01-01',
    risks: [
      {
        id: 'dependency',
        title: 'External dependency slips',
        probability: 4,
        impact: 5,
        residualProbability: 2,
        residualImpact: 4,
        owner: 'Alice',
        mitigation: 'Contract tests and fallback',
        status: 'mitigating',
        due: '2026-01-10'
      },
      {
        id: 'closed-risk',
        title: 'Closed risk',
        probability: 2,
        impact: 2,
        residualProbability: 1,
        residualImpact: 1,
        owner: 'Bob',
        mitigation: 'Done',
        status: 'closed',
        due: ''
      }
    ]
  });
  assert.equal(result.ok, true);
  assert.equal(result.totals.count, 2);
  assert.equal(result.totals.openCount, 1);
  assert.equal(result.totals.inherentExposure, 24);
  assert.equal(result.totals.residualExposure, 8);
  const dependency = result.risks.find((risk) => risk.id === 'dependency');
  assert.equal(dependency.inherent, 20);
  assert.equal(dependency.residual, 8);
  assert.equal(dependency.reduction, 12);
  assert.equal(result.inherentMatrix[4][3].count, 1);
  assert.equal(result.residualMatrix[3][1].count, 1);

  const hygiene = engine.analyzeRisks({
    asOf: '2026-02-01',
    risks: [{
      id: 'hygiene',
      probability: 4,
      impact: 4,
      residualProbability: 4,
      residualImpact: 4,
      owner: '',
      mitigation: '',
      status: 'open',
      due: '2026-01-01'
    }]
  });
  assert.equal(hygiene.ok, true);
  assert.ok(hygiene.alerts.some((alert) => /owner/i.test(alert.message)));
  assert.ok(hygiene.alerts.some((alert) => /no mitigation/i.test(alert.message)));
  assert.ok(hygiene.alerts.some((alert) => /due date/i.test(alert.message)));
  assert.ok(hygiene.alerts.some((alert) => /residual exposure/i.test(alert.message)));

  const invalid = engine.analyzeRisks({
    risks: [{ id: 'bad', probability: 6, impact: 3, residualProbability: 2, residualImpact: 2 }]
  });
  assert.equal(invalid.ok, false);
  assert.match(invalid.errors.join('\n'), /integer from 1 to 5/i);

  const empty = engine.analyzeRisks({ risks: [] });
  assert.equal(empty.ok, false);
}

testDag();
testMonteCarlo();
testSprint();
testPriority();
testRisks();

console.log('delivery suite tests passed');
